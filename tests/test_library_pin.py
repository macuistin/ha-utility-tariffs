"""The manifest names a range of each shared library, and the test environments install its floor.

Home Assistant keeps one copy of each package. A range lets this integration and any other that
uses a library share one copy, where two exact pins would each put their own version back.
The floor is the version tested here, so the test environments install exactly that.
"""

from __future__ import annotations

import json
import re

import pytest

from tests.helpers import PKG, ROOT

LIBRARIES = ("utility-devices-lib", "utility-ha-lib", "utility-tariffs-lib")
RANGE = re.compile(r"([a-z-]+)>=(\d+\.\d+\.\d+),<1\.0")


def _floors() -> dict[str, str]:
    manifest = json.loads((PKG / "manifest.json").read_text(encoding="utf-8"))
    floors = {}
    for requirement in manifest["requirements"]:
        match = RANGE.fullmatch(requirement)
        assert match, requirement
        floors[match.group(1)] = match.group(2)
    return floors


def test_the_manifest_names_a_range_of_each_library_below_the_next_major_version() -> None:
    assert tuple(sorted(_floors())) == LIBRARIES


@pytest.mark.parametrize("name", ["requirements-test.txt", "tests/requirements-floor.txt"])
def test_each_test_environment_installs_the_floor_of_each_range(name: str) -> None:
    text = (ROOT / name).read_text(encoding="utf-8")
    pins = {line.strip() for line in text.splitlines() if line.startswith("utility-")}
    assert pins == {f"{library}=={floor}" for library, floor in _floors().items()}
