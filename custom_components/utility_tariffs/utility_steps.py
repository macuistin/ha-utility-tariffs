"""The pages of a custom utility, shared by first setup and the utility's own subentry flow.

  utility         its name, what it counts in and an icon
  utility_rates   the base price for one unit and the charges
  utility_more    a menu: add a timed rate, or go on
  utility_usage   a usage sensor, a typical use, or both. One of the two is needed

The prices are in Home Assistant's currency. They are held in the subentry and never sent anywhere.
"""

from __future__ import annotations

from datetime import date
from typing import Any

import voluptuous as vol
from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowHandler
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    IconSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TimeSelector,
)
from homeassistant.util import ulid as ulid_util
from utility_tariffs_lib.tariff import estimate_gaps

from .const import (
    CONF_ENTITY_KEY,
    CONF_ICON,
    CONF_IMPORT_ENERGY,
    CONF_MANUAL,
    CONF_NAME,
    CONF_RATE_CHANGES,
    CONF_SERVICE,
    CONF_TYPICAL_AMOUNT,
    CONF_UNIT,
    DOMAIN,
    MAX_BILL_START_DAY,
    SERVICE_CUSTOM,
    UNITS,
)
from .manual import definition_from, problem_with
from .option_fields import saved_typical, typical_fields
from .plan_steps import _schema
from .rate_change_steps import RateChangeSteps
from .units import meter_factor, shown_unit

_RATE_KEYS = (
    "base_rate_name", "base_rate", "standing_charge", "levy", "vat_rate", "vat_included",
    "bill_start_day",
)


def utility_names(hass: HomeAssistant, but: str | None = None) -> set[str]:
    """The names of the custom utilities already set up, leaving out the subentry *but*."""
    return {
        str(subentry.data[CONF_NAME]).casefold()
        for entry in hass.config_entries.async_entries(DOMAIN)
        for subentry in entry.subentries.values()
        if subentry.subentry_type == SERVICE_CUSTOM and subentry.subentry_id != but
    }


def new_key() -> str:
    """A key fixed for the life of a utility, so renaming it keeps its entities."""
    return f"{SERVICE_CUSTOM}_{ulid_util.ulid_now()[-10:].lower()}"


