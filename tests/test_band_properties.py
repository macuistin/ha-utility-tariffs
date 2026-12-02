"""When a band applies and when it next does, from the tariff's zones and the prices held."""

from __future__ import annotations

from datetime import datetime, time, timedelta, timezone
from decimal import Decimal

from utility_tariffs_lib.tariff import PriceSlot
from utility_tariffs_lib.tariff.definition import Band, ImportPrices, Zone

from custom_components.utility_tariffs.band_properties import band_runs, band_windows

UTC = timezone.utc
START = datetime(2026, 11, 14, tzinfo=UTC)


def _slot(hour: int, band: str) -> PriceSlot:
    start = START + timedelta(hours=hour)
    return PriceSlot(start, start + timedelta(hours=1), band, "flat", Decimal("0.1"), Decimal(0))


def _prices() -> ImportPrices:
    night = Zone("Night", 2, Decimal("0.1"), time(23), time(8), frozenset(), frozenset(), False)
    weekend = Zone(
        "Night", 1, Decimal("0.1"), time(0), time(23, 59), frozenset({5, 6}), frozenset({6}), True
    )
    return ImportPrices(Band("Day", Decimal("0.3")), (night, weekend))


def test_each_zone_of_a_band_is_a_window_and_the_base_band_is_otherwise() -> None:
    windows = band_windows(_prices(), "Night")

    assert [w["priority"] for w in windows] == [2, 1]
    assert windows[0]["from"] == "23:00"
    assert windows[1]["days"] == ["sat", "sun"]
    assert windows[1]["holidays"] == "as_weekend"
    assert band_windows(_prices(), "Day") == [{"otherwise": True}]
    assert band_windows(_prices(), "Unknown") == []


def test_a_run_that_is_in_force_has_an_end_and_the_next_run_a_start_and_end() -> None:
    slots = [_slot(h, "Night" if h < 2 or h >= 22 else "Day") for h in range(24)]

    runs = band_runs(slots, "Night", "import", START + timedelta(hours=1))

    assert runs.active is True
    assert runs.until == START + timedelta(hours=2)
    assert runs.next_start == START + timedelta(hours=22)
    assert runs.next_end == START + timedelta(hours=24)


def test_a_band_not_held_in_the_prices_has_no_run() -> None:
    runs = band_runs([_slot(0, "Day")], "Night", "import", START)

    assert (runs.active, runs.until, runs.next_start, runs.next_end) == (False, None, None, None)
