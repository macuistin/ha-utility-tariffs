"""Configure: a menu of pages, each opened, changed and returned from, and saved together.

  init        the first page: a row for each tariff followed, a row to add each of the others,
              the store and Done. Coming back to it saves
  tariff      one tariff: Plan, Bills and Meters, the same for every fuel, and Back
  plan_menu   choose a different plan through the same pages as setup (country, plan, area or
              own rates), the selling price and the windows
  meters_menu the electricity meters, the battery and the payback. Every other service has one page
  store       read the store again, or delete the saved files

A page goes back to the menu it was opened from (`_BACK_TO`), and saves on the way.

One entry holds both fuels, so this one flow changes either. A page keeps its answers on the flow
until the menu opens again. Then the plans, a new fuel and the settings of each fuel are applied
together in `_apply`, and the entry reloads once. Done only closes the flow.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from types import MappingProxyType
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlowResult, ConfigSubentry, OptionsFlow
from homeassistant.helpers.selector import (
    DateSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)
from homeassistant.util import dt as dt_util

from .backfill import async_fill_history
from .const import (
    CHEAP_BAND,
    CHEAP_RULES,
    CONF_BACKFILL_NOW,
    CONF_BATTERY_CAPACITY,
    CONF_BATTERY_CHARGE_ENERGY,
    CONF_BATTERY_COST,
    CONF_BATTERY_DISCHARGE_ENERGY,
    CONF_BATTERY_INSTALLED,
    CONF_BATTERY_SOC,
    CONF_BATTERY_WEAR,
    CONF_BILL_DAYS,
    CONF_BILL_FROM,
    CONF_BILL_MONTHS,
    CONF_BILL_START_DAY,
    CONF_BILL_START_MONTH,
    CONF_CHEAP_RULE,
    CONF_CLEAR_CACHE,
    CONF_CONDITIONS,
    CONF_CONNECTED_LOAD,
    CONF_CONTRACT_ENDS_ON,
    CONF_CONTRACT_REMINDER_DAYS,
    CONF_CORRECTIONS,
    CONF_COUNTRY,
    CONF_EXPORT_ENERGY,
    CONF_EXPORT_SINCE,
    CONF_EXPORT_TARIFF,
    CONF_GAS_FIGURES,
    CONF_GAS_FROM,
    CONF_HEATING_VALUE,
    CONF_HISTORY_START,
    CONF_HOUSE_ENERGY,
    CONF_IMPORT_ENERGY,
    CONF_IMPORT_HISTORY,
    CONF_KWH_PER_M3,
    CONF_MANUAL,
    CONF_MAX_METER_KW,
    CONF_PAST_PLANS,
    CONF_PEAK_METER,
    CONF_PRESSURE_FACTOR,
    CONF_REFRESH_NOW,
    CONF_SERVICE,
    CONF_SIGNED_UP_ON,
    CONF_SOLAR_COST,
    CONF_SOLAR_INSTALLED,
    CONF_SUPPLY_TARIFF,
    CONF_TYPICAL_AMOUNT,
    CONF_TYPICAL_PER,
    CONF_WINDOW_MINUTES,
    DEFAULT_WINDOW_MINUTES,
    FUEL_TITLES,
    MAX_WINDOW_MINUTES,
    MIN_WINDOW_MINUTES,
    NO_LOAD_SERVICES,
    ONE_METER_SERVICES,
    SERVICE_ELECTRICITY,
    SERVICE_GAS,
    SERVICE_HEATING,
    SERVICE_WATER,
    WINDOW_STEP_MINUTES,
)
from .correction import DEFAULT_MODE, MODES
from .energy_setup import SERVICES as ENERGY_SERVICES
from .energy_setup import EnergySetup
from .energy_suggest import energy_dashboard_meters, one_meter_dashboard_meter
from .fuel import Fuel
from .gas_energy import with_figure
from .history_meter import HISTORY_FIELDS, join_history
from .manual import priced_in
from .meter_check import reused_meter
from .option_fields import (
    _bill_fields,
    _day_count_fields,
    _meter_fields,
    _one_meter_fields,
    _saved_setup,
    gas_meter_errors,
    setup_fields,
    setup_meters,
)
from .options_summary import (
    battery_line,
    bills_line,
    meters_line,
    payback_line,
    tariff_line,
    windows_line,
)
from .peak import averages_months
from .peak_meter import known_peak_sensor
from .plan_memory import plans_to_remember
from .plan_steps import PLAN_KEYS, PlanSteps, _schema, entry_data, heating_offered
from .rates_day import RatesDaySteps, prices_differ

_LOGGER = logging.getLogger(__name__)
_INTS = (
    CONF_WINDOW_MINUTES, CONF_BILL_START_DAY, CONF_BILL_MONTHS, CONF_BILL_START_MONTH,
    CONF_BILL_DAYS, CONF_CONTRACT_REMINDER_DAYS,
)
_FLOATS = (
    CONF_KWH_PER_M3, CONF_BATTERY_CAPACITY, CONF_BATTERY_WEAR, CONF_CONNECTED_LOAD,
    CONF_MAX_METER_KW, CONF_TYPICAL_AMOUNT, CONF_SOLAR_COST, CONF_BATTERY_COST,
)

_METER_KEYS = (CONF_IMPORT_ENERGY, CONF_EXPORT_ENERGY, CONF_HOUSE_ENERGY, CONF_HISTORY_START)
_ONE_METER_KEYS = (
    CONF_IMPORT_ENERGY,
    CONF_KWH_PER_M3,
    CONF_GAS_FIGURES,
    CONF_HISTORY_START,
    CONF_TYPICAL_AMOUNT,
    CONF_TYPICAL_PER,
)
# What the gas page asks for that becomes one of the saved figures.
_FIGURE_KEYS = (CONF_HEATING_VALUE, CONF_PRESSURE_FACTOR, CONF_GAS_FROM)
_BATTERY_KEYS = (
    CONF_BATTERY_DISCHARGE_ENERGY,
    CONF_BATTERY_CHARGE_ENERGY,
    CONF_BATTERY_SOC,
    CONF_BATTERY_CAPACITY,
    CONF_BATTERY_WEAR,
)
_PAYBACK_KEYS = (
    CONF_SOLAR_COST, CONF_SOLAR_INSTALLED, CONF_BATTERY_COST, CONF_BATTERY_INSTALLED,
)
_BILL_KEYS = (
    CONF_BILL_START_DAY, CONF_BILL_MONTHS, CONF_BILL_START_MONTH, CONF_BILL_DAYS,
    CONF_BILL_FROM, CONF_SIGNED_UP_ON, CONF_CONDITIONS, CONF_CONTRACT_ENDS_ON,
    CONF_CONTRACT_REMINDER_DAYS,
)
_WINDOW_KEYS = (CONF_WINDOW_MINUTES, CONF_CHEAP_RULE)
# The menu a page was opened from. Saving the page goes back there.
_BACK_TO = {
    "bills": "tariff", "meters_gas": "tariff", "meters_water": "tariff",
    "meters_heating": "tariff",
    "windows": "plan_menu", "export": "plan_menu",
    "meters": "meters_menu", "battery": "meters_menu", "payback": "meters_menu",
}
_SERVICES = (SERVICE_ELECTRICITY, SERVICE_GAS, SERVICE_WATER)  # heating only if the store has some


@dataclass
class _StagedPlan:
    unique: str
    title: str
    data: dict[str, Any]
    switch_day: date | None = None  # changed own rates: the first day of the new ones


@dataclass
class _NewFuel:
    service: str
    plan: _StagedPlan
    options: dict[str, Any]


def _clean(key: str, raw: Any) -> Any:
    """The value to keep for a field, or None to leave the option out."""
    if key == CONF_WINDOW_MINUTES:
        return int(raw)
    if key == CONF_CHEAP_RULE:
        return None if raw in (None, CHEAP_BAND) else raw
    if key in _FLOATS:
        return None if raw is None else float(raw)
    if key in _INTS:
        return int(raw) if raw else None
    return raw or None


def _number(unit: str | None = None) -> Any:
    config = NumberSelectorConfig(min=0, step="any", mode=NumberSelectorMode.BOX)
    if unit:
        config["unit_of_measurement"] = unit
    return NumberSelector(config)


def _export_selector(choices: dict[str, str]) -> Any:
    items = [SelectOptionDict(value=value, label=name) for value, name in choices.items()]
    return SelectSelector(SelectSelectorConfig(options=items, mode=SelectSelectorMode.DROPDOWN))


def _suggest(key: str, options: Any) -> Any:
    return vol.Optional(key, description={"suggested_value": options.get(key)})


def _answers(user_input: dict[str, Any], keys: tuple[str, ...]) -> dict[str, Any]:
    """What was typed for each of *keys*. A box left empty is a meter cleared."""
    return {key: user_input.get(key) for key in keys}


def _meter_page_fields(options: dict[str, Any]) -> dict[Any, Any]:
    fields = {
        key: value
        for key, value in _meter_fields(options).items()
        if str(key) in (*_METER_KEYS, *HISTORY_FIELDS.values())
    }
    fields[_suggest(CONF_MAX_METER_KW, options)] = _number("kW")
    return fields


def _battery_page_fields(options: dict[str, Any]) -> dict[Any, Any]:
    energy = EntitySelector(EntitySelectorConfig(domain="sensor", device_class="energy"))
    charge = EntitySelector(EntitySelectorConfig(domain="sensor", device_class="battery"))
    return {
        _suggest(CONF_BATTERY_DISCHARGE_ENERGY, options): energy,
        _suggest(CONF_BATTERY_CHARGE_ENERGY, options): energy,
        _suggest(CONF_BATTERY_SOC, options): charge,
        _suggest(CONF_BATTERY_CAPACITY, options): _number("kWh"),
        _suggest(CONF_BATTERY_WEAR, options): _number(),
    }


def _payback_page_fields(options: dict[str, Any]) -> dict[Any, Any]:
    return {
        _suggest(key, options): _number() if key in _FLOATS else DateSelector()
        for key in _PAYBACK_KEYS
    }


class TariffOptionsFlow(PlanSteps, RatesDaySteps, OptionsFlow):
    """The pages for every service. Each return to the menu saves, and reloads the entry once."""

    def __init__(self) -> None:
        super().__init__()
        self._changes: dict[str, dict[str, Any]] = {}  # each followed fuel's changed settings
        self._new_plans: dict[str, _StagedPlan] = {}  # a new plan for each fuel already followed
        self._new_fuel: _NewFuel | None = None
        self._changed_rates: _StagedPlan | None = None  # waiting for their first day
        self._refresh = False
        self._clear = False
        self._backfill: set[str] = set()  # fuels whose history is filled when saved
        self._saved_on_the_way = False  # saved going back to a tariff page, not yet said
        self._energy_saved = False  # the Energy dashboard was just updated

    # -- what each fuel is and what would change -------------------------------------------------

    def _sub(self, service: str) -> ConfigSubentry | None:
        """The subentry that follows this fuel, or None when it is not followed yet."""
        for subentry in self.config_entry.subentries.values():
            if subentry.subentry_type == service:
                return subentry
        return None

    def _stage_corrections(self, mode: str) -> None:
        """Keep the chosen mode for each followed fuel whose saved mode it differs from."""
        for service in self._followed():
            if self._options_of(service).get(CONF_CORRECTIONS, DEFAULT_MODE) != mode:
                self._changes.setdefault(service, {})[CONF_CORRECTIONS] = mode

    def _followed(self) -> list[str]:
        """The fuels this entry follows, electricity first."""
        return sorted({c.service for c in self.config_entry.runtime_data.values()})

    def _plan_of(self, service: str) -> Mapping[str, Any]:
        """A fuel's plan, the one chosen here before the one saved."""
        if staged := self._new_plans.get(service):
            return staged.data
        sub = self._sub(service)
        return sub.data if sub else {}

    def _options_of(self, service: str) -> dict[str, Any]:
        """A followed fuel's settings with the changes made here."""
        sub = self._sub(service)
        merged = dict(sub.data) if sub else {}
        for key, value in self._changes.get(service, {}).items():
            if value is None:
                merged.pop(key, None)
            else:
                merged[key] = value
        return merged

    def _dirty(self) -> bool:
        return bool(
            self._new_plans
            or any(self._changes.values())
            or self._new_fuel
            or self._refresh
            or self._clear
            or self._backfill
        )

    def _current_country(self) -> str | None:
        sub = self._sub(self._service)
        country = sub.data.get("country") if sub else None
        return country if isinstance(country, str) else None

    def _tariff_line(self, service: str) -> str:
        """What the Electricity tariff and Gas tariff rows say: the plan now, or the one chosen."""
        sub = self._sub(service)
        if sub is None:
            if self._new_fuel and self._new_fuel.service == service:
                return f"{self._new_fuel.plan.title} is added when you save"
            return f"not followed yet, choose a {service} plan"
        staged = self._new_plans.get(service)
        name = Fuel(self.config_entry, sub.subentry_id).title
        line = tariff_line(name, sub.data, staged.title if staged else None)
        options = self._options_of(service)
        if any(options.get(k) for k in (CONF_BILL_START_DAY, CONF_BILL_MONTHS, CONF_BILL_DAYS)):
            line += f", {bills_line(options)}"
        return line

    def _meters_line(self, service: str) -> str:
        line = meters_line(self._options_of(service), service)
        return line + (", history is filled when you save" if service in self._backfill else "")

    # -- the menu --------------------------------------------------------------------------------

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """The first page: a row for each tariff followed, and one to add each of the others."""
        self._service = SERVICE_ELECTRICITY
        saved = await self._apply() if self._dirty() else self._saved_on_the_way
        self._saved_on_the_way = False
        pages = [
            f"tariff_{service}" if self._sub(service) else f"add_{service}"
            for service in _SERVICES
        ]
        if self._sub(SERVICE_HEATING):
            pages.append("tariff_heating")
        elif self._has_store() and await heating_offered(self.hass):
            pages.append("add_heating")
        if self._has_store():
            pages.append("store")
        pages.append("done")
        return self.async_show_menu(
            step_id="init",
            menu_options=pages,
            description_placeholders={
                "saved": "Your changes are saved.\n\n" if saved else "",
                "electricity_summary": self._tariff_line(SERVICE_ELECTRICITY),
                "gas_summary": self._tariff_line(SERVICE_GAS),
                "water_summary": self._tariff_line(SERVICE_WATER),
                "heating_summary": self._tariff_line(SERVICE_HEATING),
                "store_summary": self._store_line(),
            },
        )

    def _has_store(self) -> bool:
        """The store is read for every plan except the household's own rates."""
        return any(CONF_MANUAL not in sub.data for sub in self.config_entry.subentries.values())

    def _store_line(self) -> str:
        if self._clear:
            return "the saved files will be deleted and read again when you save"
        if self._refresh:
            return "the store will be read again when you save"
        return "read the store again, or delete the saved files"

    # -- the tariff ------------------------------------------------------------------------------

    async def async_step_tariff_electricity(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._tariff_of(SERVICE_ELECTRICITY)

    async def async_step_tariff_gas(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._tariff_of(SERVICE_GAS)

    async def async_step_tariff_water(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._tariff_of(SERVICE_WATER)

    async def async_step_tariff_heating(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._tariff_of(SERVICE_HEATING)

    async def async_step_add_electricity(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._tariff_of(SERVICE_ELECTRICITY)

    async def async_step_add_gas(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._tariff_of(SERVICE_GAS)

    async def async_step_add_water(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._tariff_of(SERVICE_WATER)

    async def async_step_add_heating(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._tariff_of(SERVICE_HEATING)

    async def _tariff_of(self, service: str) -> ConfigFlowResult:
        """Open one fuel. A fuel not followed yet is added with the setup pages."""
        self._service = service
        self._reset_pick()
        if self._sub(service) is None:
            return await self.async_step_country()
        return await self.async_step_tariff()

    async def async_step_tariff(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """One tariff: its plan, its bills and its meters. The same three for every fuel."""
        one_meter = self._service in ONE_METER_SERVICES
        meters = f"meters_{self._service}" if one_meter else "meters_menu"
        energy = ["energy"] if self._service in ENERGY_SERVICES else []
        return self.async_show_menu(
            step_id="tariff",
            menu_options=["plan_menu", "bills", meters, *energy, "init"],
            description_placeholders={
                "tariff_summary": self._tariff_line(self._service),
                "bills_summary": bills_line(self._options_of(self._service)),
                "meters_summary": self._meters_line(self._service),
            },
        )

    async def async_step_energy(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """What the Energy dashboard would take from this tariff, with a row to do it."""
        setup = self._energy_setup()
        saved, self._energy_saved = self._energy_saved, False
        if setup is None:  # the entry is still reloading after the last save
            return await self.async_step_tariff()
        text, pending = await setup.describe(saved=saved)
        return self.async_show_menu(
            step_id="energy",
            menu_options=["energy_apply", "tariff"] if pending else ["tariff"],
            description_placeholders={"changes": text},
        )

    async def async_step_energy_apply(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if setup := self._energy_setup():
            await setup.save()
            self._energy_saved = True
        return await self.async_step_energy()

    def _energy_setup(self) -> EnergySetup | None:
        sub = self._sub(self._service)
        coordinator = getattr(self.config_entry, "runtime_data", {}).get(
            sub.subentry_id if sub else None
        )
        return None if coordinator is None else EnergySetup(self.hass, coordinator)

    async def async_step_plan_menu(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """The plan of one tariff. The sensors keep their names and history."""
        pages = ["country", "windows"]
        if self._saved_rates() is not None:
            pages.insert(0, "manual_edit")
        if await self._export_choices():
            pages.insert(-1, "export")
        return self.async_show_menu(
            step_id="plan_menu",
            menu_options=[*pages, "tariff"],
            description_placeholders={
                "tariff_summary": self._tariff_line(self._service),
                "windows_summary": windows_line(self._options_of(self._service)),
            },
        )

    async def async_step_meters_menu(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """The electricity meters, with the battery and what solar and the battery cost."""
        options = self._options_of(SERVICE_ELECTRICITY)
        return self.async_show_menu(
            step_id="meters_menu",
            menu_options=["meters", "battery", "payback", "tariff"],
            description_placeholders={
                "meters_summary": self._meters_line(SERVICE_ELECTRICITY),
                "battery_summary": battery_line(options),
                "payback_summary": payback_line(options),
            },
        )

    def _saved_rates(self) -> dict[str, Any] | None:
        sub = self._sub(self._service)
        return sub.data.get(CONF_MANUAL) if sub else None

    async def _export_choices(self) -> dict[str, str]:
        """The export tariffs the followed electricity plan can be paired with, as
        `country/provider/tariff` to a name. None for another fuel, own rates, a plan of two
        parts, or a store that cannot be read."""
        sub = self._sub(SERVICE_ELECTRICITY)
        if self._service != SERVICE_ELECTRICITY or sub is None:
            return {}
        if CONF_MANUAL in sub.data or CONF_SUPPLY_TARIFF in sub.data:
            return {}
        country = str(sub.data[CONF_COUNTRY])
        return await self._export_plans(country)

    async def async_step_export(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """What the household is paid for exported power, and since when."""
        options = self._options_of(SERVICE_ELECTRICITY)
        fields = {
            _suggest(CONF_EXPORT_TARIFF, options): _export_selector(await self._export_choices()),
            _suggest(CONF_EXPORT_SINCE, options): DateSelector(),
        }
        keys = (CONF_EXPORT_TARIFF, CONF_EXPORT_SINCE)
        return await self._page("export", fields, keys, user_input)

    async def _plan_ready(
        self, unique: str, title: str, plan: dict[str, Any]
    ) -> ConfigFlowResult:
        """A plan was chosen. Keep it until Save changes, or ask for a new fuel's meters."""
        target = self._sub(self._service)
        taken = [
            sub
            for sub in self.config_entry.subentries.values()
            if sub.unique_id == unique and (target is None or sub.subentry_id != target.subentry_id)
        ]
        if taken:
            return self.async_abort(reason="already_configured")
        staged = _StagedPlan(unique, title, plan)
        if target is None:
            self._new_fuel = _NewFuel(self._service, staged, {})
            return await self._new_options_page(None)
        if unique == target.unique_id:
            self._new_plans.pop(self._service, None)
            saved = target.data.get(CONF_MANUAL)
            if CONF_MANUAL in plan and saved and prices_differ(saved, plan[CONF_MANUAL]):
                self._changed_rates = staged
                return await self.async_step_rates_day()
            if CONF_MANUAL in plan and plan[CONF_MANUAL] != saved:  # a new name, no new price
                self._new_plans[self._service] = staged
            return await self.async_step_init()
        self._new_plans[self._service] = staged
        return await self.async_step_plan_bills()

    async def _rates_day_chosen(self, day: date | None) -> ConfigFlowResult:
        staged = self._changed_rates
        assert staged is not None
        staged.switch_day = day
        self._new_plans[self._service] = staged
        return await self.async_step_init()

    async def async_step_plan_bills(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """The page after a plan is chosen: where a bill starts and how long it runs."""
        return await self._bills_page("plan_bills", user_input)

    async def async_step_bills(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """The bill dates of the fuel chosen on the tariff page, without changing its plan."""
        return await self._bills_page("bills", user_input)

    async def _bills_page(
        self, step_id: str, user_input: dict[str, Any] | None
    ) -> ConfigFlowResult:
        keys: tuple[str, ...] = _BILL_KEYS
        if self._service not in NO_LOAD_SERVICES:
            keys = (*_BILL_KEYS, CONF_CONNECTED_LOAD)
        if user_input and user_input.get(CONF_BILL_DAYS) and not user_input.get(CONF_BILL_FROM):
            typed = {**self._options_of(self._service), **_answers(user_input, keys)}
            return self.async_show_form(
                step_id=step_id,
                data_schema=_schema(self._bill_fields_for(self._service, typed)),
                errors={CONF_BILL_FROM: "bill_from_needed"},
            )
        fields = self._bill_fields_for(self._service, self._options_of(self._service))
        return await self._page(step_id, fields, keys, user_input)

    def _bill_fields_for(self, service: str, options: dict[str, Any]) -> dict[Any, Any]:
        fields = {**_bill_fields(options), **_day_count_fields(options)}
        if service not in NO_LOAD_SERVICES:
            fields[_suggest(CONF_CONNECTED_LOAD, options)] = _number("kW")
        return fields

    # -- one page for each topic -----------------------------------------------------------------

    async def _page(
        self,
        step_id: str,
        fields: dict[Any, Any],
        keys: tuple[str, ...],
        user_input: dict[str, Any] | None,
    ) -> ConfigFlowResult:
        """A page of the fuel in `_service`. Its answers are kept for that fuel."""
        if user_input is None:
            return self.async_show_form(step_id=step_id, data_schema=_schema(fields))
        changes = self._changes.setdefault(self._service, {})
        changes.update({key: _clean(key, user_input.get(key)) for key in keys})
        back = _BACK_TO.get(step_id)
        if back is None:
            return await self.async_step_init()
        if self._dirty():  # the first page is not passed on the way, so save here
            self._saved_on_the_way = await self._apply()
        menu: ConfigFlowResult = await getattr(self, f"async_step_{back}")()
        return menu

    async def async_step_meters(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        self._service = SERVICE_ELECTRICITY
        options = self._options_of(SERVICE_ELECTRICITY)
        extra = self._peak_field(options)
        keys = (*_METER_KEYS, CONF_MAX_METER_KW, *map(str, extra))
        if user_input is not None:
            user_input, errors = await join_history(
                self.hass, user_input, SERVICE_ELECTRICITY, "kWh"
            )
            if errors:
                fields = {**_meter_page_fields(user_input), **self._peak_field(user_input)}
                return self._meters_again("meters", fields, errors)
            if clash := reused_meter({**options, **_answers(user_input, _METER_KEYS)}):
                options = {**options, **_answers(user_input, keys)}
                fields = {**_meter_page_fields(options), **self._peak_field(options)}
                return self._meter_clash("meters", fields, clash)
        fields = {**_meter_page_fields(options), **extra}
        return await self._meters_page("meters", fields, keys, user_input)

    def _peak_field(self, options: dict[str, Any]) -> dict[Any, Any]:
        """The meter's own monthly peak, on a plan that charges for the average of months. One
        chosen for an earlier plan stays on the page, so that it can be cleared."""
        chosen = options.get(CONF_PEAK_METER) or self._options_of(SERVICE_ELECTRICITY).get(
            CONF_PEAK_METER
        )
        if not chosen and not any(map(averages_months, self.config_entry.runtime_data.values())):
            return {}
        shown = {CONF_PEAK_METER: options.get(CONF_PEAK_METER) or known_peak_sensor(self.hass)}
        return {_suggest(CONF_PEAK_METER, shown): EntitySelector(
            EntitySelectorConfig(domain="sensor", device_class="power")
        )}

    def _meters_again(
        self, step_id: str, fields: dict[Any, Any], errors: dict[str, str]
    ) -> ConfigFlowResult:
        """Show a page of meters again with what was typed, and what is wrong with it."""
        fields[vol.Optional(CONF_BACKFILL_NOW)] = bool
        return self.async_show_form(step_id=step_id, data_schema=_schema(fields), errors=errors)

    def _meter_clash(
        self, step_id: str, fields: dict[Any, Any], entity: str
    ) -> ConfigFlowResult:
        """Show the page again, with what was typed, because one sensor is two meters."""
        return self.async_show_form(
            step_id=step_id,
            data_schema=_schema(fields),
            errors={"base": "meter_reused"},
            description_placeholders={"entity": entity},
        )

    async def async_step_meters_gas(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._one_meter_page(SERVICE_GAS, user_input)

    async def async_step_meters_water(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._one_meter_page(SERVICE_WATER, user_input)

    async def async_step_meters_heating(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._one_meter_page(SERVICE_HEATING, user_input)

    async def _one_meter_page(
        self, service: str, user_input: dict[str, Any] | None
    ) -> ConfigFlowResult:
        self._service = service
        priced = priced_in({**self._plan_of(service), CONF_SERVICE: service})
        saved = self._options_of(service)
        if user_input is not None:
            user_input, errors = await join_history(self.hass, user_input, service, priced)
            if service == SERVICE_GAS:
                errors = errors or gas_meter_errors(self.hass, user_input, priced)
            if errors:
                typed = {**saved, **_answers(user_input, (*_ONE_METER_KEYS, *_FIGURE_KEYS))}
                typed[CONF_IMPORT_HISTORY] = user_input.get(CONF_IMPORT_HISTORY)
                fields = _one_meter_fields(typed, service, priced, dated=True)
                return self._meters_again(f"meters_{service}", fields, errors)
            if service == SERVICE_GAS and priced == "kWh":
                figure = with_figure(saved, user_input, dt_util.now().date())
                user_input = {**user_input, **figure}
        fields = _one_meter_fields(saved, service, priced, dated=True)
        return await self._meters_page(f"meters_{service}", fields, _ONE_METER_KEYS, user_input)

    async def _meters_page(
        self,
        step_id: str,
        fields: dict[Any, Any],
        keys: tuple[str, ...],
        user_input: dict[str, Any] | None,
    ) -> ConfigFlowResult:
        """The meters, with a tick to fill the history from their statistics when you save."""
        fields[vol.Optional(CONF_BACKFILL_NOW, default=self._service in self._backfill)] = bool
        if user_input is not None and user_input.get(CONF_BACKFILL_NOW):
            if not user_input.get(CONF_IMPORT_ENERGY):
                return self.async_show_form(
                    step_id=step_id,
                    data_schema=_schema(fields),
                    errors={"base": "backfill_needs_meter"},
                )
        if user_input is not None:
            if user_input.get(CONF_BACKFILL_NOW):
                self._backfill.add(self._service)
            else:
                self._backfill.discard(self._service)
            if user_input.get(CONF_TYPICAL_AMOUNT) is None:  # a span alone says nothing
                user_input = {k: v for k, v in user_input.items() if k != CONF_TYPICAL_PER}
        return await self._page(step_id, fields, keys, user_input)

    async def async_step_battery(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        self._service = SERVICE_ELECTRICITY
        options = self._options_of(SERVICE_ELECTRICITY)
        if user_input is not None:
            if clash := reused_meter({**options, **_answers(user_input, _BATTERY_KEYS)}):
                options = {**options, **_answers(user_input, _BATTERY_KEYS)}
                return self._meter_clash("battery", _battery_page_fields(options), clash)
        return await self._page("battery", _battery_page_fields(options), _BATTERY_KEYS, user_input)

    async def async_step_payback(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """What solar and the battery cost and when they were installed, for the payback date."""
        self._service = SERVICE_ELECTRICITY
        options = self._options_of(SERVICE_ELECTRICITY)
        if user_input is not None:
            typed = {**options, **_answers(user_input, _PAYBACK_KEYS)}
            if any(
                bool(typed[cost]) != bool(typed[day])
                for cost, day in (_PAYBACK_KEYS[:2], _PAYBACK_KEYS[2:])
            ):
                return self.async_show_form(
                    step_id="payback",
                    data_schema=_schema(_payback_page_fields(typed)),
                    errors={"base": "cost_and_day"},
                )
        return await self._page(
            "payback", _payback_page_fields(options), _PAYBACK_KEYS, user_input
        )

    async def async_step_windows(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        options = self._options_of(self._service)
        minutes = NumberSelectorConfig(
            min=MIN_WINDOW_MINUTES,
            max=MAX_WINDOW_MINUTES,
            step=WINDOW_STEP_MINUTES,
            mode=NumberSelectorMode.BOX,
            unit_of_measurement="min",
        )
        fields = {
            vol.Required(
                CONF_WINDOW_MINUTES,
                default=options.get(CONF_WINDOW_MINUTES, DEFAULT_WINDOW_MINUTES),
            ): NumberSelector(minutes),
            vol.Required(CONF_CHEAP_RULE, default=options.get(CONF_CHEAP_RULE, CHEAP_BAND)): (
                SelectSelector(
                    SelectSelectorConfig(options=list(CHEAP_RULES), translation_key="cheap_rule")
                )
            ),
        }
        return await self._page("windows", fields, _WINDOW_KEYS, user_input)

    async def async_step_store(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Read the store again, or delete the saved files. Both happen when you save."""
        errors: dict[str, str] = {}
        if user_input is not None:
            clear = bool(user_input.get(CONF_CLEAR_CACHE))
            if clear and any(c.access.offline for c in self.config_entry.runtime_data.values()):
                errors["base"] = "clear_while_offline"  # the files are all there is to run on
            else:
                self._refresh = bool(user_input.get(CONF_REFRESH_NOW))
                self._clear = clear
                self._stage_corrections(user_input[CONF_CORRECTIONS])
                return await self.async_step_init()
        followed = self._followed()
        chosen = self._options_of(followed[0]).get(CONF_CORRECTIONS, DEFAULT_MODE)
        fields = {
            vol.Optional(CONF_REFRESH_NOW, default=self._refresh): bool,
            vol.Optional(CONF_CLEAR_CACHE, default=self._clear): bool,
            vol.Required(CONF_CORRECTIONS, default=chosen): SelectSelector(
                SelectSelectorConfig(options=list(MODES), translation_key="corrections")
            ),
        }
        return self.async_show_form(step_id="store", data_schema=_schema(fields), errors=errors)

    # -- the fuel that is not followed yet -------------------------------------------------------

    async def async_step_new_options(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._new_options_page(user_input)

    async def async_step_new_options_gas(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._new_options_page(user_input)

    async def async_step_new_options_water(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._new_options_page(user_input)

    async def async_step_new_options_heating(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._new_options_page(user_input)

    async def _new_options_page(self, user_input: dict[str, Any] | None) -> ConfigFlowResult:
        """The new fuel's meters and bill dates, suggested from the Energy dashboard."""
        fuel = self._new_fuel
        assert fuel is not None  # noqa: S101  set by _plan_ready before this page
        one_meter = fuel.service in ONE_METER_SERVICES
        step_id = f"new_options_{fuel.service}" if one_meter else "new_options"
        priced = priced_in({**fuel.plan.data, CONF_SERVICE: fuel.service})
        errors: dict[str, str] = {}
        if user_input is not None:
            shown, errors = await setup_meters(self.hass, user_input, fuel.service, priced)
            if not errors:
                fuel.options = _saved_setup(shown)
                return await self.async_step_init()
        elif one_meter:
            shown = await one_meter_dashboard_meter(self.hass, fuel.service)
        else:
            shown = await energy_dashboard_meters(self.hass)
        fields = setup_fields(shown, fuel.service, priced)
        return self.async_show_form(step_id=step_id, data_schema=_schema(fields), errors=errors)

    # -- save ------------------------------------------------------------------------------------

    async def async_step_done(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Close Configure. Every change was saved when the menu last opened."""
        return self.async_create_entry(data={})

    async def _apply(self) -> bool:
        """Write the plans, the settings and the new fuel together, and reload the entry once."""
        entry = self.config_entry
        changed = self._write_fuels()
        if (self._refresh or self._clear) and not changed:
            for coordinator in entry.runtime_data.values():
                await coordinator.async_refresh_store(clear=self._clear)
        for service in self._backfill:
            if service not in changed:
                await self._fill_history(service)  # a reload does it too, so only without one
        if self._new_fuel:
            self._add_fuel(self._new_fuel)  # adding a fuel reloads the entry by itself
        elif changed or self._refresh or self._clear:
            self.hass.config_entries.async_schedule_reload(entry.entry_id)
        self._forget_staged()
        return True

    def _forget_staged(self) -> None:
        """What was written is now the saved state, so the next page starts from it."""
        self._changes.clear()
        self._new_plans.clear()
        self._new_fuel = None
        self._refresh = False
        self._clear = False
        self._backfill.clear()

    def _write_fuels(self) -> set[str]:
        """Save each fuel that has a staged plan or changed settings. Returns the fuels changed."""
        changed: set[str] = set()
        for service in {*self._changes, *self._new_plans}:
            sub = self._sub(service)
            if sub is None or not (self._changes.get(service) or service in self._new_plans):
                continue
            self._write(sub, service)
            changed.add(service)
        return changed

    def _write(self, sub: ConfigSubentry, service: str) -> None:
        """Move a fuel to its staged plan and settings. Its entity key stays, so its entities do."""
        settings = self._options_of(service)
        plan = self._new_plans.get(service)
        unique = sub.unique_id
        if plan is not None:
            key = Fuel(self.config_entry, sub.subentry_id).key
            kept = {k: v for k, v in settings.items() if k not in PLAN_KEYS}
            if plan.switch_day is not None:
                kept[CONF_PAST_PLANS] = plans_to_remember(sub.data, plan.switch_day, PLAN_KEYS)
            settings = {**kept, **entry_data(plan.data, service, plan.title, key)}
            unique = plan.unique
        self.hass.config_entries.async_update_subentry(
            self.config_entry, sub, data=settings, title=FUEL_TITLES[service], unique_id=unique
        )

    async def _fill_history(self, service: str) -> None:
        for coordinator in self.config_entry.runtime_data.values():
            if coordinator.service != service or coordinator.accountant is None:
                continue
            try:
                await async_fill_history(coordinator, coordinator.accountant)
            except (OSError, ValueError, KeyError, TypeError) as err:
                _LOGGER.warning("The meter history could not be filled: %s", err)

    def _add_fuel(self, fuel: _NewFuel) -> None:
        """Follow a fuel that was not followed yet, with its plan, meters and bill dates."""
        data = {**entry_data(fuel.plan.data, fuel.service, fuel.plan.title, fuel.plan.unique)}
        data.update(fuel.options)
        self.hass.config_entries.async_add_subentry(
            self.config_entry,
            ConfigSubentry(
                data=MappingProxyType(data),
                subentry_type=fuel.service,
                title=FUEL_TITLES[fuel.service],
                unique_id=fuel.plan.unique,
            ),
        )
