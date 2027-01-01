"""What the tariff tile shows, read once for each tariff added.

The card in `frontend/utility-tariffs-tile.js` asks for this over the websocket command
`utility_tariffs/tiles`. It then reads the live figures from the entities named here and the
hours of today from the statistics named here, so this module holds no figure of its own beyond
what the coordinator already has: the prices held, the power from the meters, the cost of today
and the best time to run something.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from utility_tariffs_lib.tariff import (
    PriceSlot,
    WindowSearch,
    find_window,
    price_level,
)

from .const import (
    CONF_BATTERY_CHARGE_ENERGY,
    CONF_BATTERY_DISCHARGE_ENERGY,
    CONF_BATTERY_SOC,
    CONF_EXPORT_ENERGY,
    CONF_HOUSE_ENERGY,
    CONF_ICON,
    CONF_IMPORT_ENERGY,
    DOMAIN,
    SERVICE_CUSTOM,
    SERVICE_ELECTRICITY,
)
from .cost_statistics import statistic_id
from .dashboard import TABS
from .device_looks import pictured
from .forecast import percents_of, window_points
from .live_power import live_power
from .price_windows import rows_ahead, usual
from .priced import cost_window_now, saving_window_now
from .solar_answer import job_times, solar_answer
from .units import UNIT_ICONS, price_unit
from .windows import end_of_tomorrow

if TYPE_CHECKING:
    from collections.abc import Sequence

    from homeassistant.core import HomeAssistant

    from .coordinator import TariffCoordinator, TariffData

_LOGGER = logging.getLogger(__name__)
WS_TYPE = f"{DOMAIN}/tiles"
STRATEGY = "custom:utility-tariffs"
# The sensors the card reads live, by the key the entity registry knows each by.
ENTITY_KEYS = (
    "cost_rate", "bill_so_far", "last_bill", "import_price", "export_price",
    "cheapest_plan_saving", "savings_this_period", "solar_savings_this_period",
    "battery_savings_this_period", "savings_share_this_period", "unit_cost", "possible_saving",
    "tariff_history", "estimated_bill", "next_tariff_change",
)
METERS = {
    "import": CONF_IMPORT_ENERGY,
    "export": CONF_EXPORT_ENERGY,
    "house": CONF_HOUSE_ENERGY,
    "battery_discharge": CONF_BATTERY_DISCHARGE_ENERGY,
    "battery_charge": CONF_BATTERY_CHARGE_ENERGY,
}
# The jobs the "best time to run something" list prices: a key, the energy and the hours it runs.
JOBS = (("dishwasher", 1.2, 2), ("car", 30.0, 4), ("washing_machine", 1.0, 1),
        ("dryer", 2.5, 2), ("hot_water", 3.0, 2))
PRICE_HOURS = 48  # today and tomorrow


def _entities(hass: HomeAssistant, fuel_key: str) -> dict[str, str]:
    registry = er.async_get(hass)
    found = {}
    for key in ENTITY_KEYS:
        entity_id = registry.async_get_entity_id("sensor", DOMAIN, f"{fuel_key}_{key}")
        if entity_id is not None:
            found[key] = entity_id
    return found


def _midnight(data: TariffData, now: datetime) -> datetime:
    zone = data.definition.timezone
    return datetime.combine(now.astimezone(zone).date(), datetime.min.time(), zone)


def _band_levels(data: TariffData, first: datetime) -> dict[str, str]:
    """Low, mid or high for each band of fixed prices: the cheapest and the dearest stand out."""
    prices: dict[str, Decimal] = {}
    for slot in usual(data.slots):
        if slot.end > first:
            prices.setdefault(slot.import_band, slot.import_price)
    if len(set(prices.values())) < 2:
        return dict.fromkeys(prices, "mid")
    low, high = min(prices.values()), max(prices.values())
    return {
        band: "low" if price == low else "high" if price == high else "mid"
        for band, price in prices.items()
    }


def _window_level(slot: PriceSlot, slots: Sequence[PriceSlot]) -> str:
    """The level of hours announced at another price, against the plan's own prices."""
    prices = [one.import_price for one in usual(slots)]
    if not prices or min(prices) < slot.import_price < max(prices):
        return "mid"
    return "low" if slot.import_price <= min(prices) else "high"


