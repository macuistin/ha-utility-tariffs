"""The maintained service, asked for real from a Home Assistant web session.

Skipped unless ACCEPT_LIVE_SERVICE is 1, so a normal run and CI never touch the network. The store
behind the service is replaced by a reader that fails, so a pass means the service itself gave every
file.

It sends no install id, so it is never counted as an installation. Once the service's limits are
enforced a request with no id gets no keys: set ACCEPT_UPLOAD_TOKEN, and it names itself the
acceptance test, which the service leaves out of its install figures.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator

import aiohttp
import pytest
import pytest_socket
from homeassistant.core import HomeAssistant
from homeassistant.helpers import aiohttp_client
from homeassistant.util import dt as dt_util
from utility_tariffs_lib.tariffstore import AsyncMemoryCache, AsyncStore, Endpoints, Who, install_id

from custom_components.utility_tariffs import const
from custom_components.utility_tariffs.helper import service_access

TOKEN = os.environ.get("ACCEPT_UPLOAD_TOKEN", "")

pytestmark = pytest.mark.skipif(
    os.environ.get("ACCEPT_LIVE_SERVICE") != "1",
    reason="set ACCEPT_LIVE_SERVICE=1 to ask the live service",
)


@pytest.fixture
async def network(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[None]:
    """A real web session that names itself as Home Assistant's does.

    The test plugin blocks connections and its shared session cannot resolve a real name, so this
    stands in for it. A proxy set in the environment is used.
    """
    pytest_socket._remove_restrictions()

    async def sign(
        request: aiohttp.ClientRequest, handler: aiohttp.ClientHandlerType
    ) -> aiohttp.ClientResponse:
        if TOKEN and str(request.url).startswith(f"{const.SERVICE_URL}/"):
            request.headers["Authorization"] = f"Bearer {TOKEN}"
        return await handler(request)

    async with aiohttp.ClientSession(
        connector=aiohttp.TCPConnector(resolver=aiohttp.ThreadedResolver()),
        headers={"User-Agent": aiohttp_client.SERVER_SOFTWARE},
        trust_env=True,
        middlewares=(sign,),
    ) as session:
        monkeypatch.setattr(aiohttp_client, "async_get_clientsession", lambda _hass: session)
        yield
    pytest_socket.disable_socket(allow_unix_socket=True)


async def _no_store(path: str) -> bytes:
    raise OSError(f"{path}: the store must not be asked")


async def test_the_live_service_gives_a_tariff_to_home_assistant(
    hass: HomeAssistant, network: None
) -> None:
    link = service_access.ServiceLink(
        Endpoints(service=const.SERVICE_URL, files=const.SERVICE_FILES_URL),
        Who(
            install=install_id("acceptance-test") if TOKEN else "",
            lib=service_access.library_version(),
            integration="acceptance-test/1",
        ),
    )
    reader = service_access.reader_through(hass, link, const.SERVICE_ELECTRICITY, _no_store)
    store = AsyncStore(reader, AsyncMemoryCache())

    today = dt_util.now().date()
    code = "IE" if "IE" in await store.countries() else next(iter(await store.countries()))
    provider = next(iter(await store.providers(code)))
    tariff = next(iter(await store.tariffs(code, provider, on=today)))
    number, definition = await store.tariff(code, provider, tariff, today)
    assert number >= 1
    assert definition
