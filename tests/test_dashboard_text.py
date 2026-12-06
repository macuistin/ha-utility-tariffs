"""The bill dashboard's own words in the language of the home."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from urllib.parse import unquote

import pytest
import yaml
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.template import Template

from custom_components.utility_tariffs.dashboard import (
    GAS_TEMPLATE,
    NOTES,
    TEMPLATE,
    build_dashboard,
)
from custom_components.utility_tariffs.dashboard_text import TEXT_DIR, read_phrases, translated
from tests.support.fuel import coordinator_of
from tests.support.meters import book_energy, house_meter_setup

LANGUAGES = sorted(path.stem for path in TEXT_DIR.glob("*.json"))
ENGLISH = TEMPLATE.read_text("utf-8")
EVERY_TEMPLATE = "".join(p.read_text("utf-8") for p in (TEMPLATE, GAS_TEMPLATE, NOTES))


def test_the_dashboard_is_written_in_every_language_the_integration_has() -> None:
    strings = Path(TEMPLATE.parent / "translations")

    assert sorted([*LANGUAGES, "en"]) == sorted(p.stem for p in strings.glob("*.json"))


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_phrase_is_on_the_dashboard_and_keeps_its_values(language: str) -> None:
    phrases = read_phrases(language)

    assert set(phrases) == set(read_phrases("de"))
    for english, other in phrases.items():
        assert translated(EVERY_TEMPLATE, {english: f"{english}⁣"}) != EVERY_TEMPLATE, english
        assert other.count("{{") == english.count("{{"), english
        assert other.count("{%") == english.count("{%"), english


def test_english_and_an_unknown_language_leave_the_dashboard_as_it_is() -> None:
    assert read_phrases("en") == {}
    assert read_phrases("xx") == {}
    assert read_phrases("../de") == {}
    assert translated(ENGLISH, {}) == ENGLISH


def test_a_short_word_is_swapped_only_where_it_stands_whole() -> None:
    text = "  - title: Plan\n{% set plan = 'Plan' %}<text>Plan</text> Planned <b>Plan B</b>"

    out = translated(text, {"Plan": "Tarif"})

    assert out == "  - title: Tarif\n{% set plan = 'Tarif' %}<text>Tarif</text> Planned <b>Plan B</b>"


@pytest.mark.parametrize("language", LANGUAGES)
async def test_every_card_renders_in_each_language(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    use_store: Callable[..., Path],
    language: str,
) -> None:
    entry, accountant = await house_meter_setup(hass, freezer)
    for day in range(4, 14):
        book_energy(accountant, day, 10, flows={"import": 2.0}, loads={"house": 4.0})
    coordinator_of(entry).async_update_listeners()
    await hass.async_block_till_done()
    views = yaml.safe_load(translated(ENGLISH, read_phrases(language)))["views"]
    cards = [c for v in views for s in v.get("sections", []) for c in s["cards"]]

    drawn = [
        unquote(Template(card["content"], hass).async_render(parse_result=False))
        for card in cards
        if card["type"] == "markdown"
    ]

    assert len(drawn) > 20  # noqa: PLR2004
    assert all(view["title"] for view in views)
    assert "BOUGHT AT THE DEAR RATE" not in "\n".join(drawn)


async def test_the_built_dashboard_follows_the_language_of_the_home(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    hass.config.language = "de"
    await house_meter_setup(hass, freezer)

    config = await build_dashboard(hass)

    assert config is not None
    assert [view["title"] for view in config["views"]][:3] == ["Strom", "Geld sparen", "Ersparnisse"]
    assert "Posten für Posten" in json.dumps(config, ensure_ascii=False)


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_notes_still_read_as_cards_in_each_language(language: str) -> None:
    notes = yaml.safe_load(translated(NOTES.read_text("utf-8"), read_phrases(language)))

    assert "TARIFF_CURRENCY" in notes["currency"]["content"]
    assert "HOME_CURRENCY" in notes["currency"]["content"]
    assert notes["gone"]["content"].startswith("<ha-alert")
