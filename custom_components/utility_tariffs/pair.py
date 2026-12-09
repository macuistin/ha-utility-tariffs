"""A household that buys its network and its supply separately follows two plans.

The price sensors read one list of slots, so the two plans' slots are merged into one: each
slot is the stretch where both plans hold one price, and its price is the two added. The plans are
priced separately everywhere else.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

    from utility_tariffs_lib.tariff import PriceSlot

BAND_JOIN = " | "


def merge_slots(network: Sequence[PriceSlot], supply: Sequence[PriceSlot]) -> tuple[PriceSlot, ...]:
    """The slots of two plans over the same days as one list, each price the two added.

    A stretch only one plan prices is left out, so a missing price is never shown as half a bill.
    The band is the network band, and the two names when the supply plan has more than one band
    over the range, so a band still says which rate applies.
    """
    supply_bands = {slot.import_band for slot in supply}
    merged: list[PriceSlot] = []
    index = 0
    for left in network:
        while index < len(supply) and supply[index].end <= left.start:
            index += 1
        cursor = index
        while cursor < len(supply) and supply[cursor].start < left.end:
            merged.append(_join(left, supply[cursor], many=len(supply_bands) > 1))
            cursor += 1
    return _joined(merged)


def _join(left: PriceSlot, right: PriceSlot, *, many: bool) -> PriceSlot:
    start, end = max(left.start, right.start), min(left.end, right.end)
    band = f"{left.import_band}{BAND_JOIN}{right.import_band}" if many else left.import_band
    export = f"{left.export_band}{BAND_JOIN}{right.export_band}" if many else right.export_band
    return replace(
        left, start=start, end=end, import_band=band, export_band=export,
        import_price=left.import_price + right.import_price,
        export_price=left.export_price + right.export_price,
        source="published" if "published" in (left.source, right.source) else left.source,
    )


def _joined(slots: Sequence[PriceSlot]) -> tuple[PriceSlot, ...]:
    """Neighbouring slots with the same bands and prices become one, as a timeline does."""
    out: list[PriceSlot] = []
    for slot in sorted(slots, key=_start):
        last = out[-1] if out else None
        if last is not None and last.end == slot.start and _same(last, slot):
            out[-1] = replace(last, end=slot.end)
        else:
            out.append(slot)
    return tuple(out)


def _start(slot: PriceSlot) -> datetime:
    return slot.start


def _same(left: PriceSlot, right: PriceSlot) -> bool:
    return (left.import_band, left.export_band, left.import_price, left.export_price,
            left.source) == (right.import_band, right.export_band, right.import_price,
                             right.export_price, right.source)
