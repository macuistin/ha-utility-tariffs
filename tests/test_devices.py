"""What each device cost over a range, and choosing devices from the dashboard."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.energy.data import async_get_manager
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockUser
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)
from utility_tariffs_lib.tariff import SlotEnergy
from utility_tariffs_lib.tariffstore import layout

from custom_components.utility_tariffs.const import (
    CONF_BATTERY_CHARGE_ENERGY,
    CONF_BATTERY_DISCHARGE_ENERGY,
    CONF_EXPORT_ENERGY,
    CONF_HOUSE_ENERGY,
    CONF_IMPORT_ENERGY,
)
from custom_components.utility_tariffs.cost_statistics import statistic_id
from custom_components.utility_tariffs.device_book import device_costs
from custom_components.utility_tariffs.device_looks import pictured
from custom_components.utility_tariffs.device_prefs import DeviceList
from tests.support.building import build_store
from tests.support.devices import (
    HEATER,
    OVEN,
    grid_source,
    list_devices,
    plug_in,
    record_hours,
    show_sensor,
)
from tests.support.feed import FEED, Feed
from tests.support.fixtures import export, flat, tariff
from tests.support.fuel import DATA, NOON, coordinator_of, setup_fuel
from tests.support.history import DUBLIN
from tests.support.meters import HOUSE, METER, set_meter

SOLD, OUT, INTO = "sensor.meter_out", "sensor.battery_out", "sensor.battery_in"
METERS = {CONF_IMPORT_ENERGY: METER, CONF_HOUSE_ENERGY: HOUSE}
FULL = {**METERS, CONF_EXPORT_ENERGY: SOLD, CONF_BATTERY_DISCHARGE_ENERGY: OUT,
        CONF_BATTERY_CHARGE_ENERGY: INTO}
TIERS = {"total": {"kind": "sum", "of": {
    "energy": {"kind": "tiered_energy", "limits": "month", "blocks": {
        "first": {"from_kwh": "0", "upto_kwh": "100", "price": "0.1"},
        "rest": {"from_kwh": "100", "price": "0.4"}}},
    "standing": {"kind": "per_day"},
}}}


@pytest.fixture(autouse=True)
def _enable_custom_integrations(recorder_mock: object, enable_custom_integrations: None) -> None:
    """Start the recorder before `hass`."""


async def _home(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, options: dict[str, str],
    data: dict[str, str] = DATA,
) -> Any:
    freezer.move_to(NOON)
    for entity_id in options.values():
        set_meter(hass, entity_id, 100.0)
    show_sensor(hass, OVEN, "Oven")
    show_sensor(hass, HEATER, "Heater")
    return coordinator_of(await setup_fuel(hass, data, options))


def _use(coordinator: Any, first: date, last: date, **flows: float) -> None:
    """The same energy in every half hour of the days given. `house` is a load."""
    house = flows.pop("house", None)
    energy = SlotEnergy(flows=flows, loads={} if house is None else {"house": house})
    cursor = datetime(first.year, first.month, first.day, tzinfo=DUBLIN).astimezone(timezone.utc)
    stop = datetime(last.year, last.month, last.day, tzinfo=DUBLIN).astimezone(timezone.utc)
    while cursor < stop + timedelta(days=1):
        end = cursor + timedelta(minutes=30)
        coordinator.accountant.store.record(energy, cursor, end)
        cursor = end
    coordinator.async_update_listeners()


async def _costs(coordinator: Any, kind: str = "bill", end: date | None = None) -> dict[str, Any]:
    devices = await DeviceList(coordinator.hass).devices()
    found = await device_costs(coordinator, devices, (kind, end))
    assert found is not None
    return found


def _adds_up(found: dict[str, Any]) -> None:
    listed = sum(row["cost"] for row in found["devices"]) + (found["rest"] or {"cost": 0})["cost"]
    assert listed == pytest.approx(found["cost"], abs=1e-6)
    for row in [*found["devices"], *([found["rest"]] if found["rest"] else [])]:
        assert sum(x["cost"] for x in row["sources"]) == pytest.approx(row["cost"], abs=1e-6)
    if bill := found["bill"]:
        parts = found["cost"] + bill["stored"] + bill["battery_sold"] + bill["other"] - bill["sold"]
        assert parts == pytest.approx(bill["total"], abs=1e-6)


def _billed(found: dict[str, Any]) -> int:
    """The days with a standing charge: today counts in the bill so far, before it is recorded."""
    today = found["range"] == "bill" and found["last"] == "2026-11-14"
    return int(found["days"]) + today


async def test_the_devices_and_the_rest_of_the_home_make_up_the_bill(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    coordinator = await _home(hass, freezer, METERS)
    _use(coordinator, date(2026, 11, 1), date(2026, 11, 13), **{"import": 0.5}, house=0.5)
    await list_devices(hass, {"stat_consumption": OVEN, "name": "Big oven"})
    # Midnight to 01:00 at the night rate and 12:00 to 13:00 at the day rate, on 2 November.
    first = datetime(2026, 11, 2, tzinfo=timezone.utc)
    await record_hours(hass, OVEN, first, [0.5, *[0.0] * 11, 1.0])

    found = await _costs(coordinator)

    _adds_up(found)
    [oven] = found["devices"]
    assert (oven["id"], oven["name"], oven["kwh"]) == (OVEN, "Big oven", 1.5)
    assert oven["cost"] == pytest.approx(0.5 * 0.15 + 0.3, abs=0.006)
    assert {row["from"]: row["kwh"] for row in oven["sources"]} == {
        "grid_cheap": 0.5, "grid_dear": 1.0,
    }
    assert (found["first"], found["last"], found["slots"]) == ("2026-11-01", "2026-11-14", 30)
    assert found["one_rate"] is False
    # What no kWh caused is the standing charge, a euro for each of the days so far.
    assert found["bill"]["other"] == pytest.approx(14.0, abs=0.02)
    assert found["bars"][1]["devices"] == {OVEN: pytest.approx(0.375)}
    assert found["bars"][1]["at"] == 1


async def test_solar_a_battery_and_selling_still_make_up_the_bill(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    folder = use_store()
    for path, doc in {"plan": tariff(export="p/out"), "out": export()}.items():
        (folder / "ie" / "p" / path).mkdir(exist_ok=True)
        (folder / "ie" / "p" / path / "1.json").write_text(layout.dumps_tariff(doc), "utf-8")
    build_store(folder)
    coordinator = await _home(hass, freezer, FULL)
    _use(coordinator, date(2026, 10, 1), date(2026, 11, 13), house=0.6, export=0.1,
         battery_charge=0.2, battery_discharge=0.15, **{"import": 0.3})
    await list_devices(hass, {"stat_consumption": OVEN}, {"stat_consumption": HEATER})
    await record_hours(hass, OVEN, datetime(2026, 10, 1, tzinfo=timezone.utc), [0.3] * 24 * 44)

    for kind, end in (("bill", None), ("bill", date(2026, 10, 31)), ("week", None), ("year", None)):
        found = await _costs(coordinator, kind, end)
        _adds_up(found)
        assert found["bill"]["sold"] > 0, kind
        assert found["bill"]["other"] == pytest.approx(_billed(found), abs=0.1), kind
        assert found["without"] > found["cost"], kind
        assert found["bills"] == ["2026-10-31"]
    oven, heater = found["devices"]
    assert heater["kwh"] == 0  # no reading of its own
    # A quarter of the home's 1.2 kWh an hour, so a quarter of its mix.
    assert {row["from"] for row in oven["sources"]} == {
        "solar", "battery", "grid_cheap", "grid_dear"
    }
    assert oven["cost"] == pytest.approx(found["cost"] / 4, abs=0.03)  # less its first hour
    assert [bar["name"] for bar in found["bars"]] == ["2026-10-31"]


async def test_battery_energy_from_before_the_history_is_said_to_have_no_known_cost(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    coordinator = await _home(hass, freezer, FULL)
    # The battery gave 4.8 kWh on the first day recorded, and was filled only from the next.
    _use(coordinator, date(2026, 11, 1), date(2026, 11, 1), house=0.1, battery_discharge=0.1)
    _use(coordinator, date(2026, 11, 2), date(2026, 11, 13), house=0.1, battery_charge=0.2,
         battery_discharge=0.1, **{"import": 0.2})
    await list_devices(hass, {"stat_consumption": OVEN})

    found = await _costs(coordinator)

    _adds_up(found)
    assert found["unpriced"] == pytest.approx(4.8)
    assert found["rest"]["unpriced"] == pytest.approx(4.8)
    assert (await _costs(coordinator, "week"))["unpriced"] == 0


async def test_a_price_in_steps_is_counted_as_the_bill_counts_it(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    folder = use_store()
    (folder / "ie" / "p" / "flat" / "1.json").write_text(
        layout.dumps_tariff(flat("0.14", bill=TIERS)), "utf-8"
    )
    build_store(folder)
    coordinator = await _home(hass, freezer, METERS, {**DATA, "tariff": "flat", "area": "all"})
    _use(coordinator, date(2026, 10, 1), date(2026, 11, 13), **{"import": 0.5}, house=1.0)
    await list_devices(hass, {"stat_consumption": OVEN})
    await record_hours(hass, OVEN, datetime(2026, 11, 1, tzinfo=timezone.utc), [1.0] * 24 * 13)

    for kind in ("bill", "week", "year"):
        found = await _costs(coordinator, kind)
        _adds_up(found)
        assert found["bill"]["other"] == pytest.approx(0.5 * _billed(found), abs=0.05), kind
    bill = await _costs(coordinator)
    # 13 days of 48 kWh in the home, bought: 100 at 0.10 and the rest at 0.40.
    assert bill["without"] == pytest.approx(100 * 0.1 + (13 * 48 - 100) * 0.4, abs=0.05)


async def test_today_is_read_from_the_five_minute_statistics(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    from homeassistant.components.recorder.db_schema import StatisticsMeta, StatisticsShortTerm
    from homeassistant.components.recorder.util import session_scope
    from homeassistant.helpers.recorder import get_instance

    coordinator = await _home(hass, freezer, METERS)
    _use(coordinator, date(2026, 11, 13), date(2026, 11, 13), **{"import": 0.5}, house=0.5)
    start = datetime(2026, 11, 14, 9, tzinfo=timezone.utc)
    for half in (start, start + timedelta(minutes=30)):
        coordinator.accountant.store.record(
            SlotEnergy({"import": 0.5}, {"house": 0.5}), half, half + timedelta(minutes=30)
        )
    coordinator.async_update_listeners()
    await list_devices(hass, {"stat_consumption": OVEN})
    await record_hours(hass, OVEN, start - timedelta(hours=20), [0.0] * 20)

    def write() -> None:
        with session_scope(session=get_instance(hass).get_session()) as session:
            meta = session.query(StatisticsMeta).filter_by(statistic_id=OVEN).one().id
            for index, total in enumerate((0.0, 0.0, 0.2, 0.4)):
                begin = (start + timedelta(minutes=5 * (index - 1))).timestamp()
                session.add(StatisticsShortTerm(
                    metadata_id=meta, start_ts=begin, created_ts=begin, state=total, sum=total,
                ))

    await get_instance(hass).async_add_executor_job(write)
    await async_wait_recording_done(hass)

    found = await _costs(coordinator, "today")
    _adds_up(found)
    assert found["devices"][0]["kwh"] == pytest.approx(0.4)
    assert found["devices"][0]["cost"] == pytest.approx(0.12)
    assert (found["days"], found["slots"]) == (1, 24)
    [bar] = [bar for bar in found["bars"] if bar["devices"]]
    assert (bar["name"], bar["at"]) == ("9", 9)


async def test_with_no_meter_for_the_home_devices_cost_what_was_bought(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    coordinator = await _home(hass, freezer, {CONF_IMPORT_ENERGY: METER})
    _use(coordinator, date(2026, 11, 1), date(2026, 11, 13), **{"import": 0.1})
    await list_devices(hass, {"stat_consumption": OVEN})
    await record_hours(hass, OVEN, datetime(2026, 11, 2, 12, tzinfo=timezone.utc), [2.0])

    found = await _costs(coordinator)

    assert found["house"] is False
    # 0.2 kWh was bought in the hour the oven used 2 kWh: the rest of it was not bought.
    assert next(device["cost"] for device in found["devices"]) == pytest.approx(0.06)
    assert found["rest"]["kwh"] > 0 and found["bill"] is not None
    _adds_up(found)


async def test_a_day_with_no_published_price_leaves_the_sums_out(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, feed: Feed
) -> None:
    feed.publish(date(2026, 11, 1), date(2026, 11, 11))
    feed.publish(date(2026, 11, 13), date(2026, 11, 15))
    coordinator = await _home(hass, freezer, METERS, FEED)
    _use(coordinator, date(2026, 11, 8), date(2026, 11, 13), **{"import": 0.5}, house=0.5)
    await coordinator.async_read_bill_prices()
    coordinator.async_update_listeners()
    await list_devices(hass, {"stat_consumption": OVEN})

    found = await _costs(coordinator, "week")

    assert found["days"] == 5
    assert found["bill"] is None
    _adds_up(found)


async def test_a_sensor_inside_another_and_a_hidden_one_count_once(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    coordinator = await _home(hass, freezer, METERS)
    _use(coordinator, date(2026, 11, 1), date(2026, 11, 13), **{"import": 0.5}, house=0.5)
    await list_devices(
        hass, {"stat_consumption": OVEN}, {"stat_consumption": HEATER, "included_in_stat": OVEN}
    )
    first = datetime(2026, 11, 2, 12, tzinfo=timezone.utc)
    await record_hours(hass, OVEN, first, [1.0])
    await record_hours(hass, HEATER, first, [0.4])

    both = await _costs(coordinator)
    assert {row["id"]: row["kwh"] for row in both["devices"]} == {OVEN: 0.6, HEATER: 0.4}

    await DeviceList(hass).hide(HEATER, hidden=True)
    one = await _costs(coordinator)
    assert {row["id"]: row["kwh"] for row in one["devices"]} == {OVEN: 1.0}
    assert one["cost"] == both["cost"]


@pytest.fixture
async def asking(
    hass: HomeAssistant, hass_ws_client: Callable[..., Any], freezer: FrozenDateTimeFactory,
    use_store: Callable[..., Path],
) -> tuple[Any, Callable[..., Any]]:
    """A home with its meters, and a way to send the commands the card sends."""
    client = await hass_ws_client(hass)  # before time is frozen
    options = {**METERS, CONF_EXPORT_ENERGY: SOLD}
    coordinator = await _home(hass, freezer, options)
    for meter in options.values():
        show_sensor(hass, meter, meter)

    async def ask(command: str, **values: Any) -> Any:
        await client.send_json_auto_id(
            {"type": f"utility_tariffs/{command}", "key": coordinator.fuel.key} | values
        )
        reply = await client.receive_json()
        return reply["result"] if reply["success"] else reply["error"]["code"]

    return coordinator, ask


def _rows(listed: dict[str, Any]) -> list[dict[str, Any]]:
    """Every sensor of the answer that is in the Energy dashboard's list."""
    return [row for group in listed["groups"] for row in group["sensors"] if row["listed"]]


