"""Home Assistant refuses a choice whose translation key has a capital in it."""

from __future__ import annotations

import json
import re

from tests.helpers import PKG

KEY = re.compile(r"[a-z0-9]([a-z0-9_-]*[a-z0-9])?")


def test_every_selector_choice_has_a_key_home_assistant_accepts() -> None:
    strings = json.loads((PKG / "strings.json").read_text(encoding="utf-8"))

    keys = [key for selector in strings["selector"].values() for key in selector["options"]]

    assert [key for key in keys if not KEY.fullmatch(key)] == []
