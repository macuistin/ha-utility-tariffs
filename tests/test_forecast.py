"""The price forecast: a fixed tariff over a revision, and a tariff on a half-hourly price feed."""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.number import DOMAIN as NUMBER_DOMAIN
from homeassistant.components.number import SERVICE_SET_VALUE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import async_fire_time_changed
from utility_tariffs_lib.tariffstore import (
    AsyncMemoryCache,
    AsyncPriceStore,
    AsyncStore,
    folder_reader,
    prices,
)

from custom_components.utility_tariffs import coordinator
from custom_components.utility_tariffs.const import DOMAIN
from custom_components.utility_tariffs.helper.store_access import PriceStoreAccess
from tests.helpers import async_reader
from tests.support.building import build_store
from tests.support.fixtures import flat, write_store
from tests.support.fuel import DATA, NOON, options_of, setup_fuel, state_of, subentry_id

AGILE_BILL = {"total": {
    "kind": "tax", "name": "VAT", "mode": "included", "percent": "$country.vat_percent",
    "of": {"kind": "sum", "of": {
        "energy": {"kind": "series_energy", "series": "octopus_agile"},
        "standing": {"kind": "per_day"}}}}}
FEED = {**DATA, "tariff": "agile", "area": "all", "name": "P Agile"}
EVENING = "2026-11-14 17:30:00+00:00"
FIRST_DAY = date(2026, 10, 17)  # 28 days before the 14th


def day_prices(day: date) -> list[str]:
    """0.10 from 00:00 to 06:00, 0.40 from 16:00 to 19:00, else 0.25. The day the clocks go back
    (25 October) has two more half hours, as a real feed would."""
    extra = ["0.25"] * 2 if day == date(2026, 10, 25) else []
    return ["0.10"] * 12 + ["0.25"] * 20 + ["0.40"] * 6 + ["0.25"] * 10 + extra


def day_file(day: date) -> bytes:
    return prices.dumps_day({
        "schema": 1, "feed": "octopus-agile", "area": "all", "date": day.isoformat(),
        "timezone": "Europe/Dublin", "interval_minutes": 30, "prices": day_prices(day)}).encode()


class Feed:
    """The day files a price feed holds, which a test can add to as time passes."""

    def __init__(self, hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch) -> None:
        self.days: dict[str, bytes] = {}

        def read(path: str) -> bytes:
            try:
                return self.days[path]
            except KeyError:
                raise OSError("404") from None

        access = PriceStoreAccess(hass, AsyncPriceStore(async_reader(read), AsyncMemoryCache()))
        monkeypatch.setattr(coordinator, "price_access", lambda _hass, _service="electricity": access)

    def publish(self, first: date, last: date) -> None:
        day = first
        while day <= last:
            self.days[prices.day_path("IE", "octopus-agile", "all", day)] = day_file(day)
            day += timedelta(days=1)