def _shown(listed: dict[str, Any]) -> dict[str, tuple[str, list[str]]]:
    """Each device by name: where it is, and the names its sensors have in the costs."""
    return {
        group["name"]: (group["where"], [row["name"] for row in group["sensors"] if row["on"]])
        for group in listed["groups"]
    }


async def test_a_device_is_one_choice_however_many_sensors_it_has(
    hass: HomeAssistant, asking: tuple[Any, Callable[..., Any]]
) -> None:
    _coordinator, ask = asking
    plug, [energy, today] = plug_in(hass, "Dryer plug", "energy", "Dryer plug energy today")
    plug_in(hass, "Tariff", "Used", platform="utility_tariffs")  # a sensor of our own is no device

    listed = await ask("devices_list")
    assert _shown(listed) == {
        "Dryer plug": ("new", []), "Heater": ("new", []), "Oven": ("new", []),
    }
    [group] = [group for group in listed["groups"] if group["id"] == plug]
    assert group["area"] == "Utility room"
    assert [row["short"] for row in group["sensors"]] == ["Energy", "Energy today"]

    listed = await ask("devices_change", change="take", device=plug)
    assert _shown(listed)["Dryer plug"] == ("in", ["Dryer plug"])
    data = (await async_get_manager(hass)).data
    assert data is not None
    assert data["device_consumption"] == [{"stat_consumption": energy, "name": "Dryer plug"}]

    listed = await ask("devices_change", change="add", device=today)
    assert _shown(listed)["Dryer plug"] == ("in", ["Dryer plug", "Dryer plug Dryer plug energy today"])