class UtilitySteps(RateChangeSteps, FlowHandler[Any, Any, Any]):
    """The pages. A flow says what to do with the finished settings in `_utility_ready`."""

    hass: HomeAssistant
    _utility: dict[str, Any]

    def _start_utility(self, saved: dict[str, Any] | None = None) -> None:
        """Begin the pages, from a utility's saved settings when it is being changed."""
        self._utility = dict(saved or {})
        self._rates: dict[str, Any] = dict(self._utility.get(CONF_MANUAL, {}))
        self._changes: list[dict[str, Any]] = list(self._utility.get(CONF_RATE_CHANGES, []))
        self._editing: str | None = None
        self._picked: date | None = None

    async def _utility_ready(self, data: dict[str, Any]) -> Any:
        raise NotImplementedError

    def _coordinator_of_utility(self) -> Any:
        return None

    async def async_step_utility(self, user_input: dict[str, Any] | None = None) -> Any:
        """The name, the unit and the icon. The unit is fixed once the utility is made."""
        errors: dict[str, str] = {}
        if user_input is not None:
            name = user_input[CONF_NAME].strip()
            if not name or name.casefold() in utility_names(self.hass, self._editing):
                errors[CONF_NAME] = "name_used"
            else:
                self._utility[CONF_NAME] = name
                self._utility.pop(CONF_ICON, None)
                if user_input.get(CONF_ICON):
                    self._utility[CONF_ICON] = user_input[CONF_ICON]
                if CONF_UNIT not in self._rates:
                    self._rates[CONF_UNIT] = UNITS[user_input[CONF_UNIT]]
                return await self.async_step_utility_rates()
        given = user_input or self._utility
        fields: dict[Any, Any] = {vol.Required(CONF_NAME, default=given.get(CONF_NAME, "")): str}
        if CONF_UNIT not in self._rates:
            fields[vol.Required(CONF_UNIT, default="l")] = SelectSelector(
                SelectSelectorConfig(
                    options=list(UNITS), translation_key="unit", mode=SelectSelectorMode.LIST
                )
            )
        icon = vol.Optional(CONF_ICON, description={"suggested_value": given.get(CONF_ICON)})
        fields[icon] = IconSelector()
        return self.async_show_form(
            step_id="utility", data_schema=_schema(fields), errors=errors, last_step=False
        )

    def _price(self, per: str) -> NumberSelector:
        return NumberSelector(
            NumberSelectorConfig(
                min=0, step="any", mode=NumberSelectorMode.BOX,
                unit_of_measurement=f"{self.hass.config.currency}/{per}",
            )
        )

    def _trial(self, rates: dict[str, Any]) -> str | None:
        return problem_with(rates, self._utility[CONF_NAME], self.hass.config.currency)

    async def async_step_utility_rates(self, user_input: dict[str, Any] | None = None) -> Any:
        errors: dict[str, str] = {}
        if user_input is not None:
            rates = {
                **self._rates,
                **user_input,
                "country": self.hass.config.country or "IE",
                "timezone": self.hass.config.time_zone,
            }
            rates.setdefault("periods", [])
            if self._trial(rates) is None:
                self._rates = rates
                return await self.async_step_utility_more()
            errors["base"] = "invalid_tariff"
        return self.async_show_form(
            step_id="utility_rates",
            data_schema=self._rates_schema(user_input or self._rates),
            errors=errors,
            last_step=False,
        )

    def _rates_schema(self, given: dict[str, Any]) -> Any:
        def field(key: str, default: Any) -> Any:
            return vol.Required(key, default=given.get(key, default))

        number = NumberSelectorMode.BOX
        return _schema(
            {
                field("base_rate_name", "Standard"): str,
                field("base_rate", 0.0): self._price(shown_unit(self._rates[CONF_UNIT])),
                field("standing_charge", 0.0): self._price("day"),
                field("levy", 0.0): self._price("month"),
                field("vat_rate", 0.0): NumberSelector(
                    NumberSelectorConfig(min=0, max=100, step="any", mode=number)
                ),
                field("vat_included", False): BooleanSelector(),
                field("bill_start_day", 1): NumberSelector(
                    NumberSelectorConfig(min=1, max=MAX_BILL_START_DAY, step=1, mode=number)
                ),
            }
        )

    async def async_step_utility_more(self, user_input: dict[str, Any] | None = None) -> Any:
        options = ["utility_period", "utility_usage"]
        if self._rates["periods"]:
            options.insert(1, "utility_clear")
        if self._editing is None:  # a utility being made can start with its earlier changes
            options.insert(options.index("utility_usage"), "rate_add")
        return self.async_show_menu(step_id="utility_more", menu_options=options)

    async def async_step_utility_clear(self, user_input: dict[str, Any] | None = None) -> Any:
        self._rates = {**self._rates, "periods": []}
        return await self.async_step_utility_more()

    async def async_step_utility_period(self, user_input: dict[str, Any] | None = None) -> Any:
        errors: dict[str, str] = {}
        if user_input is not None:
            period = {k: v for k, v in user_input.items() if v not in ("", None)}
            trial = {**self._rates, "periods": [*self._rates["periods"], period]}
            if user_input["start"] == user_input["end"]:
                errors["base"] = "empty_period"
            elif self._trial(trial):
                errors["base"] = "invalid_tariff"
            else:
                self._rates = trial
                return await self.async_step_utility_more()
        given = user_input or {}
        fields = {
            vol.Required("name", default=given.get("name", "Off peak")): str,
            vol.Required("rate", default=given.get("rate", 0.0)): self._price(
                shown_unit(self._rates[CONF_UNIT])
            ),
            vol.Required("start", default=given.get("start", "23:00:00")): TimeSelector(),
            vol.Required("end", default=given.get("end", "08:00:00")): TimeSelector(),
        }
        return self.async_show_form(
            step_id="utility_period", data_schema=_schema(fields), errors=errors,
            last_step=False,
        )

    async def async_step_utility_usage(self, user_input: dict[str, Any] | None = None) -> Any:
        """A usage sensor or a typical use. A utility with neither could never show a bill."""
        errors: dict[str, str] = {}
        if user_input is not None:
            usage = saved_typical(user_input)
            if user_input.get(CONF_IMPORT_ENERGY):
                usage[CONF_IMPORT_ENERGY] = user_input[CONF_IMPORT_ENERGY]
            if not usage:
                errors["base"] = "usage_needed"
            elif self._wrong_unit(usage):
                errors[CONF_IMPORT_ENERGY] = "wrong_unit"
            elif reason := self._refusal(usage):
                return self.async_abort(
                    reason="cannot_estimate", description_placeholders={"reason": reason}
                )
            else:
                return await self._utility_ready(self._finished(usage))
        given = user_input or self._utility
        sensor = vol.Optional(
            CONF_IMPORT_ENERGY,
            description={"suggested_value": given.get(CONF_IMPORT_ENERGY)},
        )
        fields = {
            sensor: EntitySelector(EntitySelectorConfig(domain="sensor")),
            **typical_fields(given, shown_unit(self._rates[CONF_UNIT])),
        }
        return self.async_show_form(
            step_id="utility_usage", data_schema=_schema(fields), errors=errors
        )

    def _wrong_unit(self, usage: dict[str, Any]) -> bool:
        """Whether the sensor chosen measures something else. One with no state yet is trusted."""
        state = self.hass.states.get(usage.get(CONF_IMPORT_ENERGY, ""))
        if state is None:
            return False
        measured = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT)
        return meter_factor(self._rates[CONF_UNIT], measured) is None

    def _refusal(self, usage: dict[str, Any]) -> str | None:
        """Why a bill cannot be estimated from a typical use alone, or None when it can."""
        if CONF_IMPORT_ENERGY in usage or CONF_TYPICAL_AMOUNT not in usage:
            return None
        definition = definition_from(self._rates, self._utility[CONF_NAME],
                                     self.hass.config.currency)
        return "; ".join(gap.reason for gap in estimate_gaps(definition)) or None

    def _finished(self, usage: dict[str, Any]) -> dict[str, Any]:
        name = self._utility[CONF_NAME]
        data = {
            CONF_SERVICE: SERVICE_CUSTOM,
            CONF_NAME: name,
            CONF_ENTITY_KEY: self._utility.get(CONF_ENTITY_KEY) or new_key(),
            CONF_MANUAL: {**self._rates, CONF_NAME: name},
            **usage,
        }
        changes = self._data_so_far().get(CONF_RATE_CHANGES)
        if changes:
            data[CONF_RATE_CHANGES] = list(changes)
        if CONF_ICON in self._utility:
            data[CONF_ICON] = self._utility[CONF_ICON]
        return data
