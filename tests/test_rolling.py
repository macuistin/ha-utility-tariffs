"""Cost and saving over the last days, from the recorded history."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from custom_components.utility_tariffs.const import CONF_HOUSE_ENERGY, CONF_IMPORT_ENERGY
from tests.support.fuel import NOON, setup_fuel
from tests.support.meters import HOUSE, METER, pass_minute, set_meter

SAVING_30 = "sensor.electricity_tariff_saving_last_30_days"
COST_30 = "sensor.electricity_tariff_cost_last_30_days"
SAVING_TODAY = "sensor.electricity_tariff_saving_today"
SAVING_365 = "sensor.electricity_tariff_saving_last_365_days"
SAVING_PERIOD = "sensor.electricity_tariff_savings_this_bill_period"


async def _half_a_kwh_from_the_grid(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOON)
    set_meter(hass, METER, 100.0)
    set_meter(hass, HOUSE, 50.0)
    await setup_fuel(hass, options={CONF_IMPORT_ENERGY: METER, CONF_HOUSE_ENERGY: HOUSE})
    set_meter(hass, METER, 100.5)
    set_meter(hass, HOUSE, 51.0)
    await pass_minute(hass, freezer)


async def test_the_30_day_saving_is_on_and_the_others_are_off_until_enabled(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    await _half_a_kwh_from_the_grid(hass, freezer)

    registry = er.async_get(hass)
    assert hass.states.get(SAVING_30) is not None
    assert hass.states.get(COST_30) is not None
    assert hass.states.get(SAVING_TODAY) is None
    assert hass.states.get(SAVING_365) is None
    for entity_id in (SAVING_TODAY, SAVING_365):
        entry = registry.async_get(entity_id)
        assert entry is not None
        assert entry.disabled_by is er.RegistryEntryDisabler.INTEGRATION


async def test_a_window_inside_the_history_matches_the_bill_period_saving(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    await _half_a_kwh_from_the_grid(hass, freezer)

    window = hass.states.get(SAVING_30)
    period = hass.states.get(SAVING_PERIOD)

    assert window is not None
    assert period is not None
    # One day of history sits inside both, so the 30 days hold the same saving as the period.
    assert float(window.state) == pytest.approx(float(period.state))
    assert window.attributes["unit_of_measurement"] == "EUR"


async def test_a_short_history_says_how_many_days_it_covers(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    await _half_a_kwh_from_the_grid(hass, freezer)

    state = hass.states.get(SAVING_30)

    assert state is not None
    assert state.attributes["days_in_window"] == 30
    assert state.attributes["days_covered"] == 1
    assert state.attributes["coverage"] < 0.1
    assert state.attributes["share"] == pytest.approx(
        100 * float(state.state) / state.attributes["bill_without_system"], abs=0.05
    )


async def test_the_cost_window_prices_the_recorded_use(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    await _half_a_kwh_from_the_grid(hass, freezer)

    cost = hass.states.get(COST_30)

    assert cost is not None
    assert float(cost.state) > 0
    assert cost.attributes["days_covered"] == 1


async def test_there_is_no_saving_window_without_a_house_meter(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass, options={CONF_IMPORT_ENERGY: METER})

    assert hass.states.get(SAVING_30) is None
    assert hass.states.get(COST_30) is not None
