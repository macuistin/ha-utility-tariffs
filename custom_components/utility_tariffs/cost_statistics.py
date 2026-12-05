"""Writes what the metered energy cost, hour by hour, as statistics the Energy dashboard can read.

The Energy dashboard prices a grid connection from a price sensor alone, so a standing charge or
a levy that does not follow the energy never reaches it. These statistics are the cost and the
export compensation under the plan followed, with the standing charge in. Choose them under
"Use an entity tracking the total costs" and "Use an entity tracking the total compensation".

The totals run for ever, as the dashboard expects. A refresh redoes the last two days from a saved
checkpoint. A rebuild redoes every day the history holds, which is what a history fill needs.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, tzinfo
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Literal

from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import async_add_external_statistics
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from homeassistant.util import slugify
from utility_tariffs_lib.tariff import (
    Revision,
    bill_period_bounds,
    feed_of,
    price_timeline,
    series_names,
    series_runs,
    standing_charge_per_day,
)
from utility_tariffs_lib.tariffstore import StoreError

from .bill_period import period_dates, period_rules
from .const import CONF_AREA, CONF_COUNTRY, CONF_MANUAL, CONF_PROVIDER, CONF_TARIFF, DOMAIN
from .cost_hours import CostBasis, Costed, HourCost, Unpriced, costed, export_credit, running_sum
from .price_rebuild import revisions_since

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .coordinator import TariffCoordinator

_LOGGER = logging.getLogger(__name__)
_VERSION = 1
_EARLIEST = date(2000, 1, 1)
FLOWS: tuple[Literal["import", "export"], ...] = ("import", "export")
# Energy with no price held waits this long for it. After that it is booked at zero and counted.
WAIT_FOR_PRICES = timedelta(days=3)
_NAMES = {"import": "import cost", "export": "export compensation"}


@dataclass(frozen=True)
class Written:
    """What a write saved, for the log and the service's answer."""

    hours: int = 0
    first_day: date | None = None


def statistic_id(store_key: str, flow: Literal["import", "export"]) -> str:
    """The external statistic id of one flow of one plan, `utility_tariffs:<plan>_import_cost`."""
    suffix = "cost" if flow == "import" else "compensation"
    return f"{DOMAIN}:{slugify(store_key)}_{flow}_{suffix}"


