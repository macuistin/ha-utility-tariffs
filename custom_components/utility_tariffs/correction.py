"""Spots a corrected revision in the store's index, from the index alone.

A normal price change is a new revision that starts today or later. A correction replaces a revision
that was wrong, so it carries `corrects` and may start in the past, and the revision it
replaces gets `superseded_by`. The integration keeps the checksum of every revision it has
seen. A revision it has not seen that corrects another, or one it has seen whose checksum
moved, means the past prices it saved came from a wrong file. The first day those prices are
wrong is where the correction starts.

Pure Python: no Home Assistant import, no clock.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any

MODE_AUTO = "auto"  # rebuild the saved prices as soon as a correction is seen
MODE_ASK = "ask"  # raise a repair that says how, and wait
MODE_NEVER = "never"  # leave the saved prices as they are
MODES = (MODE_AUTO, MODE_ASK, MODE_NEVER)
DEFAULT_MODE = MODE_AUTO


@dataclass(frozen=True)
class Correction:
    """A corrected revision: the first day whose saved prices came from a wrong file."""

    first_day: date
    revisions: tuple[int, ...]
    reason: str | None = None


def snapshot(rows: Mapping[str, Mapping[str, Any]]) -> dict[str, str]:
    """The checksum of each revision, by number, as the index lists them."""
    return {str(number): str(row["checksum"]) for number, row in rows.items()}


def detect(
    seen: Mapping[str, str], rows: Mapping[str, Mapping[str, Any]]
) -> Correction | None:
    """The correction the index shows against what was seen before, or None.

    With nothing seen yet there is nothing to compare, so the first read is only a baseline."""
    if not seen:
        return None
    hit = sorted(
        (str(number), row)
        for number, row in rows.items()
        if (number not in seen and row.get("corrects") is not None)
        or (number in seen and seen[number] != row["checksum"])
    )
    if not hit:
        return None
    first = min(date.fromisoformat(str(row["effective_from"])) for _, row in hit)
    return Correction(first, tuple(sorted(int(number) for number, _ in hit)))
