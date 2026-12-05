"""A tariff typed in by the household, from the flow to the sensors."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.utility_tariffs.const import DOMAIN
from tests.helpers import without_bands
from tests.support.fuel import subentry_of
from tests.support.manual import BASE, flow_step, to_base_form


async def _make(hass: HomeAssistant):
    await hass.config.async_set_time_zone("Europe/Dublin")
    result = await to_base_form(hass)
    result = await flow_step(hass, result, BASE)
    assert result["step_id"] == "manual_more"
    result = await flow_step(hass, result, {"next_step_id": "manual_period"})
    result = await flow_step(
        hass, result, {"name": "Night", "rate": 0.12, "start": "23:00:00", "end": "08:00:00"}
    )
    result = await flow_step(hass, result, {"next_step_id": "manual_done"})
    result = await flow_step(hass, result, {})  # the meters and bill dates page, left empty
    await hass.async_block_till_done()
    return result


async def test_own_rates_make_an_entry_that_prices_the_day(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to("2026-11-14 12:00:00+00:00")
    result = await _make(hass)

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert subentry_of(result["result"]).data["name"] == "My plan"
    assert subentry_of(result["result"]).data["manual"]["periods"][0]["name"] == "Night"
    assert subentry_of(result["result"]).data["entity_key"] == "manual"
    assert hass.states.get("sensor.electricity_tariff_import_price").state == "0.327"
    assert hass.states.get("sensor.electricity_tariff_export_price").state == "0.19"
    assert hass.states.get("sensor.electricity_tariff_import_rate_band").state == "Day"


async def test_the_timed_rate_applies_at_night(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to("2026-11-14 23:30:00+00:00")
    await _make(hass)

    assert hass.states.get("sensor.electricity_tariff_import_price").state == "0.1308"
    assert hass.states.get("sensor.electricity_tariff_import_rate_band").state == "Night"


async def test_rates_that_cannot_be_written_down_keep_the_form(
    hass: HomeAssistant, use_store: Callable[..., Path]
) -> None:
    result = await to_base_form(hass)
    result = await flow_step(hass, result, {**BASE, "base_rate_name": ""})

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_tariff"}


async def test_a_period_that_starts_and_ends_together_is_refused(
    hass: HomeAssistant, use_store: Callable[..., Path]
) -> None:
    result = await to_base_form(hass)
    result = await flow_step(hass, result, BASE)
    result = await flow_step(hass, result, {"next_step_id": "manual_period"})
    result = await flow_step(
        hass, result, {"name": "Night", "rate": 0.1, "start": "01:00:00", "end": "01:00:00"}
    )

    assert result["errors"] == {"base": "empty_period"}


async def test_a_period_that_cannot_be_written_down_is_refused(
    hass: HomeAssistant, use_store: Callable[..., Path]
) -> None:
    result = await to_base_form(hass)
    result = await flow_step(hass, result, BASE)
    result = await flow_step(hass, result, {"next_step_id": "manual_period"})
    result = await flow_step(
        hass, result, {"name": "", "rate": 0.1, "start": "01:00:00", "end": "02:00:00"}
    )

    assert result["errors"] == {"base": "invalid_tariff"}


async def test_a_store_plan_can_be_swapped_for_own_rates_and_keep_its_entities(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    from homeassistant.config_entries import SOURCE_RECONFIGURE
    from homeassistant.helpers import entity_registry as er

    freezer.move_to("2026-11-14 12:00:00+00:00")
    await hass.config.async_set_time_zone("Europe/Dublin")
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    for key, value in (("service", "electricity"), ("country", "IE"), ("tariff", "P Energy \u2013 Flat")):
        result = await flow_step(hass, result, {key: value})
    result = await flow_step(hass, result, {})
    entry = result["result"]
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    before = {
        e.unique_id: e.entity_id
        for e in er.async_entries_for_config_entry(registry, entry.entry_id)
    }

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
    )
    result = await flow_step(hass, result, {"country": "IE"})
    result = await flow_step(hass, result, {"tariff": "Type in my own rates"})
    result = await flow_step(hass, result, {"template": "blank"})
    result = await flow_step(hass, result, BASE)
    result = await flow_step(hass, result, {"next_step_id": "manual_done"})
    result = await flow_step(hass, result, {})
    await hass.async_block_till_done()

    assert result["reason"] == "reconfigure_successful"
    assert "manual" in subentry_of(entry).data and "tariff" not in subentry_of(entry).data
    after = {
        e.unique_id: e.entity_id
        for e in er.async_entries_for_config_entry(registry, entry.entry_id)
    }
    assert without_bands(after) == without_bands(before)
    assert hass.states.get("sensor.electricity_tariff_import_price").state == "0.327"


@pytest.mark.parametrize(
    ("template", "base_name", "timed"),
    [
        ("flat", "All day", None),
        ("day_night", "Day", ("Night", "23:00:00", "08:00:00")),
        ("peak_offpeak", "Off-peak", ("Peak", "17:00:00", "19:00:00")),
        ("cheap_midday", "Day", ("Midday", "11:00:00", "15:00:00")),
        ("cheap_overnight", "Day", ("Overnight", "02:00:00", "06:00:00")),
    ],
)
async def test_each_template_fills_the_form_and_makes_a_valid_tariff(
    hass: HomeAssistant,
    use_store: Callable[..., Path],
    template: str,
    base_name: str,
    timed: tuple[str, str, str] | None,
) -> None:
    from custom_components.utility_tariffs.manual import problem_with

    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await flow_step(hass, result, {"service": "electricity"})
    result = await flow_step(hass, result, {"country": "IE"})
    result = await flow_step(hass, result, {"tariff": "Type in my own rates"})
    result = await flow_step(hass, result, {"template": template})
    fields = {str(key): key for key in result["data_schema"].schema}
    assert fields["base_rate_name"].default() == base_name
    assert ("timed_rate" in fields) == (timed is not None)

    typed = {**BASE, "base_rate_name": base_name}
    if timed is not None:
        typed["timed_rate"] = 0.12
    result = await flow_step(hass, result, typed)
    assert result["step_id"] == "manual_more"
    result = await flow_step(hass, result, {"next_step_id": "manual_done"})
    result = await flow_step(hass, result, {})
    saved = subentry_of(result["result"]).data["manual"]
    assert problem_with(saved, "My plan", "EUR") is None
    expected = []
    if timed is not None:
        expected = [{"name": timed[0], "start": timed[1], "end": timed[2], "rate": 0.12}]
    assert [
        {k: p[k] for k in ("name", "start", "end", "rate")} for p in saved["periods"]
    ] == expected
    assert "timed_rate" not in saved


async def test_a_template_price_that_cannot_be_used_keeps_the_form(
    hass: HomeAssistant, use_store: Callable[..., Path]
) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await flow_step(hass, result, {"service": "electricity"})
    result = await flow_step(hass, result, {"country": "IE"})
    result = await flow_step(hass, result, {"tariff": "Type in my own rates"})
    result = await flow_step(hass, result, {"template": "day_night"})

    result = await flow_step(hass, result, {**BASE, "base_rate_name": "", "timed_rate": 0.1})

    assert result["step_id"] == "manual"
    assert result["errors"] == {"base": "invalid_tariff"}


async def test_the_form_takes_the_homes_currency_and_the_countrys_vat(
    hass: HomeAssistant, use_store: Callable[..., Path]
) -> None:
    hass.config.currency = "GBP"  # the store lists the country in another currency
    result = await to_base_form(hass)

    assert result["step_id"] == "manual"
    defaults = {str(key): key.default() for key in result["data_schema"].schema}
    assert defaults["country"] == "IE"
    assert "currency" not in defaults
    assert defaults["vat_rate"] == 9.0
    unit = next(
        selector.config["unit_of_measurement"]
        for key, selector in result["data_schema"].schema.items()
        if str(key) == "base_rate"
    )
    assert unit == "GBP/kWh"


async def _make_weekend(hass: HomeAssistant, holidays: str):
    await hass.config.async_set_time_zone("Europe/Dublin")
    result = await to_base_form(hass)
    result = await flow_step(hass, result, BASE)
    result = await flow_step(hass, result, {"next_step_id": "manual_period"})
    result = await flow_step(
        hass,
        result,
        {
            "name": "Weekend", "rate": 0.10, "start": "00:00:00", "end": "23:59:00",
            "days": ["sat", "sun"], "holidays": holidays,
        },
    )
    result = await flow_step(hass, result, {"next_step_id": "manual_done"})
    result = await flow_step(hass, result, {})
    await hass.async_block_till_done()
    return result


async def test_a_rate_for_chosen_days_applies_only_on_those_days(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to("2026-11-14 12:00:00+00:00")  # a Saturday
    result = await _make_weekend(hass, "normal")

    saved = subentry_of(result["result"]).data["manual"]["periods"][0]
    assert saved["days"] == ["sat", "sun"]
    assert hass.states.get("sensor.electricity_tariff_import_rate_band").state == "Weekend"


async def test_a_rate_for_chosen_days_is_not_used_on_a_weekday(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to("2026-11-16 12:00:00+00:00")  # a Monday
    await _make_weekend(hass, "normal")

    assert hass.states.get("sensor.electricity_tariff_import_rate_band").state == "Day"


async def test_a_holiday_rule_is_saved_and_the_tariff_still_prices_without_a_calendar(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to("2026-11-16 12:00:00+00:00")
    result = await _make_weekend(hass, "weekend")

    assert subentry_of(result["result"]).data["manual"]["periods"][0]["holidays"] == "weekend"
    assert hass.states.get("sensor.electricity_tariff_import_rate_band").state == "Day"
