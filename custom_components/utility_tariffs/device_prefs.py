"""The devices to cost: the Energy dashboard's own list, with our own settings kept beside it.

Home Assistant's Energy dashboard holds the list of individual devices, with a name for each and
what it is measured inside. This reads that list and writes to it, so a device is added once and
both show it. Every change reads the list fresh and keeps every device and field it does not
change. Hiding a sensor, leaving a whole device out, and what is shown with a device (its kind, its
other readings and its cars) are this integration's own settings and never touch the Energy
dashboard.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.helpers.storage import Store

from .const import (
    CONF_EXPORT_ENERGY,
    CONF_IMPORT_ENERGY,
    DOMAIN,
    METER_TARGETS,
)
from .cost_statistics import statistic_id
from .device_groups import Grouping, inside_of, suggested
from .energy_prefs import GRID, energy_prefs, is_kind
from .meter import KWH_PER_UNIT

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .coordinator import TariffCoordinator

_VERSION = 1
_COUNTING = (SensorStateClass.TOTAL, SensorStateClass.TOTAL_INCREASING)
# What a grid connection's cost can come from: the statistic, or the price it is worked out from.
_COSTS = {
    "import": ("stat_energy_from", "stat_cost", "entity_energy_price", "number_energy_price"),
    "export": (
        "stat_energy_to", "stat_compensation",
        "entity_energy_price_export", "number_energy_price_export",
    ),
}


class UnknownDevice(ValueError):
    """The sensor named cannot be added, or is not in the list."""


class CostsTaken(ValueError):
    """The Energy dashboard already has another cost, and the user has not said to replace it."""


@dataclass(frozen=True)
class Device:
    """One device of the Energy dashboard's list."""

    id: str  # the statistic the energy is read from, which is the sensor's entity id
    name: str
    inside: str | None  # the device it is measured inside
    hidden: bool


