"""The cost statistics price each kWh by the block of the tier table it fell in."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import statistics_during_period
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)
from utility_tariffs_lib.tariff import standing_charge_per_day
from utility_tariffs_lib.tariffstore import AsyncMemoryCache, AsyncStore, folder_reader

from custom_components.utility_tariffs import coordinator, plan_steps
from custom_components.utility_tariffs.const import CONF_BILL_START_DAY, CONF_IMPORT_ENERGY
from custom_components.utility_tariffs.cost_statistics import statistic_id
from custom_components.utility_tariffs.helper.store_access import TariffStoreAccess
from tests.helpers import async_reader
from tests.support.building import build_store
from tests.support.fixtures import flat, write_store
from tests.support.fuel import DATA, NOON, coordinator_of, setup_fuel
from tests.support.meters import METER, book_import, set_meter

FLAT = {**DATA, "tariff": "flat", "area": "all"}
# The first 10 kWh of a month at 0.10 and the rest at 0.15, with fuel at 0.04 on every kWh.
TIERS = {"total": {"kind": "sum", "of": {
    "energy": {"kind": "tiered_energy", "limits": "month", "blocks": {
        "first": {"from_kwh": "0", "upto_kwh": "10", "price": "0.1"},
        "rest": {"from_kwh": "10", "price": "0.15"}}},
    "fuel": {"kind": "per_kwh", "amount": "0.04"},
    "standing": {"kind": "per_day"},
}}}
MIDNIGHT = datetime(2026, 11, 13, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def _enable_custom_integrations(recorder_mock: object, enable_custom_integrations: None) -> None:
    """Start the recorder before `hass`."""


async def _setup(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path, tiers: bool, **options: int,
) -> object:
    folder = write_store(tmp_path, {"p/flat/1.json": flat("0.14", **({"bill": TIERS} if tiers else {}))})
    build_store(folder)
    access = TariffStoreAccess(hass, AsyncStore(async_reader(folder_reader(folder)), AsyncMemoryCache()))
    for module in (plan_steps, coordinator):
        monkeypatch.setattr(module, "store_access", lambda _h, _s="electricity": access)
    freezer.move_to(NOON)
    set_meter(hass, METER, 100)
    return await setup_fuel(hass, FLAT, {CONF_IMPORT_ENERGY: METER, **options})


async def _hours(hass: HomeAssistant, entry: object) -> dict[int, float]:
    """The cost of each hour of 13 November, from the saved running totals."""
    await async_wait_recording_done(hass)
    wanted = statistic_id(coordinator_of(entry).fuel.store_key, "import")  # type: ignore[arg-type]
    found = await get_instance(hass).async_add_executor_job(
        statistics_during_period, hass, MIDNIGHT, MIDNIGHT + timedelta(days=1), {wanted}, "hour",
        None, {"sum"},
    )
    totals = {datetime.fromtimestamp(r["start"], timezone.utc).hour: r["sum"] for r in found[wanted]}
    return {hour: total - totals.get(hour - 1, 0.0) for hour, total in totals.items()}


async def test_a_kwh_is_costed_at_the_price_of_the_block_it_fell_in(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    entry = await _setup(hass, freezer, monkeypatch, tmp_path, tiers=True)
    followed = coordinator_of(entry)
    book_import(followed.accountant, 8.0, hour=9, day=13)
    book_import(followed.accountant, 6.0, hour=10, day=13)

    await followed.cost_stats.async_rebuild()

    cost = await _hours(hass, entry)
    standing = float(standing_charge_per_day(followed.data.definition)) / 24
    assert cost[9] == pytest.approx(8 * 0.14 + standing)
    assert cost[10] == pytest.approx(2 * 0.14 + 4 * 0.19 + standing)  # crosses 10 kWh


async def test_a_plan_without_blocks_is_costed_at_the_band_price(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    entry = await _setup(hass, freezer, monkeypatch, tmp_path, tiers=False)
    followed = coordinator_of(entry)
    book_import(followed.accountant, 14.0, hour=9, day=13)

    await followed.cost_stats.async_rebuild()

    standing = float(standing_charge_per_day(followed.data.definition)) / 24
    assert (await _hours(hass, entry))[9] == pytest.approx(14 * 0.14 + standing)


async def test_a_refresh_carries_on_from_the_kwh_already_in_the_bill(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    entry = await _setup(hass, freezer, monkeypatch, tmp_path, tiers=True)
    followed = coordinator_of(entry)
    book_import(followed.accountant, 8.0, hour=9, day=12)
    book_import(followed.accountant, 6.0, hour=9, day=13)

    await followed.cost_stats.async_rebuild()
    await followed.cost_stats.async_refresh()  # starts on the 13th, with 8 kWh already counted

    standing = float(standing_charge_per_day(followed.data.definition)) / 24
    assert (await _hours(hass, entry))[9] == pytest.approx(2 * 0.14 + 4 * 0.19 + standing)


async def test_the_count_starts_again_on_the_bill_start_day(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    entry = await _setup(
        hass, freezer, monkeypatch, tmp_path, tiers=True, **{CONF_BILL_START_DAY: 13}
    )
    followed = coordinator_of(entry)
    book_import(followed.accountant, 8.0, hour=9, day=12)  # the bill before
    book_import(followed.accountant, 6.0, hour=9, day=13)  # the first day of a new bill

    await followed.cost_stats.async_rebuild()

    standing = float(standing_charge_per_day(followed.data.definition)) / 24
    assert (await _hours(hass, entry))[9] == pytest.approx(6 * 0.14 + standing)
