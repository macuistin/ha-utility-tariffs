"""The read-only tools an AI assistant can call, offered through Home Assistant's Assist API."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from pathlib import Path

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import Context, HomeAssistant

# The hook, and the schema library its tools use, are newer than the oldest Home Assistant.
pytest.importorskip("homeassistant.components.llm")
probatio = pytest.importorskip("probatio")

from homeassistant.helpers import llm  # noqa: E402
from homeassistant.setup import async_setup_component  # noqa: E402

from custom_components.utility_tariffs.const import CONF_IMPORT_ENERGY, DOMAIN  # noqa: E402
from tests.support.fuel import NOON, coordinator_of, setup_fuel  # noqa: E402
from tests.support.history import fill_october  # noqa: E402
from tests.support.meters import book_import, import_meter_setup, pass_minute  # noqa: E402

METER = "sensor.meter_in"
TODAY = date(2026, 11, 14)
CONTEXT = llm.LLMContext(
    platform="test", context=Context(), language="en", assistant="conversation", device_id=None
)


@pytest.fixture(autouse=True)
async def _llm(hass: HomeAssistant) -> None:
    assert await async_setup_component(hass, "llm", {})


async def _tools(hass: HomeAssistant) -> dict[str, llm.Tool]:
    api = await llm.async_get_api(hass, llm.LLM_API_ASSIST, CONTEXT)
    return {tool.name: tool for tool in api.tools}


async def _call(hass: HomeAssistant, name: str, **args: object) -> llm.ToolResult:
    tool = (await _tools(hass))[name]  # the API's own call path needs the conversation extras
    result = await tool.async_call(hass, llm.ToolInput(tool_name=name, tool_args=args), CONTEXT)
    assert isinstance(result, llm.ToolResult)
    return result


async def test_no_tools_before_a_fuel_is_followed(hass: HomeAssistant) -> None:
    assert not [name for name in await _tools(hass) if name.startswith(DOMAIN)]


async def test_seven_read_only_tools_are_offered(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass)

    ours = {n: t for n, t in (await _tools(hass)).items() if n.startswith(f"{DOMAIN}__")}

    assert set(ours) == {
        f"{DOMAIN}__{name}"
        for name in (
            "get_bill",
            "get_cost",
            "get_savings",
            "get_ways_to_save",
            "get_cheapest_plan",
            "get_cheapest_time",
            "get_price_now",
        )
    }
    assert all(t.annotations.read_only and not t.annotations.destructive for t in ours.values())
    assert all(t.integration == DOMAIN and t.description for t in ours.values())


async def test_the_bill_tool_answers_when_a_meter_is_set(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    _entry, accountant = await import_meter_setup(hass, freezer)
    book_import(accountant, 12, hour=9)
    await pass_minute(hass, freezer)  # the bill is priced again each minute

    answer = (await _call(hass, f"{DOMAIN}__get_bill")).data

    assert answer["currency"] == "EUR"
    assert answer["days_in_period"] == 30
    assert isinstance(answer["bill_so_far"], float)
    assert answer["energy_used_kwh"] > 0
    assert "projected_bill" in answer and "last_bill" in answer


async def test_the_bill_tool_says_so_without_a_meter(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass)

    result = await _call(hass, f"{DOMAIN}__get_bill")

    assert result.data["available"] is False
    assert "meter" in result.data["reason"]


async def test_the_savings_tool_needs_a_house_meter(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    hass.states.async_set(METER, "100", {"unit_of_measurement": "kWh"})
    await setup_fuel(hass, options={CONF_IMPORT_ENERGY: METER})

    result = await _call(hass, f"{DOMAIN}__get_savings")

    assert result.data["available"] is False


async def test_the_plan_tool_names_the_cheapest_plan(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    hass.states.async_set(METER, "100", {"unit_of_measurement": "kWh"})
    entry = await setup_fuel(hass, options={CONF_IMPORT_ENERGY: METER})
    coordinator = coordinator_of(entry)
    fill_october(coordinator)
    await coordinator.ranker.async_refresh(TODAY)
    ranking = coordinator.ranker.ranking

    answer = (await _call(hass, f"{DOMAIN}__get_cheapest_plan")).data

    assert answer["your_rank"] == ranking.current_rank
    assert answer["cheapest_plan"] == (ranking.cheapest or "your own plan")
    assert answer["saving_on_cheapest_plan"] == round(ranking.saving, 2)
    assert answer["summary"]


async def test_the_time_tool_gives_local_clock_times(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass)

    answer = (await _call(hass, f"{DOMAIN}__get_cheapest_time", minutes=60)).data

    assert answer["available"] is True
    assert len(answer["start"]) == 5 and answer["start"][2] == ":"
    assert answer["starts"] in {"today", "tomorrow"}
    assert answer["minutes"] == 60


async def test_a_fuel_that_is_not_followed_is_an_error(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass)

    result = await _call(hass, f"{DOMAIN}__get_bill", fuel="gas")

    assert result.error is True


async def test_the_tool_inputs_describe_themselves_to_a_model(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass)

    time_tool = (await _tools(hass))[f"{DOMAIN}__get_cheapest_time"]
    described = probatio.to_openapi(time_tool.parameters)

    assert set(described["properties"]) == {"fuel", "minutes"}
    assert not described.get("required")


async def test_the_cost_tool_prices_the_day_from_the_meter(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    _entry, accountant = await import_meter_setup(hass, freezer)
    book_import(accountant, 12, hour=9)

    today = (await _call(hass, f"{DOMAIN}__get_cost")).data
    yesterday = (await _call(hass, f"{DOMAIN}__get_cost", day="yesterday")).data

    assert today["day"] == "2026-11-14"
    assert today["cost"] > 0 and today["energy_used_kwh"] > 0
    assert yesterday["available"] is False


async def test_the_price_tool_gives_the_price_now_and_the_next_change(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass)

    answer = (await _call(hass, f"{DOMAIN}__get_price_now")).data

    assert answer["price_per_kwh"] > 0
    assert answer["currency"] == "EUR"
    assert "band" in answer


async def test_ways_to_save_wait_for_a_week_of_use(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    hass.states.async_set(METER, "100", {"unit_of_measurement": "kWh"})
    await setup_fuel(hass, options={CONF_IMPORT_ENERGY: METER})

    result = await _call(hass, f"{DOMAIN}__get_ways_to_save")

    assert result.data["available"] is False
