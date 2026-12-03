"""Discounts that end: the revisions of a tariff cut again on the day each discount term runs out.

The household says the day it signed up (`signed_up_on`) and what it has or does (`conditions`).
A discount that lasts a set number of months then ends on its own day and the standard rate
follows. A discount that needs a condition the household did not pick is priced without it.
Without a sign-up day no term ends, as before.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

from utility_tariffs_lib.tariff import Revision, apply_discounts, discount_revisions

from .const import CONF_CONDITIONS, CONF_SIGNED_UP_ON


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
        return [
            Revision(r.first_day, discount_revisions(r.definition, r.first_day, held)[0].definition)
            for r in revisions
        ]
    return list(apply_discounts(revisions, start, held))
