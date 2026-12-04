"""The bill day by day, and what each of its lines is heading for."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from utility_tariffs_lib.tariff import SlotDay, SlotHistory, TariffDefinition

from .bill_lines import PROJECTION_DAYS, day_bill, line_amounts
from .coordinator import TariffData

MAX_DAYS = 62  # the most recent days listed, so a long bill period keeps the attribute small


def _mark(day: SlotDay) -> tuple[float, float]:
    """What a day's row rests on. A row is priced again only when this moves."""
    return day.total("import"), day.total("export")


@dataclass
class DayRows:
    """Each recorded day of a range priced on its own.

    Pricing a day reads its 48 half hours, and only today's change, so a row is kept until the
    day's energy or the tariff does.
    """

    _definition: TariffDefinition | None = None
    _kept: dict[date, tuple[tuple[float, float], dict[str, Any]]] = field(default_factory=dict)

    def rows(
        self,
        history: SlotHistory,
        data: TariffData,
        options: Mapping[str, Any],
        span: tuple[date, date],
    ) -> list[dict[str, Any]]:
        """One row for each day from the first of *span* to the last that holds any reading."""
        if self._definition is not data.definition:
            self._definition, self._kept = data.definition, {}
        days = [day for day in history.between(*span) if day.coverage > 0][-MAX_DAYS:]
        kept: dict[date, tuple[tuple[float, float], dict[str, Any]]] = {}
        for day in days:
            mark, old = _mark(day), self._kept.get(day.day)
            if old is None or old[0] != mark:
                old = (mark, _row(history, data, options, day))
            kept[day.day] = old
        self._kept = kept
        return [row for _mark_, row in kept.values()]


def _row(
    history: SlotHistory, data: TariffData, options: Mapping[str, Any], day: SlotDay
) -> dict[str, Any]:
    bill = day_bill(history, data, options, day.day)
    return {
        "date": day.day.isoformat(),
        "total": round(float(bill.priced.total), 4),
        "lines": {label: round(float(amount), 4) for label, amount in line_amounts(bill).items()},
    }


def with_projection(
    lines: Sequence[dict[str, Any]],
    rows: Sequence[dict[str, Any]],
    days_left: int,
    since: date | None = None,
) -> list[dict[str, Any]]:
    """Each line with what it is heading for: so far, plus the recent pace for the days left.

    The pace is the line's average over the last whole days in *rows*, today left out, as the
    projected bill uses. Days before *since*, the day the plan last changed, set no pace: their
    lines are another plan's. `projected` is None while no whole day is recorded. A line the
    recent days had and the bill so far lacks is added with nothing paid.
    """
    first = since.isoformat() if since else ""
    recent = [row["lines"] for row in rows[:-1] if row["date"] >= first][-PROJECTION_DAYS:]
    if days_left <= 0:
        return [{**line, "projected": line["paid"]} for line in lines]
    if not recent:
        return [{**line, "projected": None} for line in lines]
    pace = {
        label: sum(day.get(label, 0.0) for day in recent) / len(recent) * days_left
        for label in dict.fromkeys(label for day in recent for label in day)
    }
    known = {line["line"] for line in lines}
    extra = [
        {"line": label, "paid": 0.0, "included": False} for label in pace if label not in known
    ]
    return [
        {**line, "projected": line["paid"] + pace.get(line["line"], 0.0)}
        for line in [*lines, *extra]
    ]
