"""The repair issues about the followed plan: ended, ending, a discount ending, prices late.

Each is raised with its text and clears itself once the cause has gone. One fuel has one set,
named by its subentry.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING

from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util

from .const import CONF_MANUAL, DOMAIN
from .discounts import discount_end, ends_soon, price_text
from .freshness import days_unreached, plan_ending
from .meter_check import reused_meter

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from homeassistant.core import HomeAssistant
    from utility_tariffs_lib.tariff import PriceSeries

    from .coordinator import TariffData
    from .fuel import Fuel

FEED_HORIZON_DAYS = 2  # a feed is read to the end of tomorrow, the furthest it is ever published
PRICES_LATE_HOUR = 22  # a repair is raised when tomorrow's prices are still missing at night
ISSUE_PRICES_LATE = "prices_not_published"
ISSUE_PLAN_ENDING = "plan_ending"
ISSUE_DISCOUNT_ENDING = "discount_ending"
ISSUE_STORE_UNREACHED = "store_unreached"
ISSUE_PLAN_ENDED = "plan_ended"
ISSUE_PLAN_WITHDRAWN = "plan_withdrawn"
ISSUE_PLAN_REPLACED = "plan_replaced"
ISSUE_METER_REUSED = "meter_reused"


class PlanRepairs:
    """Raises and clears the repairs of one followed fuel."""

    def __init__(self, hass: HomeAssistant, fuel: Fuel) -> None:
        self._hass = hass
        self._fuel = fuel

    def set_gone(self, gone: str | None) -> None:
        """Raise the repair for an ended or withdrawn plan. Clear the one that no longer holds."""
        title = {"tariff": self._fuel.title}
        self._set(ISSUE_PLAN_ENDED, title if gone == "ended" else None)
        self._set(ISSUE_PLAN_WITHDRAWN, title if gone == "withdrawn" else None)

    def set_replaced(self, old: str, new: str, day: date) -> None:
        """Tell the household its ended plan was replaced by the plan the store names."""
        self._set(ISSUE_PLAN_REPLACED, {"old": old, "new": new, "date": day.isoformat()})

    def check_meters(self) -> None:
        """Raise a repair for a sensor saved as two meters, and clear it once they differ.

        The pages in Configure refuse it. This catches an entry saved before they did.
        """
        clash = reused_meter(self._fuel.options)
        self._set(
            ISSUE_METER_REUSED,
            None if clash is None else {"tariff": self._fuel.title, "entity": clash},
        )

    def check_freshness(self, data: TariffData) -> None:
        """Raise a repair when the plan is about to end or the store has gone unreached for days."""
        now = dt_util.now()
        title = self._fuel.title
        discount = discount_end(data.revisions, self._fuel.options, now.date())
        self._set(
            ISSUE_DISCOUNT_ENDING,
            {
                "tariff": title,
                "date": discount.day.isoformat(),
                "price": price_text(discount.standard.definition),
            } if discount is not None and ends_soon(discount, now.date()) else None,
        )
        if CONF_MANUAL in self._fuel.data:
            return
        ending = plan_ending(data, now.date())
        self._set(
            ISSUE_PLAN_ENDING,
            None if ending is None else {"tariff": title, "date": ending.isoformat()},
        )
        unreached = days_unreached(data, now)
        self._set(
            ISSUE_STORE_UNREACHED,
            None if unreached is None else {"tariff": title, "days": str(unreached)},
        )

    def check_published(self, runs: Mapping[str, Sequence[PriceSeries]]) -> None:
        """Raise a repair when tomorrow's prices are still missing late in the evening."""
        if not runs:
            return
        now = dt_util.now()
        wanted = datetime.combine(
            now.date() + timedelta(days=FEED_HORIZON_DAYS), datetime.min.time(), now.tzinfo
        )
        held = all(found and found[-1].end >= wanted for found in runs.values())
        if held:
            self._set(ISSUE_PRICES_LATE, None)
        elif now.hour >= PRICES_LATE_HOUR:
            self._set(ISSUE_PRICES_LATE, {"tariff": self._fuel.title})

    def _set(self, key: str, placeholders: dict[str, str] | None) -> None:
        """Raise the repair with its text, or clear it when there are no placeholders."""
        issue = f"{key}_{self._fuel.subentry_id}"
        if placeholders is None:
            ir.async_delete_issue(self._hass, DOMAIN, issue)
            return
        ir.async_create_issue(
            self._hass, DOMAIN, issue, is_fixable=False, severity=ir.IssueSeverity.WARNING,
            translation_key=key, translation_placeholders=placeholders,
        )
