"""Energy sensors are suggested for a meter that is not set, by what their names say."""

from __future__ import annotations

from homeassistant.core import HomeAssistant

from custom_components.utility_tariffs.const import (
    CONF_BATTERY_CHARGE_ENERGY,
    CONF_BATTERY_DISCHARGE_ENERGY,
    CONF_EXPORT_ENERGY,
)
from custom_components.utility_tariffs.dashboard import (
    HintDetails,
    _hint_section,
)
from custom_components.utility_tariffs.meter_candidates import candidates

OPTIONAL = {
    "sensor.electricity_tariff_export_credit_this_bill_period",
    "sensor.electricity_tariff_solar_savings_this_bill_period",
    "sensor.electricity_tariff_battery_savings_this_bill_period",
}


def _energy(hass: HomeAssistant, entity_id: str, unit: str = "kWh", cls: str = "energy") -> None:
    hass.states.async_set(entity_id, "1", {"device_class": cls, "unit_of_measurement": unit})


async def test_sensors_are_found_by_what_their_names_say(hass: HomeAssistant) -> None:
    _energy(hass, "sensor.grid_export_energy")
    _energy(hass, "sensor.grid_import_energy")
    _energy(hass, "sensor.battery_charge_energy")
    _energy(hass, "sensor.battery_discharge_energy")
    _energy(hass, "sensor.battery_discharge_power", "W", "power")

    assert candidates(hass, CONF_EXPORT_ENERGY) == ["sensor.grid_export_energy"]
    assert candidates(hass, CONF_BATTERY_CHARGE_ENERGY) == ["sensor.battery_charge_energy"]
    assert candidates(hass, CONF_BATTERY_DISCHARGE_ENERGY) == ["sensor.battery_discharge_energy"]


async def test_a_sensor_already_chosen_is_not_suggested_again(hass: HomeAssistant) -> None:
    _energy(hass, "sensor.grid_export_energy")

    assert candidates(hass, CONF_EXPORT_ENERGY, {"sensor.grid_export_energy"}) == []


def test_the_note_shows_an_example_and_the_sensors_that_may_fit() -> None:
    details = HintDetails(
        "GBP",
        {
            CONF_EXPORT_ENERGY: ["sensor.grid_export_energy"],
            CONF_BATTERY_CHARGE_ENERGY: [],
        },
    )

    section = _hint_section(OPTIONAL, details)

    assert section is not None
    body = section["cards"][0]["content"]
    assert "for example 4.20 GBP" in body
    assert "this looks right: `sensor.grid_export_energy`." in body
    assert "**Energy put into the battery** (on the Battery page). No sensor" in body
    assert "(/config/integrations/integration/utility_tariffs)" in body  # a link, not directions
    assert "Energy used by the whole home" not in body  # not listed as unset here
