"""The example dashboard in docs/examples parses and its cards render on a real Home Assistant."""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import unquote

import yaml
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.template import Template
from utility_tariffs_lib.tariff import SlotEnergy

from custom_components.utility_tariffs.const import (
    CONF_BATTERY_CHARGE_ENERGY,
    CONF_BATTERY_DISCHARGE_ENERGY,
    CONF_EXPORT_ENERGY,
    CONF_HOUSE_ENERGY,
    CONF_IMPORT_ENERGY,
)
from tests.helpers import ROOT
from tests.support.fuel import NOON, coordinator_of, setup_fuel
from tests.support.meters import (
    METER,
    book_energy,
    book_import,
    house_meter_setup,
    import_meter_setup,
    pass_minute,
    set_meter,
)

EXAMPLE = ROOT / "docs" / "examples" / "bill-dashboard.yaml"
HOUSE = "sensor.house_energy"
EXPORT = "sensor.export_energy"
DISCHARGE = "sensor.battery_discharge_energy"
CHARGE = "sensor.battery_charge_energy"


def _text() -> str:
    """The file as it is: its entity ids use the device name a new tariff gets."""
    return EXAMPLE.read_text(encoding="utf-8")


def _cards() -> list[dict[str, Any]]:
    config = yaml.safe_load(_text())
    return [c for view in config["views"] for s in view["sections"] for c in s["cards"]]


def test_the_file_is_a_whole_dashboard_with_a_list_of_views() -> None:
    config = yaml.safe_load(EXAMPLE.read_text(encoding="utf-8"))

    assert isinstance(config["views"], list)
    assert config["views"][0]["type"] == "sections"
    assert "&gt;" not in EXAMPLE.read_text(encoding="utf-8")


