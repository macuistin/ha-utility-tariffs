"""Fixtures: a real Home Assistant, and a tariff store built on disk instead of the network."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from homeassistant.core import HomeAssistant
from utility_tariffs_lib.tariffstore import (
    AsyncFolderCache,
    AsyncMemoryCache,
    AsyncStore,
    folder_reader,
)

import custom_components.utility_tariffs as integration
from custom_components.utility_tariffs import coordinator, plan_steps, store
from custom_components.utility_tariffs.helper.store_access import TariffStoreAccess
from tests.helpers import async_reader
from tests.support.building import build_store
from tests.support.fixtures import flat, tariff, write_store


@pytest.fixture(autouse=True)
def _enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Let Home Assistant load `custom_components/utility_tariffs`."""


@pytest.fixture(autouse=True)
def _no_live_service(monkeypatch: pytest.MonkeyPatch) -> None:
    """No test asks the maintained service: with no address the integration reads the store alone."""
    for module in (integration, store):
        monkeypatch.setattr(module, "SERVICE_URL", "")
        monkeypatch.setattr(module, "SERVICE_FILES_URL", "")


@pytest.fixture
def use_store(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Callable[[Callable[[str], bytes] | None], Path]:
    """Point the integration at a small built store. Pass a reader to replace how it is read."""
    folder = write_store(tmp_path, {"p/plan/1.json": tariff(), "p/flat/1.json": flat()})
    build_store(folder)

    def use(reader: Callable[[str], bytes] | None = None) -> Path:
        store = AsyncStore(
            async_reader(reader or folder_reader(folder)), AsyncFolderCache(tmp_path / "cache")
        )
        access = TariffStoreAccess(hass, store, tmp_path / "cache")
        monkeypatch.setattr(plan_steps, "store_access", lambda _hass, _service="electricity": access)
        monkeypatch.setattr(coordinator, "store_access", lambda _hass, _service="electricity": access)
        return folder

    use()
    return use


@pytest.fixture
def stores(hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> list[str]:
    """An electricity store and a gas store at different prices. Lists the services asked for."""
    asked: list[str] = []
    accesses = {}
    for service, price in (("electricity", "0.25"), ("gas", "0.07")):
        # A gas tariff file says so, and the library only accepts that from the release that added gas.
        extra = {"service": "gas"} if service == "gas" else {}
        folder = write_store(tmp_path / service, {"p/flat/1.json": flat(price, **extra)})
        build_store(folder)
        store = AsyncStore(async_reader(folder_reader(folder)), AsyncMemoryCache())
        accesses[service] = TariffStoreAccess(hass, store)

    def access(_hass: HomeAssistant, service: str = "electricity") -> TariffStoreAccess:
        asked.append(service)
        return accesses[service]

    monkeypatch.setattr(plan_steps, "store_access", access)
    monkeypatch.setattr(coordinator, "store_access", access)
    return asked
