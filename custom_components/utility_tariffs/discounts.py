"""Discounts that end: the revisions of a tariff cut again on the day each discount term runs out.

The household says the day it signed up (`signed_up_on`) and what it has or does (`conditions`).
A discount that lasts a set number of months then ends on its own day and the standard rate
follows. A discount that needs a condition the household did not pick is priced without it.
Without a sign-up day no term ends, as before.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from utility_tariffs_lib.tariff import (
    Revision,
    TariffDefinition,
    add_months,
    apply_discounts,
    discount_revisions,
    marginal_prices,
    terms_of,
)

from .const import CONF_CONDITIONS, CONF_SIGNED_UP_ON
from .export_plan import with_export_terms
from .units import price_unit


def signed_up_on(options: Mapping[str, Any]) -> date | None:
    """The saved sign-up day, or None when it was left empty or is not a date."""
    raw = options.get(CONF_SIGNED_UP_ON)
    try:
        return date.fromisoformat(str(raw)) if raw else None
    except ValueError:
        return None


def conditions_of(options: Mapping[str, Any]) -> tuple[str, ...]:
    """What the household said it has or does."""
    return tuple(options.get(CONF_CONDITIONS) or ())


def with_discounts(revisions: Sequence[Revision], options: Mapping[str, Any]) -> list[Revision]:
    """*revisions* with each discount ended on its day and the ones whose condition is not met left
    out. Without a sign-up day no term can run out, so only the conditions are applied."""
    held = conditions_of(options)
    start = signed_up_on(options)
    if start is None:
        priced = [
            Revision(r.first_day, discount_revisions(r.definition, r.first_day, held)[0].definition)
            for r in revisions
        ]
    else:
        priced = list(apply_discounts(revisions, start, held))
    return with_export_terms(priced, revisions, options)


ENDING_DAYS = 14  # a discount ending this soon is raised, as a plan that is about to end is


@dataclass(frozen=True)
class DiscountEnd:
    """The day a discount ends and the revision, at the standard rate, that starts on it."""

    day: date
    standard: Revision


def discount_end(
    revisions: Sequence[Revision], options: Mapping[str, Any], today: date
) -> DiscountEnd | None:
    """The next day a discount ends, or None when none is running or no sign-up day is set.

    A term only counts when the revisions really change on its day, so a discount left out for a
    condition you do not meet never shows an end."""
    start = signed_up_on(options)
    if start is None:
        return None
    months = {m for revision in revisions for m in terms_of(revision.definition)}
    for day in sorted(add_months(start, m) for m in months):
        standard = next((r for r in revisions if r.first_day == day), None)
        if day > today and standard is not None and _import_changes(revisions, standard):
            return DiscountEnd(day, standard)
    return None


def _import_changes(revisions: Sequence[Revision], standard: Revision) -> bool:
    """Whether the bill changes on this day, so a step in the export price is not called the end of
    a discount."""
    before = [r for r in revisions if r.first_day < standard.first_day]
    return not before or before[-1].definition.total != standard.definition.total


def ends_soon(end: DiscountEnd | None, today: date) -> bool:
    return end is not None and end.day <= today + timedelta(days=ENDING_DAYS)


def price_text(definition: TariffDefinition) -> str:
    """The import price of each band with its unit, such as `0.327 EUR/kWh` or `Day 0.30, Night
    0.12 EUR/kWh`, for a repair or an attribute."""
    prices = {
        band: float(price) for band, price in marginal_prices(definition).import_prices.items()
    }
    unit = price_unit(definition)
    if len(prices) == 1:
        return f"{next(iter(prices.values()))} {unit}"
    return ", ".join(f"{band} {price}" for band, price in prices.items()) + f" {unit}"