async def test_a_device_left_out_counts_in_the_rest_and_comes_back_as_it_was(
    hass: HomeAssistant, asking: tuple[Any, Callable[..., Any]]
) -> None:
    _coordinator, ask = asking
    strip, [one, two] = plug_in(hass, "Strip", "Socket 1", "Socket 2")
    await ask("devices_change", change="take", device=strip)
    await ask("devices_change", change="hide", device=two)
    before = (await async_get_manager(hass)).data["device_consumption"]

    listed = await ask("devices_change", change="leave", device=strip)
    assert _shown(listed)["Strip"] == ("out", [])
    assert [device.hidden for device in await DeviceList(hass).devices()] == [True, True]
    assert (await async_get_manager(hass)).data["device_consumption"] == before

    listed = await ask("devices_change", change="take", device=strip)
    assert _shown(listed)["Strip"] == ("in", ["Strip Socket 1"])

    await ask("devices_change", change="hide", device=one)  # now all of it is hidden
    assert _shown(await ask("devices_list"))["Strip"][0] == "out"
    listed = await ask("devices_change", change="take", device=strip)
    assert _shown(listed)["Strip"] == ("in", ["Strip Socket 1", "Strip Socket 2"])


async def test_a_device_nobody_wants_is_not_offered_again(
    asking: tuple[Any, Callable[..., Any]]
) -> None:
    _coordinator, ask = asking

    await ask("devices_change", change="leave", device=OVEN)
    assert _shown(await ask("devices_list"))["Oven"] == ("out", [])
    assert _shown(await ask("devices_change", change="take", device=OVEN))["Oven"] == ("in", ["Oven"])
    for change in ("take", "leave"):
        assert await ask("devices_change", change=change, device="gone") == "not_found"


