"""Utility Tariffs: current tariff prices, windows and bills for Home Assistant."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import date, datetime
from typing import TYPE_CHECKING, Any

from homeassistant.const import Platform
from homeassistant.core import callback
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.event import async_track_time_change
from homeassistant.loader import async_get_integration
from homeassistant.util import dt as dt_util

from .accountant import EnergyAccountant, MeterSetup
from .backfill import async_fill_history
from .const import (
    CONF_BATTERY_SOC,
    CONF_HISTORY_START,
    CONF_IMPORT_ENERGY,
    CONF_MAX_METER_KW,
    CONF_MOVED_TO,
    DOMAIN,
    FUEL_TITLES,
    METER_TARGETS,
    SERVICE_CUSTOM,
    SERVICE_FILES_URL,
    SERVICE_URL,
    SERVICE_WATER,
    hub_identifier,
)
from .coordinator import Coordinators, TariffConfigEntry, TariffCoordinator
from .cost_statistics import CostStatistics
from .energy_store import EnergyStore
from .fuel import Fuel
from .helper.service_access import async_prepare
from .migrate import async_merge_entries
from .plan_ranker import PlanRanker
from .services import async_register_services
from .strategy import async_register_strategy, async_remove_resource
from .units import MAX_RISE_PER_HOUR

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.typing import ConfigType

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.BINARY_SENSOR, Platform.NUMBER, Platform.SENSOR]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    async_register_services(hass)
    await async_merge_entries(hass)
    await async_register_strategy(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: TariffConfigEntry) -> bool:
    _async_tidy(hass, entry)
    if SERVICE_URL and SERVICE_FILES_URL:
        integration = await async_get_integration(hass, DOMAIN)
        await async_prepare(hass, str(integration.version))
    coordinators = Coordinators()
    for subentry_id in entry.subentries:
        coordinator = TariffCoordinator(hass, entry, subentry_id)
        try:
            await coordinator.async_config_entry_first_refresh()
        except ConfigEntryNotReady:
            if not coordinator.plan_gone:
                raise
            # The repair says what happened. The other fuel and the entry stay loaded.
            _LOGGER.warning(
                "Not loading %s: the store no longer offers its plan", coordinator.fuel.title
            )
            coordinators.ended.add(subentry_id)
            continue
        coordinators[subentry_id] = coordinator
        await _async_start_accounting(hass, entry, coordinator)
    entry.runtime_data = coordinators
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_fuels_changed))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: TariffConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


@callback
def _async_tidy(hass: HomeAssistant, entry: TariffConfigEntry) -> None:
    """Undo what 1.5.0b4 and b5 added: the hub device, and a plan name as each tariff's title."""
    devices = dr.async_get(hass)
    for device in dr.async_entries_for_config_entry(devices, entry.entry_id):
        if (DOMAIN, hub_identifier(entry.entry_id)) in device.identifiers:
            devices.async_remove_device(device.id)
    for subentry in list(entry.subentries.values()):
        title = FUEL_TITLES.get(subentry.subentry_type)
        if title and subentry.title != title:
            hass.config_entries.async_update_subentry(entry, subentry, title=title)


async def _async_fuels_changed(hass: HomeAssistant, entry: TariffConfigEntry) -> None:
    """Reload when a fuel is added or removed. A change inside a fuel reloads from Configure."""
    if set(entry.subentries) == set(entry.runtime_data) | entry.runtime_data.ended:
        return
    gone = [
        coordinator.fuel.store_key
        for subentry_id, coordinator in entry.runtime_data.items()
        if subentry_id not in entry.subentries
    ]
    await hass.config_entries.async_reload(entry.entry_id)
    for key in gone:  # after the reload, which saves the history once more as it unloads
        await EnergyStore(hass, key, dt_util.get_default_time_zone()).async_remove()


async def _async_start_accounting(
    hass: HomeAssistant, entry: TariffConfigEntry, coordinator: TariffCoordinator
) -> None:
    """Keep the energy history when the user has chosen a meter to follow."""
    fuel = coordinator.fuel
    meters = {
        key: fuel.options[key]
        for key in (*METER_TARGETS, CONF_BATTERY_SOC)
        if fuel.options.get(key)
    }
    if CONF_IMPORT_ENERGY not in meters:
        return
    unit = coordinator.data.definition.unit
    store = EnergyStore(hass, fuel.store_key, coordinator.data.definition.timezone)
    accountant = EnergyAccountant(
        hass,
        store,
        MeterSetup(
            meters,
            float(fuel.options.get(CONF_MAX_METER_KW, MAX_RISE_PER_HOUR[unit])),
            _history_start(fuel),
            unit,
            fuel.subentry_id,
        ),
        coordinator.async_update_listeners,
    )
    entry.async_on_unload(await accountant.async_start())
    entry.async_on_unload(store.async_save)
    entry.async_on_unload(store.save_on_stop())
    entry.async_on_unload(accountant.clear_issue)
    coordinator.accountant = accountant
    if fuel.service != SERVICE_CUSTOM:  # no store plans, and no Energy dashboard costs
        _async_keep_comparisons(hass, entry, coordinator)
    entry.async_create_background_task(
        hass, _async_backfill(coordinator, accountant), "utility_tariffs backfill"
    )


def _async_keep_comparisons(
    hass: HomeAssistant, entry: TariffConfigEntry, coordinator: TariffCoordinator
) -> None:
    """Rank the store's plans over the use, and write the Energy dashboard's costs.

    Water is not ranked: a home cannot choose who supplies it.
    """
    if coordinator.service != SERVICE_WATER:
        coordinator.ranker = PlanRanker(coordinator)
        coordinator.ranker.async_start()
    coordinator.cost_stats = CostStatistics(hass, coordinator)
    entry.async_on_unload(_async_keep_cost_statistics(hass, coordinator.cost_stats))


def _history_start(fuel: Fuel) -> date | None:
    """The first day to fill from the meters' statistics, if the user chose one."""
    try:
        return date.fromisoformat(str(fuel.options[CONF_HISTORY_START]))
    except (KeyError, ValueError):
        return None


async def _async_backfill(coordinator: TariffCoordinator, accountant: EnergyAccountant) -> None:
    """Fill the history from the statistics, then price the plans again over what it now holds."""
    try:
        await async_fill_history(coordinator, accountant)
    except (OSError, ValueError, KeyError, TypeError) as err:
        _LOGGER.warning("The meter history could not be filled: %s", err)
    coordinator.async_update_listeners()
    if coordinator.cost_stats is not None:
        await coordinator.cost_stats.async_rebuild()


def _async_keep_cost_statistics(hass: HomeAssistant, stats: CostStatistics) -> Callable[[], None]:
    """Write the hour that just finished a few minutes after it ends."""

    @callback
    def hourly(_now: datetime) -> None:
        hass.async_create_background_task(stats.async_refresh(), "utility_tariffs cost statistics")

    return async_track_time_change(hass, hourly, minute=3, second=0)


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry[Any]) -> None:
    """Delete the saved energy history with the entry, unless it moved into another entry.

    The dashboard script leaves the Lovelace resources with the last entry.
    """
    if not [e for e in hass.config_entries.async_entries(DOMAIN) if e.entry_id != entry.entry_id]:
        await async_remove_resource(hass)
    if entry.data.get(CONF_MOVED_TO):
        return
    zone = dt_util.get_default_time_zone()
    keys = [Fuel(entry, subentry_id).store_key for subentry_id in entry.subentries]
    for key in keys or [entry.entry_id]:  # an entry from before fuels were subentries
        await EnergyStore(hass, key, zone).async_remove()
