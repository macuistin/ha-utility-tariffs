"""Points the Energy dashboard's own connection at one followed tariff, from Configure.

With an import meter set here, the connection on that meter takes the cost and compensation
statistics. Without one, the only connection of the fuel takes the price sensors, and on
2027.1 and newer the standing charge sensor as a fixed cost.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from homeassistant.core import valid_entity_id
from homeassistant.helpers import entity_registry as er

from .const import CONF_EXPORT_ENERGY, CONF_IMPORT_ENERGY, DOMAIN, SERVICE_ELECTRICITY
from .cost_statistics import statistic_id
from .energy_prefs import GAS, GRID, WATER, FixedCostPrefs, fixed_cost_prefs, is_kind
from .history_meter import is_history, statistic_unit
from .standing import standing_charge
from .units import GAS_VOLUME_UNITS

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .coordinator import TariffCoordinator
    from .labels import Labels

# Heat has no connection in the Energy dashboard before 2027.1, so it is not offered yet.
_KINDS = {SERVICE_ELECTRICITY: GRID, "gas": GAS, "water": WATER}
SERVICES = frozenset(_KINDS)
_RESOURCES = {GRID: "electricity", GAS: "gas", WATER: "water"}


@dataclass(frozen=True)
class _Side:
    """The three places a connection can take one direction's money from, and what to call them."""

    statistic: str
    entity: str
    number: str
    total_label: str
    price_label: str


_BUYING = _Side(
    "stat_cost", "entity_energy_price", "number_energy_price", "energy_cost", "energy_price"
)
_SELLING = _Side(
    "stat_compensation", "entity_energy_price_export", "number_energy_price_export",
    "energy_compensation", "energy_export_price",
)


class CannotSetUp(Exception):
    """Why the Energy dashboard cannot take this tariff. The argument is a label key."""

    def __init__(self, key: str, **values: object) -> None:
        super().__init__(key)
        self.key = key
        self.values = values


@dataclass
class EnergyChange:
    """What would be saved, and a line for each change. Nothing to save when `lines` is empty."""

    lines: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    sources: list[dict[str, Any]] | None = None
    fixed_costs: list[dict[str, Any]] | None = None


