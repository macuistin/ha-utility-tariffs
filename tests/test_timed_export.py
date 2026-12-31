"""Typed-in rates with export prices by time of day, and timed rates that need their own names."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from utility_tariffs_lib.tariff import SlotEnergy

from custom_components.utility_tariffs.const import CONF_IMPORT_ENERGY, DOMAIN
from custom_components.utility_tariffs.manual import uses_holidays
from tests.options_support import open_menu
from tests.support.fuel import NOON, coordinator_of, setup_fuel, state_of, subentry_of
from tests.support.history import DUBLIN, fill_october
from tests.support.manual import BASE, flow_step, to_base_form
from tests.support.meters import METER, set_meter

EVENING = {"name": "Evening", "rate": 0.03, "start": "16:00:00", "end": "21:00:00"}
TOP_UP = {"name": "Top up", "rate": 0.15, "start": "18:00:00", "end": "20:00:00"}
PLAIN = {"holidays": "normal"}
RATES = {**BASE, "discount_months": 0, "timezone": "Europe/Dublin", "periods": []}


async def _menu(hass: HomeAssistant, result: Any, *steps: str) -> Any:
    for step in steps:
        result = await flow_step(hass, result, {"next_step_id": step})
    return result


async def _to_shape(hass: HomeAssistant, template: str, service: str = "electricity") -> Any:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    for answer in ({"service": service}, {"country": "IE"}, {"tariff": "Type in my own rates"},
                   {"template": template}):
        result = await flow_step(hass, result, answer)
    return result


async def test_export_prices_by_time_of_day_are_saved(
    hass: HomeAssistant, use_store: Callable[..., Path]
) -> None:
    result = await flow_step(hass, await to_base_form(hass), {**BASE, "export_rate": 0.01})
    result = await _menu(hass, result, "manual_export")
    assert result["menu_options"] == ["manual_export_period", "manual_more"]
    for price in (EVENING, TOP_UP):
        result = await _menu(hass, result, "manual_export_period")
        result = await flow_step(hass, result, {**price, **PLAIN})
        assert result["step_id"] == "manual_export"
    assert "Top up: 0.15, 18:00" in result["description_placeholders"]["timed"]
    result = await _menu(hass, result, "manual_more", "manual_done")
    result = await flow_step(hass, result, {})

    saved = subentry_of(result["result"]).data["manual"]
    assert saved["export_periods"] == [{**EVENING, **PLAIN}, {**TOP_UP, **PLAIN}]
    assert saved["periods"] == []


async def test_the_export_price_follows_the_time_of_day(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    prices = {}
    for hour in (12, 17, 19):
        freezer.move_to(NOON.replace("12:00", f"{hour}:00"))
        rates = {**RATES, "export_rate": 0.01, "export_periods": [EVENING, TOP_UP]}
        entry = await setup_fuel(hass, {"manual": rates, "name": "Mine", "entity_key": "manual"})
        prices[hour] = float(state_of(hass, "export_price"))
        await hass.config_entries.async_remove(entry.entry_id)
    assert prices == {12: 0.01, 17: 0.03, 19: 0.15}


async def test_an_export_price_can_be_changed_and_removed_and_survives_an_edit(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    rates = {**RATES, "export_periods": [EVENING, TOP_UP]}
    entry = await setup_fuel(hass, {"manual": rates, "name": "My plan", "entity_key": "manual"})
    flow_id = (await open_menu(hass, entry.entry_id))["flow_id"]

    async def step(answer: dict[str, Any]) -> Any:
        return await hass.config_entries.options.async_configure(flow_id, answer)

    for name in ("tariff_electricity", "manual_edit"):
        await step({"next_step_id": name})
    await step(dict(BASE))
    await step({"next_step_id": "manual_export"})
    await step({"next_step_id": "manual_export_pick"})
    result = await step({"timed_rate": "0"})
    assert result["step_id"] == "manual_export_change"
    result = await step({**EVENING, **PLAIN, "name": "Top up", "remove": False})
    assert result["errors"] == {"name": "rate_name_used"}
    await step({**EVENING, **PLAIN, "rate": 0.04, "remove": False})
    await step({"next_step_id": "manual_export_pick"})
    await step({"timed_rate": "1"})
    result = await step({**TOP_UP, **PLAIN, "remove": True})
    assert result["step_id"] == "manual_export"
    await step({"next_step_id": "manual_more"})
    await step({"next_step_id": "manual_done"})
    await step({"switch_day": "2026-11-14", "correction": True})
    await hass.async_block_till_done()

    saved = subentry_of(entry).data["manual"]["export_periods"]
    assert saved == [{**EVENING, **PLAIN, "rate": 0.04}]
    hass.config_entries.options.async_abort(flow_id)


async def test_gas_has_no_export_prices(
    hass: HomeAssistant, use_store: Callable[..., Path]
) -> None:
    result = await flow_step(hass, await _to_shape(hass, "blank", "gas"), dict(BASE))
    assert result["menu_options"] == ["manual_period", "manual_done"]


async def test_the_hours_of_a_shape_can_be_changed(
    hass: HomeAssistant, use_store: Callable[..., Path]
) -> None:
    result = await _to_shape(hass, "peak_offpeak")
    shown = {
        str(key): key.default() for key in result["data_schema"].schema if callable(key.default)
    }
    assert (shown["timed_start"], shown["timed_end"]) == ("17:00:00", "19:00:00")

    peak = {"timed_rate": 0.37, "timed_start": "16:00:00", "timed_end": "23:00:00"}
    typed = {**BASE, "base_rate_name": "Shoulder", **peak}
    refused = await flow_step(hass, result, {**typed, "timed_end": "16:00:00"})
    assert refused["errors"] == {"base": "empty_period"}
    result = await flow_step(hass, result, typed)
    result = await _menu(hass, result, "manual_period")
    offpeak = {"name": "Offpeak", "rate": 0.0, "start": "11:00:00", "end": "14:00:00", **PLAIN}
    result = await flow_step(hass, result, offpeak)
    result = await flow_step(hass, await _menu(hass, result, "manual_done"), {})

    saved = subentry_of(result["result"]).data["manual"]
    assert [(p["name"], p["start"], p["end"]) for p in saved["periods"]] == [
        ("Peak", "16:00:00", "23:00:00"), ("Offpeak", "11:00:00", "14:00:00"),
    ]


async def test_a_name_already_used_is_refused_with_the_reason(
    hass: HomeAssistant, use_store: Callable[..., Path]
) -> None:
    form = await _to_shape(hass, "peak_offpeak")
    result = await flow_step(hass, form, {**BASE, "base_rate_name": "Peak"})
    assert result["errors"] == {"base_rate_name": "rate_name_used"}

    result = await flow_step(hass, form, {**BASE, "base_rate_name": "Shoulder"})
    result = await _menu(hass, result, "manual_period")
    for name in ("Peak", "Shoulder"):
        typed = {"name": name, "rate": 0.4, "start": "16:00:00", "end": "23:00:00", **PLAIN}
        result = await flow_step(hass, result, typed)
        assert result["errors"] == {"name": "rate_name_used"}


def test_a_holiday_rule_on_an_export_price_counts() -> None:
    assert not uses_holidays({**RATES, "export_periods": [EVENING]})
    assert uses_holidays({**RATES, "export_periods": [{**EVENING, "holidays": "weekend"}]})


async def test_plans_with_no_export_price_are_ranked_with_the_timed_export_prices(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    set_meter(hass, METER, 100.0)
    rates = {**RATES, "export_rate": 0.01, "export_periods": [{**TOP_UP, "rate": 0.60}]}
    entry = await setup_fuel(
        hass, {"manual": rates, "name": "Mine", "entity_key": "manual"},
        options={CONF_IMPORT_ENERGY: METER},
    )
    coordinator = coordinator_of(entry)
    fill_october(coordinator)
    for day in range(1, 32):
        start = datetime(2026, 10, day, 18, tzinfo=DUBLIN)
        coordinator.accountant.store.history.record(
            SlotEnergy({"export": 4.0}), start, start + timedelta(minutes=30)
        )

    await coordinator.ranker.async_refresh(date(2026, 11, 14))

    ranking = coordinator.ranker.ranking
    # Flat is paid the same 0.60 for the evening export, so its cheaper import makes it cheapest.
    # At the 0.01 of the rest of the day it would come second.
    assert ranking.cheapest == "P Energy Flat"
    lines = coordinator.ranker.range_lines[1]
    exported = {name: min(line["paid"] for line in plan) for name, plan in lines.items()}
    assert exported["P Energy Flat"] == exported["Your plan"] == -64.8
    # Both are priced over the same bill, 31 days from the 5th, though Flat's own begins on the 1st.
    standing = {name: line["paid"] for name, plan in lines.items() for line in plan
                if line["line"] == "Standing"}
    assert standing == {"P Energy Flat": 15.5, "Your plan": 18.6}