async def test_every_entity_exists_and_every_card_renders(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    set_meter(hass, METER, 100.0)
    set_meter(hass, HOUSE, 50.0)
    set_meter(hass, EXPORT, 10.0)
    set_meter(hass, DISCHARGE, 5.0)
    set_meter(hass, CHARGE, 8.0)
    options = {
        CONF_IMPORT_ENERGY: METER,
        CONF_HOUSE_ENERGY: HOUSE,
        CONF_EXPORT_ENERGY: EXPORT,
        CONF_BATTERY_DISCHARGE_ENERGY: DISCHARGE,
        CONF_BATTERY_CHARGE_ENERGY: CHARGE,
    }
    await setup_fuel(hass, options=options)
    set_meter(hass, METER, 100.5)
    set_meter(hass, HOUSE, 51.0)
    await pass_minute(hass, freezer)
    hass.states.async_set(
        "sensor.electricity_tariff_plan_rank",
        "1",
        {
            "summary": "Your plan is the cheapest of the 2 compared.",
            "plans_compared": 2,
            "period_start": "2026-10-16",
            "period_end": "2026-11-15",
            "days_recorded": 31,
            "top_plans": [
                {"rank": 1, "plan": "Mine", "bill": 100.0, "yours": True},
                {"rank": 2, "plan": "Other <b>plan</b>", "bill": 120.0, "yours": False},
            ],
        },
    )
    cards = _cards()

    for card in cards:
        if card["type"] == "tile":
            assert hass.states.get(card["entity"]) is not None, card["entity"]
    text = _text()
    for entity_id in set(re.findall(r"sensor\.electricity_tariff_\w+", text)):
        assert hass.states.get(entity_id) is not None, entity_id

    rendered = [
        Template(card["content"], hass).async_render(parse_result=False)
        for card in cards
        if card["type"] == "markdown"
    ]
    everything = "\n".join(rendered)
    assert "so far" in everything  # the bill card
    assert "heading for" not in everything  # no whole day is recorded yet, so no projection
    assert ">Without them</text>" in unquote(everything)  # the line table of the saving
    assert "14%20Nov" in everything  # the chart of each day's saving, with today on it
    assert "<img width=\"100%\"" in everything  # the pictures
    drawn = unquote(everything)
    assert ">1. Your plan</text>" in drawn  # the ranking, with its own plan named
    assert "Other &lt;b&gt;plan&lt;/b&gt;" in drawn  # a plan name is escaped
    assert "The cheapest of 2" in drawn
    assert "On the cheapest plan of 2" in everything
    assert "No bill yet" not in everything
    assert "No prices yet" not in everything
    assert "No saving to show yet" not in everything
    assert "No days are priced" not in everything
    assert "Not enough data yet" in everything  # the last four weeks hold too little so far


def test_every_page_a_card_opens_is_a_page_of_the_dashboard() -> None:
    config = yaml.safe_load(_text())
    paths = {view["path"] for view in config["views"]}
    opened = {
        card["tap_action"]["navigation_path"] for card in _cards() if "tap_action" in card
    }

    assert opened
    assert opened <= paths
    assert all(view.get("subview") for view in config["views"][1:])
    assert {view.get("back_path") for view in config["views"][1:]} == {"bill"}


async def test_the_comparison_with_the_last_bill_renders_when_there_is_one(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    """Home Assistant's templates refuse `dict.update`, which once left this card blank."""
    entry, accountant = await import_meter_setup(hass, freezer)
    start = datetime(2026, 10, 20, 10, tzinfo=timezone.utc)
    accountant.store.record(SlotEnergy(flows={"import": 4.0}), start, start.replace(minute=30))
    book_import(accountant, 9.0, 10, day=5)
    coordinator_of(entry).async_update_listeners()
    await hass.async_block_till_done()
    card = next(c for c in _cards() if c["type"] == "markdown" and "So far" in c["content"])

    out = Template(card["content"], hass).async_render(parse_result=False)

    drawn = unquote(out)
    assert ">Last bill</text>" in drawn
    assert ">Standing</text>" in drawn


async def test_the_days_of_this_bill_and_the_last_are_drawn(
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
    card = next(c for c in _cards() if c["type"] == "markdown" and "days to come" in c["content"])

    drawn = unquote(Template(card["content"], hass).async_render(parse_result=False))

    assert ">Thu 12 Nov</text>" in drawn
    assert "Dearest: " in drawn
    assert "days to come, at the recent pace" in drawn
    assert ">last bill</text>" in drawn


async def test_each_line_shows_what_it_is_heading_for_once_a_whole_day_is_recorded(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await import_meter_setup(hass, freezer)
    for day in (12, 13):
        book_import(accountant, 5.0, 10, day=day)
    book_import(accountant, 2.0, 10, day=14)
    coordinator_of(entry).async_update_listeners()
    await hass.async_block_till_done()
    card = next(c for c in _cards() if c["type"] == "markdown" and "So far" in c["content"])

    drawn = unquote(Template(card["content"], hass).async_render(parse_result=False))

    assert ">Heading for</text>" in drawn


async def test_each_earlier_bill_is_a_row_once_two_have_closed(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await import_meter_setup(hass, freezer)
    for month in (9, 10):
        start = datetime(2026, month, 20, 10, tzinfo=timezone.utc)
        accountant.store.record(SlotEnergy(flows={"import": 4.0}), start, start.replace(minute=30))
    coordinator_of(entry).async_update_listeners()
    await hass.async_block_till_done()
    card = next(c for c in _cards() if c["type"] == "markdown" and "'bills'" in c["content"])

    drawn = unquote(Template(card["content"], hass).async_render(parse_result=False))

    assert ">THE LAST 2 BILLS</text>" in drawn
    assert ">1 Oct 26</text>" in drawn
    assert ">1 Nov 26</text>" in drawn
    assert ">1 of 30 days</text>" in drawn


async def test_the_running_bill_is_the_last_row_of_bill_by_bill(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await import_meter_setup(hass, freezer)
    for month in (9, 10):
        start = datetime(2026, month, 20, 10, tzinfo=timezone.utc)
        accountant.store.record(SlotEnergy(flows={"import": 4.0}), start, start.replace(minute=30))
    book_import(accountant, 5.0, 10, day=12)
    coordinator_of(entry).async_update_listeners()
    await hass.async_block_till_done()
    card = next(c for c in _cards() if c["type"] == "markdown" and "'bills'" in c["content"])

    drawn = unquote(Template(card["content"], hass).async_render(parse_result=False))

    assert ">THE LAST 2 BILLS</text>" in drawn
    assert drawn.index(">1 Nov 26</text>") < drawn.index(">1 Dec 26</text>")
    assert "> so far</text>" in drawn
    assert drawn.count("stroke-dasharray") == 1


async def test_the_cheapest_hours_are_clock_times(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    await import_meter_setup(hass, freezer)
    card = next(
        c for c in _cards() if c["type"] == "markdown" and "cheapest_window_start" in c["content"]
    )

    drawn = unquote(Template(card["content"], hass).async_render(parse_result=False))

    assert re.search(r">\d\d:\d\d to \d\d:\d\d</text>", drawn)


async def test_the_spend_by_hour_names_its_worst_hour_and_has_a_key(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await house_meter_setup(hass, freezer)
    for day in range(4, 14):
        book_energy(accountant, day, 10, flows={"import": 2.0}, loads={"house": 4.0})
    coordinator_of(entry).async_update_listeners()
    await hass.async_block_till_done()
    card = next(c for c in _cards() if c["type"] == "markdown" and "'dear_week'" in c["content"])

    drawn = unquote(Template(card["content"], hass).async_render(parse_result=False))

    assert ">BOUGHT AT THE DEAR RATE</text>" in drawn
    assert "from 10:00</tspan>" in drawn
    assert ">nothing</text>" in drawn
    assert ">up to " in drawn


async def test_the_saving_is_drawn_line_by_line_with_its_total(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await house_meter_setup(hass, freezer)
    book_energy(accountant, 14, 10, flows={"import": 2.0}, loads={"house": 4.0})
    coordinator_of(entry).async_update_listeners()
    await hass.async_block_till_done()
    card = next(c for c in _cards() if c["type"] == "markdown" and "'rows'" in c["content"])

    drawn = unquote(Template(card["content"], hass).async_render(parse_result=False))

    assert ">You paid</text>" in drawn
    assert "font-weight='700' fill='#8b8f98'>Total</text>" in drawn
    assert drawn.count("fill='#4caf50'>") >= 2  # noqa: PLR2004  a line saved, and the total
