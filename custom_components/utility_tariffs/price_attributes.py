"""Price lists in the shapes other tools read: a Nordpool-style day list and an evcc forecast."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any, Literal

from utility_tariffs_lib.tariff import TariffDefinition, price_parts

from .units import price_unit

if TYPE_CHECKING:
    from .coordinator import TariffData

FORECAST_HOURS = 48
Flow = Literal["import", "export"]


def _value(slot: Any, flow: Flow) -> float:
    return float(slot.import_price if flow == "import" else slot.export_price)


def _rows(
    data: TariffData, span: tuple[datetime, datetime], flow: Flow, *, iso: bool
) -> list[dict[str, Any]]:
    """The slots overlapping *span*, cut to it, as start, end and value."""
    start, end = span
    rows = []
    for slot in data.slots:
        if slot.end <= start or slot.start >= end:
            continue
        first, last = max(slot.start, start), min(slot.end, end)
        rows.append({
            "start": first.isoformat() if iso else first,
            "end": last.isoformat() if iso else last,
            "value": _value(slot, flow),
        })
    return rows


def _local_midnight(data: TariffData, moment: datetime) -> datetime:
    local = moment.astimezone(data.definition.timezone)
    return datetime.combine(local.date(), datetime.min.time(), data.definition.timezone)


def price_attributes(data: TariffData, now: datetime, flow: Flow) -> dict[str, Any]:
    """The price lists of a price sensor.

    `raw_today` and `raw_tomorrow` follow the shape the Nordpool integration publishes, so a
    cheapest-hours blueprint or chart written for it reads this sensor too. `forecast` is the
    list evcc takes from a custom tariff. Tomorrow's list is empty until its whole day is priced.
    """
    midnight = _local_midnight(data, now)
    tomorrow = midnight + timedelta(days=1)
    stats = data.day_stats(tomorrow, flow)
    valid = stats is not None and stats.complete
    return {
        "unit": price_unit(data.definition),
        "raw_today": _rows(data, (midnight, tomorrow), flow, iso=False),
        "raw_tomorrow": _rows(data, (tomorrow, tomorrow + timedelta(days=1)), flow, iso=False)
        if valid
        else [],
        "tomorrow_valid": valid,
        "forecast": _rows(data, (now, now + timedelta(hours=FORECAST_HOURS)), flow, iso=True),
    }


def band_price_parts(
    definition: TariffDefinition, band: str, flow: Flow
) -> dict[str, float] | None:
    """The price of one more kWh in *band* split into energy, levies, discounts and taxes.

    None when the bill cannot be split, for example a price set by a feed.
    """
    try:
        found = price_parts(definition, band, export=flow == "export")
    except (ValueError, KeyError):
        return None
    return {name: float(value) for name, value in found.parts.items()}
