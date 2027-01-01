"""The history filled from the meters' long-term statistics. Its rules are tested in the library."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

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

from custom_components.utility_tariffs.backfill import async_read_hours
from custom_components.utility_tariffs.const import (
    CONF_HISTORY_START,
    CONF_IMPORT_ENERGY,
    CONF_KWH_PER_M3,
    CONF_MANUAL,
    CONF_PAST_PLANS,
    CONF_SWITCH_DAY,
    DOMAIN,
)
from tests.support.fuel import GAS, NOON, coordinator_of, options_of, setup_fuel
from tests.support.manual import BASE

DUBLIN = ZoneInfo("Europe/Dublin")
METER = "sensor.meter_in"
OUT = "sensor.meter_out"
DAY = date(2026, 11, 13)
FIRST = datetime(2026, 11, 13, 6, tzinfo=timezone.utc)  # 06:00 in Dublin in November


@pytest.fixture(autouse=True)
def _enable_custom_integrations(recorder_mock: object, enable_custom_integrations: None) -> None:
    """Start the recorder before `hass`."""


def _import_statistics(hass: HomeAssistant, entity_id: str, start: datetime, rises: list[float]) -> None:
    total = 100.0
    # The first row of a meter has nothing before it, so it carries no change.
    rows = [StatisticData(start=start - timedelta(hours=1), sum=total, state=total)]
    for number, rise in enumerate(rises):
        total += rise
        rows.append(StatisticData(start=start + timedelta(hours=number), sum=total, state=total))
    meta = StatisticMetaData(
        source="recorder",
        statistic_id=entity_id,
        name=None,
        unit_of_measurement="kWh",
        unit_class="energy",
        has_sum=True,
        mean_type=StatisticMeanType.NONE,
    )
    async_import_statistics(hass, meta, rows)


async def _history_of(hass: HomeAssistant, entry_id: str, day: date):  # type: ignore[no-untyped-def]
    accountant = coordinator_of(hass.config_entries.async_get_entry(entry_id)).accountant
    await hass.async_block_till_done()
    return accountant, accountant.store.history.get(day)


async def test_setup_fills_the_history_from_the_statistics(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    _import_statistics(hass, METER, FIRST, [2.0, 1.0])
    await async_wait_recording_done(hass)
    hass.states.async_set(METER, "102", {"unit_of_measurement": "kWh"})

    entry = await setup_fuel(hass, options={CONF_IMPORT_ENERGY: METER})

    accountant, day = await _history_of(hass, entry.entry_id, DAY)
    assert day is not None
    assert day.flows["import"][12:16] == pytest.approx([1.0, 1.0, 0.5, 0.5])
    assert accountant.last_backfill.slots == 6  # the hour before the first rise counts too


async def test_the_start_of_history_in_the_options_limits_the_fill(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    _import_statistics(hass, METER, FIRST, [2.0])
    await async_wait_recording_done(hass)
    hass.states.async_set(METER, "102", {"unit_of_measurement": "kWh"})

    entry = await setup_fuel(
        hass, options={CONF_IMPORT_ENERGY: METER, CONF_HISTORY_START: "2026-11-14"}
    )

    _, day = await _history_of(hass, entry.entry_id, DAY)
    assert day is None


async def test_the_action_fills_again_and_answers_with_what_it_did(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    hass.states.async_set(METER, "100", {"unit_of_measurement": "kWh"})
    entry = await setup_fuel(hass, options={CONF_IMPORT_ENERGY: METER})
    _import_statistics(hass, METER, FIRST, [2.0])
    await async_wait_recording_done(hass)

    answer = await hass.services.async_call(
        DOMAIN,
        "backfill",
        {"config_entry_id": entry.entry_id, "start": "2026-11-13"},
        blocking=True,
        return_response=True,
    )

    assert answer == {"half_hours_filled": 4, "first_day": "2026-11-13", "last_day": "2026-11-13"}


async def test_configure_fills_the_history_when_saved(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    from tests.options_support import configure

    freezer.move_to(NOON)
    hass.states.async_set(METER, "100", {"unit_of_measurement": "kWh"})
    entry = await setup_fuel(hass, options={CONF_IMPORT_ENERGY: METER, CONF_HISTORY_START: "2026-11-13"})
    _import_statistics(hass, METER, FIRST, [2.0])
    await async_wait_recording_done(hass)
    accountant, day = await _history_of(hass, entry.entry_id, DAY)
    assert day is None or day.flows["import"][12] == 0.0

    await configure(
        hass,
        entry.entry_id,
        meters={CONF_IMPORT_ENERGY: METER, CONF_HISTORY_START: "2026-11-13", "backfill_now": True},
    )

    assert options_of(entry)[CONF_IMPORT_ENERGY] == METER
    assert "backfill_now" not in options_of(entry)
    await hass.async_block_till_done()
    _, day = await _history_of(hass, entry.entry_id, DAY)
    assert day is not None
    assert day.flows["import"][12:14] == pytest.approx([1.0, 1.0])


async def test_configure_does_not_fill_without_the_import_meter(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    entry = await setup_fuel(hass)
    from tests.options_support import open_page

    flow = hass.config_entries.options
    menu = await flow.async_init(entry.entry_id)
    await open_page(hass, menu["flow_id"], "meters")

    page = await flow.async_configure(menu["flow_id"], {"backfill_now": True})

    assert page["step_id"] == "meters"
    assert page["errors"] == {"base": "backfill_needs_meter"}
    flow.async_abort(menu["flow_id"])


async def test_the_action_needs_a_meter(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    from homeassistant.exceptions import ServiceValidationError

    freezer.move_to(NOON)
    entry = await setup_fuel(hass)

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "backfill", {"config_entry_id": entry.entry_id}, blocking=True,
            return_response=True,
        )


async def test_what_was_filled_is_kept_across_a_restart(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    _import_statistics(hass, METER, FIRST, [2.0])
    await async_wait_recording_done(hass)
    hass.states.async_set(METER, "102", {"unit_of_measurement": "kWh"})
    entry = await setup_fuel(hass, options={CONF_IMPORT_ENERGY: METER})
    accountant, _ = await _history_of(hass, entry.entry_id, DAY)
    await accountant.store.async_save()

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    accountant, day = await _history_of(hass, entry.entry_id, DAY)
    assert accountant.store.backfilled[DAY] == {10, 11, 12, 13}
    assert day is not None
    assert day.flows["import"][12] == pytest.approx(1.0)


async def _import_volume(hass: HomeAssistant) -> None:
    """Two cubic metres used in the second hour."""
    about = StatisticMetaData(
        has_sum=True,
        mean_type=StatisticMeanType.NONE,
        name=None,
        source="recorder",
        statistic_id=METER,
        unit_class="volume",
        unit_of_measurement="m\u00b3",
    )
    rows = [StatisticData(start=FIRST, sum=1.0), StatisticData(start=FIRST + timedelta(hours=1), sum=3.0)]
    async_import_statistics(hass, about, rows)
    await async_wait_recording_done(hass)


async def test_gas_volume_statistics_are_read_as_kwh(hass: HomeAssistant) -> None:
    await _import_volume(hass)

    hours = await async_read_hours(
        hass, {CONF_IMPORT_ENERGY: METER}, (FIRST, FIRST + timedelta(hours=2)),
        ("kWh", lambda _: 11.0),
    )

    assert [hour.kwh for hour in hours[CONF_IMPORT_ENERGY]][-1] == pytest.approx(22.0)


@pytest.mark.parametrize(
    ("service", "before", "now", "filled"),
    [
        ("gas", {}, {"quantity_unit": "m3"}, False),
        ("gas", {"quantity_unit": "m3"}, {}, False),
        ("gas", {"quantity_unit": "m3"}, {"quantity_unit": "m3"}, True),
        ("water", {}, {"quantity_unit": "m3"}, True),  # saved before own water kept its unit
    ],
)
async def test_days_on_a_plan_in_another_unit_are_not_filled(  # noqa: PLR0913
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    use_store: Callable[..., Path],
    service: str,
    before: dict[str, str],
    now: dict[str, str],
    filled: bool,
) -> None:
    """Else a plan per kWh would price cubic metres, or the other way round."""
    freezer.move_to(NOON)
    await _import_volume(hass)
    hass.states.async_set(METER, "3", {"unit_of_measurement": "m\u00b3"})
    rates = {**BASE, "timezone": "Europe/Dublin", "periods": []}
    plan = {"country": "IE", "provider": "manual", "tariff": "manual", "area": "all"}
    data = {
        **plan, "name": "New", "service": service, CONF_MANUAL: {**rates, **now},
        CONF_PAST_PLANS: [{
            **plan, "name": "Old", CONF_MANUAL: {**rates, **before}, CONF_SWITCH_DAY: "2026-11-14",
        }],
    }

    entry = await setup_fuel(hass, data, options={CONF_IMPORT_ENERGY: METER, CONF_KWH_PER_M3: 11.0})
    await hass.async_block_till_done(wait_background_tasks=True)

    history = coordinator_of(entry, service).accountant.store.history
    assert (history.get(DAY) is not None) is filled


async def test_filled_gas_use_is_counted_again_before_the_meter_reports(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    use_store: Callable[..., Path],
    hass_storage: dict[str, Any],
) -> None:
    """A meter with no state yet: its statistics say it counts volume."""
    freezer.move_to(NOON)
    await _import_volume(hass)
    options = {CONF_IMPORT_ENERGY: METER, CONF_KWH_PER_M3: 11.0}
    entry = await setup_fuel(hass, GAS, options=options)
    await hass.async_block_till_done(wait_background_tasks=True)
    used = _day_total(entry)

    figures = [{"from": None, CONF_KWH_PER_M3: 11.0}, {"from": DAY.isoformat(), CONF_KWH_PER_M3: 10.0}]
    changed = {**options, CONF_KWH_PER_M3: 10.0, "gas_figures": figures}
    subentry = next(iter(entry.subentries.values()))
    hass.config_entries.async_update_subentry(
        entry, subentry, data={**subentry.data, **changed}
    )
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)

    assert used == pytest.approx(33.0)
    assert _day_total(entry) == pytest.approx(30.0)


def _day_total(entry: Any) -> float:
    day = coordinator_of(entry, "gas").accountant.store.history.get(DAY)
    assert day is not None
    return sum(kwh or 0 for kwh in day.flows["import"])
