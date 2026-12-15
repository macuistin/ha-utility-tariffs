"""The import_usage action and the CSV it reads."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError

from custom_components.utility_tariffs.const import CONF_EXPORT_ENERGY, CONF_IMPORT_ENERGY, DOMAIN
from custom_components.utility_tariffs.usage_import import UsageError, parse_usage, usage_totals
from tests.support.meters import import_meter_setup

UTC = ZoneInfo("UTC")


def test_a_bill_is_spread_evenly_over_its_half_hours() -> None:
    rows = parse_usage("start,end,kwh\n2026-10-01,2026-10-03,96", UTC)

    totals = usage_totals(rows, UTC)

    assert len(totals) == 96
    assert totals[(date(2026, 10, 1), 0)].kwh[CONF_IMPORT_ENERGY] == pytest.approx(1.0)
    assert sum(slot.kwh[CONF_IMPORT_ENERGY] for slot in totals.values()) == pytest.approx(96)


def test_a_row_may_name_its_flow_and_a_time_zone() -> None:
    rows = parse_usage(
        "kwh,Start,END,flow\n2,2026-10-01T10:00:00+00:00,2026-10-01T11:00:00+00:00,export", UTC
    )

    [row] = rows
    assert row.series == CONF_EXPORT_ENERGY
    assert row.kwh == 2.0
    assert usage_totals(rows, UTC)[(date(2026, 10, 1), 20)].kwh[CONF_EXPORT_ENERGY] == 1.0


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("start,kwh\n2026-10-01,5", "Missing: end"),
        ("start,end,kwh\n2026-10-01,2026-10-01,5", "end must be after"),
        ("start,end,kwh\nsoon,2026-10-02,5", "not a date"),
        ("start,end,kwh\n2026-10-01,2026-10-02,lots", "not a number"),
        ("start,end,kwh\n2026-10-01,2026-10-02,-1", "negative"),
        ("start,end,kwh,flow\n2026-10-01,2026-10-02,1,sideways", "import or export"),
        ("start,end,kwh\n2026-01-01,2027-12-01,1", "at most 400"),
        ("start,end,kwh\n", "no rows"),
    ],
)
def test_a_file_that_cannot_be_used_says_why(text: str, message: str) -> None:
    with pytest.raises(UsageError, match=message):
        parse_usage(text, UTC)


async def _import(hass: HomeAssistant, entry_id: str, **fields: Any) -> dict[str, Any]:
    reply = await hass.services.async_call(
        DOMAIN,
        "import_usage",
        {"config_entry_id": entry_id, **fields},
        blocking=True,
        return_response=True,
    )
    assert reply is not None
    return dict(reply)


async def test_the_action_fills_the_history_and_a_second_run_replaces_it(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await import_meter_setup(hass, freezer)
    text = "start,end,kwh\n2026-10-01,2026-10-03,96"

    reply = await _import(hass, entry.entry_id, csv=text)

    assert reply == {"half_hours_filled": 96, "first_day": "2026-10-01", "last_day": "2026-10-02"}
    day = accountant.store.history.get(date(2026, 10, 1))
    assert day is not None and sum(day.flows["import"]) == pytest.approx(48)

    await _import(hass, entry.entry_id, csv="start,end,kwh\n2026-10-01,2026-10-03,48")
    day = accountant.store.history.get(date(2026, 10, 1))
    assert day is not None and sum(day.flows["import"]) == pytest.approx(24)


async def test_a_bad_file_is_refused_with_its_reason(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, _ = await import_meter_setup(hass, freezer)

    with pytest.raises(ServiceValidationError, match="not a number"):
        await _import(hass, entry.entry_id, csv="start,end,kwh\n2026-10-01,2026-10-02,x")


async def test_a_file_in_an_allowed_folder_is_read_and_others_are_not(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await import_meter_setup(hass, freezer)
    folder = Path(hass.config.path("www"))
    folder.mkdir(exist_ok=True)
    (folder / "usage.csv").write_text("start,end,kwh\n2026-10-01,2026-10-02,48\n")

    with pytest.raises(ServiceValidationError, match="may not read"):
        await _import(hass, entry.entry_id, file="www/usage.csv")

    hass.config.allowlist_external_dirs.add(str(folder))
    reply = await _import(hass, entry.entry_id, file="www/usage.csv")
    assert reply["half_hours_filled"] == 48

    with pytest.raises(ServiceValidationError, match="may not read"):
        await _import(hass, entry.entry_id, file="/etc/hostname")
    with pytest.raises(ServiceValidationError, match="could not be read"):
        await _import(hass, entry.entry_id, file="www/missing.csv")
