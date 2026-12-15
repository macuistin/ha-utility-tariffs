"""Reads energy used from a CSV file, to fill the half-hourly history where no meter did.

A supplier's usage download or a bill gives kWh for a stretch of time. Each row is spread evenly
over the half hours it covers, so the result is exact only for a price that does not change within
the row. The columns are `start`, `end`, `kwh` and, optionally, `flow` (`import` or `export`). A
date alone starts at midnight, and the end is not included, so one bill is `2026-10-01` to
`2026-11-01`. A time without an offset is in Home Assistant's time zone.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone, tzinfo

from utility_tariffs_lib.tariff.defaults import SLOT_SECONDS
from utility_tariffs_lib.tariff.slots import local_midnight
from utility_tariffs_lib.timeutil import elapsed_seconds

from .backfill import _new_slot, _Slot
from .const import CONF_EXPORT_ENERGY, CONF_IMPORT_ENERGY

MAX_ROWS = 5000
MAX_ROW_DAYS = 400
FLOW_SERIES = {"import": CONF_IMPORT_ENERGY, "export": CONF_EXPORT_ENERGY}
COLUMNS = ("start", "end", "kwh")


class UsageError(ValueError):
    """The file cannot be used. The message says which row and why."""


@dataclass(frozen=True)
class UsageRow:
    start: datetime
    end: datetime
    kwh: float
    series: str


def _moment(text: str, tz: tzinfo, number: int) -> datetime:
    try:
        parsed = datetime.fromisoformat(text.strip())
    except ValueError as err:
        raise UsageError(f"Row {number}: {text!r} is not a date or a date and time.") from err
    if len(text.strip()) <= len("2026-10-01"):
        parsed = datetime.combine(parsed.date(), time(), tz)
    elif parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=tz)
    return parsed


def _row(record: dict[str, str], tz: tzinfo, number: int) -> UsageRow:
    start = _moment(record["start"], tz, number)
    end = _moment(record["end"], tz, number)
    if end <= start:
        raise UsageError(f"Row {number}: the end must be after the start.")
    if end - start > timedelta(days=MAX_ROW_DAYS):
        raise UsageError(f"Row {number}: a row may cover at most {MAX_ROW_DAYS} days.")
    try:
        kwh = float(record["kwh"])
    except ValueError as err:
        raise UsageError(f"Row {number}: {record['kwh']!r} is not a number of kWh.") from err
    if kwh < 0:
        raise UsageError(f"Row {number}: kWh cannot be negative.")
    flow = (record.get("flow") or "import").strip().lower()
    if flow not in FLOW_SERIES:
        raise UsageError(f"Row {number}: flow must be import or export.")
    return UsageRow(start, end, kwh, FLOW_SERIES[flow])


def parse_usage(text: str, tz: tzinfo) -> list[UsageRow]:
    """The rows of a CSV with a header line. Raises `UsageError` on the first row it cannot use."""
    reader = csv.DictReader(io.StringIO(text.strip()))
    names = [name.strip().lower() for name in reader.fieldnames or []]
    missing = [name for name in COLUMNS if name not in names]
    if missing:
        raise UsageError(f"The first line must name the columns {', '.join(COLUMNS)}. Missing: "
                         f"{', '.join(missing)}.")
    reader.fieldnames = names
    rows: list[UsageRow] = []
    for number, record in enumerate(reader, start=2):
        if not any(record.values()):
            continue
        if len(rows) >= MAX_ROWS:
            raise UsageError(f"At most {MAX_ROWS} rows are read at once.")
        rows.append(_row({k: (v or "") for k, v in record.items() if k}, tz, number))
    if not rows:
        raise UsageError("The file holds no rows.")
    return rows


def usage_totals(rows: list[UsageRow], tz: tzinfo) -> dict[tuple[date, int], _Slot]:
    """The energy of each half hour by series, each row spread over the half hours it covers."""
    slots: dict[tuple[date, int], _Slot] = {}
    for row in rows:
        total = elapsed_seconds(row.start, row.end)
        cursor = row.start.astimezone(timezone.utc)
        end = row.end.astimezone(timezone.utc)
        while cursor < end:
            day = cursor.astimezone(tz).date()
            midnight = local_midnight(day, tz)
            index = int(elapsed_seconds(midnight, cursor) // SLOT_SECONDS)
            edge = midnight.astimezone(timezone.utc) + timedelta(seconds=(index + 1) * SLOT_SECONDS)
            piece = min(end, edge)
            seconds = elapsed_seconds(cursor, piece)
            slot = slots.setdefault((day, index), _new_slot())
            slot.kwh[row.series] += row.kwh * seconds / total
            slot.covered[row.series] += seconds
            cursor = piece
    return slots
