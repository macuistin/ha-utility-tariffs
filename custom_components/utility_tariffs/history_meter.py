"""Meters that exist only as history: a statistic an integration writes, with no sensor behind it.

A utility's own website gives the energy a day or more late, so Opower and integrations like it
write long-term statistics and make no sensor. Such a meter is chosen as a statistic and kept in
the same option as a sensor. Its id has a colon in it, which an entity id never has.
"""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.components.recorder.statistics import get_metadata
from homeassistant.helpers.recorder import get_instance

from .const import (
    CONF_EXPORT_ENERGY,
    CONF_EXPORT_HISTORY,
    CONF_HEATING_VALUE,
    CONF_IMPORT_ENERGY,
    CONF_IMPORT_HISTORY,
    CONF_KWH_PER_M3,
    SERVICE_GAS,
)
from .units import GAS_VOLUME_UNITS, meter_factor

if TYPE_CHECKING:

    from homeassistant.core import HomeAssistant

# The box a statistic is chosen in, for each meter that may be one.
HISTORY_FIELDS = {
    CONF_IMPORT_ENERGY: CONF_IMPORT_HISTORY,
    CONF_EXPORT_ENERGY: CONF_EXPORT_HISTORY,
}
_HOUR = timedelta(hours=1)
# A local day is 23 hours when the clocks go forward and 25 when they go back.
_SHORTEST_DAY, _LONGEST_DAY = timedelta(hours=23), timedelta(hours=25)


def is_history(meter: object) -> bool:
    """Whether a meter is a statistic with no sensor behind it."""
    return isinstance(meter, str) and ":" in meter


async def statistic_unit(hass: HomeAssistant, statistic: str) -> str | None:
    """What a statistic that adds up is counted in, or None when it is not one."""
    if "recorder" not in hass.config.components:
        return None
    found = await get_instance(hass).async_add_executor_job(
        lambda: get_metadata(hass, statistic_ids={statistic})
    )
    about = found[statistic][1] if statistic in found else None
    return about["unit_of_measurement"] if about and about["has_sum"] else None


async def join_history(
    hass: HomeAssistant, typed: dict[str, Any], service: str, unit: str
) -> tuple[dict[str, Any], dict[str, str]]:
    """The answers of a meter page with each statistic put in its meter's place, or why not.

    With an error the answers come back as they were typed, for the page to show again.
    """
    joined = {key: value for key, value in typed.items() if key not in HISTORY_FIELDS.values()}
    # Either way to give the energy in a cubic metre will do: only whether there is one counts here.
    per_m3 = typed.get(CONF_KWH_PER_M3) or typed.get(CONF_HEATING_VALUE)
    for meter, field in HISTORY_FIELDS.items():
        statistic = typed.get(field)
        if not statistic:
            continue
        if typed.get(meter):
            return typed, {field: "meter_and_history"}
        measured = await statistic_unit(hass, statistic)
        if meter_factor(unit, measured, per_m3) is None:
            if service == SERVICE_GAS and unit == "kWh" and measured in GAS_VOLUME_UNITS:
                return typed, {"base": "gas_needs_factor"}
            return typed, {field: "history_unreadable"}
        joined[meter] = statistic
    return joined, {}