async def test_a_sensor_is_put_inside_another_and_taken_out(
    hass: HomeAssistant, asking: tuple[Any, Callable[..., Any]]
) -> None:
    _coordinator, ask = asking
    await list_devices(hass, {"stat_consumption": OVEN}, {"stat_consumption": HEATER})

    listed = await ask("devices_change", change="inside", device=HEATER, inside=OVEN)
    assert {row["id"]: row["inside"] for row in _rows(listed)} == {OVEN: None, HEATER: OVEN}
    for sensor, holder in ((OVEN, HEATER), (OVEN, OVEN), (OVEN, "sensor.none"), ("sensor.none", OVEN)):
        assert await ask("devices_change", change="inside", device=sensor, inside=holder) == "not_found"
    listed = await ask("devices_change", change="inside", device=HEATER)
    assert [row["inside"] for row in _rows(listed)] == [None, None]


async def test_a_device_is_added_named_and_hidden_from_the_dashboard(
    hass: HomeAssistant, asking: tuple[Any, Callable[..., Any]]
) -> None:
    _coordinator, ask = asking
    show_sensor(hass, "sensor.lights_power", "Lights", device_class="power")
    show_sensor(hass, "sensor.lights_reading", "Reading", state_class="measurement")
    other = {"stat_consumption": "sensor.kept", "stat_rate": "sensor.kept_power", "name": "Kept"}
    water = [{"stat_consumption": "sensor.tap"}]
    await list_devices(hass, other, device_consumption_water=water)

    listed = await ask("devices_list")
    assert _shown(listed) == {  # and none of the meters
        "Heater": ("new", []), "Oven": ("new", []), "sensor.kept": ("in", ["Kept"]),
    }

    await ask("devices_change", change="add", device=OVEN, name=" Big oven ", inside="sensor.kept")
    await ask("devices_change", change="add", device=HEATER, name="Heater")
    await ask("devices_change", change="hide", device=HEATER)
    data = (await async_get_manager(hass)).data
    assert data is not None
    assert data["device_consumption"] == [
        other,
        {"stat_consumption": OVEN, "name": "Big oven", "included_in_stat": "sensor.kept"},
        {"stat_consumption": HEATER},  # its own name is not written down
    ]
    assert data["device_consumption_water"] == water

    listed = await ask("devices_change", change="name", device=OVEN, name="")
    assert _shown(listed) == {
        "Heater": ("out", []), "Oven": ("in", ["Oven"]), "sensor.kept": ("in", ["Kept"]),
    }
    listed = await ask("devices_change", change="show", device=HEATER)
    assert all(row["on"] for row in _rows(listed))


