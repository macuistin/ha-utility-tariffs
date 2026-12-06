"""Read-only tools for an AI assistant, offered through Home Assistant's Assist API.

An assistant sees an exposed entity's state and a few attributes, so the plan name, the cheap
window and the bill's detail never reach it. These tools answer those questions. They only read,
they ask nothing of the internet, and they return figures, so the assistant words the answer in
the language the user speaks. The same tools are served to an MCP client by Home Assistant.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import TYPE_CHECKING, Any

import probatio
from homeassistant.components.llm import LLMTools
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.llm import (
    LLM_API_ASSIST,
    LLMContext,
    Tool,
    ToolAnnotations,
    ToolInput,
    ToolResult,
)
from homeassistant.util import dt as dt_util

from .const import DOMAIN, SERVICE_ELECTRICITY, SERVICES
from .plan_search import summary
from .priced import revised_bill_now, saving_now
from .windows import current_window

if TYPE_CHECKING:
    from .coordinator import TariffCoordinator

READ_ONLY = ToolAnnotations(read_only=True, destructive=False, idempotent=True, open_world=False)
FUEL = probatio.Optional("fuel", description="electricity or gas. Electricity when left out.")
DEFAULT_MINUTES = 120


def _coordinator(hass: HomeAssistant, args: dict[str, Any]) -> TariffCoordinator | None:
    """The followed fuel the question is about, or None when it is not followed."""
    fuel = args.get("fuel", SERVICE_ELECTRICITY)
    for entry in hass.config_entries.async_entries(DOMAIN):
        runtime = getattr(entry, "runtime_data", None)
        for coordinator in () if runtime is None else runtime.values():
            if coordinator.service == fuel:
                found: TariffCoordinator = coordinator
                return found
    return None


def _money(value: float | Decimal) -> float:
    return round(float(value), 2)


class _TariffTool(Tool):
    """What the tools share: the fuel, the answer to give when there is none, the annotations."""

    integration = DOMAIN
    annotations = READ_ONLY
    parameters = probatio.Schema({FUEL: probatio.In(SERVICES)})

    async def async_call(
        self, hass: HomeAssistant, tool_input: ToolInput, llm_context: LLMContext
    ) -> ToolResult:
        coordinator = _coordinator(hass, tool_input.tool_args)
        if coordinator is None:
            return ToolResult(data={"error": "That fuel is not followed."}, error=True)
        answer = self.answer(coordinator, tool_input.tool_args)
        if answer is None:
            return ToolResult(data={"available": False, "reason": self.missing})
        return ToolResult(data={"available": True, **answer})

    missing = "Not enough has been recorded yet."

    def answer(self, coordinator: TariffCoordinator, args: dict[str, Any]) -> dict[str, Any] | None:
        raise NotImplementedError


class BillTool(_TariffTool):
    name = f"{DOMAIN}__get_bill"
    title = "Get the electricity bill so far"
    description = (
        "The bill so far in the current bill period, priced from the home's own meters, with how "
        "many days it covers. Use it for 'what is my bill so far'."
    )
    missing = "No energy meter is set, or nothing has been recorded in this bill period."

    def answer(self, coordinator: TariffCoordinator, args: dict[str, Any]) -> dict[str, Any] | None:
        bill = revised_bill_now(coordinator)
        if bill is None:
            return None
        days = sum(piece.days for _, piece in bill.pieces)
        return {
            "bill_so_far": _money(bill.total),
            "currency": coordinator.data.definition.currency,
            "days_priced": days,
            "days_in_period": bill.latest.period_days,
            "period_ends": bill.latest.next_first_day.isoformat(),
        }


class SavingsTool(_TariffTool):
    name = f"{DOMAIN}__get_savings"
    title = "Get the saving from solar and a battery"
    description = (
        "What solar and a battery saved in the current bill period, against the same home with "
        "neither. Use it for 'how much have I saved'."
    )
    missing = "No house energy meter is set, so no saving can be worked out."

    def answer(self, coordinator: TariffCoordinator, args: dict[str, Any]) -> dict[str, Any] | None:
        saving = saving_now(coordinator)
        if saving is None:
            return None
        return {
            "saving": _money(saving.total),
            "currency": coordinator.data.definition.currency,
            "bill_so_far": _money(saving.actual.priced.total),
            "bill_without_solar_and_battery": _money(saving.without_system.priced.total),
        }


class CheapestPlanTool(_TariffTool):
    name = f"{DOMAIN}__get_cheapest_plan"
    title = "Get which plan is cheapest for this home"
    description = (
        "How the plan the home follows ranks against every plan in the store, priced over the "
        "home's own last whole bill, and the cheapest plan with what it would have saved. Use it "
        "for 'is my tariff the best one'. Do not answer that from general knowledge."
    )
    missing = "There is not enough recorded usage yet to compare plans."

    def answer(self, coordinator: TariffCoordinator, args: dict[str, Any]) -> dict[str, Any] | None:
        ranker = coordinator.ranker
        ranking = None if ranker is None else ranker.ranking
        if ranking is None:
            return None
        return {
            "your_rank": ranking.current_rank,
            "plans_compared": ranking.compared,
            "cheapest_plan": ranking.cheapest or "your own plan",
            "saving_on_cheapest_plan": _money(ranking.saving),
            "currency": coordinator.data.definition.currency,
            "worth_switching": ranking.worth_suggesting,
            "summary": summary(ranking, coordinator.labels),
        }


class BestTimeTool(_TariffTool):
    name = f"{DOMAIN}__get_cheapest_time"
    title = "Get the cheapest time to use electricity"
    description = (
        "The cheapest window today or tomorrow for a job of a given length, in the home's local "
        "time, with the average price a kWh. Use it for 'when is electricity cheapest'."
    )
    missing = "No window was found in the prices held."
    parameters = probatio.Schema(
        {
            FUEL: probatio.In(SERVICES),
            probatio.Optional(
                "minutes", description="How long the job runs, in minutes. 120 when left out."
            ): probatio.All(probatio.Coerce(int), probatio.Range(min=30, max=720)),
        }
    )

    def answer(self, coordinator: TariffCoordinator, args: dict[str, Any]) -> dict[str, Any] | None:
        data = coordinator.data
        minutes = args.get("minutes", DEFAULT_MINUTES)
        window = current_window(data, dt_util.now(), minutes)
        if window is None:
            return None
        zone = data.definition.timezone
        start, end = window.start.astimezone(zone), window.end.astimezone(zone)
        today = dt_util.now().astimezone(zone).date()
        return {
            "start": start.strftime("%H:%M"),
            "end": end.strftime("%H:%M"),
            "starts": _day_word(start.date(), today),
            "ends": _day_word(end.date(), today),
            "minutes": minutes,
            "average_price_per_kwh": round(float(window.average_price), 4),
            "currency": data.definition.currency,
        }


def _day_word(day: Any, today: Any) -> str:
    gap = day - today
    if gap == timedelta(0):
        return "today"
    return "tomorrow" if gap == timedelta(days=1) else day.isoformat()


@callback
def async_get_tools(hass: HomeAssistant, llm_context: LLMContext, api_id: str) -> LLMTools | None:
    """The tools for the Assist API, when a fuel is followed."""
    if api_id != LLM_API_ASSIST or not hass.config_entries.async_entries(DOMAIN):
        return None
    return LLMTools(tools=[BillTool(), SavingsTool(), CheapestPlanTool(), BestTimeTool()])
