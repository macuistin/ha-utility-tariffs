"""Each published version names itself to the tariff service with a key of its own."""

from __future__ import annotations

import re

from custom_components.utility_tariffs.const import SERVICE_APP_KEY, SERVICE_APP_KEY_VERSION
from tests.helpers import ROOT


def test_the_newest_release_in_the_changelog_has_a_key_of_its_own() -> None:
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    # "Unreleased" is not a version yet, so the first heading that is one counts.
    newest = re.search(r"^## (\d\S*)$", changelog, re.MULTILINE)
    assert newest and newest.group(1) == SERVICE_APP_KEY_VERSION, (
        "make a new key: utility-tariffs `python3 -m scripts.tools.app_keys`"
    )
    assert re.fullmatch(r"app_[0-9a-f]{64}", SERVICE_APP_KEY)
