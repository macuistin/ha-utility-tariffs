"""Serves the bill dashboard as a Lovelace strategy, so adding it needs no YAML and no renaming.

A dashboard whose whole configuration is

    strategy:
      type: custom:utility-tariffs

asks this integration for its cards each time it opens. The cards use the entity ids this install
really has. The strategy is also listed under Community dashboards when a dashboard is added.

The browser loads a small script from this integration. `utility_ha_lib.loading` puts it on the
page and keeps its Lovelace resource.

The same script loads the tariff tile card (`tile.py`, `frontend/utility-tariffs-tile.js`) and the
card the dashboard is drawn with (`board.py`, `frontend/utility-tariffs-dashboard.js`) with
its picture (`frontend/utility-tariffs-power.js`) and what it says of each kind of device
(`frontend/utility-tariffs-devices.js`) and of the year ahead (`frontend/utility-tariffs-year.js`),
so a page that has the one has the others. Their words in each language are the files in
`frontend/words/`.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration
from utility_ha_lib import loading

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
    return _script(version).url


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
    await loading.async_load(hass, _script(version), _served())


def _served() -> list[loading.Served]:
    """Every file the page loads."""
    words = [
        (f"{WORDS_PATH}/{language}.json", WORDS_FOLDER / f"{language}.json", f"words_{language}")
        for language in WORD_LANGUAGES
    ]
    files = [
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
    return [loading.Served(path, file, f"{DOMAIN}:{label}") for path, file, label in files]


def _script(version: str) -> loading.Script:
    return loading.Script(SCRIPT_PATH, version)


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


async def async_sync_resource(hass: HomeAssistant, version: str) -> None:
    """Keep one Lovelace resource for the script, at this version's address."""
    await loading.async_sync_resource(hass, _script(version))


async def async_remove_resource(hass: HomeAssistant) -> None:
    """Take the script out of the Lovelace resources, when the last config entry is removed."""
    await loading.async_remove_resource(hass, SCRIPT_PATH)
