"""The bill so far as a table that adds up, beside the last bill."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from utility_tariffs_lib.tariff import SlotEnergy

from custom_components.utility_tariffs.bill_lines import LastBill, bill_rows
from custom_components.utility_tariffs.labels import Labels
from tests.support.fuel import coordinator_of
from tests.support.meters import book_import, import_meter_setup

BILL = "sensor.electricity_tariff_bill_so_far"


def _line(name: str, paid: float, projected: float | None) -> dict[str, object]:
    return {"line": name, "paid": paid, "projected": projected, "included": False}


def test_each_line_is_set_beside_the_last_bill_and_the_rows_add_up() -> None:
    lines = [_line("Day", 4.0, 10.0), _line("Standing", 1.0, 2.0)]
    last = LastBill([_line("Day", 8.0, None), _line("Standing", 2.5, None)], 10.5)

    rows = bill_rows(lines, last, Labels())

    assert [row["change"] for row in rows] == [2.0, -0.5, 1.5]
    assert rows[-1] == {
        "line": "Total", "paid": 5.0, "projected": 12.0, "last": 10.5, "change": 1.5,
        "total": True,
    }


def test_a_line_only_the_last_bill_had_follows_with_nothing_paid() -> None:
    last = LastBill([_line("Day", 8.0, None), _line("Night", 3.0, None)], 11.0)

    rows = bill_rows([_line("Day", 4.0, 10.0)], last, Labels())

    assert rows[1] == {
        "line": "Night", "paid": 0.0, "projected": 0.0, "last": 3.0, "change": -3.0,
        "total": False,
    }


def test_a_tax_already_in_the_prices_is_no_row() -> None:
    vat = {"line": "VAT", "paid": 0.5, "projected": 1.0, "included": True}

    rows = bill_rows([_line("Day", 4.0, 10.0), vat], LastBill(), Labels())

    assert [row["line"] for row in rows] == ["Day", "Total"]


def test_nothing_is_compared_without_a_last_bill_or_before_a_projection() -> None:
    no_last = bill_rows([_line("Day", 4.0, 10.0)], LastBill(), Labels())
    no_pace = bill_rows(
        [_line("Day", 4.0, None)], LastBill([_line("Day", 8.0, None)], 8.0), Labels()
    )

    assert [(row["last"], row["change"]) for row in no_last] == [(None, None)] * 2
    assert [(row["projected"], row["change"]) for row in no_pace] == [(None, None)] * 2
    assert no_pace[-1]["last"] == 8.0


async def test_the_bill_sensor_carries_the_table(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await import_meter_setup(hass, freezer)
    start = datetime(2026, 10, 20, 10, tzinfo=timezone.utc)
    accountant.store.record(SlotEnergy(flows={"import": 4.0}), start, start.replace(minute=30))
    for day in (12, 13):
        book_import(accountant, 5.0, 10, day=day)
    book_import(accountant, 2.0, 10, day=14)
    coordinator_of(entry).async_update_listeners()
    await hass.async_block_till_done()

    state = hass.states.get(BILL)
    last = hass.states.get("sensor.electricity_tariff_last_bill")

    assert state is not None and last is not None
    *rows, total = state.attributes["rows"]
    assert total["total"] is True
    assert total["paid"] == pytest.approx(float(state.state), abs=0.01)
    assert total["projected"] == pytest.approx(state.attributes["projected_bill"], abs=0.01)
    assert total["last"] == pytest.approx(float(last.state), abs=0.01)
    assert sum(row["change"] for row in rows) == pytest.approx(total["change"], abs=0.01)
