"""
store_access.py - reads the maintained tariff store for the screens and the update timer.

The library answers every question (`utility_tariffs_lib.tariffaccess.TariffAccess`). This module
gives it what Home Assistant holds, and nothing here blocks the event loop:

- Files are fetched through Home Assistant's shared web session, so the host's proxy and
  certificate settings apply.
- What was read is kept in a folder under `.storage`, named by the caller, so a tariff in use is
  downloaded once and can be read again with no network. The folder's file work runs in a worker
  thread inside the cache.
- Calls take turns, one at a time per install, because the daily update check, the plan ranking
  and a setup screen can ask for the same file together and share one cache folder.

Only static file paths are requested from the store, and nothing about the install, its place or
its usage is sent there. The service (`service_access.py`) is asked first when one is set.
Home Assistant imports are lazy, so the unit tests do not need them.
"""

from __future__ import annotations

import asyncio
import shutil
import weakref
from collections.abc import Awaitable, Callable
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, Any, Self

from utility_tariffs_lib.tariffaccess import TariffAccess
from utility_tariffs_lib.tariffstore import (
    AsyncFolderCache,
    AsyncPriceStore,
    AsyncStore,
    StoreError,
    afallback,
    session_reader,
)

from .service_access import ServiceLink, reader_through

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from utility_tariffs_lib.tariff import TariffDefinition

REQUEST_TIMEOUT_S = 30


def _home_assistant_session(hass: HomeAssistant) -> Any:
    from homeassistant.helpers.aiohttp_client import async_get_clientsession

    return async_get_clientsession(hass)


def _reader(
    hass: HomeAssistant,
    base_url: str,
    get_session: Callable[[HomeAssistant], Any] | None = None,
) -> Callable[[str], Awaitable[bytes]]:
    """A reader that fetches through Home Assistant's web session. Raises ValueError unless the
    store is https. A failed request is an OSError to the client, which answers from its cache."""
    from aiohttp import ClientError

    session = (get_session or _home_assistant_session)(hass)
    return session_reader(session, base_url, timeout=REQUEST_TIMEOUT_S, errors=(ClientError,))


def _empty_folder(folder: Path | None) -> None:
    """Delete what the cache holds. The cache makes its folder again on the next write."""
    if folder is not None and folder.exists():
        shutil.rmtree(folder)


_LOCKS: weakref.WeakKeyDictionary[Any, asyncio.Lock] = weakref.WeakKeyDictionary()


def _lock_of(hass: Any) -> asyncio.Lock:
    if hass not in _LOCKS:
        _LOCKS[hass] = asyncio.Lock()
    return _LOCKS[hass]


class TariffStoreAccess(TariffAccess):
    """The library's store access with Home Assistant's web session, folder and lock."""

    def __init__(
        self,
        hass: HomeAssistant,
        store: AsyncStore,
        folder: Path | None = None,
        cache: AsyncFolderCache | None = None,
    ) -> None:
        super().__init__(store, _lock_of(hass), cache)
        self._hass = hass
        self._folder = folder

    @classmethod
    def for_home_assistant(  # noqa: PLR0913
        cls,
        hass: HomeAssistant,
        base_url: str,
        cache_folder: str,
        service: ServiceLink | None = None,
        service_name: str = "electricity",
    ) -> Self:
        """The store at *base_url*, cached in a folder of that name under `.storage`.

        With a *service* link, files are asked of the service first and of the store when the
        service cannot give them. *service_name* is the store's folder, such as `electricity`."""
        folder = Path(hass.config.path(".storage", cache_folder))
        read = _reader(hass, base_url)
        if service is not None:
            read = reader_through(hass, service, service_name, read)
        cache = AsyncFolderCache(folder)
        return cls(hass, AsyncStore(read, cache), folder, cache)

    async def async_clear_cache(self) -> None:
        """Delete every saved file, and read the store afresh on the next call."""
        await self.async_run(
            lambda: self._hass.async_add_executor_job(_empty_folder, self._folder)
        )
        self.store.refresh()

    async def async_definition(  # noqa: PLR0913
        self,
        country: str,
        provider: str,
        tariff: str,
        on: date,
        area: str = "all",
        export: str | None = None,
        *,
        export_may_lack: bool = True,
    ) -> TariffDefinition:
        """A plan on a day. An export tariff with no prices that day leaves the plan's own."""
        return await super().async_definition(
            country, provider, tariff, on, area, export, export_may_lack=export_may_lack
        )


class PriceStoreAccess:
    """The dynamic prices as the coordinator uses them, read one call at a time."""

    def __init__(
        self, hass: HomeAssistant, store: AsyncPriceStore, folder: Path | None = None
    ) -> None:
        self._hass = hass
        self._store = store
        self._folder = folder

    @classmethod
    def for_home_assistant(
        cls, hass: HomeAssistant, base_url: str, cache_folder: str, copy_url: str = ""
    ) -> Self:
        """The prices at *base_url*, cached in a folder of that name under `.storage`.

        *copy_url* is a second place with the same files, asked for a file the first cannot give.
        It comes second because it is filled from the first, so it can be a little behind."""
        folder = Path(hass.config.path(".storage", cache_folder))
        read = _reader(hass, base_url)
        if copy_url:
            read = afallback(read, _reader(hass, copy_url))
        store = AsyncPriceStore(read, AsyncFolderCache(folder))
        return cls(hass, store, folder)

    async def async_clear_cache(self) -> None:
        """Delete every saved price day. They are fetched again on the next read."""
        async with _lock_of(self._hass):
            await self._hass.async_add_executor_job(_empty_folder, self._folder)

    async def async_days(  # noqa: PLR0913
        self, country: str, feed: str, area: str, first: date, last: date
    ) -> tuple[list[dict[str, Any]], list[date]]:
        """(day files held, days missing) from *first* to *last*."""
        async with _lock_of(self._hass):
            return await self._store.days(country, feed, area, first, last)


__all__ = ["PriceStoreAccess", "StoreError", "TariffStoreAccess"]