@pytest.fixture
def feed(hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Feed:
    files = {"p/flat/1.json": flat(), "p/flat/2.json": flat("0.3", "2026-11-20"),
             "p/agile/1.json": flat("1", bill=AGILE_BILL)}
    folder = write_store(tmp_path, files)
    build_store(folder)
    store = AsyncStore(async_reader(folder_reader(folder)), AsyncMemoryCache())
    from custom_components.utility_tariffs.helper.store_access import TariffStoreAccess

    access = TariffStoreAccess(hass, store)
    monkeypatch.setattr(coordinator, "store_access", lambda _hass, _service="electricity": access)
    from custom_components.utility_tariffs import plan_steps

    monkeypatch.setattr(plan_steps, "store_access", lambda _hass, _service="electricity": access)
    return Feed(hass, monkeypatch)


def attributes(hass: HomeAssistant, key: str) -> dict:
    state = hass.states.get(f"sensor.electricity_tariff_{key}")
    assert state is not None, key
    return dict(state.attributes)


FLAT = {**DATA, "tariff": "flat", "area": "all", "name": "P Flat"}


async def test_a_fixed_tariff_is_forecast_over_a_revision_the_store_already_holds(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, feed: Feed
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass, FLAT)

    assert state_of(hass, "price_forecast") == "2026-11-20T00:00:00+00:00"  # prices hold until then
    assert attributes(hass, "price_forecast")["prices_fixed"] is True
    assert state_of(hass, "next_tariff_change") == "2026-11-20T00:00:00+00:00"
    change = attributes(hass, "next_tariff_change")
    assert change["import_prices_before"] == {"All day": 0.25}
    assert change["import_prices_after"] == {"All day": 0.3}
    forecast = attributes(hass, "price_forecast")
    assert forecast["complete"] is True
    assert forecast["changes"] == [
        {"effective_from": "2026-11-20", "import_prices": {"All day": 0.3}}]
    assert {row["source"] for row in forecast["slots"]} == {"fixed"}
    assert forecast["slots"][-1]["price"] == 0.25  # 48 hours from now is before the change
    assert hass.states.get("sensor.electricity_tariff_price_level") is None  # fixed prices


async def test_the_price_now_follows_the_revision_when_it_starts(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, feed: Feed
) -> None:
    freezer.move_to("2026-11-19 23:59:00+00:00")
    await setup_fuel(hass, FLAT)
    assert state_of(hass, "import_price") == "0.25"

    freezer.move_to("2026-11-20 00:00:30+00:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert state_of(hass, "import_price") == "0.3"
    assert state_of(hass, "next_tariff_change") == "unknown"
    assert state_of(hass, "price_forecast") == "unknown"  # nothing later: fixed until further notice


async def test_a_feed_tariff_shows_the_published_prices_and_where_they_stop(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, feed: Feed
) -> None:
    feed.publish(FIRST_DAY, date(2026, 11, 14))  # tomorrow is not published yet
    freezer.move_to(NOON)
    await setup_fuel(hass, FEED)

    assert state_of(hass, "import_price") == "0.25"
    assert state_of(hass, "price_forecast") == "2026-11-15T00:00:00+00:00"
    forecast = attributes(hass, "price_forecast")
    assert forecast["complete"] is False  # the second day is missing
    assert {row["source"] for row in forecast["slots"]} == {"published"}
    assert forecast["slots"][-1]["end"] == "2026-11-15T00:00:00+00:00"  # nothing is invented


async def test_tomorrows_prices_are_read_again_through_the_afternoon(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, feed: Feed
) -> None:
    feed.publish(FIRST_DAY, date(2026, 11, 14))
    freezer.move_to("2026-11-14 15:50:00+00:00")
    await setup_fuel(hass, FEED)
    assert state_of(hass, "price_forecast") == "2026-11-15T00:00:00+00:00"

    feed.publish(date(2026, 11, 15), date(2026, 11, 15))
    freezer.move_to("2026-11-14 16:02:30+00:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()

    assert state_of(hass, "price_forecast") == "2026-11-16T00:00:00+00:00"
    assert attributes(hass, "price_forecast")["complete"] is True


async def test_the_level_and_the_next_low_and_high_price_follow_the_percentiles(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, feed: Feed
) -> None:
    feed.publish(FIRST_DAY, date(2026, 11, 15))
    freezer.move_to(EVENING)  # 17:30, in the dear stretch
    await setup_fuel(hass, FEED)

    assert state_of(hass, "import_price") == "0.4"
    assert state_of(hass, "price_level") == "high"
    assert attributes(hass, "price_level")["basis"] == "history"
    history = attributes(hass, "price_forecast")["history_percentiles"]
    assert history == {"p10": 0.25, "p50": 0.4, "p90": 0.4, "days": 28}
    assert state_of(hass, "next_low_price") == "2026-11-15T00:00:00+00:00"
    low = attributes(hass, "next_low_price")
    assert (low["ends"], low["price"], low["threshold"], low["percentile"]) == (
        "2026-11-15T06:00:00+00:00", 0.1, 0.1, 10)
    assert state_of(hass, "next_high_price") == "2026-11-14T17:30:00+00:00"  # it is high now


async def test_the_level_uses_the_forecast_until_there_is_a_week_of_history(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, feed: Feed
) -> None:
    feed.publish(date(2026, 11, 13), date(2026, 11, 15))
    freezer.move_to(EVENING)
    await setup_fuel(hass, FEED)

    assert attributes(hass, "price_forecast")["history_percentiles"] is None
    assert attributes(hass, "price_level")["basis"] == "forecast"
    assert state_of(hass, "price_level") == "high"


async def test_changing_a_percentile_moves_what_counts_as_low_with_no_reload(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, feed: Feed
) -> None:
    feed.publish(FIRST_DAY, date(2026, 11, 15))
    freezer.move_to(EVENING)
    entry = await setup_fuel(hass, FEED)
    assert attributes(hass, "next_low_price")["threshold"] == 0.1

    await hass.services.async_call(
        NUMBER_DOMAIN, SERVICE_SET_VALUE,
        {"entity_id": "number.electricity_tariff_low_price_percentile", "value": 40}, blocking=True,
    )
    await hass.async_block_till_done()

    assert options_of(entry)["low_percentile"] == 40
    low = attributes(hass, "next_low_price")
    assert (low["threshold"], low["percentile"]) == (0.25, 40)  # the 40th price known is 0.25
    assert state_of(hass, "next_low_price") == "2026-11-14T19:00:00+00:00"  # 0.25 is low enough now
    assert float(hass.states.get("number.electricity_tariff_high_price_percentile").state) == 90


@pytest.mark.parametrize("published", [False, True])
async def test_a_repair_is_raised_when_tomorrow_is_still_missing_late_in_the_evening(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, feed: Feed, published: bool
) -> None:
    feed.publish(FIRST_DAY, date(2026, 11, 15) if published else date(2026, 11, 14))
    freezer.move_to("2026-11-14 22:30:00+00:00")
    entry = await setup_fuel(hass, FEED)

    issue = ir.async_get(hass).async_get_issue(DOMAIN, f"prices_not_published_{subentry_id(entry)}")
    assert (issue is not None) is (not published)


async def test_get_prices_names_the_source_of_each_price_and_how_far_they_are_known(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, feed: Feed
) -> None:
    feed.publish(FIRST_DAY, date(2026, 11, 14))
    freezer.move_to(NOON)
    entry = await setup_fuel(hass, FEED)

    reply = await hass.services.async_call(
        DOMAIN, "get_prices", {"config_entry_id": entry.entry_id, "end": "2026-11-16 00:00:00"},
        blocking=True, return_response=True,
    )

    assert reply["complete"] is False
    assert reply["known_until"] == "2026-11-15T00:00:00+00:00"
    assert {row["source"] for row in reply["prices"]} == {"published"}
    assert json.dumps(reply)  # plain values only


async def test_the_windows_are_still_searched_over_today_and_tomorrow_only(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, feed: Feed
) -> None:
    """The dearer revision from the 20th is held, but a window is for the next day or so."""
    freezer.move_to(NOON)
    entry = await setup_fuel(hass, FLAT)

    assert state_of(hass, "dearest_window_start") < "2026-11-16"
    reply = await hass.services.async_call(
        DOMAIN, "find_window",
        {"config_entry_id": entry.entry_id, "duration": "01:00:00", "highest": True},
        blocking=True, return_response=True,
    )
    assert reply["found"] is True and reply["start"] < "2026-11-16"


@pytest.mark.parametrize("published", [False, True])
async def test_tomorrow_available_follows_what_the_feed_has_published(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, feed: Feed, published: bool
) -> None:
    feed.publish(FIRST_DAY, date(2026, 11, 15) if published else date(2026, 11, 14))
    freezer.move_to(EVENING)
    await setup_fuel(hass, FEED)

    state = hass.states.get("binary_sensor.electricity_tariff_tomorrow_s_prices_available")
    assert state is not None
    assert state.state == ("on" if published else "off")


async def test_a_two_band_tariff_gives_a_handful_of_rate_rows_in_the_evcc_shape(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: object
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass)

    rows = attributes(hass, "price_forecast")["import_rates"]

    assert rows == [
        {"start": "2026-11-14T00:00:00+00:00", "end": "2026-11-14T08:00:00+00:00", "value": 0.15},
        {"start": "2026-11-14T08:00:00+00:00", "end": "2026-11-14T23:00:00+00:00", "value": 0.3},
        {"start": "2026-11-14T23:00:00+00:00", "end": "2026-11-15T08:00:00+00:00", "value": 0.15},
        {"start": "2026-11-15T08:00:00+00:00", "end": "2026-11-15T23:00:00+00:00", "value": 0.3},
        {"start": "2026-11-15T23:00:00+00:00", "end": "2026-11-16T00:00:00+00:00", "value": 0.15},
    ]


async def test_the_export_rates_follow_the_export_price(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, feed: Feed
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass, FLAT)

    [row] = attributes(hass, "price_forecast")["export_rates"]

    assert (row["start"], row["end"]) == ("2026-11-14T00:00:00+00:00", "2026-11-16T00:00:00+00:00")
    assert row["value"] == 0.0


async def test_a_feed_tariff_stays_far_below_the_recorder_limit(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, feed: Feed
) -> None:
    feed.publish(FIRST_DAY, date(2026, 11, 15))
    freezer.move_to(EVENING)
    await setup_fuel(hass, FEED)

    forecast = attributes(hass, "price_forecast")

    assert len(forecast["import_rates"]) > 4  # a price per band change, not per half hour
    assert len(json.dumps(forecast)) < 16384
    assert forecast["slots"][0]["export_price"] == 0.0


async def test_tomorrows_figures_are_unknown_until_tomorrow_is_priced(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, feed: Feed
) -> None:
    feed.publish(FIRST_DAY, date(2026, 11, 14))  # tomorrow is not published yet
    freezer.move_to(EVENING)
    entry = await setup_fuel(hass, FEED)
    registry = er.async_get(hass)
    registry.async_update_entity("sensor.electricity_tariff_lowest_import_price_tomorrow", disabled_by=None)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert state_of(hass, "lowest_import_price_tomorrow") == "unknown"

    feed.publish(date(2026, 11, 15), date(2026, 11, 15))
    freezer.move_to("2026-11-14 18:02:30+00:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()

    assert state_of(hass, "lowest_import_price_tomorrow") == "0.1"


def _publish_with_negative_evening(feed: Feed) -> None:
    feed.publish(FIRST_DAY, date(2026, 11, 14))
    prices_today = day_prices(date(2026, 11, 14))
    prices_today[35] = "-0.05"  # the half hour from 17:30
    feed.days[prices.day_path("IE", "octopus-agile", "all", date(2026, 11, 14))] = (
        prices.dumps_day({
            "schema": 1, "feed": "octopus-agile", "area": "all", "date": "2026-11-14",
            "timezone": "Europe/Dublin", "interval_minutes": 30, "prices": prices_today,
        }).encode()
    )


async def test_the_negative_price_sensor_is_on_while_the_price_is_below_zero(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, feed: Feed
) -> None:
    _publish_with_negative_evening(feed)
    freezer.move_to(EVENING)
    await setup_fuel(hass, FEED)

    assert float(state_of(hass, "import_price")) < 0
    state = hass.states.get("binary_sensor.electricity_tariff_negative_price")
    assert state is not None
    assert state.state == "on"

    freezer.move_to("2026-11-14 18:00:30+00:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()

    state = hass.states.get("binary_sensor.electricity_tariff_negative_price")
    assert state is not None
    assert state.state == "off"


async def test_a_fixed_tariff_has_no_negative_price_sensor(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, feed: Feed
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass, FLAT)

    assert hass.states.get("binary_sensor.electricity_tariff_negative_price") is None


async def test_a_feed_tariff_has_no_band_price_sensor(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, feed: Feed
) -> None:
    feed.publish(FIRST_DAY, date(2026, 11, 15))
    freezer.move_to(NOON)
    await setup_fuel(hass, FEED)

    assert hass.states.get("sensor.electricity_tariff_import_price_all_day") is None


async def test_the_price_level_sensor_names_its_thresholds_and_the_runs_of_each_level(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, feed: Feed
) -> None:
    feed.publish(FIRST_DAY, date(2026, 11, 15))
    freezer.move_to(NOON)
    await setup_fuel(hass, FEED)

    level = attributes(hass, "price_level")

    assert level["low_at_or_below"] == pytest.approx(0.10)
    assert level["high_at_or_above"] == pytest.approx(0.40)  # of the prices known ahead
    first = level["periods"][0]
    assert first["level"] == "low"
    assert first["start"].startswith("2026-11-14T00:00")
    assert first["end"].startswith("2026-11-14T06:00")
    assert (first["lowest"], first["highest"], first["average"]) == pytest.approx((0.1, 0.1, 0.1))
    peak = next(row for row in level["periods"] if row["level"] == "high")
    assert peak["start"].startswith("2026-11-14T16:00")
    assert peak["end"].startswith("2026-11-14T19:00")
    assert [row["level"] for row in level["periods"]][:3] == ["low", "mid", "high"]


async def test_a_price_four_times_the_middle_is_a_spike_and_a_normal_peak_is_not(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, feed: Feed
) -> None:
    feed.publish(FIRST_DAY, date(2026, 11, 15))
    freezer.move_to(EVENING)  # 17:30: the 0.40 peak, against a middle price of 0.25

    await setup_fuel(hass, FEED)

    assert state_of(hass, "import_price") == "0.4"
    assert hass.states.get("binary_sensor.electricity_tariff_price_spike").state == "off"  # type: ignore[union-attr]


async def test_a_price_at_least_twice_the_usual_for_the_hour_is_a_spike(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, feed: Feed, monkeypatch: pytest.MonkeyPatch
) -> None:
    usual = day_prices

    def today_runs_away(day: date) -> list[str]:
        prices = usual(day)
        return [*prices[:35], "0.90", *prices[36:]] if day == date(2026, 11, 14) else prices

    monkeypatch.setattr("tests.test_forecast.day_prices", today_runs_away)
    feed.publish(FIRST_DAY, date(2026, 11, 15))
    freezer.move_to(EVENING)  # 17:30, slot 35: usually 0.40, today 0.90

    await setup_fuel(hass, FEED)

    assert state_of(hass, "import_price") == "0.9"
    assert hass.states.get("binary_sensor.electricity_tariff_price_spike").state == "on"  # type: ignore[union-attr]


async def test_a_fixed_tariff_has_no_price_spike_sensor(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, feed: Feed
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass, FLAT)

    assert hass.states.get("binary_sensor.electricity_tariff_price_spike") is None

async def test_a_price_the_store_changed_is_listed_with_its_day(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, feed: Feed
) -> None:
    freezer.move_to("2026-11-25 12:00:00+00:00")
    await setup_fuel(hass, FLAT)

    state = hass.states.get("sensor.electricity_tariff_tariff_price_changes")

    assert state is not None
    assert state.state == "1"
    assert [row["from"] for row in state.attributes["revisions"]] == ["2026-01-01", "2026-11-20"]
    assert state.attributes["standing"] == "1 on record"
    (change,) = state.attributes["changes"]
    assert (change["date"], change["what"]) == ("2026-11-20", "All day")
    assert change["after"] > change["before"]
    assert change["change"] == pytest.approx(change["after"] - change["before"])
