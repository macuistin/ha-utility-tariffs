"""What is shown with each device beside its energy: its kind, its other readings and its cars.

The readings are found among the entities of the same Home Assistant device, and any of them can be
changed to an entity of another device, such as a thermometer on a hot water tank. What someone
chose is this integration's own setting (`DeviceList`), and everything else is found again each
time, so a sensor added later is picked up.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from itertools import takewhile
from typing import TYPE_CHECKING, Any

from homeassistant.helpers import entity_registry

from .device_groups import Grouping
from .device_prefs import DeviceList
from .device_types import (
    CHARGER,
    FREEZER,
    KINDS,
    LEFT,
    OTHER,
    PICTURED,
    POWER,
    ROLES,
    STATUS,
    TARGET,
    WARM,
    guess,
    plain,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant, State

AWAKE = ("06:00", "23:00")  # when people are taken to be up, until someone says otherwise
_THERMOSTATS = ("climate", "water_heater")
_STATUS_DOMAINS = ("climate", "media_player", "vacuum", "fan", "light", "switch")
_STATUS_WORDS = ("status", "state", "program", "phase", "operation", "job", "mode", "zustand",
                 "etat", "estado", "stato", "stan ")
_LEFT_WORDS = ("remaining", "left", "finish", "completion", "end time", "restzeit", "restant",
               "restante", "rimanente", "resterende", "pozostal")
_TARGET_WORDS = ("target", "setpoint", "set point", "set temp", "soll", "consigne", "objetivo",
                 "wanted", "desired")
_ODOMETER_WORDS = ("odometer", "mileage", "odometre", "kilometr", "kilometerstand", "cuentakilo",
                   "przebieg", "contachilometri", "conta quilometros")
_CAR_WORDS = ("range", "reichweite", "autonomie", "autonomia", "charge limit", "plugged")


@dataclass(frozen=True)
class CarParts:
    """One car, known by the entity of its battery level."""

    id: str
    name: str
    charging: str | None = None
    plugged: str | None = None
    odometer: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {"id": self.id, "name": self.name, "charging": self.charging,
                "plugged": self.plugged}


@dataclass(frozen=True)
class Look:
    """What is shown with one device."""

    kind: str = OTHER
    shows: Mapping[str, str] = field(default_factory=dict)  # the entity of each reading
    cars: tuple[CarParts, ...] = ()
    awake: tuple[str, str] = AWAKE

    def as_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind, "icon": KINDS[self.kind].icon, "shows": dict(self.shows),
            "cars": [car.as_dict() for car in self.cars], "awake": list(self.awake),
        }


class Looks:
    """Finds what is shown with each device. Made for one answer, as it reads every state once."""

    def __init__(self, hass: HomeAssistant, chosen: Mapping[str, Mapping[str, Any]]) -> None:
        self._homes = Grouping(hass)
        self._chosen = chosen
        self._sensors = entity_registry.async_get(hass)
        self._states = {state.entity_id: state for state in hass.states.async_all()}
        self._beside: dict[str, list[State]] = defaultdict(list)
        self._settings: set[str] = set()  # a child lock or a status light says nothing of its use
        for state in self._states.values():
            entry = self._sensors.async_get(state.entity_id)
            if entry is not None and entry.device_id is not None:
                self._beside[entry.device_id].append(state)
                if entry.entity_category is not None and state.domain != "sensor":
                    self._settings.add(state.entity_id)

    def of(self, sensor: str, name: str) -> Look:
        """What is shown with the device that *sensor* counts for, called *name*."""
        chosen, home = self._chosen.get(sensor, {}), self._homes.of(sensor)
        beside = self._beside.get(home.id, [])
        kind = chosen.get("kind")
        if kind not in KINDS:
            kind = guess(
                [name, home.name, sensor.partition(".")[2]], self._homes.platform(sensor),
                {state.domain for state in beside},
            )
        shows = {}
        for role in KINDS[kind].roles:
            found = chosen.get(role) if role in chosen else _best(
                role, self._nearest(role, beside, sensor), home.name
            )
            if found:
                shows[role] = found
        cars = chosen.get("cars", []) if kind == CHARGER else []
        return Look(
            kind, shows, tuple(self.car(level) for level in cars),
            tuple(chosen.get("awake", AWAKE)),
        )

    def _nearest(self, role: str, beside: list[State], sensor: str) -> list[State]:
        """What can be the power or the status of *sensor*, those named most like it first: each
        socket of a power strip has its own, and all of them are on one device."""
        if role not in (POWER, STATUS):
            return beside
        used = [state for state in beside if state.entity_id not in self._settings]
        return sorted(used, key=lambda state: -_alike(sensor, state.entity_id))

    def car(self, level: str) -> CarParts:
        """The car whose battery level *level* is, with what else its device reports."""
        home = self._homes.of(level)
        beside = self._beside.get(home.id, [])
        return CarParts(
            level, home.name,
            _first(beside, "binary_sensor", ("battery_charging",)),
            _first(beside, "binary_sensor", ("plug",)),
            _odometer(beside),
        )

    def cars_here(self) -> list[dict[str, Any]]:
        """Every battery level of the home, saying which look like a car's."""
        found = []
        for state in self._states.values():
            if state.domain != "sensor" or state.attributes.get("device_class") != "battery" \
                    or state.attributes.get("unit_of_measurement") != "%":
                continue
            home = self._homes.of(state.entity_id)
            beside = self._beside.get(home.id, [])
            found.append({
                "id": state.entity_id, "name": home.name,
                "car": any(_is_odometer(other) or _named(other, _CAR_WORDS) for other in beside),
            })
        return sorted(found, key=lambda car: str(car["name"]).casefold())

    def choices(self) -> dict[str, list[dict[str, str]]]:
        """What each reading can be taken from, whichever device it is on."""
        found: dict[str, list[dict[str, str]]] = {role: [] for role in ROLES}
        for state in self._states.values():
            fits = [role for role in ROLES if _fits(role, state)]
            if not fits:
                continue
            home = self._homes.of(state.entity_id).name
            short = self._homes.reading(state.entity_id).short
            name = home if home == short else f"{home}: {short}"
            for role in fits:
                found[role].append({"id": state.entity_id, "name": name})
        return {
            role: sorted(rows, key=lambda row: row["name"].casefold())
            for role, rows in found.items()
        }


