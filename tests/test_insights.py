"""How the home uses electricity and where it could pay less, read from recorded half hours."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timezone
from pathlib import Path

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from utility_tariffs_lib.tariff import SlotDay

from custom_components.utility_tariffs.insights import (
    Rates,
    Slot,
    always_on_by_hour,
    always_on_kw,
    dearest_hour,
    is_dear,
    recorded_days,
    savings_of,
    slots_of,
    solar_limit,
    sources_of,
    spend_summary,
    week_costs,
)
from tests.support.fuel import NOON, coordinator_of, setup_fuel
from tests.support.meters import book_energy, house_meter_setup

UTC = timezone.utc
SAVING = "sensor.electricity_tariff_possible_saving_a_month"
UNIT = "sensor.electricity_tariff_cost_per_unit_used_this_bill_period"
HISTORY = "sensor.electricity_tariff_tariff_price_changes"
# Night until 08:00 and from 23:00 at 0.10, the rest of the day at 0.30.
RATES = Rates(
    {"Day": 0.30, "Night": 0.10},
    lambda moment: "Day" if 8 <= moment.hour < 23 else "Night",  # noqa: PLR2004
)


def _day(number: int, **hours: dict[int, float]) -> SlotDay:
    """A day of November 2026 with the kWh given for the first half of each hour named."""
    day = SlotDay(date(2026, 11, number), UTC)
    for name, by_hour in hours.items():
        series = day.loads["house"] if name == "house" else day.flows[name]
        for hour, kwh in by_hour.items():
            series[hour * 2] = kwh
    return day


def _slots(days: list[SlotDay]) -> list[list[Slot]]:
    return [slots_of(day, RATES) for day in days]


def test_a_half_hour_takes_the_price_of_its_band_and_dear_means_above_the_middle() -> None:
    slots = slots_of(_day(2, **{"import": {3: 1.0, 10: 2.0}}), RATES)

    assert (slots[6].price, slots[6].dear, slots[6].imported) == (0.10, False, 1.0)
    assert (slots[20].price, slots[20].dear, slots[20].imported) == (0.30, True, 2.0)
    assert slots[20].start == datetime(2026, 11, 2, 10, tzinfo=UTC)


def test_a_day_with_nothing_recorded_is_left_out() -> None:
    days = [_day(2), _day(3, **{"import": {3: 1.0}}), _day(4, house={5: 0.2})]

    assert [day.day.day for day in recorded_days(days)] == [3, 4]


def test_the_always_on_load_is_what_the_home_stays_above_nine_tenths_of_the_time() -> None:
    use = dict.fromkeys(range(24), 0.5)
    use[3] = 0.1  # one quiet half hour in 24 is not the floor, the tenth lowest reading is

    low = slots_of(_day(2, house=use), RATES)

    assert always_on_kw(low) == pytest.approx(1.0)  # 0.5 kWh in a half hour is 1 kW
    assert always_on_kw(slots_of(_day(2), RATES)) is None  # no house meter, no answer


def test_house_use_is_split_between_the_battery_the_grid_and_the_rest() -> None:
    day = _day(
        2,
        house={3: 1.0, 12: 2.0, 19: 1.0},
        battery_discharge={19: 0.6},
        **{"import": {3: 1.0, 12: 0.5, 19: 0.4}},
    )

    sources = sources_of([slots_of(day, RATES)], [solar_limit(day)])

    assert sources.grid_cheap == pytest.approx(1.0)  # the night hour
    assert sources.grid_dear == pytest.approx(0.9)  # 0.5 at noon and 0.4 in the evening
    assert sources.battery == pytest.approx(0.6)
    assert sources.solar == pytest.approx(1.5)  # noon's use the grid did not give
    assert sources.shares() == {
        "grid_cheap": 25.0, "grid_dear": 22.5, "battery": 15.0, "solar": 37.5,
    }


def test_a_step_of_use_supplied_in_the_next_half_hour_is_not_solar() -> None:
    # The house meter steps at 10:00 and the grid meter an hour later: no sun in it.
    day = _day(2, house={10: 0.5, 11: 0.5}, **{"import": {11: 1.0}})

    sources = sources_of([slots_of(day, RATES)], [solar_limit(day)])

    assert sources.solar == 0.0
    assert sources.grid_dear == pytest.approx(1.0)


def test_solar_is_held_to_what_the_day_s_meters_leave() -> None:
    day = _day(
        2,
        house={10: 1.0, 12: 1.0},
        battery_charge={3: 1.0},
        battery_discharge={12: 0.5},
        **{"import": {3: 1.0, 11: 0.5}},
    )

    sources = sources_of([slots_of(day, RATES)], [solar_limit(day)])

    assert solar_limit(day) == pytest.approx(1.0)  # 2 used and 1 stored, less 1.5 and 0.5 given
    assert sources.solar == pytest.approx(1.0)
    assert sources.battery == pytest.approx(1.0)  # its 0.5 and the 0.5 that was not solar
    assert sources.total == pytest.approx(2.0)


def test_a_battery_with_no_charge_recorded_sets_no_limit() -> None:
    day = _day(2, house={20: 1.0}, battery_discharge={15: 0.5})

    assert solar_limit(day) is None


def test_the_week_shows_what_the_grid_cost_in_each_hour_of_each_weekday() -> None:
    monday, next_monday = _day(2, **{"import": {19: 2.0}}), _day(9, **{"import": {19: 4.0}})
    tuesday = _day(3, **{"import": {3: 1.0}})

    week = week_costs(_slots([monday, tuesday, next_monday]))

    assert week[0][19] == pytest.approx(0.9)  # (2 + 4) kWh at 0.30 over two Mondays
    assert week[1][3] == pytest.approx(0.1)
    assert week[2] == [0.0] * 24
    assert dearest_hour(week) == 19  # noqa: PLR2004
    assert dearest_hour([[0.0] * 24] * 7) is None


def test_a_week_of_days_is_needed_before_any_saving_is_named() -> None:
    days = [_day(n, **{"import": {19: 2.0}}) for n in range(2, 8)]

    assert savings_of(_slots(days), RATES) is None


def test_energy_bought_dear_could_be_bought_at_the_lowest_rate() -> None:
    days = [_day(n, **{"import": {19: 2.0, 3: 5.0}}) for n in range(2, 12)]  # ten days

    ways = savings_of(_slots(days), RATES)

    assert ways is not None
    assert [way.kind for way in ways] == ["move_load"]
    # 2 kWh a day at 0.20 over the night rate is 0.40 a day, 12.00 a month. A tenth is moved.
    assert ways[0].amount == pytest.approx(1.2)
    assert ways[0].detail == {"dear_kwh": 60.0, "moved_kwh": 6.0}


def test_a_battery_that_stops_before_the_dear_rate_ends_is_counted() -> None:
    short = [
        _day(n, battery_discharge={17: 1.0, 18: 1.0}, **{"import": {20: 1.5, 21: 0.5}})
        for n in range(2, 6)
    ]
    lasted = [_day(n, battery_discharge=dict.fromkeys(range(17, 23), 0.5)) for n in range(6, 12)]

    ways = savings_of(_slots(short + lasted), RATES)

    assert ways is not None
    battery = next(way for way in ways if way.kind == "battery_empty")
    # It last gave energy in the half hour to 18:30, and left 2 kWh a day to buy.
    assert battery.detail == {
        "days": 4, "of_days": 10, "kwh": 8.0, "stops_at": 18 * 60 + 30, "short_kwh": 2.0,
    }
    # 8 kWh at 0.20 over the night rate in ten days, for a month of thirty.
    assert battery.amount == pytest.approx(4.8)
    # Those kWh are the battery's to save, so moving load does not count them again.
    assert "move_load" not in [way.kind for way in ways]


def test_a_battery_that_ran_out_says_on_how_many_days_it_had_been_full() -> None:
    days = [
        _day(n, battery_discharge={17: 1.0, 18: 1.0}, **{"import": {20: 2.0}})
        for n in range(2, 10)
    ]
    for index, day in enumerate(days):
        day.soc_pct[12] = 100.0 if index < 3 else 60.0  # full by 06:00 on three days only

    ways = savings_of(_slots(days), RATES)

    assert ways is not None
    battery = next(way for way in ways if way.kind == "battery_empty")
    assert battery.detail["filled_days"] == 3  # noqa: PLR2004


def test_the_dear_week_counts_only_what_was_bought_at_dear_rates() -> None:
    monday = _day(2, **{"import": {3: 9.0, 19: 2.0}})  # a big night charge and a dear evening

    slots = _slots([monday])
    week, dear = week_costs(slots), week_costs(slots, is_dear)

    assert dearest_hour(week) == 3  # the night charge is the biggest spend  # noqa: PLR2004
    assert dear[0][3] == 0.0
    assert dearest_hour(dear) == 19  # the spend worth moving  # noqa: PLR2004


def test_the_spend_summary_adds_up_the_dear_rate_and_names_its_worst_hour() -> None:
    week = [[0.0] * 24 for _ in range(7)]
    dear = [[0.0] * 24 for _ in range(7)]
    week[0][3], week[2][19] = 3.0, 1.5
    dear[2][19], dear[4][18] = 1.5, 0.25

    assert spend_summary(week, dear) == {
        "by_rate": True, "total": 1.75, "day": 2, "hour": 19, "top": 1.5,
    }


def test_the_spend_summary_is_all_of_the_grid_spend_when_no_rate_is_dear() -> None:
    week = [[0.0] * 24 for _ in range(7)]
    nothing = [[0.0] * 24 for _ in range(7)]
    week[0][3] = 3.0

    assert spend_summary(week, nothing) == {
        "by_rate": False, "total": 3.0, "day": 0, "hour": 3, "top": 3.0,
    }
    assert spend_summary(nothing, nothing) is None


def test_the_always_on_load_is_given_for_each_hour_of_the_day() -> None:
    days = [_day(n, house={3: 0.1, 19: 0.4}) for n in range(2, 12)]
    every = [slot for day in _slots(days) for slot in day]

    hours = always_on_by_hour(every)

    assert hours is not None
    assert (hours[3], hours[19], hours[12]) == (200, 800, 0)
    assert always_on_by_hour([slot for day in _slots([_day(2)]) for slot in day]) is None


def test_trimming_the_always_on_load_is_priced_at_the_average_price() -> None:
    days = [_day(n, house=dict.fromkeys(range(24), 0.2)) for n in range(2, 10)]

    ways = savings_of(_slots(days), RATES)

    assert ways is not None
    always = next(way for way in ways if way.kind == "always_on")
    assert always.detail == {"watts": 400, "per_watts": 50}
    # 15 hours at 0.30 and 9 at 0.10 average 0.225. 50 W for 720 hours is 36 kWh.
    assert always.amount == pytest.approx(36 * 0.225)


async def test_the_sensors_are_unknown_until_a_week_is_recorded(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await house_meter_setup(hass, freezer)
    for day in range(10, 14):
        book_energy(accountant, day, 10, flows={"import": 2.0}, loads={"house": 2.0})
    coordinator_of(entry).async_update_listeners()
    await hass.async_block_till_done()

    saving, unit = hass.states.get(SAVING), hass.states.get(UNIT)

    assert saving is not None
    assert saving.state == "unknown"
    assert "ways" not in saving.attributes
    assert unit is not None
    assert "sources" not in unit.attributes


async def test_a_week_of_dear_use_shows_as_a_saving_and_a_cost_per_unit(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await house_meter_setup(hass, freezer)
    for day in range(4, 14):  # ten days before today, the 14th
        book_energy(accountant, day, 10, flows={"import": 2.0}, loads={"house": 4.0})  # day, 0.30
    coordinator_of(entry).async_update_listeners()
    await hass.async_block_till_done()

    saving, unit = hass.states.get(SAVING), hass.states.get(UNIT)

    assert saving is not None
    ways = {way["kind"]: way for way in saving.attributes["ways"]}
    # 2 kWh a day at 0.15 over the night rate, for a month of thirty days, a tenth moved.
    assert ways["move_load"]["amount"] == pytest.approx(0.9)
    assert saving.attributes["days"] == 10  # noqa: PLR2004
    assert float(saving.state) == pytest.approx(sum(w["amount"] for w in ways.values()), abs=0.01)
    assert saving.attributes["unit_of_measurement"] == "EUR"
    assert unit is not None
    assert unit.attributes["unit_of_measurement"] == "EUR/kWh"
    assert unit.attributes["sources"] == {
        "grid_cheap": 0.0, "grid_dear": 50.0, "battery": 0.0, "solar": 50.0,
    }
    assert unit.attributes["daily_kwh"] == 4.0  # noqa: PLR2004
    assert unit.attributes["dearest_hour"] == 10  # noqa: PLR2004
    assert float(unit.state) > 0


async def test_there_are_no_usage_sensors_without_a_meter(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass)

    assert hass.states.get(SAVING) is None
    assert hass.states.get(UNIT) is None


async def test_the_tariff_history_lists_each_set_of_prices_and_what_moved(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass)

    state = hass.states.get(HISTORY)

    assert state is not None
    revisions = state.attributes["revisions"]
    assert revisions[0]["import_prices"]
    assert int(state.state) == len(revisions) - 1
    assert len(state.attributes["changes"]) >= int(state.state)
