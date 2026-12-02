"""What is relevant about one rate band: when it applies, and when it next does.

Pure Python: no Home Assistant import.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from utility_tariffs_lib.tariff import PriceSlot
from utility_tariffs_lib.tariff.definition import ExportPrices, ImportPrices, Zone

type Flow = Literal["import", "export"]
_DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def _holidays(zone: Zone) -> str | None:
    if zone.holidays_as_sunday:
        return "as_sunday"
    return "as_weekend" if zone.holidays_as_weekend else None


def band_windows(prices: ImportPrices | ExportPrices, band: str) -> list[dict[str, Any]]:
    """Each rule that puts a day or hour into *band*, highest priority first.

    A zone gives its clock times, weekdays and months, with an empty list meaning every one. The
    base band applies in every hour no zone claims, so it is `otherwise`."""
    rows: list[dict[str, Any]] = [
        {
            "from": zone.start.strftime("%H:%M"),
            "to": zone.end.strftime("%H:%M"),
            "days": [_DAYS[day] for day in sorted(zone.days)],
            "months": sorted(zone.months),
            "holidays": _holidays(zone),
            "priority": zone.priority,
        }
        for zone in sorted(prices.zones, key=lambda zone: -zone.priority)
        if zone.name == band
    ]
    if prices.base.name == band:
        rows.append({"otherwise": True})
    return rows


@dataclass(frozen=True)
class BandRuns:
    """When the band in force ends, and when it next starts and ends, from the prices held."""

    active: bool
    until: datetime | None  # the end of the run in force now, if this band is in force
    next_start: datetime | None
    next_end: datetime | None


def band_runs(slots: Sequence[PriceSlot], band: str, flow: Flow, now: datetime) -> BandRuns:
    """The runs of *band* in the slots held, from *now*. Unbroken slots of the band join up."""
    runs = _runs(slots, band, flow)
    current = next((run for run in runs if run[0] <= now < run[1]), None)
    later = next((run for run in runs if run[0] > now), None)
    return BandRuns(
        current is not None,
        None if current is None else current[1],
        None if later is None else later[0],
        None if later is None else later[1],
    )


def _runs(slots: Sequence[PriceSlot], band: str, flow: Flow) -> list[tuple[datetime, datetime]]:
    runs: list[tuple[datetime, datetime]] = []
    for slot in slots:
        name = slot.import_band if flow == "import" else slot.export_band
        if name != band:
            continue
        if runs and runs[-1][1] == slot.start:
            runs[-1] = (runs[-1][0], slot.end)
        else:
            runs.append((slot.start, slot.end))
    return runs
