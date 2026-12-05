"""The previous price, day figures, rating and the get_prices action, on a real Home Assistant."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er

from custom_components.utility_tariffs.const import DOMAIN
from tests.support.fuel import NOON, setup_fuel, state_of


async def test_the_previous_price_is_the_one_before_the_current_band(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass)

    assert state_of(hass, "previous_import_price") == "0.15"


async def test_the_previous_price_is_known_just_after_midnight(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to("2026-11-15 00:30:00+00:00")  # night since 23:00, day before it at 0.30
    await setup_fuel(hass)

    assert state_of(hass, "import_price") == "0.15"
    assert state_of(hass, "previous_import_price") == "0.3"


async def test_the_day_figures_weight_each_price_by_its_time(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass)

    assert state_of(hass, "lowest_import_price_today") == "0.15"
    assert state_of(hass, "highest_import_price_today") == "0.3"
    # 9 hours at 0.15 and 15 hours at 0.30
    assert float(state_of(hass, "average_import_price_today")) == pytest.approx(0.24375)


async def test_the_export_day_figures_are_off_until_asked_for(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass)

    registry = er.async_get(hass)
    for key in ("lowest", "highest", "average"):
        entity = registry.async_get(f"sensor.electricity_tariff_{key}_export_price_today")
        assert entity is not None and entity.disabled_by is er.RegistryEntryDisabler.INTEGRATION
    assert registry.async_get("sensor.electricity_tariff_lowest_import_price_today").disabled_by is None


async def test_the_rating_places_the_price_in_the_day(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass)

    assert state_of(hass, "import_price_rating") == "very_high"
    freezer.move_to("2026-11-14 03:00:00+00:00")
    await hass.config_entries.async_reload(hass.config_entries.async_entries(DOMAIN)[0].entry_id)
    await hass.async_block_till_done()
    assert state_of(hass, "import_price_rating") == "very_low"


async def _prices(hass: HomeAssistant, entry_id: str, **fields: str) -> dict:
    return await hass.services.async_call(
        DOMAIN, "get_prices", {"config_entry_id": entry_id, **fields},
        blocking=True, return_response=True,
    )


async def test_get_prices_returns_each_stretch_cut_to_the_range(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    entry = await setup_fuel(hass)

    reply = await _prices(
        hass, entry.entry_id, start="2026-11-14 22:00:00", end="2026-11-15 01:00:00"
    )

    assert reply["currency"] == "EUR" and reply["unit"] == "EUR/kWh"
    assert reply["complete"] is True
    assert reply["known_until"] == "2026-11-28T00:00:00+00:00"
    assert reply["prices"] == [
        {"start": "2026-11-14T22:00:00+00:00", "end": "2026-11-14T23:00:00+00:00",
         "import_price": 0.3, "export_price": 0.0, "import_band": "Day", "export_band": "Export", "source": "fixed"},
        {"start": "2026-11-14T23:00:00+00:00", "end": "2026-11-15T01:00:00+00:00",
         "import_price": 0.15, "export_price": 0.0, "import_band": "Night", "export_band": "Export", "source": "fixed"},
    ]


async def test_get_prices_defaults_to_the_next_day_from_now(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    entry = await setup_fuel(hass)

    reply = await _prices(hass, entry.entry_id)

    assert reply["prices"][0]["start"] == "2026-11-14T12:00:00+00:00"
    assert reply["prices"][-1]["end"] == "2026-11-15T12:00:00+00:00"


async def test_get_prices_says_when_the_range_goes_past_the_held_prices(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    entry = await setup_fuel(hass)

    reply = await _prices(
        hass, entry.entry_id, start="2026-11-27 20:00:00", end="2026-12-01 06:00:00"
    )

    assert reply["complete"] is False
    assert reply["prices"][-1]["end"] == "2026-11-28T00:00:00+00:00"


async def test_get_prices_for_a_range_with_no_prices_is_empty_not_complete(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    entry = await setup_fuel(hass)

    reply = await _prices(hass, entry.entry_id, start="2026-12-01 00:00:00", end="2026-12-02 00:00:00")

    assert reply["prices"] == [] and reply["complete"] is False


async def test_get_prices_refuses_an_end_before_the_start(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    entry = await setup_fuel(hass)

    with pytest.raises(ServiceValidationError):
        await _prices(hass, entry.entry_id, start="2026-11-14 12:00:00", end="2026-11-14 11:00:00")


def _enable(hass: HomeAssistant, keys: list[str]) -> None:
    registry = er.async_get(hass)
    for key in keys:
        registry.async_update_entity(f"sensor.electricity_tariff_{key}", disabled_by=None)


async def test_tomorrows_figures_are_off_until_asked_for(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass)

    registry = er.async_get(hass)
    for flow in ("import", "export"):
        for key in ("lowest", "highest", "average"):
            entity = registry.async_get(f"sensor.electricity_tariff_{key}_{flow}_price_tomorrow")
            assert entity is not None
            assert entity.disabled_by is er.RegistryEntryDisabler.INTEGRATION


async def test_tomorrows_figures_are_the_prices_of_the_whole_day(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    entry = await setup_fuel(hass)
    _enable(hass, ["lowest_import_price_tomorrow", "highest_import_price_tomorrow",
                   "average_import_price_tomorrow"])
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    assert state_of(hass, "lowest_import_price_tomorrow") == "0.15"
    assert state_of(hass, "highest_import_price_tomorrow") == "0.3"
    assert float(state_of(hass, "average_import_price_tomorrow")) == pytest.approx(0.24375)


PRICE_FIGURES = (
    "lowest_import_price_time_today",
    "highest_import_price_time_today",
    "lowest_import_price_time_tomorrow",
    "import_price_as_a_share_of_today_s_highest",
    "cheaper_periods_today",
)


async def _setup_with_price_figures(hass: HomeAssistant) -> None:
    """Set up, enable the figures that are off by default, and reload so they exist."""
    await setup_fuel(hass)
    registry = er.async_get(hass)
    for key in PRICE_FIGURES:
        entity = registry.async_get(f"sensor.electricity_tariff_{key}")
        assert entity is not None and entity.disabled_by is er.RegistryEntryDisabler.INTEGRATION
        registry.async_update_entity(entity.entity_id, disabled_by=None)
    await hass.config_entries.async_reload(hass.config_entries.async_entries(DOMAIN)[0].entry_id)
    await hass.async_block_till_done()


async def test_the_price_figures_report_the_day_from_the_held_slots(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await _setup_with_price_figures(hass)

    assert state_of(hass, "lowest_import_price_time_today") == "2026-11-14T00:00:00+00:00"
    assert state_of(hass, "highest_import_price_time_today") == "2026-11-14T08:00:00+00:00"
    assert state_of(hass, "lowest_import_price_time_tomorrow") == "2026-11-15T00:00:00+00:00"
    assert state_of(hass, "import_price_as_a_share_of_today_s_highest") == "100.0"
    assert state_of(hass, "cheaper_periods_today") == "18"


def _attributes(hass: HomeAssistant, key: str) -> dict:
    entity_id = next(
        entity.entity_id
        for entity in er.async_get(hass).entities.values()
        if entity.unique_id.endswith(f"_{key}")
    )
    state = hass.states.get(entity_id)
    assert state is not None
    return dict(state.attributes)


async def test_the_price_sensor_lists_today_in_the_nordpool_shape(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass)

    attributes = _attributes(hass, "import_price")

    today = attributes["raw_today"]
    assert [set(row) for row in today] == [{"start", "end", "value"}] * len(today)
    assert today[0]["start"].isoformat() == "2026-11-14T00:00:00+00:00"
    assert today[-1]["end"].isoformat() == "2026-11-15T00:00:00+00:00"
    assert {row["value"] for row in today} == {0.15, 0.3}
    assert attributes["unit"] == "EUR/kWh"


async def test_tomorrow_is_listed_once_its_whole_day_is_priced(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass)

    attributes = _attributes(hass, "import_price")

    assert attributes["tomorrow_valid"] is True
    assert attributes["raw_tomorrow"][0]["start"].isoformat() == "2026-11-15T00:00:00+00:00"
    assert attributes["raw_tomorrow"][-1]["end"].isoformat() == "2026-11-16T00:00:00+00:00"


async def test_the_forecast_runs_from_now_in_the_evcc_shape(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass)

    forecast = _attributes(hass, "import_price")["forecast"]

    assert forecast[0] == {
        "start": "2026-11-14T12:00:00+00:00", "end": "2026-11-14T23:00:00+00:00", "value": 0.3,
    }
    assert forecast[-1]["end"] == "2026-11-16T12:00:00+00:00"


async def test_other_sensors_carry_no_day_lists(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass)

    assert "raw_today" not in _attributes(hass, "previous_import_price")