class DeviceList:
    """Reads and changes the list of devices."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass
        self._store: Store[dict[str, Any]] = Store(hass, _VERSION, f"{DOMAIN}.devices")

    async def _rows(self) -> list[dict[str, Any]]:
        """The Energy dashboard's rows, copied so that nothing changes before it is saved."""
        return (await energy_prefs(self._hass)).devices()

    async def looks(self) -> dict[str, dict[str, Any]]:
        """What someone chose to show with each device, by its sensor (`device_looks`)."""
        found: dict[str, dict[str, Any]] = (await self._store.async_load() or {}).get("looks", {})
        return found

    async def look(self, sensor: str, **chosen: Any) -> None:
        """Keep what someone chose to show with a device of the list."""
        if sensor not in {row["stat_consumption"] for row in await self._rows()}:
            raise UnknownDevice(f"{sensor} is not in the list")
        held = await self._store.async_load() or {}
        looks = held.get("looks", {})
        looks = {**looks, sensor: {**looks.get(sensor, {}), **chosen}}
        await self._store.async_save({**held, "looks": looks})

    async def car(self, sensor: str, level: str, *, here: bool) -> None:
        """Add the car with that battery level to a charger, or take it away."""
        cars = [car for car in (await self.looks()).get(sensor, {}).get("cars", []) if car != level]
        await self.look(sensor, cars=[*cars, level] if here else cars)

    async def _kept(self, what: str) -> set[str]:
        """The sensors `hidden` here, or the devices `left_out`."""
        return set((await self._store.async_load() or {}).get(what, []))

    async def _keep(self, what: str, names: Iterable[str]) -> None:
        held = await self._store.async_load() or {}
        await self._store.async_save({**held, what: sorted(names)})

    async def devices(self) -> list[Device]:
        hidden, left_out = await self._kept("hidden"), await self._kept("left_out")
        rows, homes = await self._rows(), Grouping(self._hass)
        return [
            Device(
                row["stat_consumption"],
                row.get("name") or self._own_name(row["stat_consumption"], rows),
                row.get("included_in_stat"),
                row["stat_consumption"] in hidden
                or homes.of(row["stat_consumption"]).id in left_out,
            )
            for row in rows
        ]

    def _own_name(self, sensor: str, rows: Sequence[dict[str, Any]]) -> str:
        """The name of a device nobody named: the Home Assistant device's, which a person knows it
        by, or the sensor's own where two sensors of one device are in the list."""
        homes = Grouping(self._hass)
        home = homes.of(sensor)
        beside = [row for row in rows if homes.of(row["stat_consumption"]).id == home.id]
        return home.name if len(beside) < 2 else homes.name(sensor)  # noqa: PLR2004

    def _name(self, sensor: str) -> str:
        return Grouping(self._hass).name(sensor)

    async def _found(self, meters: Sequence[str]) -> list[str]:
        """The sensors that count energy and are not in the list, without the home's *meters*."""
        saved = await energy_prefs(self._hass)
        taken = {row["stat_consumption"] for row in saved.devices()} | set(meters)
        for source in saved.sources():
            # A battery can have a meter for each direction, such as `stat_energy_from_solar`.
            taken |= {meter for key, meter in source.items() if key.startswith("stat_energy_")}
        homes = Grouping(self._hass)
        return [
            state.entity_id
            for state in self._hass.states.async_all("sensor")
            if state.entity_id not in taken
            and state.attributes.get("device_class") == SensorDeviceClass.ENERGY
            and state.attributes.get("state_class") in _COUNTING
            and state.attributes.get("unit_of_measurement") in KWH_PER_UNIT
            and homes.platform(state.entity_id) != DOMAIN
        ]

    async def groups(self, meters: Sequence[str]) -> list[dict[str, Any]]:
        """Every device that counts energy, with its sensors and whether it is in the costs.

        A device is `in` with a sensor that counts, `out` when it was left out or all it has in the
        list is hidden, and `new` until someone says.
        """
        listed = {device.id: device for device in await self.devices()}
        left_out, homes = await self._kept("left_out"), Grouping(self._hass)
        held: dict[str, dict[str, Any]] = {}
        for sensor in [*listed, *await self._found(meters)]:
            home = homes.of(sensor)
            group = held.setdefault(
                home.id, {"id": home.id, "name": home.name, "area": home.area, "sensors": []}
            )
            device = listed.get(sensor)
            group["sensors"].append({
                "id": sensor, "short": homes.reading(sensor).short,
                "listed": device is not None, "on": device is not None and not device.hidden,
                "name": device.name if device else homes.name(sensor),
                "inside": device.inside if device else None,
            })
        for group in held.values():
            group["where"] = _where(group, left_out)
            group["sensors"].sort(key=lambda sensor: sensor["short"].casefold())
        return sorted(held.values(), key=lambda group: group["name"].casefold())

    async def take(self, group_id: str, meters: Sequence[str]) -> None:
        """Put a device in the costs: as it was before, or with the sensors that suit it best."""
        group = await self._group(group_id, meters)
        await self._keep("left_out", await self._kept("left_out") - {group_id})
        sensors = group["sensors"]
        listed = [sensor["id"] for sensor in sensors if sensor["listed"]]
        hidden = await self._kept("hidden")
        if listed and hidden.issuperset(listed):
            await self._keep("hidden", hidden - set(listed))
        if listed:
            return
        homes = Grouping(self._hass)
        best = suggested(group["name"], [homes.reading(sensor["id"]) for sensor in sensors])
        for sensor in best:
            await self.add(sensor, group["name"] if len(best) == 1 else "", None)

    async def leave(self, group_id: str, meters: Sequence[str]) -> None:
        """Leave a device out of the costs. What it used counts in the rest of the home."""
        await self._group(group_id, meters)
        await self._keep("left_out", await self._kept("left_out") | {group_id})

    async def _group(self, group_id: str, meters: Sequence[str]) -> dict[str, Any]:
        for group in await self.groups(meters):
            if group["id"] == group_id:
                return group
        raise UnknownDevice(f"{group_id} is not a device that counts energy")

    async def add(self, sensor: str, name: str, inside: str | None) -> None:
        rows = await self._rows()
        held = {row["stat_consumption"] for row in rows}
        if sensor in held or self._hass.states.get(sensor) is None:
            raise UnknownDevice(f"{sensor} is already in the list, or is not a sensor here")
        if inside is not None and inside not in held:
            raise UnknownDevice(f"{inside} is not in the list")
        row = {"stat_consumption": sensor}
        if name and name != self._name(sensor):
            row["name"] = name
        if inside is not None:
            row["included_in_stat"] = inside
        await self._save([*rows, row])
        await self.hide(sensor, hidden=False)

    async def rename(self, sensor: str, name: str) -> None:
        """Give a device a name. An empty one, or its own, goes back to its own."""
        rows = await self._rows()
        row = next((row for row in rows if row["stat_consumption"] == sensor), None)
        if row is None:
            raise UnknownDevice(f"{sensor} is not in the list")
        row.pop("name", None)
        if name and name != self._own_name(sensor, rows):
            row["name"] = name
        await self._save(rows)

    async def put_inside(self, sensor: str, holder: str | None) -> None:
        """Say which device a sensor is measured inside, so its energy is counted once."""
        rows = await self._rows()
        by_id = {row["stat_consumption"]: row for row in rows}
        if sensor not in by_id or (holder is not None and holder not in by_id):
            raise UnknownDevice(f"{sensor} or {holder} is not in the list")
        inside = {name: row.get("included_in_stat") for name, row in by_id.items()}
        if holder is not None and sensor in (holder, *inside_of(holder, inside)):
            raise UnknownDevice(f"{holder} is itself measured inside {sensor}")
        by_id[sensor].pop("included_in_stat", None)
        if holder is not None:
            by_id[sensor]["included_in_stat"] = holder
        await self._save(rows)

    async def _save(self, rows: list[dict[str, Any]]) -> None:
        await (await energy_prefs(self._hass)).save_devices(rows)

    async def hide(self, sensor: str, *, hidden: bool) -> None:
        held = await self._kept("hidden")
        changed = held | {sensor} if hidden else held - {sensor}
        if changed != held:
            await self._keep("hidden", changed)

    async def async_remove(self) -> None:
        await self._store.async_remove()

    async def costs(self, coordinator: TariffCoordinator) -> dict[str, Any] | None:
        """Whether the Energy dashboard's grid costs are this plan's, and what they are if not.

        None when it has no grid connection on the meter this tariff follows.
        """
        source = _grid_of((await energy_prefs(self._hass)).sources(), coordinator)
        if source is None:
            return None
        ours = _ours(source, coordinator)
        now = [
            self._cost_now(source, flow)
            for flow, (_meter, statistic, *_rest) in _COSTS.items()
            if statistic in ours and source.get(statistic) != ours[statistic]
        ]
        return {"ours": not now, "replaces": [cost for cost in now if cost is not None]}

    def _cost_now(self, source: dict[str, Any], flow: str) -> str | None:
        """What a grid connection's cost comes from now, as a person would name it."""
        _meter, statistic, entity, number = _COSTS[flow]
        chosen = source.get(statistic) or source.get(entity)
        if chosen:
            return self._name(chosen)
        price = source.get(number)
        return None if price is None else str(price)

    async def use_our_costs(self, coordinator: TariffCoordinator, *, replace: bool) -> None:
        """Have the Energy dashboard read this plan's cost and compensation statistics."""
        saved = await energy_prefs(self._hass)
        sources = saved.sources()
        source = _grid_of(sources, coordinator)
        if source is None:
            raise UnknownDevice("The Energy dashboard has no grid connection on this meter")
        if not replace and (await self.costs(coordinator) or {}).get("replaces"):
            raise CostsTaken("The Energy dashboard already has a cost for the grid")
        ours = _ours(source, coordinator)
        for _meter, statistic, entity, number in _COSTS.values():
            if statistic in ours:
                source.update({statistic: ours[statistic], entity: None, number: None})
        await saved.save_sources(sources)


