"""A utility of your own fills its history from the meter's long-term statistics, read in the
unit its price is for."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import async_import_statistics
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)

from custom_components.utility_tariffs.const import DOMAIN
from tests.support.fuel import NOON, coordinator_of
from tests.support.meters import set_meter
from tests.support.utility import add_first

METER = "sensor.tank_used"
DAY = date(2026, 11, 13)
FIRST = datetime(2026, 11, 13, 6, tzinfo=timezone.utc)  # 06:00 in Dublin in November
# 06:00 to 08:00 on the day, as the history's half hours
SLOTS = slice(12, 16)


@pytest.fixture(autouse=True)
def _enable_custom_integrations(recorder_mock: object, enable_custom_integrations: None) -> None:
    """Start the recorder before `hass`."""


@pytest.fixture(autouse=True)
async def _home(hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Any) -> None:
    freezer.move_to(NOON)
    await hass.config.async_set_time_zone("Europe/Dublin")
    hass.config.currency = "EUR"
    hass.config.country = "IE"


def _statistics(hass: HomeAssistant, kind: str | None, measured: str, rises: list[float]) -> None:
    """The meter's hourly statistics from 06:00 on the day, as the recorder holds them."""
    total = 0.0
    # As the recorder keeps it: the sum starts at nothing, whatever the meter itself reads.
    rows = [StatisticData(start=FIRST - timedelta(hours=1), sum=total, state=100.0)]
    for number, rise in enumerate(rises):
        total += rise
        start = FIRST + timedelta(hours=number)
        rows.append(StatisticData(start=start, sum=total, state=100.0 + total))
    meta = StatisticMetaData(
        source="recorder",
        statistic_id=METER,
        name=None,
        unit_of_measurement=measured,
        unit_class=kind,
        has_sum=True,
        mean_type=StatisticMeanType.NONE,
    )
    async_import_statistics(hass, meta, rows)


async def _tank(
    hass: HomeAssistant, unit: str, measured: str, kind: str | None, rises: list[float]
) -> Any:
    """A utility set up over a meter that already has statistics. Returns its coordinator."""
    _statistics(hass, kind, measured, rises)
    await async_wait_recording_done(hass)
    set_meter(hass, METER, 100.0 + sum(rises), measured)
    await add_first(hass, "Tank", unit, {"import_energy_entity": METER})
    await hass.async_block_till_done(wait_background_tasks=True)
    return coordinator_of(hass.config_entries.async_entries(DOMAIN)[0], "custom")


def _filled(coordinator: Any) -> list[float]:
    day = coordinator.accountant.store.history.get(DAY)
    assert day is not None
    return day.flows["import"][SLOTS]


@pytest.mark.parametrize(
    ("unit", "measured", "kind", "rises", "used"),
    [
        # More than 100 in an hour: a litre or a kilogram meter has a larger limit than kWh.
        ("l", "L", "volume", [500.0, 300.0], [500.0, 300.0]),
        ("l", "m³", "volume", [0.5, 0.3], [500.0, 300.0]),
        ("m3", "m³", "volume", [2.0, 1.0], [2.0, 1.0]),
        ("m3", "L", "volume", [2000.0, 1000.0], [2.0, 1.0]),
        ("kg", "kg", "mass", [500.0, 300.0], [500.0, 300.0]),
        ("kg", "g", "mass", [5000.0, 3000.0], [5.0, 3.0]),
        ("unit", "lifts", None, [6.0, 4.0], [6.0, 4.0]),
    ],
)
async def test_the_history_is_filled_in_the_unit_the_price_is_for(  # noqa: PLR0913
    hass: HomeAssistant,
    unit: str, measured: str, kind: str | None, rises: list[float], used: list[float],
) -> None:
    coordinator = await _tank(hass, unit, measured, kind, rises)

    first, second = used
    assert _filled(coordinator) == pytest.approx([first / 2, first / 2, second / 2, second / 2])
    # the filled use at 1.0 a unit, and 14 days of standing charge at 0.1
    bill = hass.states.get("sensor.tank_bill_so_far")
    amount = hass.states.get("sensor.tank_used_this_bill_period")
    assert amount is not None
    assert bill is not None
    assert float(amount.state) == pytest.approx(first + second, abs=0.001)
    assert float(bill.state) == pytest.approx(first + second + 1.4, abs=0.01)


@pytest.mark.parametrize(
    ("unit", "measured", "kind", "too_much"),
    [
        ("l", "L", "volume", 20000.0),
        ("m3", "m³", "volume", 200.0),
        ("kg", "kg", "mass", 2000.0),
    ],
)
async def test_an_hour_beyond_the_largest_rise_of_the_unit_is_left_unread(  # noqa: PLR0913
    hass: HomeAssistant, unit: str, measured: str, kind: str, too_much: float
) -> None:
    coordinator = await _tank(hass, unit, measured, kind, [too_much, 2.0])

    assert _filled(coordinator) == pytest.approx([0.0, 0.0, 1.0, 1.0])


async def test_the_action_fills_a_named_utility_again(hass: HomeAssistant) -> None:
    await _tank(hass, "l", "L", "volume", [500.0, 300.0])
    entry = hass.config_entries.async_entries(DOMAIN)[0]

    answer = await hass.services.async_call(
        DOMAIN,
        "backfill",
        {
            "config_entry_id": entry.entry_id,
            "service": "custom",
            "utility": "Tank",
            "start": DAY.isoformat(),
        },
        blocking=True,
        return_response=True,
    )

    # the hour before the first rise is read too, as an hour with no use
    assert answer == {"half_hours_filled": 6, "first_day": "2026-11-13", "last_day": "2026-11-13"}
