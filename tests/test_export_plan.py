"""Picking the export tariff a household sells with, and the day its sell contract began."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from utility_tariffs_lib.tariff import Revision, parse_definition
from utility_tariffs_lib.tariffstore import AsyncMemoryCache, AsyncStore, folder_reader
from utility_tariffs_lib.tariffstore.compile import compile_area

from custom_components.utility_tariffs import coordinator, plan_steps
from custom_components.utility_tariffs.discounts import discount_end
from custom_components.utility_tariffs.export_plan import export_of, with_export_terms
from custom_components.utility_tariffs.helper.store_access import TariffStoreAccess
from tests.helpers import async_reader
from tests.options_support import open_menu
from tests.support.building import build_store
from tests.support.fixtures import export, flat, write_store
from tests.support.fuel import NOON, setup_fuel

SELLING = {"country": "IE", "export_tariff": "IE/p/out"}


def test_the_picked_tariff_is_used_only_in_its_own_country() -> None:
    assert export_of(SELLING) == "p/out"
    assert export_of({**SELLING, "country": "GB"}) is None
    assert export_of({"country": "IE"}) is None
    assert export_of({**SELLING, "supply_tariff": "s"}) is None


def _definition(export_price: str) -> Any:
    block = {"country": "IE", "currency": "EUR", "timezone": "Europe/Dublin", "vat_percent": "0",
             "bill": {"period": {"rule": "monthly", "start_day": 1},
                      "total": {"kind": "sum", "of": {"energy": {"kind": "energy_by_band"}}}}}
    plan = {"schema": 1, "name": "Flat", "provider": "P", "effective_from": "2026-01-01",
            "source": {"id": "s", "url": "https://example.test/"}, "bands": [{"name": "All day"}],
            "areas": {"all": {"standing": "0.5", "rates": {"All day": "0.25"}}}}
    sells = {**plan, "direction": "export", "areas": {"all": {"rates": {"All day": export_price}}}}
    meta = {"country": "IE", "provider": "p", "tariff": "t", "revision": 1, "id": "t"}
    return parse_definition(compile_area(plan, "all", block=block, meta=meta, on="2026-06-01",
                                         export_file=sells))


def test_the_export_price_follows_its_own_days_and_the_import_side_keeps_its_own() -> None:
    first, later = _definition("0.20"), _definition("0.07")
    priced = [Revision(date(2026, 1, 1), first), Revision(date(2027, 1, 1), first)]
    original = [Revision(date(2026, 1, 1), first), Revision(date(2028, 1, 1), later)]
    out = with_export_terms(priced, original, {**SELLING, "export_started_on": "2026-01-01"})
    assert [(r.first_day.year, r.definition.export_prices.base.price) for r in out] == [
        (2026, Decimal("0.20")), (2027, Decimal("0.20")), (2028, Decimal("0.07")),
    ]
    assert out[2].definition.total == first.total


def test_a_change_of_the_export_price_alone_is_not_the_end_of_a_discount() -> None:
    first = _definition("0.20")
    stepped = replace(first, export_prices=_definition("0.07").export_prices)
    revisions = [Revision(date(2026, 1, 1), first), Revision(date(2027, 1, 1), stepped)]
    assert discount_end(revisions, {"signed_up_on": "2026-01-01"}, date(2026, 6, 1)) is None


@pytest.fixture
def selling_store(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """An electricity store holding one plan and one export tariff."""
    folder = write_store(tmp_path, {"p/flat/1.json": flat(), "p/out/1.json": export()})
    build_store(folder)
    store = AsyncStore(async_reader(folder_reader(folder)), AsyncMemoryCache())
    access = TariffStoreAccess(hass, store)
    for module in (plan_steps, coordinator):
        monkeypatch.setattr(module, "store_access", lambda *_args: access)


PLAN = {"country": "IE", "provider": "p", "tariff": "flat", "area": "all", "name": "P Flat"}


async def test_the_selling_price_is_picked_in_configure_and_priced(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, selling_store: None
) -> None:
    freezer.move_to(NOON)
    entry = await setup_fuel(hass, PLAN)

    menu = await open_menu(hass, entry.entry_id)
    flow, step = hass.config_entries.options, menu["flow_id"]
    page = await flow.async_configure(step, {"next_step_id": "tariff_electricity"})
    assert "export" in page["menu_options"]
    form = await flow.async_configure(step, {"next_step_id": "export"})
    assert form["type"] == FlowResultType.FORM
    await flow.async_configure(
        step, {"export_tariff": "IE/p/out", "export_started_on": "2026-03-01"}
    )
    await hass.async_block_till_done()

    followed = next(iter(entry.runtime_data.values()))
    assert followed.data.definition.export_prices.base.price == Decimal("0.12")
