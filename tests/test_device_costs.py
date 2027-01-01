"""How an hour of the home is shared between its devices, and that no money is made or lost."""

from __future__ import annotations

import random
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from utility_tariffs_lib.tariff import SlotDay

from custom_components.utility_tariffs.device_costs import (
    BATTERY,
    GRID_CHEAP,
    GRID_DEAR,
    SOLAR,
    DayPrices,
    HomeDay,
    Kit,
    Pool,
    apart,
    holders,
    home_day,
    pool_of,
    split,
    to_cents,
)

DUBLIN = ZoneInfo("Europe/Dublin")
DAY = date(2026, 11, 13)
FULL = Kit(house=True, battery=True, charge_meter=True)


def _day(day: date = DAY, tz: ZoneInfo = DUBLIN, **slots: dict[int, float]) -> SlotDay:
    """A day with the given kWh in the given half hours. `house` is a load."""
    made = SlotDay(day, tz)
    for name, values in slots.items():
        series = made.loads["house"] if name == "house" else made.flows[name]
        for index, kwh in values.items():
            series[index] = kwh
    return made


def _flat(day: SlotDay, price: float = 0.3, cheap_until: int = 0, cheap: float = 0.1) -> DayPrices:
    prices = [cheap if index < cheap_until else price for index in range(day.slot_count)]
    return DayPrices(prices, prices)


def _priced(day: SlotDay, prices: DayPrices, kit: Kit = FULL, pool: Pool | None = None) -> HomeDay:
    found = home_day(day, prices, kit, pool or Pool())
    assert found is not None
    return found


def _cells(day: HomeDay) -> list[tuple[tuple[str, int], object]]:
    return [((day.day.isoformat(), 0), cell) for cell in day.cells]


def _at(hour: int) -> datetime:
    return datetime(2026, 11, 13, hour, tzinfo=timezone.utc)


def test_a_device_gets_the_homes_own_mix_of_solar_battery_and_grid() -> None:
    # 12:00 to 13:00: the home used 4 kWh, 1 from the grid, 1 from the battery and 2 from solar.
    day = _day(house={24: 2.0, 25: 2.0}, **{"import": {24: 1.0}, "battery_discharge": {25: 1.0}})
    found = _priced(day, _flat(day, 0.4), pool=Pool(kwh=4.0, cost=0.8))

    result = split(_cells(found), {"oven": {_at(12): 2.0}}, FULL)

    use = result.devices["oven"].use
    assert use.kwh == pytest.approx({SOLAR: 1.0, BATTERY: 0.5, GRID_CHEAP: 0.5, GRID_DEAR: 0.0})
    assert use.cost == pytest.approx({SOLAR: 0.0, BATTERY: 0.1, GRID_CHEAP: 0.2, GRID_DEAR: 0.0})
    assert use.without == pytest.approx(0.8)
    assert result.devices["oven"].hours[12] == pytest.approx(2.0)
    assert result.rest.use.total_kwh == pytest.approx(2.0)
    assert result.home.total_cost == pytest.approx(0.6)


def test_battery_energy_costs_what_filled_it_and_what_was_lost_on_the_way() -> None:
    # 10 kWh in at 0.10 overnight, 8 kWh out in the evening: each kWh out cost 0.125.
    day = _day(**{"import": {0: 10.0}, "battery_charge": {0: 10.0},
                  "battery_discharge": {40: 8.0}}, house={40: 8.0})
    pool = pool_of([day], None)
    found = _priced(day, _flat(day, 0.3, cheap_until=2), pool=pool)

    result = split(_cells(found), {}, FULL)

    assert result.home.cost[BATTERY] == pytest.approx(1.0)
    assert found.stored == pytest.approx(0.0)
    assert pool.kwh == pytest.approx(0.0)


def test_solar_put_in_the_battery_makes_its_energy_cheaper() -> None:
    day = _day(**{"import": {0: 5.0}, "battery_charge": {0: 5.0, 24: 5.0},
                  "battery_discharge": {40: 10.0}}, house={40: 5.0})
    found = _priced(day, _flat(day, 0.3, cheap_until=2))

    result = split(_cells(found), {}, FULL)

    # Half of what came out was used, and half was sold: each bears half of what filling cost.
    assert result.home.cost[BATTERY] == pytest.approx(0.25)
    assert found.battery_sold == pytest.approx(0.25)


def test_a_battery_holds_no_more_than_its_size() -> None:
    pool = Pool(capacity=5.0)
    pool.put(8.0, 0.8)

    assert pool.kwh == 5.0
    assert pool.take(5.0) == pytest.approx(0.8)
    assert pool.take(1.0) == 0.0  # energy it never saw go in


