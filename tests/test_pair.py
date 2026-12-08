"""A household that follows a network plan and a supply plan sees the two prices added."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from utility_tariffs_lib.tariff import PriceSlot, price_period
from utility_tariffs_lib.tariffstore import folder_reader

from custom_components.utility_tariffs.bill import supply_view
from custom_components.utility_tariffs.bill_lines import day_bill
from custom_components.utility_tariffs.const import CONF_IMPORT_ENERGY
from custom_components.utility_tariffs.pair import merge_slots
from tests.support.building import build_store
from tests.support.fixtures import tariff, write_store
from tests.support.fuel import DATA, NOON, coordinator_of, setup_fuel, state_of
from tests.support.meters import METER, book_import, pass_minute, set_meter


def _slot(start: int, end: int, band: str, price: str) -> PriceSlot:
    day = datetime(2026, 11, 14, tzinfo=timezone.utc)
    return PriceSlot(
        day.replace(hour=start), day.replace(hour=end) if end < 24 else day.replace(day=15),
        band, "Flat", Decimal(price), Decimal(0),
    )


def test_two_plans_merge_into_slots_where_both_hold_one_price() -> None:
    network = [_slot(0, 8, "Night", "0.05"), _slot(8, 24, "Day", "0.10")]
    supply = [_slot(0, 12, "Early", "0.20"), _slot(12, 24, "Late", "0.30")]

    merged = merge_slots(network, supply)

    assert [(s.start.hour, s.end.hour or 24, s.import_price) for s in merged] == [
        (0, 8, Decimal("0.25")), (8, 12, Decimal("0.30")), (12, 24, Decimal("0.40")),
    ]
    assert [s.import_band for s in merged] == ["Night | Early", "Day | Early", "Day | Late"]


def test_a_supply_plan_with_one_band_leaves_the_network_band_names() -> None:
    network = [_slot(0, 8, "Night", "0.05"), _slot(8, 24, "Day", "0.10")]
    supply = [_slot(0, 24, "All day", "0.20")]

    merged = merge_slots(network, supply)

    assert [s.import_band for s in merged] == ["Night", "Day"]


def test_a_stretch_only_one_plan_prices_is_left_out() -> None:
    network = [_slot(0, 24, "Day", "0.10")]
    supply = [_slot(6, 12, "All day", "0.20")]

    merged = merge_slots(network, supply)

    assert [(s.start.hour, s.end.hour) for s in merged] == [(6, 12)]


async def test_the_price_sensors_follow_the_two_plans_added(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path],
    tmp_path: Path,
) -> None:
    folder = write_store(tmp_path / "pair", {
        "grid/net/1.json": tariff(name="Network", provider="Grid Co", component="network"),
        "sup/energy/1.json": tariff(
            name="Energy", provider="Supply Co", component="supply",
            bands=[{"name": "All day"}],
            areas={"all": {"standing": "0", "rates": {"All day": "0.1"}}},
        ),
    })
    build_store(folder)
    use_store(folder_reader(folder))
    freezer.move_to(NOON)

    await setup_fuel(hass, {
        **DATA, "provider": "grid", "tariff": "net",
        "supply_provider": "sup", "supply_tariff": "energy", "supply_area": "all",
    })

    assert state_of(hass, "import_price") == "0.4"  # the network's 0.3 by day, and 0.1 supply
    assert hass.states.get("sensor.electricity_tariff_import_price_day") is None


async def test_the_bill_is_the_two_plans_billed_and_added(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path],
    tmp_path: Path,
) -> None:
    folder = write_store(tmp_path / "pair", {
        "grid/net/1.json": tariff(name="Network", provider="Grid Co", component="network"),
        "sup/energy/1.json": tariff(
            name="Energy", provider="Supply Co", component="supply",
            bands=[{"name": "All day"}],
            areas={"all": {"standing": "0.2", "rates": {"All day": "0.1"}}},
        ),
    })
    build_store(folder)
    use_store(folder_reader(folder))
    freezer.move_to(NOON)
    set_meter(hass, METER, 100.0)
    entry = await setup_fuel(hass, {
        **DATA, "provider": "grid", "tariff": "net",
        "supply_provider": "sup", "supply_tariff": "energy", "supply_area": "all",
    }, options={CONF_IMPORT_ENERGY: METER})
    coordinator = coordinator_of(entry)
    book_import(coordinator.accountant, 10.0, 10)
    await pass_minute(hass, freezer)

    history = coordinator.accountant.store.history
    today = date(2026, 11, 14)
    network = price_period(history, coordinator.data.definition, today).priced.total
    supply = price_period(history, coordinator.data.pair.definition, today).priced.total

    assert supply > 0 and network > 0
    assert float(state_of(hass, "bill_so_far")) == float(network + supply)


async def test_a_day_of_a_pair_is_the_two_plans_priced_for_it(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path],
    tmp_path: Path,
) -> None:
    folder = write_store(tmp_path / "pair", {
        "grid/net/1.json": tariff(name="Network", provider="Grid Co", component="network"),
        "sup/energy/1.json": tariff(
            name="Energy", provider="Supply Co", component="supply",
            bands=[{"name": "All day"}],
            areas={"all": {"standing": "0.2", "rates": {"All day": "0.1"}}},
        ),
    })
    build_store(folder)
    use_store(folder_reader(folder))
    freezer.move_to(NOON)
    set_meter(hass, METER, 100.0)
    entry = await setup_fuel(hass, {
        **DATA, "provider": "grid", "tariff": "net",
        "supply_provider": "sup", "supply_tariff": "energy", "supply_area": "all",
    }, options={CONF_IMPORT_ENERGY: METER})
    coordinator = coordinator_of(entry)
    book_import(coordinator.accountant, 10.0, 10)
    history = coordinator.accountant.store.history
    day = date(2026, 11, 14)

    paired = day_bill(history, coordinator.data, {}, day)
    own = day_bill(history, replace(coordinator.data, pair=None), {}, day)
    supply = day_bill(history, supply_view(coordinator.data), {}, day)

    assert paired.priced.total == own.priced.total + supply.priced.total
    assert set(paired.priced.root.children) == {"network", "supply"}
