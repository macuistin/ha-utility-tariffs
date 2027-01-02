"""Set the integration, its entry and each tariff up, and take them down again."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.const import Platform
from homeassistant.core import callback
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.event import async_track_time_change, async_track_time_interval
from homeassistant.loader import async_get_integration
from homeassistant.util import dt as dt_util

from .accountant import EnergyAccountant, MeterSetup
from .backfill import async_fill_history
from .const import (
    CONF_BATTERY_SOC,
    CONF_CONNECTED_LOAD,
    CONF_HISTORY_START,
    CONF_IMPORT_ENERGY,
    CONF_MAX_METER_KW,
    CONF_MOVED_TO,
    CONF_PEAK_METER,
    DOMAIN,
    FUEL_TITLES,
    METER_TARGETS,
    SERVICE_APP_KEY,
    SERVICE_CUSTOM,
    SERVICE_ELECTRICITY,
    SERVICE_FILES_URL,
    SERVICE_GAS,
    SERVICE_HEATING,
    SERVICE_URL,
    SERVICE_WATER,
    hub_identifier,
)
from .coordinator import Coordinators, TariffConfigEntry, TariffCoordinator
from .cost_statistics import CostStatistics
from .device_prefs import DeviceList
from .energy_store import EnergyStore
from .fixed_cost_check import async_check_fixed_costs, async_watch_fixed_costs
from .fuel import Fuel
from .gas_energy import gas_energy
from .helper.service_access import async_prepare
from .migrate import async_merge_entries
from .peak_meter import PeakMeter
from .plan_memory import counted_since
from .plan_ranker import PlanRanker
from .plan_saved import SavedComparison
from .services import async_register_services
from .slot_length import use_slot_seconds
from .solar_forecast import solar_of
from .spare_load import grid_peak_of
from .strategy import async_register_strategy, async_remove_resource
from .units import MAX_RISE_PER_HOUR
from .use_setup import SetupStore

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.typing import ConfigType

_LOGGER = logging.getLogger(__name__)
HISTORY_CHECK = timedelta(hours=1)  # how often a meter with only a history is looked at
_M3_HISTORY = "_m3"
PLATFORMS = [Platform.BINARY_SENSOR, Platform.NUMBER, Platform.SELECT, Platform.SENSOR]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    async_register_services(hass)
    await async_merge_entries(hass)
    await async_register_strategy(hass)
    await async_watch_fixed_costs(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: TariffConfigEntry) -> bool:
    _async_tidy(hass, entry)
    if SERVICE_URL and SERVICE_FILES_URL:
        integration = await async_get_integration(hass, DOMAIN)
        await async_prepare(hass, str(integration.version), SERVICE_APP_KEY)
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
    await async_check_fixed_costs(hass, list(coordinators.values()))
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
        await _async_remove_history(hass, key)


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
    # Gas counted in m3 keeps its own history, so it is never mixed with kWh.
    key = f"{fuel.store_key}{_M3_HISTORY}" if _gas_by_volume(fuel, unit) else fuel.store_key
    store = EnergyStore(hass, key, coordinator.data.definition.timezone)
    max_rise = float(fuel.options.get(CONF_MAX_METER_KW, MAX_RISE_PER_HOUR[unit]))
    accountant = EnergyAccountant(
        hass,
        store,
        MeterSetup(
            meters,
            max_rise,
            _history_start(fuel),
            counted_since(coordinator.data.past_plans, unit),
            unit,
            fuel.subentry_id,
            gas_energy(fuel.options),
        ),
        coordinator.async_update_listeners,
    )
    entry.async_on_unload(await accountant.async_start())
    entry.async_on_unload(store.async_save)
    entry.async_on_unload(store.save_on_stop())
    entry.async_on_unload(accountant.clear_issue)
    coordinator.accountant = accountant
    _async_keep_slot_length(entry, coordinator, store)
    if peak_entity := fuel.options.get(CONF_PEAK_METER):
        coordinator.peak_meter = PeakMeter(coordinator, store, peak_entity, max_rise)
        entry.async_on_unload(coordinator.peak_meter.async_start())
    if fuel.service == SERVICE_ELECTRICITY:
        entry.async_on_unload(solar_of(coordinator).async_start())
        if fuel.options.get(CONF_CONNECTED_LOAD):
            entry.async_on_unload(grid_peak_of(coordinator).async_start())
    if fuel.service != SERVICE_CUSTOM:  # no store plans, and no Energy dashboard costs
        await _async_keep_comparisons(hass, entry, coordinator)
    entry.async_create_background_task(
        hass, _async_backfill(coordinator, accountant), "utility_tariffs backfill"
    )
    if not accountant.live:
        entry.async_on_unload(_async_follow_history(hass, entry, coordinator, accountant))


@callback
def _async_keep_slot_length(
    entry: TariffConfigEntry, coordinator: TariffCoordinator, store: EnergyStore
) -> None:
    """Keep the use as finely as the plan is billed, also when its prices start to change faster."""

    @callback
    def look() -> None:
        store.history.slot_seconds = use_slot_seconds(coordinator.data)

    look()
    entry.async_on_unload(coordinator.async_add_listener(look))


async def _async_keep_comparisons(
    hass: HomeAssistant, entry: TariffConfigEntry, coordinator: TariffCoordinator
) -> None:
    """Rank the store's plans over the use, and write the Energy dashboard's costs.

    Water and district heating are not ranked: a home cannot choose who supplies them.
    """
    fuel, unit = coordinator.fuel, coordinator.data.definition.unit
    chosen = coordinator.service not in (SERVICE_WATER, SERVICE_HEATING)
    if chosen and not _gas_by_volume(fuel, unit):
        coordinator.ranker = PlanRanker(coordinator)
        await coordinator.ranker.async_restore()
        coordinator.ranker.async_start()
    coordinator.cost_stats = CostStatistics(hass, coordinator)
    entry.async_on_unload(_async_keep_cost_statistics(hass, coordinator.cost_stats))


async def _async_remove_history(hass: HomeAssistant, key: str) -> None:
    for name in (key, f"{key}{_M3_HISTORY}"):
        await EnergyStore(hass, name, dt_util.get_default_time_zone()).async_remove()
    await SavedComparison(hass, key).async_remove()


def _gas_by_volume(fuel: Fuel, unit: str) -> bool:
    """Gas priced and counted per m3, which the store's kWh plans cannot be set against."""
    return fuel.service == SERVICE_GAS and unit != "kWh"