async def test_a_device_that_cannot_be_added_or_named_is_refused(
    asking: tuple[Any, Callable[..., Any]]
) -> None:
    _coordinator, ask = asking

    assert await ask("devices_change", change="add", device="sensor.none") == "not_found"
    assert await ask("devices_change", change="add", device=OVEN, inside=HEATER) == "not_found"
    assert await ask("devices_change", change="name", device=OVEN, name="x") == "not_found"
    await ask("devices_change", change="add", device=OVEN)
    assert await ask("devices_change", change="add", device=OVEN) == "not_found"
    assert await ask("devices_change", change="add", device=HEATER, name="x" * 99) == "invalid_format"


async def test_only_an_administrator_chooses_devices(
    hass: HomeAssistant, asking: tuple[Any, Callable[..., Any]], hass_admin_user: MockUser
) -> None:
    _coordinator, ask = asking
    hass_admin_user.groups = []

    assert await ask("devices_list") == "unauthorized"
    assert await ask("devices_change", change="costs") == "unauthorized"
    assert await ask("devices") == {"listed": 0, "costs": None}  # nothing is recorded yet


async def test_the_costs_come_over_the_websocket(
    asking: tuple[Any, Callable[..., Any]]
) -> None:
    coordinator, ask = asking
    _use(coordinator, date(2026, 11, 1), date(2026, 11, 13), **{"import": 0.5}, house=0.5)

    found = await ask("devices", range="week")

    assert (found["listed"], found["costs"]["range"], found["costs"]["days"]) == (0, "week", 6)
    assert (await ask("devices", end="2026-10-31"))["costs"] is None
    for command, more in (("devices", {}), ("devices_list", {}), ("devices_change", {"change": "costs"})):
        assert await ask(command, key="gone", **more) == "not_found"


