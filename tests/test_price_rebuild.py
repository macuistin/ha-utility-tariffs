"""A corrected tariff: the saved price statistics are written again, as the chosen mode says."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import (
    async_import_statistics,
    statistics_during_period,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)

from custom_components.utility_tariffs.const import CONF_CORRECTIONS, DOMAIN
from custom_components.utility_tariffs.price_rebuild import ISSUE_CORRECTED
from tests.support.fuel import NOON, coordinator_of, setup_fuel, subentry_id

IMPORT = "sensor.electricity_tariff_import_price"
DAY = date(2026, 11, 13)
MIDNIGHT = datetime(2026, 11, 13, tzinfo=timezone.utc)  # Dublin is on UTC in November


@pytest.fixture(autouse=True)
def _enable_custom_integrations(recorder_mock: object, enable_custom_integrations: None) -> None:
    """Start the recorder before `hass`."""


CORRECTION = {"effective_from": "2026-11-01", "effective_to": None, "checksum": "sha256:b",
              "corrects": 1}


async def _hold_rows(
    coordinator: Any, monkeypatch: pytest.MonkeyPatch
) -> dict[str, dict[str, Any]]:
    """The store's real revision rows, which the test then changes the way a correction would."""
    entry = coordinator.fuel.data
    rows = dict(
        await coordinator.access.async_revision_rows(
            entry["country"], entry["provider"], entry["tariff"]
        )
    )

    async def read(*_: str) -> dict[str, dict[str, Any]]:
        return rows

    monkeypatch.setattr(coordinator.access, "async_revision_rows", read)
    return rows


def _correct(rows: dict[str, dict[str, Any]]) -> None:
    """Revision 1 is replaced by a new revision 2 that starts the same day."""
    rows["1"] = {**rows["1"], "superseded_by": 2}
    rows["2"] = dict(CORRECTION)


async def _seed_wrong_prices(hass: HomeAssistant) -> None:
    """A whole day of hours that all saved the wrong price."""
    meta = StatisticMetaData(
        mean_type=StatisticMeanType.ARITHMETIC, has_sum=False, name=None, source="recorder",
        statistic_id=IMPORT, unit_class=None, unit_of_measurement="EUR/kWh",
    )
    rows = [
        StatisticData(start=MIDNIGHT + timedelta(hours=n), mean=9.99, min=9.99, max=9.99)
        for n in range(24)
    ]
    async_import_statistics(hass, meta, rows)
    await async_wait_recording_done(hass)


async def _saved(hass: HomeAssistant) -> dict[int, float]:
    """The saved mean of each hour of the day, by hour."""
    found = await get_instance(hass).async_add_executor_job(
        statistics_during_period, hass, MIDNIGHT, MIDNIGHT + timedelta(days=1), {IMPORT}, "hour",
        None, {"mean"},
    )
    return {
        datetime.fromtimestamp(row["start"], timezone.utc).hour: row["mean"]
        for row in found.get(IMPORT, [])
    }


async def test_a_rebuild_writes_the_price_each_hour_should_have_had(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    entry = await setup_fuel(hass)
    await _seed_wrong_prices(hass)

    result = await coordinator_of(entry).rebuilder.async_rebuild(DAY)
    await async_wait_recording_done(hass)

    saved = await _saved(hass)
    assert result.hours > 24
    assert saved[12] == pytest.approx(0.3)  # Day band
    assert saved[2] == pytest.approx(0.15)  # Night band, 23:00 to 08:00
    assert 9.99 not in saved.values()


async def test_the_first_read_only_notes_the_revisions_and_a_correction_rebuilds_automatically(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    freezer.move_to(NOON)
    entry = await setup_fuel(hass)
    coordinator = coordinator_of(entry)
    rebuilt: list[date] = []

    async def spy(first_day: date) -> None:
        rebuilt.append(first_day)

    monkeypatch.setattr(coordinator.rebuilder, "async_rebuild", spy)
    rows = await _hold_rows(coordinator, monkeypatch)
    await coordinator.rebuilder.async_check()
    assert rebuilt == []

    _correct(rows)
    await coordinator.rebuilder.async_check()
    assert rebuilt == [date(2026, 11, 1)]

    await coordinator.rebuilder.async_check()
    assert rebuilt == [date(2026, 11, 1)]  # the same correction is not applied twice


@pytest.mark.parametrize(("mode", "issue", "rebuilds"), [("ask", True, 0), ("never", False, 0)])
async def test_ask_raises_a_repair_and_never_leaves_the_history_alone(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch, mode: str, issue: bool, rebuilds: int,
) -> None:
    freezer.move_to(NOON)
    entry = await setup_fuel(hass, options={CONF_CORRECTIONS: mode})
    coordinator = coordinator_of(entry)
    rebuilt: list[date] = []

    async def spy(first_day: date) -> None:
        rebuilt.append(first_day)

    monkeypatch.setattr(coordinator.rebuilder, "async_rebuild", spy)
    rows = await _hold_rows(coordinator, monkeypatch)
    await coordinator.rebuilder.async_check()
    _correct(rows)
    await coordinator.rebuilder.async_check()

    raised = ir.async_get(hass).async_get_issue(DOMAIN, f"{ISSUE_CORRECTED}_{subentry_id(entry)}")
    assert (raised is not None) is issue
    assert len(rebuilt) == rebuilds