def test_battery_energy_no_meter_saw_go_in_has_no_known_cost() -> None:
    # 2 kWh at 0.10 went in, and 6 kWh came out: 4 in the home and 2 sold. Nobody saw 4 of them.
    day = _day(**{"import": {0: 2.0}, "battery_charge": {0: 2.0},
                  "battery_discharge": {40: 6.0}}, house={40: 4.0})
    found = _priced(day, _flat(day, 0.3, cheap_until=2))

    result = split(_cells(found), {"oven": {_at(20): 1.0}}, FULL)

    assert result.home.unpriced == pytest.approx(4.0 * 4 / 6)
    assert result.devices["oven"].use.unpriced == pytest.approx(result.home.unpriced / 4)
    assert result.home.cost[BATTERY] == pytest.approx(0.2 * 4 / 6)


def test_battery_energy_that_was_seen_going_in_is_all_priced() -> None:
    day = _day(**{"battery_charge": {24: 5.0}, "battery_discharge": {40: 5.0}}, house={40: 5.0})
    found = _priced(day, _flat(day))

    # Filled by solar, so it cost nothing, and that is known.
    home = split(_cells(found), {}, FULL).home
    assert (home.cost[BATTERY], home.unpriced) == (0.0, 0.0)


def test_with_no_charge_meter_what_the_home_did_not_use_went_into_the_battery() -> None:
    kit = Kit(house=True, battery=True)
    day = _day(**{"import": {0: 5.0}, "battery_discharge": {40: 2.0}}, house={0: 1.0, 40: 2.0})
    found = _priced(day, _flat(day, 0.3, cheap_until=2), kit)

    assert found.stored + split(_cells(found), {}, kit).home.total_cost == pytest.approx(0.5)
    assert split(_cells(found), {}, kit).home.kwh[GRID_CHEAP] == pytest.approx(1.0)


def test_a_load_outside_the_homes_meter_is_in_the_rest_of_the_home() -> None:
    day = _day(**{"import": {4: 7.0}}, house={4: 1.0})
    found = _priced(day, _flat(day))

    result = split(_cells(found), {"car": {_at(2): 6.0}}, FULL)

    assert result.devices["car"].use.total_kwh == pytest.approx(6.0)
    assert result.rest.use.total_kwh == pytest.approx(1.0)
    assert result.home.total_cost == pytest.approx(2.1)


def test_a_step_counted_in_the_next_half_hour_is_not_solar() -> None:
    # The home's meter steps before the grid's, over and over, with no sun at all.
    day = _day(**{"import": dict.fromkeys(range(1, 9, 2), 0.1)}, house=dict.fromkeys(range(0, 8, 2), 0.1))
    result = split(_cells(_priced(day, _flat(day))), {}, FULL)

    assert result.home.kwh[SOLAR] == pytest.approx(0.0)
    assert result.home.total_kwh == pytest.approx(0.4)
    assert result.home.total_cost == pytest.approx(0.12)


def test_devices_that_seem_to_use_more_than_the_home_share_what_it_paid() -> None:
    day = _day(**{"import": {24: 1.0}}, house={24: 1.0})
    found = _priced(day, _flat(day))

    result = split(_cells(found), {"a": {_at(12): 3.0}, "b": {_at(12): 1.0}}, FULL)

    costs = [tally.use.total_cost for tally in result.devices.values()]
    assert costs == pytest.approx([0.225, 0.075])
    assert result.rest.use.total_cost == pytest.approx(0.0)


def test_with_no_meter_for_the_home_what_no_device_counted_is_the_rest_of_the_home() -> None:
    # 4 kWh bought from 12:00 to 13:00 and 1 kWh at 20:00, when no device ran.
    kit = Kit(house=False)
    day = _day(**{"import": {24: 2.0, 25: 2.0, 40: 1.0}})
    found = _priced(day, _flat(day), kit)

    result = split(_cells(found), {"tv": {_at(12): 2.0}}, kit)

    assert result.devices["tv"].use.total_cost == pytest.approx(0.6)
    assert (result.rest.use.total_kwh, result.rest.use.total_cost) == pytest.approx((3.0, 0.9))
    assert result.home.total_cost == pytest.approx(1.5)


def test_with_no_meter_for_the_home_what_was_not_bought_is_free() -> None:
    # 12:00 to 13:00: 0.5 kWh bought and 2 kWh used. At 20:00 nothing was bought.
    kit = Kit(house=False)
    day = _day(**{"import": {24: 0.5}})
    found = _priced(day, _flat(day), kit)

    result = split(_cells(found), {"tv": {_at(12): 2.0, _at(20): 1.0}}, kit)

    use = result.devices["tv"].use
    assert use.total_cost == pytest.approx(0.15)
    assert (use.kwh[GRID_CHEAP], use.kwh[SOLAR]) == pytest.approx((0.5, 2.5))
    assert use.without == pytest.approx(0.9)
    assert result.home.total_cost == pytest.approx(0.15)
    assert sum(bar.devices["tv"] for bar in result.bars) == pytest.approx(0.15)


