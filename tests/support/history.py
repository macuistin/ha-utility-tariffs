"""Record energy in the slot history of a followed fuel."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from utility_tariffs_lib.tariff import SlotEnergy

DUBLIN = ZoneInfo("Europe/Dublin")


def fill_october(coordinator, kwh_per_slot: float = 0.5) -> None:
    """Half-hourly import for every day of October, so the last whole bill is recorded."""
    history = coordinator.accountant.store.history
    cursor = datetime(2026, 10, 1, tzinfo=DUBLIN)
    while cursor.month == 10:
        end = cursor + timedelta(minutes=30)
        history.record(SlotEnergy({"import": kwh_per_slot}), cursor, end)
        cursor = end
