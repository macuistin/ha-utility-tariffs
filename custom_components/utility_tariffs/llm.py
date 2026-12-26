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

from .bill_lines import day_bill, projected_total
from .const import DOMAIN, SERVICE_ELECTRICITY, SERVICE_GAS
from .insight_sensor import recent
from .insights import savings_of
from .plan_search import summary
from .priced import last_bill_now, revised_bill_now, saving_now
from .windows import current_window

if TYPE_CHECKING:
    from .coordinator import TariffCoordinator

READ_ONLY = ToolAnnotations(read_only=True, destructive=False, idempotent=True, open_world=False)
FUEL = probatio.Optional("fuel", description="electricity or gas. Electricity when left out.")
DEFAULT_MINUTES = 120
# Water is left out: the answers speak of energy and kWh.
ENERGY_FUELS = (SERVICE_ELECTRICITY, SERVICE_GAS)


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
    parameters = probatio.Schema({FUEL: probatio.In(ENERGY_FUELS)})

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
        "The bill so far in the current bill period, priced from the home's own meters, with the "
        "energy used, how many days it covers, where the bill is heading by the end of the "
        "period and what the last bill was. Use it for 'what is my bill', 'how much energy have I "
        "used' and 'what will my bill be'."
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
            "energy_used_kwh": round(
                sum(sum(p.import_kwh_by_band.values()) for _, p in bill.pieces), 1
            ),
            "days_priced": days,
            "days_in_period": bill.latest.period_days,
            "period_ends": bill.latest.next_first_day.isoformat(),
            "projected_bill": _projected(coordinator, bill),
            "last_bill": _last_bill(coordinator),
        }


def _projected(coordinator: TariffCoordinator, bill: Any) -> float | None:
    """The bill for the whole period at the pace of the recent days, None while it is unknown."""
    accountant = coordinator.accountant
    if accountant is None:
        return None
    total = projected_total(
        accountant.store.history, coordinator.data, coordinator.fuel.options, bill
    )
    return None if total is None else _money(total)


def _last_bill(coordinator: TariffCoordinator) -> float | None:
    bill = last_bill_now(coordinator)
    return None if bill is None else _money(bill.total)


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
            FUEL: probatio.In(ENERGY_FUELS),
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


class CostTool(_TariffTool):
    name = f"{DOMAIN}__get_cost"
    title = "Get what electricity cost today or yesterday"
    description = (
        "What one day of electricity cost, priced from the home's own meters at the prices of "
        "that day, with the energy used. Use it for 'what did it cost today' and 'what did "
        "yesterday cost'."
    )
    parameters = probatio.Schema(
        {
            FUEL: probatio.In(ENERGY_FUELS),
            probatio.Optional("day", description="today or yesterday. Today when left out."): (
                probatio.In(("today", "yesterday"))
            ),
        }
    )
    missing = "No energy meter is set, or nothing has been recorded for that day."

    def answer(self, coordinator: TariffCoordinator, args: dict[str, Any]) -> dict[str, Any] | None:
        accountant = coordinator.accountant
        if accountant is None:
            return None
        zone = coordinator.data.definition.timezone
        day = dt_util.now().astimezone(zone).date()
        if args.get("day") == "yesterday":
            day -= timedelta(days=1)
        history = accountant.store.history
        if not any(d.coverage > 0 for d in history.between(day, day)):
            return None
        bill = day_bill(history, coordinator.data, coordinator.fuel.options, day)
        return {
            "day": day.isoformat(),
            "cost": _money(bill.priced.total),
            "energy_used_kwh": round(sum(bill.import_kwh_by_band.values()), 1),
            "currency": coordinator.data.definition.currency,
            "so_far": args.get("day") != "yesterday",
        }


class WaysToSaveTool(_TariffTool):
    name = f"{DOMAIN}__get_ways_to_save"
    title = "Get ways to pay less for electricity"
    description = (
        "What the last four weeks of the home's own use show it could save a month: a battery "
        "that runs out early, always-on load, or use that could move to a cheaper time. Each way "
        "has its kind and its worth a month. Use it for 'how can I save money' and 'where am I "
        "wasting electricity'."
    )
    missing = "Fewer than a week of use is recorded, so no way to save can be shown yet."

    def answer(self, coordinator: TariffCoordinator, args: dict[str, Any]) -> dict[str, Any] | None:
        found = recent(coordinator)
        savings = None if found is None else savings_of(found.days, found.rates)
        if found is None or savings is None:
            return None
        return {
            "per_month": _money(sum(s.amount for s in savings)),
            "currency": coordinator.data.definition.currency,
            "days_looked_at": len(found.days),
            "ways": [{"kind": s.kind, "per_month": _money(s.amount), **s.detail} for s in savings],
        }


class PriceNowTool(_TariffTool):
    name = f"{DOMAIN}__get_price_now"
    title = "Get the electricity price now and the next change"
    description = (
        "The price a kWh right now, its rate band, and the next time the price changes with the "
        "price after it, in the home's local time. Use it for 'what is the price now' and 'when "
        "does the price change'."
    )
    missing = "The prices held do not cover now."

    def answer(self, coordinator: TariffCoordinator, args: dict[str, Any]) -> dict[str, Any] | None:
        data, now = coordinator.data, dt_util.now()
        slot = data.slot_at(now)
        if slot is None:
            return None
        found: dict[str, Any] = {
            "price_per_kwh": round(float(slot.import_price), 4),
            "band": slot.import_band,
            "currency": data.definition.currency,
        }
        change = data.next_change(now)
        if change is not None:
            local = change.start.astimezone(data.definition.timezone)
            found |= {
                "next_change_at": local.strftime("%H:%M"),
                "next_change_day": _day_word(local.date(), now.astimezone(local.tzinfo).date()),
                "next_price_per_kwh": round(float(change.import_price), 4),
                "next_band": change.import_band,
            }
        return found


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
    return LLMTools(
        tools=[
            BillTool(),
            CostTool(),
            SavingsTool(),
            WaysToSaveTool(),
            CheapestPlanTool(),
            BestTimeTool(),
            PriceNowTool(),
        ]
    )
