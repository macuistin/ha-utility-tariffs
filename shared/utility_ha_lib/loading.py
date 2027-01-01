"""Puts an integration's dashboard scripts on the page.

The script reaches the browser in two ways, so a page served before the integration was ready
still has it: Home Assistant adds it to every page, and it is kept as a Lovelace resource, which
the page reads over the websocket on each load. Where the resource list is written by hand (YAML
mode) nothing is added to it.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.http import HomeAssistantView

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class Served:
    """One file a page loads."""

    path: str  # its address
    file: Path
    name: str  # of the route, unique in Home Assistant


@dataclass(frozen=True)
class Script:
    """The script an integration puts on every page. The version keeps an old copy out."""

    path: str
    version: str

    @property
    def url(self) -> str:
        return f"{self.path}?v={self.version}"


async def async_load(hass: HomeAssistant, script: Script, files: Sequence[Served]) -> None:
    """Serve *files* and put *script* on the page. Call it once for each Home Assistant."""
    if getattr(hass, "http", None) is None:
        return
    try:
        for served in files:
            hass.http.register_view(_view(served))
    except RuntimeError as err:
        _LOGGER.warning("Could not serve %s: %s", script.path, err)
        return
    if "frontend_extra_module_url" in hass.data:
        from homeassistant.components import frontend  # noqa: PLC0415

        frontend.add_extra_js_url(hass, script.url)
    await async_sync_resource(hass, script)


def _view(served: Served) -> HomeAssistantView:
    from aiohttp import web  # noqa: PLC0415
    from homeassistant.helpers.http import HomeAssistantView  # noqa: PLC0415

    class ScriptView(HomeAssistantView):
        """One of the files. The browser checks its copy on each load."""

        url = served.path
        name = served.name
        requires_auth = False

        async def get(self, request: web.Request) -> web.StreamResponse:
            return web.FileResponse(served.file, headers={"Cache-Control": "no-cache"})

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


async def async_sync_resource(hass: HomeAssistant, script: Script) -> None:
    """Keep one Lovelace resource for the script, at this version's address."""
    resources = _resources(hass)
    if resources is None:
        return
    try:
        await resources.async_get_info()
        mine = _mine(resources, script.path)
        current = next((item for item in mine if item.get("url") == script.url), None)
        for item in mine:
            if item is not current:
                await resources.async_delete_item(item["id"])
        if current is None:
            await resources.async_create_item({"res_type": "module", "url": script.url})
    except Exception as err:  # noqa: BLE001 - the page still loads the script without the resource
        _LOGGER.warning("Could not keep %s in the Lovelace resources: %s", script.path, err)


async def async_remove_resource(hass: HomeAssistant, path: str) -> None:
    """Take the script at *path* out of the Lovelace resources, whatever its version."""
    resources = _resources(hass)
    if resources is None:
        return
    try:
        await resources.async_get_info()
        for item in _mine(resources, path):
            await resources.async_delete_item(item["id"])
    except Exception as err:  # noqa: BLE001 - a leftover resource only fails to load
        _LOGGER.warning("Could not remove %s from the resources: %s", path, err)


def _mine(resources: Any, path: str) -> list[dict[str, Any]]:
    return [
        item
        for item in resources.async_items() or []
        if str(item.get("url", "")).split("?", 1)[0] == path
    ]
