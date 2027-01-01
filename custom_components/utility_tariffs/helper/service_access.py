"""
service_access.py - reads tariff files through the service in front of the store, when there is one.

The service hands out the files encrypted and one key for each file you ask for. The library's
`AsyncServiceReader` does the asking and the opening. This module gives it what Home Assistant
holds: the web session, the anonymous id of this install and the versions to send. A file the
service cannot give is read from the store as before, so a service that is down changes nothing.

No domain or constant of the integration lives here: the addresses are arguments. Home Assistant
imports are lazy, so the unit tests do not need them.
"""

from __future__ import annotations

import asyncio
import weakref
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version
from typing import TYPE_CHECKING, Any

from utility_tariffs_lib.tariffstore import (
    AsyncServiceReader,
    Endpoints,
    Who,
    afallback,
    install_id,
    refresh_delay,
)

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from homeassistant.core import HomeAssistant

REQUEST_TIMEOUT_S = 30
_WHO: weakref.WeakKeyDictionary[Any, Who] = weakref.WeakKeyDictionary()


@dataclass(frozen=True)
class ServiceLink:
    """The service this install reads through: where it is and who is asking."""

    endpoints: Endpoints
    who: Who


def library_version() -> str:
    try:
        return version("utility-tariffs-lib")
    except PackageNotFoundError:  # pragma: no cover - the library is a requirement
        return "unknown"


async def async_prepare(hass: HomeAssistant, integration: str, app_key: str = "") -> Who:
    """Work out who is asking, once. Call it before the first read: it needs the instance id.
    `app_key` names the app to the service, and is public."""
    from homeassistant.helpers import instance_id

    if hass not in _WHO:
        _WHO[hass] = Who(
            install=install_id(await instance_id.async_get(hass)),
            # Reading a package's version reads folders, so it is not done on the event loop.
            lib=await hass.async_add_executor_job(library_version),
            integration=integration,
            key=app_key,
        )
    return _WHO[hass]


def link_for(hass: HomeAssistant, service_url: str, files_url: str) -> ServiceLink | None:
    """The link to the service, or None when no address is set or `async_prepare` has not run."""
    who = _WHO.get(hass)
    if not (service_url and files_url and who):
        return None
    return ServiceLink(Endpoints(service=service_url, files=files_url), who)


def refresh_delay_for(hass: HomeAssistant, window: float = 3600.0) -> float:
    """Seconds to wait before this install's daily read, so installs do not all arrive together.
    Zero when no service is used."""
    who = _WHO.get(hass)
    return refresh_delay(who.install, window) if who else 0.0


def _fetcher(hass: HomeAssistant) -> Callable[[str, dict[str, str]], Awaitable[bytes]]:
    from aiohttp import ClientError
    from homeassistant.helpers.aiohttp_client import async_get_clientsession

    session = async_get_clientsession(hass)

    async def fetch(url: str, headers: dict[str, str]) -> bytes:
        try:
            async with asyncio.timeout(REQUEST_TIMEOUT_S):
                async with session.get(url, headers=headers) as reply:
                    reply.raise_for_status()
                    body: bytes = await reply.read()
                    return body
        except ClientError as error:
            raise OSError(str(error)) from error

    return fetch


def reader_through(
    hass: HomeAssistant,
    link: ServiceLink,
    service: str,
    store_reader: Callable[[str], Awaitable[bytes]],
) -> Callable[[str], Awaitable[bytes]]:
    """The service first, and the store behind it for whatever the service cannot give."""
    through = AsyncServiceReader(link.endpoints, link.who, _fetcher(hass), service=service)
    return afallback(through, store_reader)


__all__ = [
    "ServiceLink",
    "async_prepare",
    "library_version",
    "link_for",
    "reader_through",
    "refresh_delay_for",
]
