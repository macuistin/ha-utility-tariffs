"""The cost of each hour: energy at the price in force, plus the standing charge."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from utility_tariffs_lib.tariff import PriceSlot, SlotDay

from custom_components.utility_tariffs.cost_hours import (
    CostBasis,
    costed,
    export_credit,
    hourly_costs,
    running_sum,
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


def _with_a_gap() -> list[PriceSlot]:
    """A price for the first ten hours of the day and for none of the rest."""
    return _prices((0, 10, "0.30", "0.05"))


def test_energy_with_no_price_is_counted_and_never_silently_free() -> None:
    day = _day({4: 1.0, 30: 5.0, 31: 1.0})  # 02:00, then 15:00 and 15:30

    result = costed([day], "import", CostBasis(_with_a_gap(), Decimal(0), LATER))

    assert result.unpriced.kwh == pytest.approx(6.0)
    assert result.unpriced.half_hours == 2
    assert result.unpriced.first == MIDNIGHT + timedelta(hours=15)
    assert result.held_from is None  # nothing says to wait, so the old behaviour holds


def test_a_run_stops_at_the_first_hour_with_unpriced_energy_once_it_is_time_to_wait() -> None:
    day = _day({4: 1.0, 30: 5.0, 40: 2.0})  # 02:00, 15:00 and 20:00
    basis = CostBasis(_with_a_gap(), Decimal(0), LATER, wait_from=MIDNIGHT)

    result = costed([day], "import", basis)

    assert result.held_from == MIDNIGHT + timedelta(hours=15)
    assert result.rows[-1].start == MIDNIGHT + timedelta(hours=14)
    assert sum(row.amount for row in result.rows) == pytest.approx(0.30)


def test_unpriced_energy_before_the_wait_limit_is_booked_at_zero_and_does_not_stop_the_run() -> None:
    day = _day({30: 5.0, 40: 2.0})
    basis = CostBasis(_with_a_gap(), Decimal(0), LATER, wait_from=MIDNIGHT + timedelta(hours=18))

    result = costed([day], "import", basis)

    assert result.held_from == MIDNIGHT + timedelta(hours=20)  # only the later hour is held
    assert result.unpriced.kwh == pytest.approx(7.0)