def price_rows(coordinator: TariffCoordinator, now: datetime) -> list[dict[str, Any]]:
    """Each price held from the start of today to the end of tomorrow, rated low, mid or high.

    A price feed is rated against the prices known ahead, at the percentiles set in the options.
    Fixed prices are rated by band.
    """
    data = coordinator.data
    first = _midnight(data, now)
    limit = first + timedelta(hours=PRICE_HOURS)
    percents = percents_of(coordinator.fuel.options)
    points = window_points(data, now, percents) if data.on_a_feed else None
    bands = _band_levels(data, first)
    rows = []
    for slot in data.slots:
        if slot.end <= first or slot.start >= limit:
            continue
        if points is not None:
            level = str(price_level(slot.import_price, points, percents.low, percents.high))
        else:
            level = bands.get(slot.import_band) or _window_level(slot, data.slots)
        rows.append({
            "start": max(slot.start, first).isoformat(),
            "end": min(slot.end, limit).isoformat(),
            "price": float(slot.import_price),
            "export_price": float(slot.export_price),
            "band": slot.import_band,
            "level": level,
        })
    return rows


def powers(coordinator: TariffCoordinator) -> dict[str, float] | None:
    """The power each meter shows, in kW over the last minutes, or None with no import meter.

    A meter that has not risen twice yet has no power to show, so it is left out."""
    accountant = coordinator.accountant
    if accountant is None:
        return None
    found = {}
    for name, option in METERS.items():
        power = accountant.power_kw(option)
        if power is not None:
            found[name] = round(power, 3)
    return found


def best_times(data: TariffData, now: datetime) -> list[dict[str, Any]]:
    """The cheapest start for each job before the end of tomorrow, with its cost and the saving
    against starting now. A job that fits nowhere in the prices held is left out."""
    rows = []
    for name, kwh, hours in JOBS:
        search = WindowSearch(
            duration=timedelta(hours=hours),
            power_kw=Decimal(str(kwh)) / hours,
            earliest_start=now,
            latest_end=end_of_tomorrow(data, now),
        )
        window = find_window(data.slots, search)
        if window is None:
            continue
        rows.append({
            "job": name,
            "kwh": kwh,
            "start": window.start.isoformat(),
            "end": window.end.isoformat(),
            "cost": float(window.cost),
            "saving": None if window.saving is None else float(window.saving),
        })
    return rows


def _best_times(coordinator: TariffCoordinator, now: datetime) -> list[dict[str, Any]]:
    """The best starts, counting solar energy to spare at what selling it would pay."""
    with_solar = job_times(coordinator, JOBS)
    return best_times(coordinator.data, now) if with_solar is None else with_solar


def live_of(coordinator: TariffCoordinator) -> bool:
    """Whether today's energy is known as it is used. True too when there is no meter at all."""
    return coordinator.accountant is None or coordinator.accountant.live


def _today_known(coordinator: TariffCoordinator) -> bool:
    return coordinator.accountant is not None and coordinator.accountant.live


def _cost_today(coordinator: TariffCoordinator) -> float | None:
    figure = cost_window_now(coordinator, 1) if _today_known(coordinator) else None
    return None if figure is None else float(figure.total)


def _saved_today(coordinator: TariffCoordinator) -> float | None:
    """What solar and the battery saved today, with a house meter."""
    figure = saving_window_now(coordinator, 1) if _today_known(coordinator) else None
    return None if figure is None else float(figure.total)


def _cheaper(coordinator: TariffCoordinator) -> dict[str, Any] | None:
    """The plan worth moving to over the range plans are compared over, if there is one."""
    ranker = coordinator.ranker
    ranking = None if ranker is None else ranker.compared
    if ranker is None or ranking is None or not ranking.worth_suggesting:
        return None
    return {
        "plan": ranking.cheapest,
        "saving": ranking.saving,
        "bills": ranker.compared_over,
        "year_ahead": ranking.twelve_months,
    }


def _tab(coordinator: TariffCoordinator) -> tuple[str, str]:
    """The path of this tariff's tab on the bundled dashboard, and its icon."""
    fuel, service = coordinator.fuel, coordinator.service
    if service == SERVICE_CUSTOM:
        icon = str(fuel.data.get(CONF_ICON) or UNIT_ICONS[coordinator.data.definition.unit])
        return fuel.key.replace("_", "-"), icon
    kind = next(tab for tab in TABS if tab.service == service)
    return kind.path, kind.icon


