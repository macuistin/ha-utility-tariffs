"""Spotting a corrected revision in the store's index, and the hourly prices a rebuild writes."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from utility_tariffs_lib.tariff import PriceSlot

from custom_components.utility_tariffs.correction import detect, snapshot
from custom_components.utility_tariffs.price_history import hourly_prices


def _row(first: str, checksum: str, **more: object) -> dict[str, object]:
    return {"effective_from": first, "effective_to": None, "checksum": checksum, **more}


SEEN = {"1": "sha256:a", "2": "sha256:b"}
ROWS = {"1": _row("2026-01-01", "sha256:a"), "2": _row("2026-06-01", "sha256:b")}


def test_the_first_read_is_only_a_baseline() -> None:
    assert detect({}, ROWS) is None
    assert snapshot(ROWS) == SEEN


def test_the_same_revisions_are_no_correction() -> None:
    assert detect(SEEN, ROWS) is None


def test_a_new_revision_that_corrects_nothing_is_a_normal_price_change() -> None:
    rows = {**ROWS, "3": _row("2026-12-01", "sha256:c")}
    assert detect(SEEN, rows) is None


def test_a_new_revision_that_corrects_another_gives_the_day_it_starts() -> None:
    rows = {
        "1": _row("2026-01-01", "sha256:a"),
        "2": _row("2026-06-01", "sha256:b", superseded_by=3),
        "3": _row("2026-06-01", "sha256:c", corrects=2),
    }
    found = detect(SEEN, rows)
    assert found is not None
    assert (found.first_day, found.revisions) == (date(2026, 6, 1), (3,))


def test_a_seen_revision_whose_checksum_moved_is_a_correction_from_its_start() -> None:
    rows = {**ROWS, "1": _row("2026-01-01", "sha256:changed")}
    found = detect(SEEN, rows)
    assert found is not None
    assert found.first_day == date(2026, 1, 1)


def test_the_earliest_of_several_corrections_wins() -> None:
    rows = {
        "1": _row("2026-01-01", "sha256:a", superseded_by=3),
        "2": _row("2026-06-01", "sha256:b", superseded_by=4),
        "3": _row("2026-01-01", "sha256:c", corrects=1),
        "4": _row("2026-06-01", "sha256:d", corrects=2),
    }
    found = detect(SEEN, rows)
    assert found is not None
    assert (found.first_day, found.revisions) == (date(2026, 1, 1), (3, 4))


def _slot(start: datetime, minutes: int, price: str) -> PriceSlot:
    return PriceSlot(
        start, start + timedelta(minutes=minutes), "Day", "Day", Decimal(price), Decimal("0.1")
    )


NOON = datetime(2026, 11, 14, 12, tzinfo=timezone.utc)


def test_an_hour_is_the_time_weighted_mean_of_its_slots() -> None:
    slots = [_slot(NOON, 30, "0.30"), _slot(NOON + timedelta(minutes=30), 30, "0.20")]
    [hour] = hourly_prices(slots, "import")
    assert hour.start == NOON
    assert hour.mean == pytest.approx(0.25)
    assert (hour.low, hour.high) == (0.2, 0.3)


def test_a_slot_that_crosses_an_hour_is_split_at_the_boundary() -> None:
    slots = [_slot(NOON + timedelta(minutes=45), 30, "0.40")]
    hours = hourly_prices(slots, "import")
    assert [h.start for h in hours] == [NOON, NOON + timedelta(hours=1)]
    assert [h.mean for h in hours] == [0.4, 0.4]


def test_the_export_flow_reads_the_export_price() -> None:
    [hour] = hourly_prices([_slot(NOON, 60, "0.30")], "export")
    assert hour.mean == pytest.approx(0.1)