class EnergySetup:
    """One tariff's place in the Energy dashboard."""

    def __init__(self, hass: HomeAssistant, coordinator: TariffCoordinator) -> None:
        self._hass = hass
        self._coordinator = coordinator
        self._kind = _KINDS[coordinator.service]
        self._options: Mapping[str, Any] = coordinator.fuel.options

    @property
    def _labels(self) -> Labels:
        return self._coordinator.labels

    async def change(self) -> EnergyChange:
        """What saving would do. Raises CannotSetUp."""
        home, plan = self._hass.config.currency, self._coordinator.data.definition.currency
        if home != plan:
            raise CannotSetUp("energy_currency", home=home, plan=plan)
        prefs = await fixed_cost_prefs(self._hass)
        sources = prefs.sources()
        source = self._source(sources)
        found = EnergyChange()
        before = dict(source)
        if self._options.get(CONF_IMPORT_ENERGY):
            self._use_statistics(source, found)
            self._drop_standing_cost(prefs, found)
        else:
            await self._use_prices(source, found)
            self._add_standing_cost(prefs, found)
        if source != before:
            found.sources = sources
        return found

    async def describe(self, *, saved: bool) -> tuple[str, bool]:
        """What the Configure page says, and whether there is anything to save."""
        try:
            found = await self.change()
        except CannotSetUp as why:
            return self._labels.text(why.key, **why.values), False
        if found.lines:
            intro = self._labels.text("energy_intro")
            parts = [intro, "\n".join(found.lines), *found.notes]
        else:
            done = self._labels.text("energy_updated" if saved else "energy_current")
            parts = [done, *found.notes]
        return "\n\n".join(parts), bool(found.lines)

    async def save(self) -> None:
        found = await self.change()
        prefs = await fixed_cost_prefs(self._hass)
        if found.sources is not None:
            await prefs.save_sources(found.sources)
        if found.fixed_costs is not None:
            await prefs.save_fixed_costs(found.fixed_costs)

    def _source(self, sources: list[dict[str, Any]]) -> dict[str, Any]:
        """The connection on the meter set here, or without one the only connection there is."""
        meter = self._options.get(CONF_IMPORT_ENERGY)
        found = [
            source for source in sources
            if is_kind(source, self._kind) and source.get("stat_energy_from")
            and (not meter or source["stat_energy_from"] == meter)
        ]
        if not found or (not meter and len(found) > 1):
            raise CannotSetUp("energy_no_connection")
        return found[0]

    def _use_statistics(self, source: dict[str, Any], found: EnergyChange) -> None:
        key = self._coordinator.fuel.store_key
        self._set(source, _BUYING, statistic_id(key, "import"), found)
        sold = source.get("stat_energy_to")
        if sold and sold == self._options.get(CONF_EXPORT_ENERGY):
            self._set(source, _SELLING, statistic_id(key, "export"), found)

    async def _use_prices(self, source: dict[str, Any], found: EnergyChange) -> None:
        meter = source["stat_energy_from"]
        if not valid_entity_id(meter):
            raise CannotSetUp("energy_external_meter")
        price = self._sensor(await self._price_key(meter))
        if price is None:
            raise CannotSetUp("energy_no_connection")
        self._set(source, _BUYING, price, found)
        export = self._sensor("export_price")
        if source.get("stat_energy_to") and export and self._kind == GRID:
            self._set(source, _SELLING, export, found)

    async def _price_key(self, meter: str) -> str:
        """A gas meter that counts volume takes the price of a cubic metre, where there is one."""
        if self._kind != GAS:
            return "import_price"
        if is_history(meter):
            unit = await statistic_unit(self._hass, meter)
        else:
            state = self._hass.states.get(meter)
            unit = state.attributes.get("unit_of_measurement") if state else None
        volume = unit in GAS_VOLUME_UNITS and self._sensor("import_price_per_m3")
        return "import_price_per_m3" if volume else "import_price"

    def _set(
        self, source: dict[str, Any], side: _Side, ours: str, found: EnergyChange
    ) -> None:
        """Have one direction's money come from *ours*, a statistic or a price sensor, alone."""
        is_total = ours.startswith(f"{DOMAIN}:")
        chosen = side.statistic if is_total else side.entity
        if source.get(chosen) == ours:
            return
        fields = (side.statistic, side.entity, side.number)
        old = next((source[name] for name in fields if source.get(name) is not None), None)
        what = self._labels.text(side.total_label if is_total else side.price_label)
        line = f"- {what}: {self._name(ours)}"
        if old is not None:
            line += f" ({self._labels.text('energy_replaces', old=self._name(old))})"
        found.lines.append(line)
        source.update({name: None for name in fields if name in source or name == chosen})
        source[chosen] = ours

    def _add_standing_cost(self, prefs: FixedCostPrefs, found: EnergyChange) -> None:
        entity = self._sensor("standing_charge")
        if not standing_charge(self._coordinator.data) or entity is None:
            return
        if not prefs.takes_fixed_costs:
            found.notes.append(self._labels.text("energy_no_fixed"))
            return
        costs, resource = prefs.fixed_costs(), _RESOURCES[self._kind]
        held = [cost for cost in costs if cost["resource"] == resource]
        if held:
            if all(cost.get("entity_amount") != entity for cost in held):
                found.notes.append(self._labels.text("energy_fixed_kept"))
            return
        name = self._labels.text("energy_standing")
        found.lines.append(f"- {name}: {self._name(entity)}")
        found.fixed_costs = [*costs, {
            "id": uuid4().hex, "resource": resource, "name": name,
            "number_amount": None, "entity_amount": entity, "period": "day",
        }]

    def _drop_standing_cost(self, prefs: FixedCostPrefs, found: EnergyChange) -> None:
        """The import cost holds the standing charge, so our sensor beside it counts it twice."""
        entity = self._sensor("standing_charge")
        costs = prefs.fixed_costs()
        kept = [cost for cost in costs if entity is None or cost.get("entity_amount") != entity]
        if len(kept) == len(costs):
            return
        removed = self._labels.text("energy_removed")
        found.lines.append(f"- {self._labels.text('energy_standing')}: {removed}")
        found.fixed_costs = kept

    def _sensor(self, key: str) -> str | None:
        registry = er.async_get(self._hass)
        unique = f"{self._coordinator.fuel.key}_{key}"
        entity_id = registry.async_get_entity_id("sensor", DOMAIN, unique)
        entry = None if entity_id is None else registry.async_get(entity_id)
        return None if entry is None or entry.disabled else entity_id

    def _name(self, chosen: object) -> str:
        """A sensor or a statistic as a person would know it."""
        state = self._hass.states.get(str(chosen))
        if state is not None:
            return state.name
        key = self._coordinator.fuel.store_key
        ours = {statistic_id(key, "import"): "import cost",
                statistic_id(key, "export"): "export compensation"}
        named = ours.get(str(chosen))
        return f"{self._coordinator.fuel.title} {named}" if named else str(chosen)
