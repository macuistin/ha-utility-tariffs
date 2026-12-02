"""What the price forecast says: the slots ahead, the percentiles, and the next low or high price.

This reads the held `TariffData` and the two percentiles the user chose. It never touches Home
Assistant, so the entities only format what it returns. All the price maths is in the copied
`utility_tariffs_lib.tariff`.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Literal

from utility_tariffs_lib.tariff import (
    HistoryPercentiles,
    PriceSlot,
    TariffDefinition,
    history_percentiles,
    marginal_prices,
    next_at_or_below,
    price_level,
    price_percentiles,
)

from .const import (
    CONF_HIGH_PERCENTILE,
    CONF_LOW_PERCENTILE,
    DEFAULT_HIGH_PERCENTILE,
    DEFAULT_LOW_PERCENTILE,
)
from .coordinator import TariffData
from .windows import end_of_tomorrow

SPIKE_MULTIPLE = 2  # a price this many times the middle price, and high, is a spike
FORECAST_HOURS = 48  # how much of the forecast is written into the sensor's attributes


@dataclass(frozen=True)
class Percents:
    """The two percentiles the user chose for what counts as a low and a high price."""

    low: int
    high: int

    @property
    def points(self) -> tuple[int, int, int]:
        return (self.low, 50, self.high)


def percents_of(options: Mapping[str, Any]) -> Percents:
    """The low and high percentiles the user chose, else the defaults."""
    return Percents(
        int(options.get(CONF_LOW_PERCENTILE, DEFAULT_LOW_PERCENTILE)),
        int(options.get(CONF_HIGH_PERCENTILE, DEFAULT_HIGH_PERCENTILE)),
    )


def _price(value: Decimal | None) -> float | None:
    return None if value is None else float(value)


def ahead(data: TariffData, now: datetime) -> list[PriceSlot]:
    """The held slots from *now* on (the one in force is cut to start now)."""
    return [slot for slot in data.slots if slot.end > now]


def window_points(data: TariffData, now: datetime, percents: Percents) -> dict[int, Decimal] | None:
    """The percentiles of every price known from *now*, when 6 hours of it are known."""
    known = data.known_until(now)
    if known is None:
        return None
    return price_percentiles(data.slots, now, known, "import", percents.points)


def history_points(
    data: TariffData, now: datetime, percents: Percents
) -> HistoryPercentiles | None:
    """The percentiles of this time of day over the past days, when 7 of them are held."""
    return history_percentiles(data.slots, now, "import", points=percents.points)


def level_points(
    data: TariffData, now: datetime, percents: Percents
) -> dict[int, Decimal] | None:
    """The percentiles a price is rated against: the past days at this time of day, else the
    prices known ahead when there is not enough history yet."""
    history = history_points(data, now, percents)
    return history.points if history else window_points(data, now, percents)


def level(data: TariffData, now: datetime, percents: Percents) -> str | None:
    """Low, mid or high for the price now, against the past days' prices at this time of day, or
    against the prices known ahead when there is not enough history yet."""
    slot = data.slot_at(now)
    points = level_points(data, now, percents)
    if slot is None or points is None:
        return None
    return price_level(slot.import_price, points, percents.low, percents.high)


def level_periods(
    data: TariffData, now: datetime, percents: Percents
) -> list[dict[str, Any]]:
    """Today's and tomorrow's prices cut into runs of low, mid and high, each with its time range
    and its lowest, highest and time-weighted average price. Empty when nothing can be rated.

    A run is rated against the prices known ahead, the same for every hour, so the runs show where
    the cheap and dear stretches of those days lie. The level sensor's own state is rated against
    the same time of day on past days when it has them."""
    points = window_points(data, now, percents)
    if points is None:
        return []
    midnight = datetime.combine(
        now.astimezone(data.definition.timezone).date(), datetime.min.time(),
        data.definition.timezone,
    )
    runs: list[list[Any]] = []  # [level, start, end, prices, weighted sum, seconds]
    for slot in data.slots:
        if slot.end <= midnight:
            continue
        rated = price_level(slot.import_price, points, percents.low, percents.high)
        seconds = (slot.end - slot.start).total_seconds()
        if runs and runs[-1][0] == rated and runs[-1][2] == slot.start:
            runs[-1][2] = slot.end
            runs[-1][3].append(slot.import_price)
            runs[-1][4] += slot.import_price * Decimal(str(seconds))
            runs[-1][5] += seconds
        else:
            runs.append(
                [rated, slot.start, slot.end, [slot.import_price],
                 slot.import_price * Decimal(str(seconds)), seconds]
            )
    return [_period_row(run) for run in runs]


def _period_row(run: list[Any]) -> dict[str, Any]:
    level_name, start, end, prices, weighted, seconds = run
    return {
        "level": level_name,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "lowest": float(min(prices)),
        "highest": float(max(prices)),
        "average": float(weighted / Decimal(str(seconds))),
    }


def is_spike(data: TariffData, now: datetime, percents: Percents) -> bool | None:
    """Whether the price now is high and at least SPIKE_MULTIPLE times the middle price of the
    prices it is rated against. None when no price is held for now or nothing can be rated."""
    slot = data.slot_at(now)
    points = level_points(data, now, percents)
    if slot is None or points is None:
        return None
    middle = points.get(50)
    if middle is None or middle <= 0:
        return False
    high = price_level(slot.import_price, points, percents.low, percents.high) == "high"
    return high and slot.import_price >= middle * SPIKE_MULTIPLE


def _threshold(
    data: TariffData, now: datetime, percents: Percents, *, high: bool
) -> Decimal | None:
    points = window_points(data, now, percents)
    return None if points is None else points.get(percents.high if high else percents.low)


def next_cheap(data: TariffData, now: datetime, percents: Percents) -> dict[str, Any] | None:
    """The next slot at or below the low percentile of the prices known ahead, and when that
    stretch of low prices ends."""
    threshold = _threshold(data, now, percents, high=False)
    if threshold is None:
        return None
    slot = next_at_or_below(data.slots, now, threshold)
    if slot is None:
        return None
    return {"start": max(slot.start, now), "end": _stretch_end(data.slots, slot, threshold),
            "price": slot.import_price, "threshold": threshold}


def next_dear(data: TariffData, now: datetime, percents: Percents) -> dict[str, Any] | None:
    """The next slot at or above the high percentile of the prices known ahead."""
    threshold = _threshold(data, now, percents, high=True)
    if threshold is None:
        return None
    for slot in sorted(data.slots, key=lambda item: item.start):
        if slot.end > now and slot.import_price >= threshold:
            return {"start": max(slot.start, now), "end": _stretch_end(
                data.slots, slot, threshold, above=True), "price": slot.import_price,
                    "threshold": threshold}
    return None


def _stretch_end(
    slots: tuple[PriceSlot, ...], first: PriceSlot, threshold: Decimal, *, above: bool = False
) -> datetime:
    end = first.end
    for slot in sorted(slots, key=lambda item: item.start):
        if slot.start != end:
            continue
        within = slot.import_price >= threshold if above else slot.import_price <= threshold
        if not within:
            break
        end = slot.end
    return end


def slot_rows(data: TariffData, now: datetime, hours: int = FORECAST_HOURS) -> list[dict[str, Any]]:
    """The slots from *now* for *hours*, as plain values for an attribute or a chart."""
    limit = now + timedelta(hours=hours)
    return [
        {
            "start": max(slot.start, now).isoformat(),
            "end": min(slot.end, limit).isoformat(),
            "price": _price(slot.import_price),
            "export_price": _price(slot.export_price),
            "band": slot.import_band,
            "source": slot.source,
        }
        for slot in ahead(data, now)
        if slot.start < limit
    ]


def band_prices(definition: TariffDefinition) -> dict[str, float | None]:
    """The price of one more kWh in each import band, with every tax and discount in."""
    return {
        band: _price(price)
        for band, price in marginal_prices(definition).import_prices.items()
    }


def rate_rows(
    data: TariffData, now: datetime, flow: Literal["import", "export"]
) -> list[dict[str, Any]]:
    """Today's and tomorrow's prices as `start`, `end` and `value` rows, the shape evcc reads.

    Slots that meet at the same price are joined, so a two-band tariff is a handful of rows and
    the attribute stays small however long the prices are held. The rows start at local midnight,
    so a chart can draw the whole of today.
    """
    zone = data.definition.timezone
    first = datetime.combine(now.astimezone(zone).date(), datetime.min.time(), zone)
    last = end_of_tomorrow(data, now)
    rows: list[dict[str, Any]] = []
    for slot in sorted(data.slots, key=lambda item: item.start):
        if slot.end <= first or slot.start >= last:
            continue
        price = slot.import_price if flow == "import" else slot.export_price
        start, end = max(slot.start, first), min(slot.end, last)
        if rows and rows[-1]["value"] == _price(price) and rows[-1]["end"] == start.isoformat():
            rows[-1]["end"] = end.isoformat()
        else:
            row = {"start": start.isoformat(), "end": end.isoformat(), "value": _price(price)}
            rows.append(row)
    return rows


def revision_rows(data: TariffData, now: datetime) -> list[dict[str, Any]]:
    """The revisions that start after *now*: the day each applies from and each band price."""
    rows = []
    for revision in data.revisions:
        start = datetime.combine(
            revision.first_day, datetime.min.time(), revision.definition.timezone
        )
        if start > now:
            rows.append({
                "effective_from": revision.first_day.isoformat(),
                "import_prices": band_prices(revision.definition),
            })
    return rows


def points_row(points: dict[int, Decimal] | None) -> dict[str, float | None] | None:
    return None if points is None else {f"p{key}": _price(value) for key, value in points.items()}
