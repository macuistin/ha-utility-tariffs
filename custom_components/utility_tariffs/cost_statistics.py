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
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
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
    CostBasis,
    HourCost,
    OneOffPrice,
    PeriodRules,
    PriceSlot,
    PriceStep,
    Revision,
    TierBasis,
    band_at,
    export_credit,
    feed_of,
    hourly_costs,
    one_off_at,
    paid_steps,
    priced_by_usage,
    running_sum,
    series_runs,
    standing_charge_per_day,
    unpriced_kwh,
)
from utility_tariffs_lib.tariffstore import StoreError

from .bill import in_step
from .bill_period import bill_bounds, period_rules
from .const import CONF_AREA, CONF_COUNTRY, DOMAIN
from .pair import merge_slots
from .plan_reader import feed_names
from .price_rebuild import first_priced_day, plans_followed, revisions_since
from .price_windows import Timeline, timeline_over, windowed, windows_by_plan
from .tier import add_steps

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .coordinator import TariffCoordinator, TariffData

_LOGGER = logging.getLogger(__name__)
_VERSION = 1
_EARLIEST = date(2000, 1, 1)
# A day with no price holds the checkpoint back for this many days, so a feed that was late is
# repriced when it catches up. A day that never gets a price must not hold it for ever.
MAX_HOLD_DAYS = 7
FLOWS: tuple[Literal["import", "export"], ...] = ("import", "export")
_NAMES = {"import": "import cost", "export": "export compensation"}


def standing_charge(data: TariffData) -> Decimal:
    """The fixed charge for a day: both plans' of a network plan and a supply plan."""
    charge = standing_charge_per_day(data.definition)
    return charge if data.pair is None else charge + standing_charge_per_day(data.pair.definition)


@dataclass(frozen=True)
class Written:
    """What a write saved, for the log and the service's answer."""

    hours: int = 0
    first_day: date | None = None
    unpriced_kwh: float = 0.0  # energy in the hours written that had no price yet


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
        self.unpriced_kwh = 0.0  # energy the last write counted with no price held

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
        first = await first_priced_day(coordinator, days[0].day, today)
        days = history.between(first, today)
        found = await self._price_slots(first, today)
        if found is None:
            # The whole history could not be priced, but the bill period may still be.
            await self._refresh_export_credit()
            return Written()
        prices, missing, plans = found
        basis = CostBasis(
            prices,
            standing_charge(data),
            dt_util.utcnow().replace(minute=0, second=0, microsecond=0),
            self._tiers(plans, days[0].day),
        )
        checkpoint_day = _checkpoint_day(today, missing, {d.day for d in days})
        checkpoint_at = datetime.combine(checkpoint_day, time.min, zone)
        sums: dict[str, float] = {}
        written = 0
        # A local total: two writes can overlap at the awaits below, and a shared one counted twice.
        unpriced = 0.0
        for flow in FLOWS:
            rows = await self._rows(days, flow, basis, base[flow])
            self._publish(flow, rows, data.definition.currency)
            sums[flow] = _total_before(rows, checkpoint_at, base[flow])
            written += len(rows)
            unpriced += unpriced_kwh(days, flow, basis)
        await self._store.async_save({"day": checkpoint_day.isoformat(), **sums})
        self._report_unpriced(unpriced)
        _LOGGER.info("Wrote %d hours of cost statistics for %s", written, coordinator.fuel.title)
        await self._refresh_export_credit()
        return Written(written, first, unpriced)

    async def _rows(
        self, days: list[Any], flow: Literal["import", "export"], basis: CostBasis, base: float
    ) -> list[tuple[HourCost, float]]:
        """The hours of *flow* with their running totals. A tier table takes some work."""
        costs = await self._hass.async_add_executor_job(hourly_costs, days, flow, basis)
        return running_sum(costs, base)

    def _report_unpriced(self, unpriced: float) -> None:
        self.unpriced_kwh = unpriced
        if unpriced:
            _LOGGER.warning(
                "%s: %.2f kWh in the cost statistics has no price yet and costs only the "
                "standing charge. It is repriced when the prices arrive.",
                self._coordinator.fuel.title,
                unpriced,
            )

    def _tiers(self, plans: list[list[Revision]], first: date) -> TierBasis | None:
        """Price import by the block each kWh fell in, or None when no plan has blocks.

        The count of the first day's bill period starts from what the history holds before it.
        """
        coordinator = self._coordinator
        accountant, data = coordinator.accountant, coordinator.data
        definitions = [revision.definition for revisions in plans for revision in revisions]
        if accountant is None or data is None or feed_names(definitions):
            return None
        if not any(priced_by_usage(definition.total) for definition in definitions):
            return None
        rules = self._rules(data)

        def period_first(day: date) -> date:
            return bill_bounds(data.definition, rules, day)[0]

        tables = _Tables(plans, rules, windows_by_plan(coordinator))
        history = accountant.store.history
        begin = period_first(first)
        before = history.between(begin, first - timedelta(days=1)) if begin < first else []
        carried = sum(day.total("import") for day in before)
        return TierBasis(tables.at, period_first, float(carried))

    def _rules(self, data: TariffData) -> PeriodRules:
        """The dates of the bill. A pair's are one bill's, as `in_step` settles them."""
        options = self._coordinator.fuel.options
        return period_rules(in_step(data, options) if data.paired else options, data.is_holiday)

    async def _refresh_export_credit(self) -> None:
        """Price the export recorded since the bill period began, for the Export credit sensor."""
        coordinator = self._coordinator
        accountant, data = coordinator.accountant, coordinator.data
        if accountant is None or data is None:
            return
        definition = data.definition
        today = dt_util.now().astimezone(definition.timezone).date()
        first, _next = bill_bounds(definition, self._rules(data), today)
        days = accountant.store.history.between(first, today)
        found = await self._price_slots(first, today) if days else None
        if found is None:
            return
        prices = found[0]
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

    async def _price_slots(
        self, first: date, today: date
    ) -> tuple[tuple[PriceSlot, ...], list[date], list[list[Revision]]] | None:
        """The prices from *first* to the end of today, under the revision in force each day. A
        network plan and a supply plan are priced one by one and added.

        With them, the days a price feed has no file for, and the revisions of each plan.
        """
        coordinator = self._coordinator
        if coordinator.data is None:
            return None
        missing: set[date] = set()
        plans, slots = [], []
        try:
            for plan, windows in zip(
                plans_followed(coordinator), windows_by_plan(coordinator), strict=True
            ):
                revisions = await revisions_since(coordinator, first, today, plan)
                area = plan[3] if plan else coordinator.fuel.data[CONF_AREA]
                runs, gaps = await self._published(revisions, area, (first, today))
                missing |= gaps
                plans.append(revisions)
                timeline = self._timeline(runs, (first, today))
                slots.append(await self._hass.async_add_executor_job(
                    windowed, timeline, revisions, windows
                ))
        except (StoreError, OSError, ValueError, KeyError, TypeError) as err:
            _LOGGER.warning("Cost statistics skipped, the prices could not be read: %s", err)
            return None
        both = slots[0] if len(slots) == 1 else merge_slots(slots[0], slots[1])
        return both, sorted(missing), plans

    async def _published(
        self, revisions: list[Revision], area: str, days: tuple[date, date]
    ) -> tuple[dict[str, Any], set[date]]:
        """The published prices of each series the revisions read, and the days with no file."""
        coordinator = self._coordinator
        runs: dict[str, Any] = {}
        missing: set[date] = set()
        for name in feed_names([r.definition for r in revisions]):
            docs, gaps = await coordinator.prices.async_days(
                coordinator.fuel.data[CONF_COUNTRY], feed_of(name), area, *days
            )
            missing.update(gaps)
            runs[name] = series_runs(docs)
        return runs, missing

    def _timeline(self, runs: dict[str, Any], days: tuple[date, date]) -> Timeline:
        data = self._coordinator.data
        zone = data.definition.timezone
        start = datetime.combine(days[0], time.min, zone)
        end = datetime.combine(days[1] + timedelta(days=1), time.min, zone)
        return timeline_over((start, end), runs, data.is_holiday)


