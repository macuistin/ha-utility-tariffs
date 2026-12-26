"""The export tariff a household picked, and the day its sell contract began.

Some export prices change a number of months after the contract began. The library cuts a
definition on those days, as it does for a discount with a term. The import side keeps its own
sign-up day, so the two are cut apart and put together here.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import date
from typing import Any

from utility_tariffs_lib.tariff import Revision, apply_discounts

from .const import (
    CONF_COUNTRY,
    CONF_EXPORT_SINCE,
    CONF_EXPORT_TARIFF,
    CONF_MANUAL,
    CONF_SUPPLY_TARIFF,
)


def export_of(data: Mapping[str, Any]) -> str | None:
    """The picked export tariff as `provider/tariff`, or None to keep the plan's own.

    It is saved with its country, so a plan moved to another country drops it. Own rates and a
    plan of two parts have no picker."""
    saved = data.get(CONF_EXPORT_TARIFF)
    if not saved or CONF_MANUAL in data or CONF_SUPPLY_TARIFF in data:
        return None
    country, _, target = str(saved).partition("/")
    return target if country == data.get(CONF_COUNTRY) else None


def export_since(options: Mapping[str, Any]) -> date | None:
    """The day the sell contract began, or None when it was left empty or is not a date."""
    raw = options.get(CONF_EXPORT_SINCE)
    try:
        return date.fromisoformat(str(raw)) if raw else None
    except ValueError:
        return None


def with_export_terms(
    priced: Sequence[Revision], original: Sequence[Revision], options: Mapping[str, Any]
) -> list[Revision]:
    """*priced* with the export prices counted from the day the sell contract began, not from the
    import sign-up day. Without that day the first price is paid. *original* is what the store
    gave, before any discount was applied."""
    if export_of(options) is None:
        return list(priced)
    start = export_since(options)
    sells = list(original) if start is None else list(apply_discounts(original, start, ()))
    days = sorted({r.first_day for r in (*priced, *sells)})
    return [
        Revision(
            day,
            replace(
                _on(priced, day).definition, export_prices=_on(sells, day).definition.export_prices
            ),
        )
        for day in days
    ]


def _on(revisions: Sequence[Revision], day: date) -> Revision:
    """The revision that applies on *day*, or the first one for a day before it."""
    return next((r for r in reversed(revisions) if r.first_day <= day), revisions[0])