def _where(group: dict[str, Any], left_out: set[str]) -> str:
    if group["id"] in left_out:
        return "out"
    if any(sensor["on"] for sensor in group["sensors"]):
        return "in"
    return "out" if any(sensor["listed"] for sensor in group["sensors"]) else "new"


def _grid_of(
    sources: Sequence[dict[str, Any]], coordinator: TariffCoordinator
) -> dict[str, Any] | None:
    """The grid connection that reads the meter this tariff follows."""
    meter = coordinator.fuel.options.get(CONF_IMPORT_ENERGY)
    if not meter or coordinator.cost_stats is None:
        return None
    return next(
        (s for s in sources if is_kind(s, GRID) and s.get("stat_energy_from") == meter), None
    )


def _ours(source: dict[str, Any], coordinator: TariffCoordinator) -> dict[str, str]:
    """The statistics to choose for a connection. Selling only where its meter is ours too."""
    key = coordinator.fuel.store_key
    found = {"stat_cost": statistic_id(key, "import")}
    sold = source.get("stat_energy_to")
    if sold and sold == coordinator.fuel.options.get(CONF_EXPORT_ENERGY):
        found["stat_compensation"] = statistic_id(key, "export")
    return found


def meters_of(coordinator: TariffCoordinator) -> list[str]:
    """The home's own meters, which are no device."""
    options = coordinator.fuel.options
    return [options[option] for option in METER_TARGETS if options.get(option)]
