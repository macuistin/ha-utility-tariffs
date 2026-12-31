"""Own rates paid on top of an area's day-ahead price."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from utility_tariffs_lib.tariffstore import AsyncMemoryCache, AsyncPriceStore, prices

from custom_components.utility_tariffs import coordinator, plan_steps
from custom_components.utility_tariffs.helper.store_access import PriceStoreAccess
from tests.helpers import async_reader
from tests.support.manual import BASE, flow_step, to_base_form

NOW = datetime(2026, 10, 14, 12, tzinfo=dt_util.UTC)
FEED = "entsoe-day-ahead"


@pytest.fixture
def market(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch, use_store: Callable[..., Path]
) -> dict[str, bytes]:
    """The day files of Ireland's day-ahead price, at 0.10 all day, around today."""
    hass.config.currency = "EUR"
    files = {}
    for offset in range(-40, 3):
        day = date(2026, 10, 14) + timedelta(days=offset)
        files[prices.day_path("IE", FEED, "ie-sem", day)] = prices.dumps_day({
            "schema": 1, "feed": FEED, "area": "ie-sem", "date": day.isoformat(),
            "timezone": "Europe/Dublin", "interval_minutes": 60,
            "prices": ["0.10"] * (25 if day == date(2026, 10, 25) else 24)}).encode()

    def read(path: str) -> bytes:
        try:
            return files[path]
        except KeyError:
            raise OSError("404") from None

    access = PriceStoreAccess(hass, AsyncPriceStore(async_reader(read), AsyncMemoryCache()))
    for module in (coordinator, plan_steps):
        monkeypatch.setattr(module, "price_access", lambda _hass, _service="electricity": access)
    return files


async def finish(hass: HomeAssistant, result, typed):
    result = await flow_step(hass, result, typed)
    assert result["step_id"] == "manual_more", result.get("errors")
    result = await flow_step(hass, result, {"next_step_id": "manual_done"})
    return await flow_step(hass, result, {})  # the meters and bill dates page, left empty


@pytest.mark.freeze_time(NOW)
async def test_the_price_is_the_market_price_and_what_is_typed_on_top(
    hass: HomeAssistant, market: dict[str, bytes]
) -> None:
    typed = {**BASE, "market_area": "ie-sem", "base_rate": 0.05, "vat_rate": 10.0}
    result = await finish(hass, await to_base_form(hass), typed)
    assert result["type"] == "create_entry"
    await hass.async_block_till_done()
    (running,) = result["result"].runtime_data.values()
    slot = running.data.slot_at(NOW)
    assert slot is not None and float(slot.import_price) == pytest.approx((0.10 + 0.05) * 1.1)


@pytest.mark.freeze_time(NOW)
async def test_an_area_with_no_price_today_is_refused(
    hass: HomeAssistant, market: dict[str, bytes]
) -> None:
    market.clear()
    result = await to_base_form(hass)
    result = await flow_step(hass, result, {**BASE, "market_area": "ie-sem"})
    assert result["errors"] == {"market_area": "no_market_prices"}


@pytest.mark.freeze_time(NOW)
async def test_an_area_of_another_country_is_refused(
    hass: HomeAssistant, market: dict[str, bytes]
) -> None:
    result = await to_base_form(hass)
    result = await flow_step(hass, result, {**BASE, "country": "FI", "market_area": "ie-sem"})
    assert result["errors"] == {"market_area": "market_area_country"}


async def test_no_area_is_offered_in_another_currency(
    hass: HomeAssistant, use_store: Callable[..., Path]
) -> None:
    hass.config.currency = "USD"
    result = await to_base_form(hass)
    assert "market_area" not in [str(key) for key in result["data_schema"].schema]