async def test_the_energy_dashboard_is_given_this_plans_costs(
    hass: HomeAssistant, asking: tuple[Any, Callable[..., Any]]
) -> None:
    coordinator, ask = asking
    ours = [statistic_id(coordinator.fuel.store_key, flow) for flow in ("import", "export")]
    solar = {"type": "solar", "stat_energy_from": "sensor.pv", "config_entry_solar_forecast": None}
    assert (await ask("devices_list"))["costs"] is None
    assert await ask("devices_change", change="costs") == "not_found"

    await list_devices(hass, energy_sources=[grid_source("sensor.other"), solar, grid_source(METER, SOLD)])
    assert (await ask("devices_list"))["costs"] == {"ours": False, "replaces": []}
    assert (await ask("devices_change", change="costs"))["costs"] == {"ours": True, "replaces": []}

    data = (await async_get_manager(hass)).data
    assert data is not None
    other, kept, mine = data["energy_sources"]
    assert (other["stat_cost"], kept) == (None, solar)
    assert [mine["stat_cost"], mine["stat_compensation"]] == ours


async def test_a_cost_already_chosen_is_replaced_only_when_told_to(
    hass: HomeAssistant, asking: tuple[Any, Callable[..., Any]]
) -> None:
    _coordinator, ask = asking
    show_sensor(hass, "sensor.price", "My price")
    chosen = grid_source(METER, "sensor.not_ours", entity_energy_price="sensor.price",
                         number_energy_price_export=0.2)
    await list_devices(hass, energy_sources=[chosen])

    assert (await ask("devices_list"))["costs"] == {"ours": False, "replaces": ["My price"]}
    assert await ask("devices_change", change="costs") == "costs_taken"
    data = (await async_get_manager(hass)).data
    assert data is not None and data["energy_sources"] == [chosen]

    await ask("devices_change", change="costs", replace=True)
    [source] = (await async_get_manager(hass)).data["energy_sources"]
    assert source["entity_energy_price"] is None
    assert source["number_energy_price_export"] == 0.2  # its meter is not the one followed

    await list_devices(hass, energy_sources=[grid_source(METER, SOLD, number_energy_price=0.3)])
    assert (await ask("devices_list"))["costs"]["replaces"] == ["0.3"]