async def pictured(hass: HomeAssistant) -> list[dict[str, Any]]:
    """The devices drawn in the picture of the home, with the part of it each one is.

    One measured inside another of the same part is left out, or its power would count twice."""
    devices = DeviceList(hass)
    listed = [device for device in await devices.devices() if not device.hidden]
    if not listed:
        return []
    looks = Looks(hass, await devices.looks())
    shown = {device.id: looks.of(device.id, device.name) for device in listed}
    parts = {name: PICTURED[look.kind] for name, look in shown.items() if look.kind in PICTURED}
    return [
        {
            "id": device.id, "part": parts[device.id], "look": shown[device.id].as_dict(),
            "within": device.inside in parts,  # its power is part of another one's
        }
        for device in listed
        if device.id in parts and parts.get(device.inside or "") != parts[device.id]
    ]


def _named(state: State, words: Sequence[str], device: str = "") -> bool:
    """Whether the entity's name or id holds one of the words, leaving out the *device*'s own name:
    every sensor of a "Fridge freezer" has freezer in its name."""
    name = plain(f"{state.name} {state.entity_id.partition('.')[2]}")
    if own := plain(device).strip():
        name = name.replace(f" {own} ", " ")
    return any(word in name for word in words)


def _is_odometer(state: State) -> bool:
    return (
        state.domain == "sensor" and state.attributes.get("unit_of_measurement") in ("km", "mi")
        and _named(state, _ODOMETER_WORDS)
    )


def _odometer(beside: Iterable[State]) -> str | None:
    """The highest of them: a trip, or a template that divides by 1,000, is below the real one.
    One without a state class comes last, as it has no history to take a distance from."""
    def rank(state: State) -> tuple[bool, float]:
        try:
            reads = float(state.state)
        except ValueError:  # unavailable or unknown
            reads = 0.0
        return "state_class" in state.attributes, reads

    found = max(filter(_is_odometer, beside), key=rank, default=None)
    return found.entity_id if found else None


def _alike(one: str, other: str) -> int:
    """How many words two entity ids start with in common, after the domain."""
    words = zip(*(name.partition(".")[2].split("_") for name in (one, other)), strict=False)
    return sum(1 for _ in takewhile(lambda pair: pair[0] == pair[1], words))


def _first(states: Iterable[State], domain: str, classes: Sequence[str]) -> str | None:
    return next((
        state.entity_id for state in states
        if state.domain == domain and state.attributes.get("device_class") in classes
    ), None)


def _fits(role: str, state: State) -> bool:
    """Whether the entity can be shown as *role* at all."""
    kind, unit = state.attributes.get("device_class"), state.attributes.get("unit_of_measurement")
    if role == POWER:
        return kind == "power" and unit in ("W", "kW")
    if role in (WARM, FREEZER):
        return state.domain in _THERMOSTATS or (state.domain == "sensor" and kind == "temperature")
    if role == TARGET:
        return state.domain in _THERMOSTATS or (
            state.domain in ("sensor", "number") and unit in ("°C", "°F")
        )
    if role == LEFT:
        return state.domain == "sensor" and (
            kind in ("timestamp", "duration") or _named(state, _LEFT_WORDS)
        )
    return state.domain in (*_STATUS_DOMAINS, *_THERMOSTATS, "binary_sensor") or (
        state.domain == "sensor" and unit is None and kind in (None, "enum")
    )


def _best(role: str, beside: Sequence[State], device: str) -> str | None:
    """The entity of the same device that most likely is *role*, or None when none stands out."""
    fits = [state for state in beside if _fits(role, state)]
    def said(state: State, words: Sequence[str]) -> bool:
        return _named(state, words, device)

    if role == POWER:
        return fits[0].entity_id if fits else None
    if role == LEFT:
        return next((s.entity_id for s in fits if said(s, _LEFT_WORDS)), None)
    if role == FREEZER:
        return next((s.entity_id for s in fits if said(s, ("freezer",))), None)
    thermostat = next((s.entity_id for s in fits if s.domain in _THERMOSTATS), None)
    if role == TARGET:
        return next((s.entity_id for s in fits if said(s, _TARGET_WORDS)), thermostat)
    if role == WARM:
        # A sensor before a thermostat: only a sensor has a history to draw.
        sensors = (s for s in fits if s.domain == "sensor")
        return next(
            (s.entity_id for s in sensors if not said(s, (*_TARGET_WORDS, "freezer", "outdoor",
                                                           "outside", "chip", "device temp"))),
            thermostat,
        )
    worded = (s.entity_id for s in fits if s.domain == "sensor" and said(s, _STATUS_WORDS))
    return next(worded, None) or next(
        (s.entity_id for domain in _STATUS_DOMAINS for s in fits if s.domain == domain), None
    )
