"""
store_access.py - reads the maintained tariff store for the screens and the update timer.

The store client (`utility_tariffs_lib.tariffstore.AsyncStore`) is async and takes the web session
it reads through, so nothing here blocks the event loop and no thread is involved:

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
import logging
import shutil
import weakref
from collections.abc import Awaitable, Callable, Iterable
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, Any, Self, TypeVar

from utility_tariffs_lib.tariff import TariffDefinition, parse_definition
from utility_tariffs_lib.tariffstore import (
    AsyncFolderCache,
    AsyncPriceStore,
    AsyncStore,
    StoreError,
    session_reader,
)
from utility_tariffs_lib.tariffstore.schema import vat_on

from .service_access import ServiceLink, reader_through

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from utility_tariffs_lib.tariffstore.core import Calendar

_LOG = logging.getLogger(__name__)
_T = TypeVar("_T")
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


class TariffStoreAccess:
    """The store as the screens use it: awaitable calls that never block the event loop."""

    def __init__(
        self,
        hass: HomeAssistant,
        store: AsyncStore,
        folder: Path | None = None,
        cache: AsyncFolderCache | None = None,
    ) -> None:
        self._hass = hass
        self._store = store
        self._folder = folder
        self._cache = cache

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

    async def async_trim_cache(self) -> int:
        """Delete the oldest files nobody has needed for a month once the folder is over its limit.
        Returns the bytes freed. A deleted file is read again if it is asked for."""
        if self._cache is None:
            return 0
        async with _lock_of(self._hass):
            return await self._cache.trim()

    @property
    def offline(self) -> bool:
        """True when the last read was answered from the cache because the store was unreachable."""
        return self._store.offline

    async def _run(self, call: Callable[[], Awaitable[_T]]) -> _T:
        async with _lock_of(self._hass):
            return await call()

    async def async_refresh(self) -> None:
        """Read the countries index again on the next call, whatever its age."""
        self._store.refresh()

    async def async_clear_cache(self) -> None:
        """Delete every saved file, and read the store afresh on the next call."""
        async with _lock_of(self._hass):
            await self._hass.async_add_executor_job(_empty_folder, self._folder)
            self._store.refresh()

    async def async_countries(self) -> dict[str, dict[str, Any]]:
        return await self._run(self._store.countries)

    async def async_country_values(self, country: str, on: date) -> tuple[str, str | None]:
        """The currency of a country and its VAT rate in percent on *on*, None when none applies."""
        block = await self._run(lambda: self._store.country(country))
        return str(block["currency"]), vat_on(block, on.isoformat())

    async def async_providers(self, country: str) -> dict[str, str]:
        return await self._run(lambda: self._store.providers(country))

    async def async_tariffs(  # noqa: PLR0913
        self,
        country: str,
        provider: str,
        on: date,
        component: str | None = None,
        region: str | None = None,
    ) -> dict[str, str]:
        """The tariffs in force on a day. A `component` ("network" or "supply") keeps those only,
        and a `region` (ISO 3166-2) keeps those sold there and those sold everywhere."""
        return await self._run(
            lambda: self._store.tariffs(
                country, provider, on=on, component=component, region=region
            )
        )

    async def async_export_tariffs(self, country: str, on: date) -> dict[str, str]:
        """The export tariffs in force on a day, as `provider/tariff` to a readable name."""
        found: dict[str, str] = {}
        for provider, provider_name in (await self.async_providers(country)).items():
            sold = await self._export_tariffs_of(country, provider, on)
            for tariff, name in sold.items():
                found[f"{provider}/{tariff}"] = f"{provider_name} \u2013 {name}"
        return found

    async def _export_tariffs_of(self, country: str, provider: str, on: date) -> dict[str, str]:
        return await self._run(
            lambda: self._store.tariffs(country, provider, direction="export", on=on)
        )

    async def async_regions(self, country: str) -> dict[str, str]:
        """The regions plans are sold by in a country, as code to name. Empty when it has none."""
        block = await self._run(lambda: self._store.country(country))
        return {code: str(row["name"]) for code, row in block.get("regions", {}).items()}

    async def async_area_for_region(  # noqa: PLR0913
        self, country: str, provider: str, tariff: str, on: date, region: str | None
    ) -> str | None:
        """The area key whose row names the region, or None when no row does."""
        return await self._run(
            lambda: self._store.area_for_region(country, provider, tariff, on, region)
        )

    async def async_areas(
        self, country: str, provider: str, tariff: str, on: date
    ) -> dict[str, str]:
        return await self._run(lambda: self._store.areas(country, provider, tariff, on))

    async def async_tariff_state(
        self, country: str, provider: str, tariff: str, on: date
    ) -> str:
        """Where a tariff stands in the store's index on a day.

        "current" when a revision is in force, "ended" when the store lists it but no revision is
        in force (it was withdrawn or ran out), "withdrawn" when the store no longer lists it.
        A store that cannot be read raises StoreError, so an unreachable store is not "withdrawn".
        """
        await self._run(self._store.countries)
        try:
            listed = await self._run(
                lambda: self._store.tariffs(country, provider, on=None)
            )
        except StoreError:  # the provider itself is gone
            return "withdrawn"
        if tariff not in listed:
            return "withdrawn"
        in_force = await self._run(lambda: self._store.tariffs(country, provider, on=on))
        return "current" if tariff in in_force else "ended"

    async def async_revision_rows(
        self, country: str, provider: str, tariff: str
    ) -> dict[str, dict[str, Any]]:
        """The index's row for each revision of a tariff, by number: dates, checksum and, for a
        correction, `corrects` and `superseded_by`."""
        block = await self._run(lambda: self._store.country(country))
        return dict(block["providers"][provider]["tariffs"][tariff]["revisions"])

    async def async_replaced_by(
        self, country: str, provider: str, tariff: str
    ) -> tuple[str, str] | None:
        """(provider, tariff) the store names as the plan that took over, or None."""
        block = await self._run(lambda: self._store.country(country))
        target = block["providers"][provider]["tariffs"][tariff].get("replaced_by")
        found, _, name = (target or "").partition("/")
        return (found, name) if name else None

    async def async_is_holiday(
        self, country: str, region: str | None = None
    ) -> Callable[[date], bool]:
        """Whether a day is a public holiday there. Raises StoreError when none are held."""
        return await self._run(lambda: self._store.is_holiday(country, region))

    async def async_calendar(self, country: str, region: str | None = None) -> Calendar:
        """The country's public holidays and announced event lists as one callable for the engine.

        Pass it where `async_is_holiday`'s answer goes: it answers a holiday question the same way
        and has `in_event`, which a band that follows announced events needs. It does not refuse a
        country that holds no holidays until a holiday is asked about."""
        return await self._run(lambda: self._store.calendar(country, region))

    async def async_event_cover(
        self, country: str, names: Iterable[str]
    ) -> dict[str, tuple[date, date]]:
        """The first and last day each named event list is complete for.

        A list the country does not hold is left out."""
        block = await self._run(lambda: self._store.country(country))
        held = block.get("events", {})
        return {
            name: (date.fromisoformat(held[name]["from"]), date.fromisoformat(held[name]["to"]))
            for name in names
            if name in held
        }

    async def async_revision_starts(  # noqa: PLR0913
        self, country: str, provider: str, tariff: str, on: date, until: date
    ) -> list[tuple[date, int]]:
        """(first day, revision) of each revision that starts after *on*, up to *until*."""
        return await self._run(
            lambda: self._store.revision_starts(country, provider, tariff, on, until)
        )

    async def async_definition(  # noqa: PLR0913
        self,
        country: str,
        provider: str,
        tariff: str,
        on: date,
        area: str = "all",
        export: str | None = None,
    ) -> TariffDefinition:
        """The checked, parsed definition of one area of a tariff on a day.

        A named export tariff with no prices for the day leaves the plan's own pairing."""

        async def read(sells: str | None) -> Any:
            return await self._run(
                lambda: self._store.definition(
                    country, provider, tariff, on, area=area, export=sells
                )
            )

        try:
            document = await read(export)
        except StoreError:
            if export is None:
                raise
            document = await read(None)
            _LOG.warning("The export tariff %s could not be read for %s", export, on)
        return parse_definition(document)


class PriceStoreAccess:
    """The dynamic prices as the coordinator uses them, read one call at a time."""

    def __init__(
        self, hass: HomeAssistant, store: AsyncPriceStore, folder: Path | None = None
    ) -> None:
        self._hass = hass
        self._store = store
        self._folder = folder

    @classmethod
    def for_home_assistant(cls, hass: HomeAssistant, base_url: str, cache_folder: str) -> Self:
        folder = Path(hass.config.path(".storage", cache_folder))
        store = AsyncPriceStore(_reader(hass, base_url), AsyncFolderCache(folder))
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