async def test_the_list_of_hidden_devices_goes_with_the_integration(
    hass: HomeAssistant, asking: tuple[Any, Callable[..., Any]]
) -> None:
    _coordinator, ask = asking
    await ask("devices_change", change="add", device=OVEN)
    await ask("devices_change", change="hide", device=OVEN)
    [entry] = hass.config_entries.async_entries("utility_tariffs")

    await hass.config_entries.async_remove(entry.entry_id)

    assert [device.hidden for device in await DeviceList(hass).devices()] == [False]


async def test_the_picture_draws_the_chargers_and_heaters_that_are_counted(
    hass: HomeAssistant,
) -> None:
    show_sensor(hass, HEATER, "Hall heater")
    show_sensor(hass, "sensor.heat_pump", "Heat pump")
    show_sensor(hass, "sensor.tank", "Immersion")
    show_sensor(hass, "sensor.wallbox", "Wallbox")
    show_sensor(hass, OVEN, "Oven")
    assert await pictured(hass) == []  # none is in the list yet
    await list_devices(
        hass, {"stat_consumption": "sensor.heat_pump"},
        {"stat_consumption": HEATER, "included_in_stat": "sensor.heat_pump"},
        {"stat_consumption": "sensor.tank", "included_in_stat": "sensor.heat_pump"},
        {"stat_consumption": "sensor.wallbox"}, {"stat_consumption": OVEN},
    )

    found = {row["id"]: row["part"] for row in await pictured(hass)}

    # The heater is measured inside the heat pump, whose power holds it already.
    assert found == {
        "sensor.heat_pump": "heating", "sensor.tank": "water", "sensor.wallbox": "charger",
    }
    # The tank's power is part of the heat pump's, so the two are not added up.
    assert {row["id"] for row in await pictured(hass) if row["within"]} == {"sensor.tank"}
    await DeviceList(hass).hide("sensor.tank", hidden=True)
    assert "sensor.tank" not in {row["id"] for row in await pictured(hass)}
