"""Where a bill period stands on a tier table: the step reached and how far it is from the next.

Pure Python: no Home Assistant import. The steps come from the library's `price_steps`.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Sequence

    from utility_tariffs_lib.tariff import PriceStep


@dataclass(frozen=True)
class TierPosition:
    """The step of a bill period's price the kWh imported so far has reached."""

    number: int  # from 1
    count: int  # how many steps the period has
    price: Decimal  # per kWh, all in, at this step
    used: Decimal  # kWh imported in the bill period
    left: Decimal | None  # kWh before the next step, None on the last
    next_price: Decimal | None  # per kWh at the next step, None on the last


def tier_position(steps: Sequence[PriceStep], used: Decimal) -> TierPosition | None:
    """The position of *used* kWh on *steps*, or None for a price that never steps."""
    if len(steps) < 2:
        return None
    reached = max(i for i, step in enumerate(steps) if step.from_kwh <= used)
    after = steps[reached + 1] if reached + 1 < len(steps) else None
    return TierPosition(
        number=reached + 1,
        count=len(steps),
        price=steps[reached].price,
        used=used,
        left=None if after is None else after.from_kwh - used,
        next_price=None if after is None else after.price,
    )


def tier_attributes(position: TierPosition | None) -> dict[str, Any]:
    """The step of a tier table the bill period has reached, for the price sensor."""
    if position is None:
        return {}
    return {
        "tier": position.number,
        "tier_count": position.count,
        "tier_price": float(position.price),
        "tier_kwh_used": float(position.used),
        "tier_kwh_left": None if position.left is None else float(position.left),
        "next_tier_price": None if position.next_price is None else float(position.next_price),
    }
