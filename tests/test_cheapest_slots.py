"""The find_cheapest_slots action: separate and continuous slots, limits, on a real Home Assistant."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError

from custom_components.utility_tariffs.const import DOMAIN
from tests.support.fuel import NOON, setup_fuel


async def _call(hass: HomeAssistant, entry_id: str, **fields: Any) -> dict[str, Any]:
    reply = await hass.services.async_call(
        DOMAIN,
        "find_cheapest_slots",
        {"config_entry_id": entry_id, **fields},
        blocking=True,
        return_response=True,
    )
    assert reply is not None
    return dict(reply)


async def test_separate_slots_are_the_cheapest_wherever_they_fall(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    entry = await setup_fuel(hass)

    reply = await _call(hass, entry.entry_id, duration="03:00:00")

    assert reply["found"] is True
    assert reply["start"] == "2026-11-14T23:00:00+00:00"
    assert reply["end"] == "2026-11-15T02:00:00+00:00"
    assert reply["minutes"] == 180
    assert reply["average_price"] == pytest.approx(0.15)
    assert reply["cost"] == pytest.approx(0.45)
    assert reply["runs"] == [{"start": reply["start"], "end": reply["end"]}]
    assert reply["currency"] == "EUR"


async def test_a_longer_load_adds_the_dearer_slots_as_a_separate_run(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    entry = await setup_fuel(hass)

    # The two nights held give ten cheap hours, so the eleventh is the first day slot after now.
    reply = await _call(hass, entry.entry_id, duration="11:00:00")

    assert reply["minutes"] == 660
    assert [run["start"] for run in reply["runs"]] == [
        "2026-11-14T12:00:00+00:00",
        "2026-11-14T23:00:00+00:00",
        "2026-11-15T23:00:00+00:00",
    ]
    assert reply["runs"][0]["end"] == "2026-11-14T13:00:00+00:00"


async def test_continuous_mode_gives_one_stretch(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    entry = await setup_fuel(hass)

    reply = await _call(hass, entry.entry_id, duration="02:00:00", mode="continuous")

    assert reply["start"] == "2026-11-14T23:00:00+00:00"
    assert reply["end"] == "2026-11-15T01:00:00+00:00"
    assert len(reply["runs"]) == 1


async def test_a_maximum_price_that_leaves_too_little_finds_nothing(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    entry = await setup_fuel(hass)

    reply = await _call(hass, entry.entry_id, duration="20:00:00", max_price=0.2)

    assert reply == {"found": False}


async def test_the_dearest_slots_are_at_the_day_price(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    entry = await setup_fuel(hass)

    reply = await _call(hass, entry.entry_id, duration="01:00:00", highest=True)

    assert reply["average_price"] == pytest.approx(0.30)


async def test_an_unknown_entry_is_refused(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass)

    with pytest.raises(ServiceValidationError):
        await _call(hass, "nope", duration="01:00:00")
