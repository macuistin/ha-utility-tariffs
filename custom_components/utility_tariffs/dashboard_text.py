"""The bill dashboard's own words in the language of the home.

The dashboard is written in English. `dashboard_text/<language>.json` maps each English phrase
of `dashboard_bill.yaml` to that language, and `translated` swaps them in before the dashboard
is built. A phrase a language lacks stays English. Names that come from the tariff, such as the
lines of a bill, are never touched.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

TEXT_DIR = Path(__file__).parent / "dashboard_text"
# A short plain word could also be part of a template's code, so it is swapped only where it
# stands whole: as a text node, a quoted string or the value of a title, heading or name.
SHORT = 12
_PLAIN = re.compile(r"[^<>{}'\"]+")


def read_phrases(language: str) -> dict[str, str]:
    """The phrases of *language*, or none when the dashboard is not written in it."""
    path = TEXT_DIR / f"{language}.json"
    if not re.fullmatch(r"[a-z]{2}", language) or not path.is_file():
        return {}
    found: dict[str, str] = json.loads(path.read_text("utf-8"))
    return found


def _whole(text: str, english: str, other: str) -> str:
    for before, after in ((">", "<"), ("'", "'"), ('"', '"')):
        text = text.replace(f"{before}{english}{after}", f"{before}{other}{after}")
    label = re.compile(rf"^(\s*(?:- )?(?:title|heading|name): ){re.escape(english)}$", re.M)
    return label.sub(lambda match: match.group(1) + other, text)


def translated(text: str, phrases: dict[str, str]) -> str:
    """*text* with each English phrase swapped for its translation, the longest first."""
    for english in sorted(phrases, key=len, reverse=True):
        if len(english) < SHORT and _PLAIN.fullmatch(english):
            text = _whole(text, english, phrases[english])
        else:
            text = text.replace(english, phrases[english])
    return text