class _Tables:
    """The price steps in force at a moment, each table worked out once. A pair's are added."""

    def __init__(
        self, plans: list[list[Revision]], rules: PeriodRules,
        windows: Sequence[Sequence[OneOffPrice]],
    ) -> None:
        self._plans = [
            (revisions, replace(rules, one_offs=offers))
            for revisions, offers in zip(plans, windows, strict=True)
        ]
        self._held: dict[tuple[int, str, datetime | None], tuple[PriceStep, ...] | None] = {}

    def at(self, moment: datetime) -> tuple[PriceStep, ...] | None:
        """None where a plan's price is not a step table, so the price of the band is used."""
        tables = [self._table(revisions, rules, moment) for revisions, rules in self._plans]
        held = [table for table in tables if table is not None]
        return add_steps(held) if len(held) == len(tables) else None

    def _table(
        self, revisions: list[Revision], rules: PeriodRules, moment: datetime
    ) -> tuple[PriceStep, ...] | None:
        day = moment.astimezone(revisions[0].definition.timezone).date()
        revision = next((r for r in reversed(revisions) if r.first_day <= day), revisions[0])
        definition = revision.definition
        window = one_off_at(rules.one_offs, moment)
        band = band_at(definition, moment, rules.is_holiday)
        key = (id(definition), band, None if window is None else window.start)
        if key not in self._held:
            self._held[key] = paid_steps(definition, moment, rules)
        return self._held[key]


def _checkpoint_day(today: date, missing: list[date], recorded: set[date]) -> date:
    """The day a later refresh starts from: yesterday, or the first recent day missing a price.

    A day that has recorded energy but no price is booked with no energy cost. Starting the next
    refresh at that day reprices it once the price arrives. Only the last MAX_HOLD_DAYS count, so
    a day that never gets a price does not hold the checkpoint for ever.
    """
    yesterday = today - timedelta(days=1)
    oldest = today - timedelta(days=MAX_HOLD_DAYS)
    held = [d for d in missing if oldest <= d < today and d in recorded]
    return min([yesterday, *held])


def _total_before(rows: list[tuple[HourCost, float]], moment: datetime, base: float) -> float:
    """The running total just before *moment*, which is what a later refresh starts from."""
    before = base
    for row, total in rows:
        if row.start >= moment:
            break
        before = total
    return before


__all__ = ["CostStatistics", "Written", "standing_charge", "statistic_id"]
