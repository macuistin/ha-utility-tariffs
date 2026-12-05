"""A refresh prices the bill and the saving once, however many sensors read them."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant

from custom_components.utility_tariffs import priced
from custom_components.utility_tariffs.const import CONF_HOUSE_ENERGY, CONF_IMPORT_ENERGY
from tests.support.fuel import NOON, coordinator_of, setup_fuel
from tests.support.meters import HOUSE, METER, pass_minute, set_meter

SAVING = "sensor.electricity_tariff_savings_this_bill_period"


def _counted(monkeypatch: pytest.MonkeyPatch, name: str) -> list[int]:
    """Count the calls of one pricing function, which still does its work."""
    calls: list[int] = []
    real = getattr(priced, name)

    def counting(*args: Any) -> Any:
        calls.append(1)
        return real(*args)

    monkeypatch.setattr(priced, name, counting)
    return calls


async def test_a_refresh_prices_the_saving_and_the_bill_once(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    use_store: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    freezer.move_to(NOON)
    set_meter(hass, METER, 100.0)
    set_meter(hass, HOUSE, 50.0)
    entry = await setup_fuel(hass, options={CONF_IMPORT_ENERGY: METER, CONF_HOUSE_ENERGY: HOUSE})
    refreshes: list[int] = []
    coordinator_of(entry).async_add_listener(lambda: refreshes.append(1))
    savings = _counted(monkeypatch, "saving_so_far")
    bills = _counted(monkeypatch, "revised_bill_so_far")

    set_meter(hass, METER, 100.5)
    set_meter(hass, HOUSE, 51.0)
    await pass_minute(hass, freezer)

    assert refreshes
    # The saving, its share and their attributes read the same one, as do the bill's sensors.
    assert len(savings) == len(refreshes)
    assert len(bills) == len(refreshes)


async def test_the_next_refresh_prices_again(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    use_store: Callable[..., Path],
) -> None:
    freezer.move_to(NOON)
    set_meter(hass, METER, 100.0)
    set_meter(hass, HOUSE, 50.0)
    await setup_fuel(hass, options={CONF_IMPORT_ENERGY: METER, CONF_HOUSE_ENERGY: HOUSE})
    set_meter(hass, METER, 100.5)
    set_meter(hass, HOUSE, 51.0)
    await pass_minute(hass, freezer)
    first = hass.states.get(SAVING)

    set_meter(hass, HOUSE, 52.0)
    await pass_minute(hass, freezer)
    second = hass.states.get(SAVING)

    assert first is not None
    assert second is not None
    assert float(second.state) > float(first.state)
