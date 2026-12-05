"""The diagnostics report: what it holds, and what it leaves out."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant

from custom_components.utility_tariffs.diagnostics import async_get_config_entry_diagnostics
from tests.support.fuel import DATA, NOON, setup_fuel

METER = "sensor.grid_import_total"


async def test_the_report_holds_the_held_prices_and_hides_the_household(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    entry = await setup_fuel(hass, DATA, {"import_energy_entity": METER})

    report = await async_get_config_entry_diagnostics(hass, entry)

    fuel = report["fuels"]["electricity"]
    assert fuel["settings"]["area"] == "**REDACTED**"
    assert fuel["settings"]["provider"] == "p"
    assert fuel["settings"]["import_energy_entity"] == "**REDACTED**"
    held = fuel["coordinator"]
    assert held["last_update_success"] is True
    assert held["tariff"] == "plan-urban"
    assert held["own_rates"] is False
    assert held["slots"] > 0
    assert held["bill_kept"] is True
    assert held["energy_without_price_kwh"] == 0
    assert isinstance(held["energy_by_day"], list)  # each recorded day's totals, by series
    assert METER not in str(report)
