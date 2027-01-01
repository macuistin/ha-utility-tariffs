"""When a device ran, found in what it counted in each five minutes, and what each run cost."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from custom_components.utility_tariffs.device_costs import Cell, Use
from custom_components.utility_tariffs.device_runs import STEP, hour_rates, runs_of

START = datetime(2026, 11, 13, tzinfo=timezone.utc)
NOW = START + timedelta(days=1)
FLAT = {START + timedelta(hours=hour): 0.3 for hour in range(24)}


def _steps(idle: float = 0.0, **used: list[float]) -> dict[datetime, float]:
    """A day of five-minute steps. `at_1905=[...]` is what was used from five past seven."""
    steps = dict.fromkeys((START + STEP * index for index in range(288)), idle)
    for name, kwh in used.items():
        clock = name.removeprefix("at_")
        first = START + timedelta(hours=int(clock[:2]), minutes=int(clock[2:]))
        steps |= {first + STEP * index: value for index, value in enumerate(kwh)}
    return steps


def _clock(moment: datetime) -> str:
    return moment.strftime("%H:%M")


def test_a_wash_that_pauses_is_one_run() -> None:
    steps = _steps(at_1905=[0.15, 0.15, *[0.0] * 4, 0.01, 0.01, *[0.0] * 5, 0.1])

    [run] = runs_of(steps, FLAT, NOW)

    assert (_clock(run.start), _clock(run.end)) == ("19:05", "20:15")
    assert run.kwh == pytest.approx(0.42)
    assert run.cost == pytest.approx(0.126)


def test_half_an_hour_of_rest_parts_two_runs() -> None:
    steps = _steps(at_0800=[0.1, 0.1, *[0.0] * 6, 0.1, 0.1])

    assert [_clock(run.start) for run in runs_of(steps, FLAT, NOW)] == ["08:00", "08:40"]


def test_each_part_of_a_run_costs_the_price_of_its_hour() -> None:
    rates = {**FLAT, START + timedelta(hours=9): 0.1}

    [run] = runs_of(_steps(at_0850=[0.5] * 4), rates, NOW)

    assert run.cost == pytest.approx(1.0 * 0.3 + 1.0 * 0.1)


def test_standby_is_not_a_run_and_does_not_stretch_one() -> None:
    [run] = runs_of(_steps(idle=0.003, at_0800=[0.1, 0.1]), FLAT, NOW)

    assert _clock(run.end) == "08:10"


def test_a_run_not_over_yet_is_left_out() -> None:
    steps = _steps(at_0800=[0.1, 0.1], at_2340=[0.1, 0.1])

    assert [_clock(run.start) for run in runs_of(steps, FLAT, NOW)] == ["08:00"]


def test_a_run_that_began_before_the_first_reading_is_left_out() -> None:
    assert runs_of(_steps(at_0010=[0.1, 0.1]), FLAT, NOW) == []


@pytest.mark.parametrize("steps", [
    {},
    _steps(),
    _steps(idle=0.05),  # always on
    _steps(at_0800=[0.1]),  # one tick of a meter that counts in tenths
    _steps(at_0800=[0.01, 0.01]),  # too little to be a run
    _steps(**{f"at_{hour:02}00": [0.05, 0.06] for hour in range(1, 23)}),  # a fridge
])
def test_what_is_no_run(steps: dict[datetime, float]) -> None:
    assert runs_of(steps, FLAT, NOW) == []


def test_a_run_in_an_hour_with_no_price_is_left_out() -> None:
    steps = _steps(at_0850=[0.1] * 4)

    assert runs_of(steps, {START + timedelta(hours=8): 0.3}, NOW) == []


def _cell(hour: int, kwh: float, cost: float, slots: int = 2) -> Cell:
    home = Use()
    home.book("grid_dear", kwh, cost)
    return Cell(START + timedelta(hours=hour), hour, home, slots * 1800, [0.3] * slots)


def test_an_hour_costs_every_device_the_homes_own_mix() -> None:
    cells = [_cell(8, 2.0, 0.4), _cell(9, 1.0, 0.3)]
    devices = {"oven": {START + timedelta(hours=9): 1.5}}

    rates = hour_rates(cells, devices)

    assert rates[START + timedelta(hours=8)] == pytest.approx(0.2)
    # The device counted more than the home did, so it is not charged more than was paid.
    assert rates[START + timedelta(hours=9)] == pytest.approx(0.2)


def test_an_hour_with_nothing_bought_costs_a_device_nothing() -> None:
    devices = {"oven": {START + timedelta(hours=8): 1.5}}

    assert hour_rates([_cell(8, 0.0, 0.0)], devices) == {START + timedelta(hours=8): 0.0}
