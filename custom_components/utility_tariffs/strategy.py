"""Serves the bill dashboard as a Lovelace strategy, so adding it needs no YAML and no renaming.

A dashboard whose whole configuration is

    strategy:
      type: custom:utility-tariffs

asks this integration for its cards each time it opens. The cards use the entity ids this install
really has. The strategy is also listed under Community dashboards when a dashboard is added.

The browser loads a small script from this integration. It reaches the page in two ways, so a
page served before the integration was ready still has it: Home Assistant adds it to every page,
and it is kept as a Lovelace resource, which the page reads over the websocket on each load.
Where the resource list is written by hand (YAML mode) nothing is added to it.

The same script loads the tariff tile card (`tile.py`, `frontend/utility-tariffs-tile.js`) and the
card the dashboard is drawn with (`board.py`, `frontend/utility-tariffs-dashboard.js`) with
its picture (`frontend/utility-tariffs-power.js`) and what it says of each kind of device
(`frontend/utility-tariffs-devices.js`) and of the year ahead (`frontend/utility-tariffs-year.js`),
so a page that has the one has the others. Their words in each language are the files in
`frontend/words/`.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from .bill_date_commands import register_commands as register_bill_date_commands
from .board import register_commands as register_board_commands
from .budget_commands import register_commands as register_budget_commands
from .const import DOMAIN
from .dashboard import build_dashboard
from .device_commands import register_commands as register_device_commands
from .tile import register_command as register_tile_command
from .use_commands import register_commands as register_use_commands
from .year_commands import register_commands as register_year_commands

if TYPE_CHECKING:
    from homeassistant.components.websocket_api.connection import ActiveConnection
    from homeassistant.helpers.http import HomeAssistantView

_LOGGER = logging.getLogger(__name__)

WS_TYPE = f"{DOMAIN}/dashboard"
STRATEGY_TYPE = "custom:utility-tariffs"
SCRIPT_PATH = f"/{DOMAIN}/utility-tariffs-strategy.js"
SCRIPT_FILE = Path(__file__).parent / "frontend" / "utility-tariffs-strategy.js"
TILE_PATH = f"/{DOMAIN}/utility-tariffs-tile.js"
TILE_FILE = Path(__file__).parent / "frontend" / "utility-tariffs-tile.js"
POWER_PATH = f"/{DOMAIN}/utility-tariffs-power.js"
POWER_FILE = Path(__file__).parent / "frontend" / "utility-tariffs-power.js"
DEVICES_PATH = f"/{DOMAIN}/utility-tariffs-devices.js"
DEVICES_FILE = Path(__file__).parent / "frontend" / "utility-tariffs-devices.js"
USES_PATH = f"/{DOMAIN}/utility-tariffs-uses.js"
USES_FILE = Path(__file__).parent / "frontend" / "utility-tariffs-uses.js"
SOLAR_PATH = f"/{DOMAIN}/utility-tariffs-solar.js"
SOLAR_FILE = Path(__file__).parent / "frontend" / "utility-tariffs-solar.js"
YEAR_PATH = f"/{DOMAIN}/utility-tariffs-year.js"
YEAR_FILE = Path(__file__).parent / "frontend" / "utility-tariffs-year.js"
BOARD_PATH = f"/{DOMAIN}/utility-tariffs-dashboard.js"
BOARD_FILE = Path(__file__).parent / "frontend" / "utility-tariffs-dashboard.js"
WORDS_PATH = f"/{DOMAIN}/words"
WORDS_FOLDER = Path(__file__).parent / "frontend" / "words"
WORD_LANGUAGES = ("da", "de", "es", "fr", "ga", "it", "nl", "pl", "pt")  # English is in the script
_REGISTERED_KEY = f"{DOMAIN}_strategy_registered"


def script_url(version: str) -> str:
    """The address the page loads the script from. The version keeps an old copy out."""
    return f"{SCRIPT_PATH}?v={version}"


async def async_register_strategy(hass: HomeAssistant) -> None:
    """Add the websocket command and serve the script. Safe to call more than once."""
    if hass.data.get(_REGISTERED_KEY):
        return
    hass.data[_REGISTERED_KEY] = True
    version = str((await async_get_integration(hass, DOMAIN)).version)
    _register_command(hass)
    register_tile_command(hass)
    register_board_commands(hass)
    register_bill_date_commands(hass)
    register_device_commands(hass)
    register_use_commands(hass)
    register_year_commands(hass)
    register_budget_commands(hass)
    if getattr(hass, "http", None) is None:
        return
    try:
        for path, file, label in _served():
            hass.http.register_view(_script_view(path, file, label))
    except RuntimeError as err:
        _LOGGER.warning("Could not serve the dashboard script: %s", err)
        return
    if "frontend_extra_module_url" in hass.data:
        from homeassistant.components import frontend  # noqa: PLC0415

        frontend.add_extra_js_url(hass, script_url(version))
    await async_sync_resource(hass, version)


def _served() -> list[tuple[str, Path, str]]:
    """Every file the page loads: its address, where it is and a name for the route."""
    words = [
        (f"{WORDS_PATH}/{language}.json", WORDS_FOLDER / f"{language}.json", f"words_{language}")
        for language in WORD_LANGUAGES
    ]
    return [
        (SCRIPT_PATH, SCRIPT_FILE, "strategy_script"),
        (TILE_PATH, TILE_FILE, "tile_script"),
        (POWER_PATH, POWER_FILE, "power_script"),
        (DEVICES_PATH, DEVICES_FILE, "devices_script"),
        (USES_PATH, USES_FILE, "uses_script"),
        (SOLAR_PATH, SOLAR_FILE, "solar_script"),
        (YEAR_PATH, YEAR_FILE, "year_script"),
        (BOARD_PATH, BOARD_FILE, "dashboard_script"),
        *words,
    ]


def _register_command(hass: HomeAssistant) -> None:
    import voluptuous as vol  # noqa: PLC0415
    from homeassistant.components import websocket_api  # noqa: PLC0415
    from homeassistant.components.websocket_api.decorators import (  # noqa: PLC0415
        async_response,
        websocket_command,
    )

    schema: dict[Any, Any] = {
        vol.Required("type"): WS_TYPE,
        vol.Optional("dark"): bool,
        vol.Optional("look"): str,  # a script from before the dashboard card sends none
    }

    @websocket_command(schema)
    @async_response
    async def ws_dashboard(
        hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
    ) -> None:
        config = await build_dashboard(hass, dark=msg.get("dark"), look=msg.get("look"))
        if config is None:
            connection.send_error(msg["id"], "not_found", "Utility Tariffs is not set up")
            return
        connection.send_result(msg["id"], config)

    websocket_api.async_register_command(hass, ws_dashboard)


def _script_view(path: str, file: Path, label: str) -> HomeAssistantView:
    from aiohttp import web  # noqa: PLC0415
    from homeassistant.helpers.http import HomeAssistantView  # noqa: PLC0415

    class ScriptView(HomeAssistantView):
        """One of the scripts. The browser checks its copy on each load."""

        url = path
        name = f"{DOMAIN}:{label}"
        requires_auth = False

        async def get(self, request: web.Request) -> web.StreamResponse:
            return web.FileResponse(file, headers={"Cache-Control": "no-cache"})

    return ScriptView()


def _resources(hass: HomeAssistant) -> Any:
    """The stored Lovelace resources, or None in YAML mode or before Lovelace is set up."""
    data = hass.data.get("lovelace")
    resources = (
        data.get("resources") if isinstance(data, dict) else getattr(data, "resources", None)
    )
    needed = ("async_get_info", "async_items", "async_create_item", "async_delete_item")
    if resources is None or not all(callable(getattr(resources, n, None)) for n in needed):
        return None
    return resources


async def async_sync_resource(hass: HomeAssistant, version: str) -> None:
    """Keep one Lovelace resource for the script, at this version's address."""
    resources = _resources(hass)
    if resources is None:
        return
    url = script_url(version)
    try:
        await resources.async_get_info()
        mine = _mine(resources)
        current = next((item for item in mine if item.get("url") == url), None)
        for item in mine:
            if item is not current:
                await resources.async_delete_item(item["id"])
        if current is None:
            await resources.async_create_item({"res_type": "module", "url": url})
    except Exception as err:  # noqa: BLE001 - the page still loads the script without the resource
        _LOGGER.warning("Could not keep the dashboard script in the Lovelace resources: %s", err)


async def async_remove_resource(hass: HomeAssistant) -> None:
    """Take the script out of the Lovelace resources, when the last config entry is removed."""
    resources = _resources(hass)
    if resources is None:
        return
    try:
        await resources.async_get_info()
        for item in _mine(resources):
            await resources.async_delete_item(item["id"])
    except Exception as err:  # noqa: BLE001 - a leftover resource only fails to load
        _LOGGER.warning("Could not remove the dashboard script from the resources: %s", err)


def _mine(resources: Any) -> list[dict[str, Any]]:
    """The resources that point at this integration's script, whatever their version."""
    return [
        item
        for item in resources.async_items() or []
        if str(item.get("url", "")).split("?", 1)[0] == SCRIPT_PATH
    ]
