"""The words sensors put in attributes follow the language of the home."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from pathlib import Path

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from custom_components.utility_tariffs.const import (
    CONF_HOUSE_ENERGY,
    CONF_IMPORT_ENERGY,
    DOMAIN,
)
from custom_components.utility_tariffs.labels import Labels
from custom_components.utility_tariffs.plan_search import PlanRanking, summary
from tests.support.fuel import NOON, setup_fuel
from tests.support.meters import HOUSE, METER, pass_minute, set_meter


def test_english_stands_in_for_a_missing_or_broken_translation() -> None:
    labels = Labels({"cheapest_of": "Billigst af {antal}"})  # a placeholder the code never fills

    assert labels.text("total") == "Total"
    assert labels.text("cheapest_of", count=14) == "Cheapest of 14"


def test_a_translation_takes_the_values() -> None:
    labels = Labels({"rank_of": "{rank} von {count}"})

    assert labels.text("rank_of", rank=3, count=14) == "3 von 14"


async def test_the_total_row_is_in_the_language_of_the_home(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    hass.config.language = "de"
    freezer.move_to(NOON)
    set_meter(hass, METER, 100.0)
    set_meter(hass, HOUSE, 50.0)
    await setup_fuel(hass, options={CONF_IMPORT_ENERGY: METER, CONF_HOUSE_ENERGY: HOUSE})
    set_meter(hass, METER, 100.5)
    set_meter(hass, HOUSE, 51.0)
    await pass_minute(hass, freezer)

    # The entity id is in German too, so the sensor is found by its unique id.
    entity_id = er.async_get(hass).async_get_entity_id(
        "sensor", DOMAIN, "IE/p/plan/urban_savings_this_period"
    )
    assert entity_id is not None
    state = hass.states.get(entity_id)

    assert state is not None
    assert state.attributes["rows"][-1]["line"] == "Gesamt"


def test_the_plan_summary_is_a_sentence_in_the_language_given() -> None:
    ranking = PlanRanking(
        current_rank=7, compared=20, plans=(), cheapest="Other plan", saving=12.5,
        current_bill=100.0, first_day=date(2026, 10, 1), last_day=date(2026, 10, 31),
        days_recorded=31, left_out=0,
    )
    german = Labels({
        "summary_above": "Nummer {rank} der {count}, {gap} über dem günstigsten.",
        "summary_last_bill": "Mit {plan} {saving} weniger.",
    })

    assert summary(ranking, Labels()) == (
        "Your plan is number 7 of the 20 compared, 12.50 above the cheapest. "
        "The last bill would have been cheapest on Other plan, 12.50 less."
    )
    assert summary(ranking, german) == (
        "Nummer 7 der 20, 12.50 über dem günstigsten. Mit Other plan 12.50 weniger."
    )