def tile_of(hass: HomeAssistant, coordinator: TariffCoordinator) -> dict[str, Any]:
    """Everything the card needs for one tariff that it cannot read from an entity."""
    data, fuel, now = coordinator.data, coordinator.fuel, dt_util.now()
    options = fuel.options
    path, icon = _tab(coordinator)
    electricity = coordinator.service == SERVICE_ELECTRICITY
    return {
        "key": fuel.key,
        "service": coordinator.service,
        "title": fuel.title,
        "icon": icon,
        "path": path,
        "currency": data.definition.currency,
        "price_unit": price_unit(data.definition),
        "entities": _entities(hass, fuel.key),
        "battery_soc": options.get(CONF_BATTERY_SOC),
        "meters": {name: options[option] for name, option in METERS.items() if options.get(option)},
        "statistics": {
            "import": statistic_id(fuel.store_key, "import"),
            "export": statistic_id(fuel.store_key, "export"),
        },
        "dynamic": data.on_a_feed,
        "out_of_date": None if data.priced_on is None else data.priced_on.isoformat(),
        "prices": price_rows(coordinator, now),
        "powers": powers(coordinator),
        "late": not live_of(coordinator),  # the meter is read from a history that comes later
        "cost_today": _cost_today(coordinator),
        "best_times": _best_times(coordinator, now) if electricity else [],
        "solar": solar_answer(coordinator),
        "offers": rows_ahead(coordinator, now),
        "saved_today": _saved_today(coordinator),
        "cheaper": _cheaper(coordinator),
    }


async def dashboard_url(hass: HomeAssistant) -> str | None:
    """The address of the first dashboard that shows the bundled strategy, or None with none."""
    lovelace = hass.data.get("lovelace")
    dashboards = getattr(lovelace, "dashboards", None)
    if not isinstance(dashboards, dict):
        return None  # Lovelace is not set up, or keeps its dashboards another way
    for url_path, dashboard in dashboards.items():
        if url_path is None:
            continue
        if await _shows_strategy(dashboard):
            return f"/{url_path}"
    return None


async def _shows_strategy(dashboard: Any) -> bool:
    try:
        config = await dashboard.async_load(False)
    except Exception as err:  # noqa: BLE001 - Lovelace raises its own errors for a bad dashboard
        _LOGGER.debug("A dashboard could not be read, so it is not the bundled one: %s", err)
        return False
    strategy = config.get("strategy") if isinstance(config, dict) else None
    return isinstance(strategy, dict) and strategy.get("type") == STRATEGY


async def build_tiles(hass: HomeAssistant) -> dict[str, Any]:
    """A tile for each tariff added, electricity first, and where the bundled dashboard is."""
    order = [tab.service for tab in TABS]
    coordinators = [
        coordinator
        for entry in hass.config_entries.async_loaded_entries(DOMAIN)
        for coordinator in entry.runtime_data.values()
        if coordinator.data is not None
    ]
    coordinators.sort(key=lambda c: order.index(c.service))
    tiles = []
    for coordinator in coordinators:
        tile = tile_of(hass, coordinator)
        if coordinator.service == SERVICE_ELECTRICITY:  # what the picture of the home draws
            tile["drawn"] = await pictured(hass)
            tile["power_sensors"] = await live_power(hass, coordinator)
        tiles.append(tile)
    return {"dashboard": await dashboard_url(hass), "tiles": tiles}


def register_command(hass: HomeAssistant) -> None:
    """Add the websocket command the card asks."""
    import voluptuous as vol  # noqa: PLC0415
    from homeassistant.components import websocket_api  # noqa: PLC0415
    from homeassistant.components.websocket_api.connection import (  # noqa: PLC0415
        ActiveConnection,
    )
    from homeassistant.components.websocket_api.decorators import (  # noqa: PLC0415
        async_response,
        websocket_command,
    )

    schema: dict[Any, Any] = {vol.Required("type"): WS_TYPE}

    @websocket_command(schema)
    @async_response
    async def ws_tiles(
        hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
    ) -> None:
        connection.send_result(msg["id"], await build_tiles(hass))

    websocket_api.async_register_command(hass, ws_tiles)