def _history_start(fuel: Fuel) -> date | None:
    """The first day to fill from the meters' statistics, if the user chose one."""
    try:
        return date.fromisoformat(str(fuel.options[CONF_HISTORY_START]))
    except (KeyError, ValueError):
        return None


async def _async_backfill(coordinator: TariffCoordinator, accountant: EnergyAccountant) -> None:
    """Fill the history from the statistics, then price the plans again over what it now holds."""
    try:
        if coordinator.peak_meter is not None:
            await coordinator.peak_meter.async_fill()
        await async_fill_history(coordinator, accountant)
    except (OSError, ValueError, KeyError, TypeError) as err:
        _LOGGER.warning("The meter history could not be filled: %s", err)
    await coordinator.async_read_bill_prices()
    coordinator.async_update_listeners()
    if coordinator.cost_stats is not None:
        await coordinator.cost_stats.async_rebuild()


@callback
def _async_follow_history(
    hass: HomeAssistant,
    entry: TariffConfigEntry,
    coordinator: TariffCoordinator,
    accountant: EnergyAccountant,
) -> Callable[[], None]:
    """Look every hour for energy the utility has given since, and fill it in when there is."""

    async def run() -> None:
        if await accountant.async_has_news():
            await _async_backfill(coordinator, accountant)

    @callback
    def hourly(_now: object) -> None:
        entry.async_create_background_task(hass, run(), "utility_tariffs meter history")

    return async_track_time_interval(hass, hourly, HISTORY_CHECK)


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
        await DeviceList(hass).async_remove()
        await SetupStore(hass).async_remove()
    if entry.data.get(CONF_MOVED_TO):
        return
    keys = [Fuel(entry, subentry_id).store_key for subentry_id in entry.subentries]
    for key in keys or [entry.entry_id]:  # an entry from before fuels were subentries
        await _async_remove_history(hass, key)
