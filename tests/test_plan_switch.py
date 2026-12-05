"""A change of plan: earlier days keep the plan they were billed at."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import unquote

import pytest
import yaml
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import SOURCE_RECONFIGURE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.template import Template
from utility_tariffs_lib.tariff import SlotEnergy

from custom_components.utility_tariffs.const import (
    CONF_IMPORT_ENERGY,
    CONF_MANUAL,
    CONF_PAST_PLANS,
    CONF_SWITCH_DAY,
    DOMAIN,
)
from tests.helpers import ROOT
from tests.support.fuel import DATA, NOON, coordinator_of, setup_fuel, subentry_of
from tests.support.manual import BASE
from tests.support.meters import METER, book_import

EXAMPLE = ROOT / "docs" / "examples" / "bill-dashboard.yaml"
BILL = "sensor.electricity_tariff_bill_so_far"
LAST_BILL = "sensor.electricity_tariff_last_bill"
FLAT = {**DATA, "tariff": "flat", "area": "all", "name": "P Energy Flat"}


async def _switched(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, switch_day: str
) -> tuple[Any, Any]:
    """On the flat plan now, on the banded plan until *switch_day*."""
    freezer.move_to(NOON)
    hass.states.async_set(METER, "100", {"unit_of_measurement": "kWh"})
    data = {**FLAT, CONF_PAST_PLANS: [{**DATA, CONF_SWITCH_DAY: switch_day}]}
    entry = await setup_fuel(hass, data, options={CONF_IMPORT_ENERGY: METER})
    accountant = coordinator_of(entry).accountant
    assert accountant is not None
    return entry, accountant


async def _refresh(hass: HomeAssistant, entry: Any) -> None:
    coordinator_of(entry).async_update_listeners()
    await hass.async_block_till_done()


async def test_changing_plan_asks_the_day_and_remembers_the_plan_before(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    entry = await setup_fuel(hass)
    flow = hass.config_entries.flow
    result = await flow.async_init(
        DOMAIN, context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
    )
    result = await flow.async_configure(result["flow_id"], {"country": "IE"})
    result = await flow.async_configure(result["flow_id"], {"tariff": "P Energy – Flat"})

    assert result["step_id"] == "switch_day"
    result = await flow.async_configure(result["flow_id"], {CONF_SWITCH_DAY: "2026-11-10"})
    await hass.async_block_till_done()

    assert result["reason"] == "reconfigure_successful"
    [before] = subentry_of(entry).data[CONF_PAST_PLANS]
    assert (before["tariff"], before[CONF_SWITCH_DAY]) == ("plan", "2026-11-10")
    assert subentry_of(entry).data["tariff"] == "flat"


async def test_a_switch_day_to_come_is_taken_as_today(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    entry = await setup_fuel(hass)
    flow = hass.config_entries.flow
    result = await flow.async_init(
        DOMAIN, context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
    )
    result = await flow.async_configure(result["flow_id"], {"country": "IE"})
    result = await flow.async_configure(result["flow_id"], {"tariff": "P Energy – Flat"})
    await flow.async_configure(result["flow_id"], {CONF_SWITCH_DAY: "2027-01-01"})
    await hass.async_block_till_done()

    assert subentry_of(entry).data[CONF_PAST_PLANS][0][CONF_SWITCH_DAY] == "2026-11-14"


async def test_a_bill_period_holding_the_change_is_priced_in_two_parts(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await _switched(hass, freezer, "2026-11-13")
    book_import(accountant, 5.0, 10, day=12)  # the banded plan's day rate, 0.30
    book_import(accountant, 5.0, 10, day=13)  # the flat plan, 0.25
    await _refresh(hass, entry)

    state = hass.states.get(BILL)

    assert state is not None
    old, new = state.attributes["plans"]
    assert (old["plan"], old["from"], old["days"]) == ("P Energy Plan (Urban)", "2026-11-01", 12)
    assert (new["plan"], new["from"], new["days"]) == ("P Energy Flat", "2026-11-13", 2)
    assert old["paid"] + new["paid"] == pytest.approx(float(state.state), abs=0.01)
    by_day = {row["date"]: row["lines"] for row in state.attributes["days"]}
    assert set(by_day["2026-11-12"]) != set(by_day["2026-11-13"])  # each day has its plan's lines
    assert state.attributes["switch_saving"] is not None


async def test_the_days_on_the_plan_before_set_no_pace_for_the_days_to_come(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await _switched(hass, freezer, "2026-11-13")
    book_import(accountant, 5.0, 10, day=12)
    book_import(accountant, 5.0, 10, day=13)
    book_import(accountant, 1.0, 10, day=14)
    await _refresh(hass, entry)

    state = hass.states.get(BILL)

    assert state is not None
    lines = {line["line"]: line for line in state.attributes["lines"]}
    assert lines["Day"]["projected"] == pytest.approx(lines["Day"]["paid"])  # the old plan's line
    heading_for = sum(row["projected"] for row in lines.values() if not row["included"])
    assert heading_for == pytest.approx(state.attributes["projected_bill"], abs=0.01)


async def test_a_bill_with_no_change_in_it_names_one_plan_and_no_saving(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await _switched(hass, freezer, "2026-10-20")
    book_import(accountant, 5.0, 10, day=12)
    await _refresh(hass, entry)

    state = hass.states.get(BILL)

    assert state is not None
    assert [plan["plan"] for plan in state.attributes["plans"]] == ["P Energy Flat"]
    assert state.attributes["switch_saving"] is None


async def test_the_last_bill_keeps_the_plan_it_was_billed_at(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await _switched(hass, freezer, "2026-11-05")
    start = datetime(2026, 10, 20, 10, tzinfo=timezone.utc)
    accountant.store.record(SlotEnergy(flows={"import": 4.0}), start, start.replace(minute=30))
    book_import(accountant, 2.0, 10, day=12)
    await _refresh(hass, entry)

    state = hass.states.get(LAST_BILL)

    assert state is not None
    assert state.attributes["plan"] == "P Energy Plan (Urban)"
    names = {line["line"] for line in state.attributes["lines"]}
    this_bill = hass.states.get(BILL)
    assert this_bill is not None
    assert names != {line["line"] for line in this_bill.attributes["lines"]}


async def test_the_dashboard_shows_both_plans_of_a_bill_and_the_plan_of_the_last(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await _switched(hass, freezer, "2026-11-13")
    start = datetime(2026, 10, 20, 10, tzinfo=timezone.utc)
    accountant.store.record(SlotEnergy(flows={"import": 4.0}), start, start.replace(minute=30))
    book_import(accountant, 5.0, 10, day=12)
    book_import(accountant, 5.0, 10, day=13)
    await _refresh(hass, entry)
    cards = [c for v in yaml.safe_load(EXAMPLE.read_text(encoding="utf-8"))["views"]
             for s in v["sections"] for c in s["cards"]]
    card = next(c for c in cards if c["type"] == "markdown" and "So far" in c["content"])

    drawn = unquote(Template(card["content"], hass).async_render(parse_result=False))

    assert ">P Energy Plan (Urban)</text>" in drawn
    assert ">from 13 Nov</text>" in drawn
    assert "The change of plan has " in drawn
    assert "The last bill was on P Energy Plan (Urban)." in drawn


async def test_an_earlier_plan_typed_by_hand_is_priced_in_the_homes_currency(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    hass.config.currency = "SEK"
    typed = {**DATA, CONF_MANUAL: {**BASE, "timezone": "Europe/Dublin", "periods": []}}
    data = {**FLAT, CONF_PAST_PLANS: [{**typed, CONF_SWITCH_DAY: "2026-11-13"}]}

    entry = await setup_fuel(hass, data)

    [before] = await coordinator_of(entry).reader.past_plans(hass.config.currency)
    assert before.definition.currency == "SEK"
