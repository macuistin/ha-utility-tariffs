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
from dataclasses import dataclass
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
    PriceStep,
    Revision,
    band_at,
    bill_period_bounds,
    feed_of,
    price_steps,
    price_timeline,
    priced_by_usage,
    series_names,
    series_runs,
    standing_charge_per_day,
)
from utility_tariffs_lib.tariffstore import StoreError

from .bill_period import period_dates, period_rules
from .const import CONF_AREA, CONF_COUNTRY, CONF_MANUAL, CONF_PROVIDER, CONF_TARIFF, DOMAIN
from .cost_hours import (
    CostBasis,
    HourCost,
    TierBasis,
    export_credit,
    hourly_costs,
    running_sum,
    unpriced_kwh,
)
from .price_rebuild import revisions_since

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


def _standing(data: TariffData) -> Decimal:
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
        first = await self._first_priced_day(days[0].day, today)
        days = history.between(first, today)
        found = await self._price_slots(first, today)
        if found is None:
            # The whole history could not be priced, but the bill period may still be.
            await self._refresh_export_credit()
            return Written()
        prices, missing, revisions = found
        basis = CostBasis(
            prices,
            _standing(data),
            dt_util.utcnow().replace(minute=0, second=0, microsecond=0),
            self._tiers(revisions, days[0].day),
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

    def _tiers(self, revisions: list[Revision], first: date) -> TierBasis | None:
        """Price import by the block each kWh fell in, or None when the plan has no blocks.

        The count of the first day's bill period starts from what the history holds before it.
        """
        coordinator = self._coordinator
        accountant, data = coordinator.accountant, coordinator.data
        if accountant is None or data is None or data.on_a_feed:
            return None
        if not any(priced_by_usage(r.definition.total) for r in revisions):
            return None
        rules = period_rules(coordinator.fuel.options, data.is_holiday)
        start_day, months, month = period_dates(data.definition, rules)

        def period_first(day: date) -> date:
            return bill_period_bounds(start_day, day, months, month)[0]

        cache: dict[tuple[int, str], tuple[PriceStep, ...] | None] = {}

        def steps_at(moment: datetime) -> tuple[PriceStep, ...] | None:
            day = moment.astimezone(data.definition.timezone).date()
            revision = next((r for r in reversed(revisions) if r.first_day <= day), revisions[0])
            definition = revision.definition
            band = band_at(definition, moment, data.is_holiday)
            key = (id(definition), band)
            if key not in cache:
                cache[key] = price_steps(definition, moment, rules)
            return cache[key]

        history = accountant.store.history
        begin = period_first(first)
        before = history.between(begin, first - timedelta(days=1)) if begin < first else []
        carried = sum(day.total("import") for day in before)
        return TierBasis(steps_at, period_first, float(carried))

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
    ) -> tuple[tuple[Any, ...], list[date], list[Revision]] | None:
        """The prices from *first* to the end of today, under the revision in force each day.

        With them, the days a price feed has no file for, and the revisions the prices follow.
        """
        coordinator = self._coordinator
        data = coordinator.data
        if data is None:
            return None
        entry = coordinator.fuel.data
        try:
            revisions = await revisions_since(coordinator, first, today)
            names = tuple(dict.fromkeys(n for r in revisions for n in series_names(r.definition)))
            runs = {}
            missing: set[date] = set()
            for name in names:
                docs, gaps = await coordinator.prices.async_days(
                    entry[CONF_COUNTRY], feed_of(name), entry[CONF_AREA], first, today
                )
                missing.update(gaps)
                runs[name] = series_runs(docs)
            zone = data.definition.timezone
            start = datetime.combine(first, time.min, zone)
            end = datetime.combine(today + timedelta(days=1), time.min, zone)
            timeline = await self._hass.async_add_executor_job(
                price_timeline, revisions, start, end, runs, data.is_holiday
            )
            return tuple(timeline), sorted(missing), revisions
        except (StoreError, OSError, ValueError, KeyError, TypeError) as err:
            _LOGGER.warning("Cost statistics skipped, the prices could not be read: %s", err)
            return None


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


__all__ = ["CostStatistics", "Written", "statistic_id"]
