"""Reading tariff files through the service: who is asking, what is sent, and the way back.

The service hands out encrypted files and a key for each. The tests stand in for it with a small
fake that seals a built store, so a read goes the whole way: index, key, file, open.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import threading
import time
from collections.abc import Callable
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import async_fire_time_changed
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker
from utility_tariffs_lib.tariffstore import AsyncFolderCache, Endpoints, Who, folder_reader

from custom_components.utility_tariffs import coordinator, lifecycle
from custom_components.utility_tariffs.const import SERVICE_APP_KEY
from custom_components.utility_tariffs.helper import service_access, store_access
from custom_components.utility_tariffs.helper.service_access import ServiceLink
from custom_components.utility_tariffs.helper.store_access import TariffStoreAccess
from tests.helpers import async_reader
from tests.support.building import build_store
from tests.support.fixtures import flat, tariff, write_store
from tests.support.fuel import DATA, setup_fuel

AT = Endpoints(service="https://service.example", files="https://files.example")
MASTER = bytes(range(32))
DAY = date(2026, 11, 12)


def _seal(plain: bytes) -> tuple[bytes, bytes, bytes]:
    """(file id, key, encrypted file) in the format the service stores."""
    file_id = hashlib.sha256(plain).digest()

    def derive(label: bytes) -> bytes:
        return hmac.new(MASTER, label + b"\x00" + file_id, hashlib.sha256).digest()

    key = derive(b"utility-tariffs/encrypted-file/key/v1")
    nonce = derive(b"utility-tariffs/encrypted-file/nonce/v1")[:12]
    aad = b"UTE1" + bytes([1]) + file_id
    return file_id, key, b"UTE1" + bytes([1]) + nonce + AESGCM(key).encrypt(nonce, plain, aad)


class FakeService:
    """The service and the files host over one folder, with the requests it was sent."""

    def __init__(self, folder: Path) -> None:
        self.rows: list[dict[str, object]] = []
        self.keys: dict[str, str] = {}
        self.blobs: dict[str, bytes] = {}
        self.asked: list[tuple[str, dict[str, str]]] = []
        self.down = False
        for path in sorted(p for p in folder.rglob("*.json") if "usage" not in p.name):
            file_id, key, blob = _seal(path.read_bytes())
            name = hashlib.sha256(blob).hexdigest()
            rel = f"v1/electricity/{path.relative_to(folder).as_posix()}"
            self.rows.append({"path": rel, "blob": name, "file_id": file_id.hex(), "key_version": 1})
            self.keys[name], self.blobs[name] = key.hex(), blob

    async def fetch(self, url: str, headers: dict[str, str]) -> bytes:
        self.asked.append((url, headers))
        if self.down:
            raise OSError("the service is down")
        parts = urlsplit(url)
        query = parse_qs(parts.query)
        if parts.path == "/v2/index":
            scope = (query.get("prefix") or query.get("path"))[0]  # type: ignore[index]
            found = [r for r in self.rows if str(r["path"]).startswith(scope)]
            return json.dumps({"files": found}).encode()
        if parts.path == "/v2/keys":
            blob = query["blobs"][0]
            return json.dumps({"keys": {blob: {"key": self.keys[blob]}}}).encode()
        return self.blobs[parts.path.removeprefix("/v2/blob/").removesuffix(".bin")]


@pytest.fixture
def built(tmp_path: Path) -> Path:
    folder = write_store(tmp_path, {"p/plan/1.json": tariff(), "p/flat/1.json": flat()})
    build_store(folder)
    return folder


@pytest.fixture
def service(built: Path) -> FakeService:
    return FakeService(built)


def _link() -> ServiceLink:
    return ServiceLink(AT, Who(install="ab" * 32, lib="0.16.0", integration="1.11.0"))


def _through(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch, service: FakeService, built: Path
) -> Callable[[], TariffStoreAccess]:
    """Build the access the way the integration does, with the web session replaced."""
    monkeypatch.setattr(service_access, "_fetcher", lambda _hass: service.fetch)
    monkeypatch.setattr(store_access, "_reader", lambda _h, _b, _g=None: async_reader(folder_reader(built)))

    def make() -> TariffStoreAccess:
        hass.config.path = lambda *parts: str(built.parent.joinpath("saved", *parts))  # type: ignore[method-assign]
        return TariffStoreAccess.for_home_assistant(hass, "https://github.example", "cache", _link())

    return make


async def test_a_read_goes_through_the_service_and_carries_who_is_asking(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch, service: FakeService, built: Path
) -> None:
    access = _through(hass, monkeypatch, service, built)()
    assert "IE" in await access.async_countries()
    assert list(await access.async_tariffs("IE", "p", DAY)) == ["flat", "plan"]
    assert service.asked, "the service was asked"
    paths = [urlsplit(url).path for url, _ in service.asked]
    assert "/v2/index" in paths and "/v2/keys" in paths
    assert any(path.startswith("/v2/blob/") for path in paths)
    assert all(url.startswith((AT.service, AT.files)) for url, _ in service.asked)


async def test_the_headers_name_the_install_and_set_no_user_agent(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch, service: FakeService, built: Path
) -> None:
    await _through(hass, monkeypatch, service, built)().async_countries()
    url, headers = service.asked[0]
    assert headers["X-Tariffs-Install"] == "ab" * 32
    assert headers["X-Tariffs-Lib"] == "0.16.0"
    assert headers["X-Tariffs-Integration"] == "1.11.0"
    assert "User-Agent" not in headers
    assert url.startswith("https://service.example/v2/index?")


async def test_a_service_that_is_down_leaves_the_store_to_answer(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch, service: FakeService, built: Path
) -> None:
    service.down = True
    access = _through(hass, monkeypatch, service, built)()
    assert "IE" in await access.async_countries()
    assert list(await access.async_providers("IE")) == ["p"]


async def test_without_a_link_the_store_alone_is_used(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch, service: FakeService, built: Path
) -> None:
    _through(hass, monkeypatch, service, built)
    hass.config.path = lambda *parts: str(built.parent.joinpath("saved", *parts))  # type: ignore[method-assign]
    access = TariffStoreAccess.for_home_assistant(hass, "https://github.example", "cache")
    assert "IE" in await access.async_countries()
    assert service.asked == []


async def test_the_fetcher_sends_the_headers_and_turns_a_failure_into_an_oserror(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get("https://service.example/ok", content=b"body")
    aioclient_mock.get("https://service.example/missing", status=404)
    fetch = service_access._fetcher(hass)
    assert await fetch("https://service.example/ok", {"X-Tariffs-Install": "x"}) == b"body"
    assert aioclient_mock.mock_calls[0][3] == {"X-Tariffs-Install": "x"}
    with pytest.raises(OSError):
        await fetch("https://service.example/missing", {})


async def test_who_is_made_once_from_the_instance_id_and_names_no_one(hass: HomeAssistant) -> None:
    who = await service_access.async_prepare(hass, "1.11.0")
    assert len(who.install) == 64 and who.integration == "1.11.0" and who.lib
    from homeassistant.helpers import instance_id

    assert who.install != await instance_id.async_get(hass)
    assert await service_access.async_prepare(hass, "1.11.0") is who


async def test_setting_up_names_this_app_to_the_service(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch, use_store: Callable[[], Path]
) -> None:
    use_store()
    monkeypatch.setattr(lifecycle, "SERVICE_URL", AT.service)
    monkeypatch.setattr(lifecycle, "SERVICE_FILES_URL", AT.files)
    await setup_fuel(hass, DATA)
    link = service_access.link_for(hass, AT.service, AT.files)
    assert link is not None and link.who.key == SERVICE_APP_KEY


async def test_the_library_version_is_read_off_the_event_loop(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    read_on: list[int] = []
    monkeypatch.setattr(
        service_access, "library_version", lambda: str(read_on.append(threading.get_ident()))
    )

    await service_access.async_prepare(hass, "1.11.0")

    assert read_on and read_on[0] != threading.get_ident()


async def test_a_link_needs_both_addresses_and_a_prepared_install(hass: HomeAssistant) -> None:
    assert service_access.link_for(hass, "https://s.example", "https://f.example") is None
    await service_access.async_prepare(hass, "1.11.0")
    assert service_access.link_for(hass, "", "https://f.example") is None
    assert service_access.link_for(hass, "https://s.example", "") is None
    link = service_access.link_for(hass, "https://s.example", "https://f.example")
    assert link is not None and link.endpoints.service == "https://s.example"


async def test_the_delay_is_zero_without_a_service_and_the_same_each_time_with_one(
    hass: HomeAssistant,
) -> None:
    assert service_access.refresh_delay_for(hass) == 0.0
    await service_access.async_prepare(hass, "1.11.0")
    delay = service_access.refresh_delay_for(hass)
    assert 0 <= delay <= 3600 and delay == service_access.refresh_delay_for(hass)


async def test_trimming_a_cache_under_its_limit_keeps_every_file(
    hass: HomeAssistant, tmp_path: Path
) -> None:
    cache = AsyncFolderCache(tmp_path / "saved")
    await cache.put("a/1.json", b"x" * 20)
    old = time.time() - 90 * 86400
    os.utime(tmp_path / "saved" / "a" / "1.json", (old, old))
    access = TariffStoreAccess(hass, None, tmp_path / "saved", cache)  # type: ignore[arg-type]
    assert await access.async_trim_cache() == 0, "under the limit nothing goes"
    assert await cache.get("a/1.json") is not None
    assert await TariffStoreAccess(hass, None).async_trim_cache() == 0  # type: ignore[arg-type]


async def test_the_nightly_read_waits_its_turn_then_reads_and_trims(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch, freezer: FrozenDateTimeFactory,
    use_store: Callable[[], Path],
) -> None:
    order: list[str] = []
    slept: list[float] = []

    async def sleep(seconds: float) -> None:
        order.append("wait")
        slept.append(seconds)

    monkeypatch.setattr(coordinator, "refresh_delay_for", lambda _hass: 1234.0)
    monkeypatch.setattr(coordinator, "asyncio", SimpleNamespace(sleep=sleep))
    real = coordinator.TariffCoordinator.async_request_refresh

    async def refresh(self: coordinator.TariffCoordinator) -> None:
        order.append("read")
        await real(self)

    async def trim(self: TariffStoreAccess) -> int:
        order.append("trim")
        return 0

    monkeypatch.setattr(coordinator.TariffCoordinator, "async_request_refresh", refresh)
    monkeypatch.setattr(TariffStoreAccess, "async_trim_cache", trim)
    freezer.move_to("2026-11-19 23:59:00+00:00")
    await setup_fuel(hass, DATA)
    order.clear()
    freezer.move_to("2026-11-20 00:06:00+00:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert slept == [1234.0]
    assert order == ["wait", "read", "trim"]

