"""The device every sensor of one tariff sits on."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from functools import partial
from typing import TYPE_CHECKING

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_ICON, DOMAIN, FUEL_TITLES, SERVICE_CUSTOM, SERVICE_ELECTRICITY
from .coordinator import TariffConfigEntry, TariffCoordinator
from .units import UNIT_ICONS

if TYPE_CHECKING:
    from homeassistant.helpers.entity import Entity
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

type AddEntities = Callable[[Iterable[Entity]], None]


def per_fuel(
    entry: TariffConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> Iterator[tuple[TariffCoordinator, AddEntities]]:
    """Each followed fuel with an adder that puts its entities under its own subentry."""
    for subentry_id, coordinator in entry.runtime_data.items():
        yield coordinator, partial(async_add_entities, config_subentry_id=subentry_id)

GAS_NAMES = frozenset(
    {
        "gas_average_import_price_today",
        "gas_average_import_price_tomorrow",
        "gas_cheap_share_30_days",
        "gas_cheap_share_period",
        "gas_cheap_share_today",
        "gas_cheap_use_rating",
        "gas_highest_import_price_today",
        "gas_highest_import_price_tomorrow",
        "gas_highest_price_time_today",
        "gas_highest_price_time_tomorrow",
        "gas_import_band",
        "gas_import_band_price",
        "gas_import_price",
        "gas_import_price_percent_of_highest",
        "gas_import_price_rating",
        "gas_lowest_import_price_today",
        "gas_lowest_import_price_tomorrow",
        "gas_lowest_price_time_today",
        "gas_lowest_price_time_tomorrow",
        "gas_next_import_price",
        "gas_period_import",
        "gas_previous_import_price",
    }
)

# A custom utility's main sensors carry its icon. The others keep icons with a meaning of their own.
ICON_KEYS = frozenset({"import_price", "import_band", "estimated_bill", "bill_so_far"})


class TariffEntity(CoordinatorEntity[TariffCoordinator]):
    """Base of the tariff's entities."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: TariffCoordinator, key: str) -> None:
        super().__init__(coordinator)
        # The key is fixed when the fuel is first followed. A plan chosen later changes its unique
        # id but not this key, so the entities, their ids and their history stay as they were.
        stable = coordinator.fuel.key
        self._attr_unique_id = f"{stable}_{key}"
        custom = coordinator.service == SERVICE_CUSTOM
        if custom and key in ICON_KEYS:
            chosen = coordinator.fuel.data.get(CONF_ICON)
            self._attr_icon = str(chosen or UNIT_ICONS[coordinator.data.definition.unit])
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, stable)},
            name=coordinator.fuel.title if custom else FUEL_TITLES[coordinator.service],
            manufacturer=coordinator.data.definition.provider.name,
            model=coordinator.fuel.title,
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def translation_key(self) -> str | None:
        """A gas entry says gas, and a custom utility says neither, where the electricity name
        says import or electricity.

        The key is the same for all, so the entity ids of an electricity entry do not change.
        """
        key = super().translation_key
        service = self.coordinator.service
        if key and service != SERVICE_ELECTRICITY and f"gas_{key}" in GAS_NAMES:
            return f"{service}_{key}"
        return key
