"""The check_bill action: a supplier's bill against the meters over the same days."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from utility_tariffs_lib.tariff import SlotEnergy

from custom_components.utility_tariffs.const import DOMAIN
from tests.support.fuel import NOON, setup_fuel
from tests.support.meters import import_meter_setup


def _book_days(accountant: Any, first: int, last: int, kwh: float) -> None:
    """Book *kwh* a day, every half hour of the days from *first* to *last* of November."""
    slot = timedelta(minutes=30)
    for day in range(first, last + 1):
        start = datetime(2026, 11, day, tzinfo=timezone.utc)
        for index in range(48):
            accountant.store.record(
                SlotEnergy(flows={"import": kwh / 48}), start + slot * index, start + slot * (index + 1)
            )


async def _check(hass: HomeAssistant, entry_id: str, **fields: Any) -> dict[str, Any]:
    reply = await hass.services.async_call(
        DOMAIN,
        "check_bill",
        {"config_entry_id": entry_id, **fields},
        blocking=True,
        return_response=True,
    )
    assert reply is not None
    return dict(reply)


async def test_a_bill_is_set_against_the_meters_over_its_own_days(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await import_meter_setup(hass, freezer)
    _book_days(accountant, 1, 10, 12.0)

    reply = await _check(
        hass, entry.entry_id, first_day="2026-11-01", last_day="2026-11-10", amount=60, kwh=125
    )

    assert reply["matched"] is True
    assert reply["metered_kwh"] == pytest.approx(120.0)
    assert reply["billed_kwh"] == 125
    assert reply["kwh_difference"] == pytest.approx(5.0)
    assert reply["metered"] > 0
    assert reply["difference"] == pytest.approx(60 - reply["metered"])
    assert reply["currency"] == "EUR"


async def test_a_bill_over_the_threshold_is_flagged_and_can_notify(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await import_meter_setup(hass, freezer)
    _book_days(accountant, 1, 10, 12.0)

    quiet = await _check(
        hass, entry.entry_id, first_day="2026-11-01", last_day="2026-11-10", amount=5000
    )
    assert quiet["exceeds_threshold"] is True
    path = "custom_components.utility_tariffs.services.persistent_notification.async_create"
    with patch(path) as create:
        await _check(
            hass, entry.entry_id, first_day="2026-11-01", last_day="2026-11-10", amount=5000
        )
        assert not create.called
        await _check(
            hass, entry.entry_id, first_day="2026-11-01", last_day="2026-11-10", amount=5000,
            notify=True,
        )
    assert create.call_count == 1
    assert "differs" in create.call_args.kwargs["title"]

    close = await _check(
        hass, entry.entry_id, first_day="2026-11-01", last_day="2026-11-10",
        amount=quiet["metered"], threshold_percent=1,
    )
    assert close["exceeds_threshold"] is False


async def test_a_bill_the_history_only_partly_covers_stays_unmatched(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await import_meter_setup(hass, freezer)
    _book_days(accountant, 6, 10, 12.0)

    reply = await _check(
        hass, entry.entry_id, first_day="2026-11-01", last_day="2026-11-10", amount=60
    )

    assert reply["matched"] is False
    assert reply["coverage"] == pytest.approx(0.5, abs=0.05)
    assert "metered" not in reply


async def test_a_last_day_before_the_first_is_refused(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, _ = await import_meter_setup(hass, freezer)

    with pytest.raises(ServiceValidationError):
        await _check(hass, entry.entry_id, first_day="2026-11-10", last_day="2026-11-01", amount=1)


async def test_without_an_import_meter_there_is_nothing_to_check(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    entry = await setup_fuel(hass)

    with pytest.raises(ServiceValidationError, match="import meter"):
        await _check(hass, entry.entry_id, first_day="2026-11-01", last_day="2026-11-02", amount=1)
