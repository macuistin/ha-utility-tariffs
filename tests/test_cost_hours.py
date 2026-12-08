"""The cost of each hour: energy at the price in force, plus the standing charge."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from utility_tariffs_lib.tariff import PriceSlot, PriceStep, SlotDay

from custom_components.utility_tariffs.cost_hours import (
    CostBasis,
    TierBasis,
    export_credit,
    hourly_costs,
    running_sum,
    unpriced_kwh,
)

UTC = timezone.utc
DAY = date(2026, 11, 13)
MIDNIGHT = datetime(2026, 11, 13, tzinfo=UTC)
LATER = datetime(2026, 11, 15, tzinfo=UTC)


def _prices(*steps: tuple[int, int, str, str]) -> list[PriceSlot]:
    """Slots from hour to hour, with an import and an export price."""
    return [
        PriceSlot(
            MIDNIGHT + timedelta(hours=start), MIDNIGHT + timedelta(hours=end), "band", "band",
            Decimal(price), Decimal(export),
        )
        for start, end, price, export in steps
    ]


def _day(import_kwh: dict[int, float], export_kwh: dict[int, float] | None = None) -> SlotDay:
    day = SlotDay(DAY, UTC)
    for slot, kwh in import_kwh.items():
        day.flows["import"][slot] = kwh
    for slot, kwh in (export_kwh or {}).items():
        day.flows["export"][slot] = kwh
    return day


def test_each_hour_is_its_energy_at_the_price_in_force() -> None:
    prices = _prices((0, 8, "0.15", "0.05"), (8, 24, "0.30", "0.05"))
    day = _day({4: 1.0, 5: 1.0, 20: 3.0})  # 02:00 to 03:00, then 10:00

    rows = hourly_costs([day], "import", CostBasis(prices, Decimal(0), LATER))

    cost = {row.start.hour: row.amount for row in rows}
    assert cost[2] == pytest.approx(0.30)
    assert cost[10] == pytest.approx(0.90)
    assert cost[5] == 0


def test_the_standing_charge_is_shared_over_every_half_hour_of_the_day() -> None:
    prices = _prices((0, 24, "0.30", "0.05"))

    rows = hourly_costs([_day({})], "import", CostBasis(prices, Decimal("0.48"), LATER))

    assert len(rows) == 24
    assert all(row.amount == pytest.approx(0.02) for row in rows)


def test_export_is_paid_at_the_export_price_and_carries_no_standing_charge() -> None:
    prices = _prices((0, 24, "0.30", "0.05"))
    day = _day({}, {24: 2.0})  # 12:00

    rows = hourly_costs([day], "export", CostBasis(prices, Decimal("0.48"), LATER))

    assert [row.start.hour for row in rows if row.amount] == [12]
    assert sum(row.amount for row in rows) == pytest.approx(0.10)


def test_export_credit_adds_the_finished_half_hours_across_days() -> None:
    prices = _prices((0, 48, "0.30", "0.05"))
    first = _day({}, {24: 2.0})  # 12:00 on the 13th
    second = SlotDay(date(2026, 11, 14), UTC)
    second.flows["export"][2] = 4.0  # 01:00 on the 14th
    second.flows["export"][40] = 9.0  # 20:00, not yet finished

    until = datetime(2026, 11, 14, 12, 0, tzinfo=UTC)
    credit = export_credit([first, second], CostBasis(prices, Decimal(0), until))

    assert credit == pytest.approx(2.0 * 0.05 + 4.0 * 0.05)


def test_energy_with_no_price_held_is_left_out_not_priced_as_zero_cost() -> None:
    prices = _prices((0, 12, "0.30", "0.05"))
    day = _day({4: 1.0, 30: 5.0})

    rows = hourly_costs([day], "import", CostBasis(prices, Decimal(0), LATER))

    assert sum(row.amount for row in rows) == pytest.approx(0.30)


def test_an_hour_that_has_not_finished_is_not_written() -> None:
    prices = _prices((0, 24, "0.30", "0.05"))
    until = MIDNIGHT + timedelta(hours=10, minutes=30)

    rows = hourly_costs([_day({20: 1.0, 21: 1.0})], "import", CostBasis(prices, Decimal(0), until))

    assert rows[-1].start.hour == 9


def test_the_running_total_adds_each_hour_to_a_base() -> None:
    prices = _prices((0, 24, "0.30", "0.05"))
    rows = hourly_costs([_day({0: 1.0, 2: 1.0})], "import", CostBasis(prices, Decimal(0), LATER))

    totals = [total for _, total in running_sum(rows, base=10.0)]

    assert totals[0] == pytest.approx(10.30)
    assert totals[1] == pytest.approx(10.60)
    assert totals[-1] == pytest.approx(10.60)


def test_a_clock_change_day_has_its_own_number_of_half_hours() -> None:
    zone = ZoneInfo("Europe/Dublin")
    day = SlotDay(date(2026, 10, 25), zone)  # clocks go back: 50 half hours
    start = day.start.astimezone(UTC)
    prices = [PriceSlot(start, start + timedelta(hours=25), "band", "band", Decimal("0.1"),
                        Decimal(0))]

    rows = hourly_costs([day], "import", CostBasis(prices, Decimal("1.0"), start + timedelta(days=2)))

    assert len(rows) == 25
    assert sum(row.amount for row in rows) == pytest.approx(1.0)


def test_energy_with_no_price_held_is_counted_and_costs_nothing() -> None:
    prices = _prices((0, 6, "0.30", "0.05"))  # no price from 06:00
    day = _day({2: 1.0, 14: 2.0, 15: 0.5})  # 01:00, then 07:00 and 07:30
    basis = CostBasis(prices, Decimal(0), LATER)

    rows = hourly_costs([day], "import", basis)

    assert {row.start.hour: row.amount for row in rows}[7] == 0
    assert unpriced_kwh([day], "import", basis) == pytest.approx(2.5)
    assert unpriced_kwh([day], "export", basis) == 0


def test_a_half_hour_that_is_not_finished_is_not_counted_as_unpriced() -> None:
    day = _day({2: 1.0})
    basis = CostBasis([], Decimal(0), MIDNIGHT + timedelta(hours=1))  # stops at 01:00

    assert unpriced_kwh([day], "import", basis) == 0


DUBLIN = ZoneInfo("Europe/Dublin")


def _flat_prices(first: datetime, hours: int) -> list[PriceSlot]:
    return [
        PriceSlot(
            first, first + timedelta(hours=hours), "band", "band", Decimal("0.30"), Decimal("0.05")
        )
    ]


@pytest.mark.parametrize(
    ("day", "hours"),
    [(date(2026, 3, 29), 23), (date(2026, 10, 25), 25)],
    ids=["spring-forward", "fall-back"],
)
def test_a_clock_change_day_has_its_real_length_and_one_standing_charge(
    day: date, hours: int
) -> None:
    slot_day = SlotDay(day, DUBLIN)
    first = slot_day.start.astimezone(UTC)
    basis = CostBasis(_flat_prices(first, hours), Decimal("0.48"), first + timedelta(days=2))

    rows = hourly_costs([slot_day], "import", basis)

    assert slot_day.slot_count == hours * 2
    assert [row.start for row in rows] == [first + timedelta(hours=h) for h in range(hours)]
    assert sum(row.amount for row in rows) == pytest.approx(0.48)


def test_energy_on_a_fall_back_day_lands_in_the_hour_it_was_used() -> None:
    slot_day = SlotDay(date(2026, 10, 25), DUBLIN)
    first = slot_day.start.astimezone(UTC)  # 23:00 UTC the day before
    # Slots 2 and 4 start at 00:00 and 01:00 UTC. Both read 01:00 on an Irish clock, so a
    # wall-clock sum would put them in one hour. Slot 8 is 03:00 UTC.
    for slot in (2, 4, 8):
        slot_day.flows["import"][slot] = 1.0
    basis = CostBasis(_flat_prices(first, 25), Decimal(0), first + timedelta(days=2))

    rows = hourly_costs([slot_day], "import", basis)

    paid = {row.start: row.amount for row in rows if row.amount}
    assert paid == {
        first + timedelta(hours=hours): pytest.approx(0.30) for hours in (1, 2, 4)
    }


# A tier table: 0.10 for the first 10 kWh of a bill period, 0.20 after. Bills start on the 15th.
STEPS = (PriceStep(Decimal(0), Decimal("0.10")), PriceStep(Decimal(10), Decimal("0.20")))


def _tiers(carried: float = 0.0) -> TierBasis:
    def period_first(day: date) -> date:
        return date(day.year, day.month, 15) if day.day >= 15 else date(day.year, day.month - 1, 15)

    return TierBasis(lambda _moment: STEPS, period_first, carried)


def _on(day: date, import_kwh: dict[int, float]) -> SlotDay:
    out = SlotDay(day, UTC)
    for slot, kwh in import_kwh.items():
        out.flows["import"][slot] = kwh
    return out


def _tiered(days: list[SlotDay], carried: float = 0.0) -> dict[tuple[int, int], float]:
    prices = [
        PriceSlot(
            MIDNIGHT, MIDNIGHT + timedelta(days=30), "band", "band", Decimal("0.20"), Decimal(0)
        )
    ]
    basis = CostBasis(prices, Decimal(0), MIDNIGHT + timedelta(days=30), _tiers(carried))
    return {(r.start.day, r.start.hour): r.amount for r in hourly_costs(days, "import", basis)}


def test_a_block_is_priced_at_its_own_price_across_the_limit() -> None:
    day = _on(date(2026, 11, 15), {2: 6.0, 4: 6.0})  # 6 kWh, then 6 more: 4 cheap and 2 dear

    cost = _tiered([day])

    assert cost[(15, 1)] == pytest.approx(0.60)  # inside the first block
    assert cost[(15, 2)] == pytest.approx(4 * 0.10 + 2 * 0.20)  # crosses 10 kWh


def test_kwh_already_counted_in_the_period_start_the_count() -> None:
    day = _on(date(2026, 11, 16), {2: 5.0})

    assert _tiered([day], carried=8.0)[(16, 1)] == pytest.approx(2 * 0.10 + 3 * 0.20)


def test_the_count_starts_again_on_the_first_day_of_the_next_bill() -> None:
    last = _on(date(2026, 11, 14), {2: 12.0})
    first = _on(date(2026, 11, 15), {2: 5.0})

    cost = _tiered([last, first])

    assert cost[(14, 1)] == pytest.approx(10 * 0.10 + 2 * 0.20)
    assert cost[(15, 1)] == pytest.approx(5 * 0.10)  # a new bill: the first block again


def test_a_plan_with_no_steps_keeps_the_band_price() -> None:
    day = _on(date(2026, 11, 15), {2: 12.0})
    tiers = TierBasis(lambda _moment: None, _tiers().period_first)
    prices = [
        PriceSlot(MIDNIGHT, MIDNIGHT + timedelta(days=30), "b", "b", Decimal("0.20"), Decimal(0))
    ]

    rows = hourly_costs([day], "import", CostBasis(prices, Decimal(0), LATER + timedelta(days=30), tiers))

    assert sum(row.amount for row in rows) == pytest.approx(2.40)