def test_with_no_meter_for_the_home_devices_share_what_was_bought() -> None:
    kit = Kit(house=False)
    day = _day(**{"import": {24: 1.0}})
    found = _priced(day, _flat(day), kit)

    result = split(_cells(found), {"a": {_at(12): 3.0}, "b": {_at(12): 1.0}}, kit)

    costs = [tally.use.total_cost for tally in result.devices.values()]
    assert costs == pytest.approx([0.225, 0.075])
    assert result.bars[-1].devices == pytest.approx({"a": 0.225, "b": 0.075})


def test_a_day_that_waits_for_a_price_is_left_out() -> None:
    day = _day(**{"import": {4: 1.0}})
    prices = _flat(day)

    assert home_day(day, DayPrices([None] * 48, [None] * 48), FULL, Pool()) is None
    assert home_day(_day(), DayPrices([None] * 48, [None] * 48), FULL, Pool()) is not None
    assert home_day(day, prices, FULL, Pool()) is not None


def test_a_day_the_homes_meter_missed_uses_what_was_bought() -> None:
    day = _day(**{"import": {4: 1.0}})

    assert split(_cells(_priced(day, _flat(day))), {}, FULL).home.total_kwh == pytest.approx(1.0)


def test_an_hour_split_by_midnight_is_in_both_days() -> None:
    kolkata = ZoneInfo("Asia/Kolkata")  # its midnight is 18:30 UTC
    days = [_day(DAY + timedelta(days=n), kolkata, **{"import": dict.fromkeys(range(48), 0.5)},
                 house=dict.fromkeys(range(48), 0.5)) for n in range(2)]
    named = [((d.day.isoformat(), n), cell) for n, d in enumerate(
        _priced(day, _flat(day)) for day in days) for cell in d.cells]
    edge = datetime(2026, 11, 13, 18, tzinfo=timezone.utc)

    result = split(named, {"tv": {edge: 1.0}}, FULL)

    assert [bar.devices["tv"] for bar in result.bars] == pytest.approx([0.15, 0.15])


def test_a_device_measured_inside_another_is_not_counted_twice() -> None:
    hours = {"desk": {_at(9): 1.0, _at(10): 0.1}, "screen": {_at(9): 0.4, _at(10): 0.3, _at(11): 1.0}}

    found = apart(hours, {"screen": "desk"})

    assert found == {"desk": {_at(9): 0.6, _at(10): 0.0}, "screen": hours["screen"]}


def test_a_hidden_device_passes_what_is_inside_it_to_the_one_around_it() -> None:
    inside = {"lamp": "strip", "strip": "desk", "a": "b", "b": "a"}

    assert holders(inside, ["lamp", "desk"]) == {"lamp": "desk"}
    assert holders(inside, ["lamp"]) == {}
    assert holders(inside, ["a"]) == {}  # each says it is inside the other


def test_rounded_parts_add_up_to_the_whole() -> None:
    assert sum(to_cents({"a": 0.333, "b": 0.333, "c": 0.333}, 1.0).values()) == pytest.approx(1.0)
    assert to_cents({}, 0.0) == {}


def test_a_day_kept_by_the_quarter_hour_is_priced_by_its_quarters() -> None:
    day = SlotDay(DAY, DUBLIN, slot_seconds=900)
    day.flows["import"][40:44] = day.loads["house"][40:44] = [1.0, 2.0, 0.0, 0.0]
    prices: list[float | None] = [0.1, 0.4] * 48

    found = _priced(day, DayPrices(prices, prices))

    cell = found.cells[10]
    assert (cell.hour, cell.share) == (_at(10), 1.0)
    assert cell.home.total_cost == pytest.approx(0.1 + 2 * 0.4)


@pytest.mark.parametrize("seed", range(25))
def test_no_money_is_made_or_lost(seed: int) -> None:
    """Whatever the meters say, what was bought is what the home cost, holds and sold."""
    rng = random.Random(seed)
    kit = Kit(True, rng.random() < 0.7, rng.random() < 0.7)
    pool, paid, home, elsewhere = Pool(kept=0.9), 0.0, 0.0, 0.0
    for number in range(5):
        flows = {name: {i: rng.random() * 2 for i in range(48) if rng.random() < 0.6}
                 for name in ("import", "battery_charge", "battery_discharge", "house")}
        day = _day(DAY + timedelta(days=number), **flows)
        prices = [rng.random() for _ in range(48)]
        found = _priced(day, DayPrices(prices, prices), kit, pool)
        result = split(_cells(found), {"x": {cell.hour: rng.random() * 3 for cell in found.cells}}, kit)
        parts = result.devices["x"].use.total_cost + result.rest.use.total_cost
        assert parts == pytest.approx(result.home.total_cost)
        assert sum(bar.home.total_cost for bar in result.bars) == pytest.approx(parts)
        assert min(result.home.kwh.values()) >= -1e-9
        paid += sum(kwh * price for kwh, price in zip(day.flows["import"], prices, strict=True))
        home += parts
        elsewhere += found.stored + found.battery_sold
    assert home + elsewhere == pytest.approx(paid)
    assert pool.cost >= -1e-9