class CostStatistics:
    """Keeps the cost and compensation statistics of one followed plan."""

    def __init__(self, hass: HomeAssistant, coordinator: TariffCoordinator) -> None:
        self._hass = hass
        self._coordinator = coordinator
        key = coordinator.fuel.store_key
        self._store: Store[dict[str, Any]] = Store(hass, _VERSION, f"{DOMAIN}.cost_stats_{key}")
        self.export_credit: float | None = None  # earned this bill period, set by each write
        # Energy the last write found with no price held, by flow. Not a complete total while any.
        self.unpriced: dict[str, Unpriced] = {}

    async def async_refresh(self) -> Written:
        """Write the hours since the saved checkpoint, or everything when there is none."""
        saved = await self._store.async_load()
        if not saved:
            return await self.async_rebuild()
        try:
            day = date.fromisoformat(saved["day"])
            base = {"import": float(saved["import"]), "export": float(saved["export"])}
        except (KeyError, ValueError, TypeError):
            return await self.async_rebuild()
        return await self._write(day, base)

    async def async_rebuild(self) -> Written:
        """Write every hour the history holds, from a total of nothing."""
        return await self._write(_EARLIEST, {"import": 0.0, "export": 0.0})

    async def _write(self, first: date, base: dict[str, float]) -> Written:
        coordinator = self._coordinator
        accountant = coordinator.accountant
        data = coordinator.data
        if accountant is None or data is None or "recorder" not in self._hass.config.components:
            return Written()
        history = accountant.store.history
        zone = data.definition.timezone
        today = dt_util.now().astimezone(zone).date()
        days = history.between(first, today)
        if not days:
            return Written()
        first = await self._first_priced_day(days[0].day, today)
        days = history.between(first, today)
        prices = await self._price_slots(first, today)
        if prices is None:
            # The whole history could not be priced, but the bill period may still be.
            await self._refresh_export_credit()
            return Written()
        until = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
        basis = CostBasis(
            prices, standing_charge_per_day(data.definition), until, until - WAIT_FOR_PRICES
        )
        results: dict[str, Costed] = {flow: costed(days, flow, basis) for flow in FLOWS}
        checkpoint_at = _checkpoint(results.values(), today, zone)
        sums: dict[str, float] = {}
        written = 0
        for flow in FLOWS:
            rows = running_sum(results[flow].rows, base[flow])
            self._publish(flow, rows, data.definition.currency)
            sums[flow] = _total_before(rows, checkpoint_at, base[flow])
            written += len(rows)
        await self._store.async_save({"day": checkpoint_at.date().isoformat(), **sums})
        self._report_unpriced(results)
        _LOGGER.info("Wrote %d hours of cost statistics for %s", written, coordinator.fuel.title)
        await self._refresh_export_credit()
        return Written(written, first)

    def _report_unpriced(self, results: Mapping[str, Costed]) -> None:
        """Keep what had no price, and say so in the log when it changes."""
        found = {flow: result.unpriced for flow, result in results.items()}
        if found != self.unpriced and any(item.half_hours for item in found.values()):
            _LOGGER.warning(
                "Cost statistics for %s leave out energy with no price held: %s",
                self._coordinator.fuel.title,
                ", ".join(
                    f"{flow} {item.kwh:.2f} kWh in {item.half_hours} half hours"
                    for flow, item in found.items()
                    if item.half_hours
                ),
            )
        self.unpriced = found

    async def _first_priced_day(self, first: date, today: date) -> date:
        """*first*, or the day the plan's first revision starts when that is later.

        A history can reach back before the store holds the plan, and the days before it have
        no price. They are left out, so the days that can be priced still are.
        """
        coordinator = self._coordinator
        entry = coordinator.fuel.data
        if CONF_MANUAL in entry or coordinator.data is None:
            return first
        where = (entry[CONF_COUNTRY], entry[CONF_PROVIDER], entry[CONF_TARIFF])
        try:
            await coordinator.access.async_definition(*where, first, area=entry[CONF_AREA])
        except StoreError:
            starts = await coordinator.access.async_revision_starts(*where, first, today)
            return starts[0][0] if starts else first
        return first

    async def _refresh_export_credit(self) -> None:
        """Price the export recorded since the bill period began, for the Export credit sensor."""
        coordinator = self._coordinator
        accountant, data = coordinator.accountant, coordinator.data
        if accountant is None or data is None:
            return
        definition = data.definition
        today = dt_util.now().astimezone(definition.timezone).date()
        rules = period_rules(coordinator.fuel.options, data.is_holiday)
        day, months, month = period_dates(definition, rules)
        first, _next = bill_period_bounds(day, today, months, month)
        days = accountant.store.history.between(first, today)
        prices = await self._price_slots(first, today) if days else None
        if prices is None:
            return
        now = dt_util.utcnow()
        until = now.replace(minute=now.minute // 30 * 30, second=0, microsecond=0)
        self.export_credit = export_credit(days, CostBasis(prices, Decimal(0), until))
        coordinator.async_update_listeners()

    def _publish(
        self, flow: Literal["import", "export"], rows: list[tuple[HourCost, float]], currency: str
    ) -> None:
        if not rows:
            return
        fuel = self._coordinator.fuel
        meta = StatisticMetaData(
            mean_type=StatisticMeanType.NONE,
            has_sum=True,
            name=f"{fuel.title} {_NAMES[flow]}",
            source=DOMAIN,
            statistic_id=statistic_id(fuel.store_key, flow),
            unit_class=None,
            unit_of_measurement=currency,
        )
        async_add_external_statistics(
            self._hass,
            meta,
            [StatisticData(start=row.start, state=total, sum=total) for row, total in rows],
        )

    async def _price_slots(self, first: date, today: date) -> tuple[Any, ...] | None:
        """The prices from *first* to the end of today, under the revision in force each day."""
        coordinator = self._coordinator
        data = coordinator.data
        if data is None:
            return None
        entry = coordinator.fuel.data
        try:
            if CONF_MANUAL in entry:
                revisions = [Revision(first, data.definition)]
            else:
                revisions = await revisions_since(coordinator, first, today)
            names = tuple(dict.fromkeys(n for r in revisions for n in series_names(r.definition)))
            runs = {}
            for name in names:
                docs, _missing = await coordinator.prices.async_days(
                    entry[CONF_COUNTRY], feed_of(name), entry[CONF_AREA], first, today
                )
                runs[name] = series_runs(docs)
            zone = data.definition.timezone
            start = datetime.combine(first, time.min, zone)
            end = datetime.combine(today + timedelta(days=1), time.min, zone)
            return tuple(
                await self._hass.async_add_executor_job(
                    price_timeline, revisions, start, end, runs, data.is_holiday
                )
            )
        except (StoreError, OSError, ValueError, KeyError, TypeError) as err:
            _LOGGER.warning("Cost statistics skipped, the prices could not be read: %s", err)
            return None


def _checkpoint(results: Iterable[Costed], today: date, zone: tzinfo) -> datetime:
    """The start of the day a later refresh begins from: yesterday, or earlier when a run stopped.

    A run that stopped for a missing price must be done again from the day it stopped on.
    """
    at = datetime.combine(today - timedelta(days=1), time.min, zone)
    for result in results:
        if result.held_from is not None:
            held = result.held_from.astimezone(zone).date()
            at = min(at, datetime.combine(held, time.min, zone))
    return at


def _total_before(rows: list[tuple[HourCost, float]], moment: datetime, base: float) -> float:
    """The running total just before *moment*, which is what a later refresh starts from."""
    before = base
    for row, total in rows:
        if row.start >= moment:
            break
        before = total
    return before


__all__ = ["CostStatistics", "Written", "statistic_id"]
