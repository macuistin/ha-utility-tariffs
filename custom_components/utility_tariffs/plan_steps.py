"""The pages that choose a plan, shared by setup and Configure: country, plan, area, own rates."""

from __future__ import annotations

import logging
from dataclasses import dataclass, replace
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.core import HomeAssistant
from homeassistant.helpers.selector import (
    CountrySelector,
    CountrySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TimeSelector,
)
from homeassistant.helpers.translation import async_get_translations
from homeassistant.util import dt as dt_util
from utility_tariffs_lib.tariffstore import StoreError
from utility_tariffs_lib.tariffstore.day_ahead import DayAheadArea

from .const import (
    CONF_AREA,
    CONF_COUNTRY,
    CONF_ENTITY_KEY,
    CONF_MANUAL,
    CONF_MARKET_AREA,
    CONF_MARKET_SERIES,
    CONF_NAME,
    CONF_PRICE_UNIT,
    CONF_PROVIDER,
    CONF_QUANTITY_UNIT,
    CONF_REGION,
    CONF_SERVICE,
    CONF_SUPPLY_AREA,
    CONF_SUPPLY_PROVIDER,
    CONF_SUPPLY_TARIFF,
    CONF_TARIFF,
    CONF_TYPED_UNIT,
    DOMAIN,
    PRICE_UNITS,
    SERVICE_ELECTRICITY,
    SERVICE_GAS,
    SERVICE_WATER,
)
from .country_reason import PAIRED, reason_for
from .helper.store_access import TariffStoreAccess
from .labels import async_labels
from .manual import CountryDefaults, market_areas, priced_in, problem_with
from .manual_templates import BLANK, TEMPLATES, Template, timed_period, typed_shape
from .store import price_access, store_access
from .timed_rate_steps import TimedRateSteps
from .typed_unit import as_saved, as_typed
from .units import shown_unit

# What a plan stores, replaced when the plan changes. The rest of a fuel's settings is kept.
PLAN_KEYS = (
    CONF_COUNTRY, CONF_REGION, CONF_PROVIDER, CONF_TARIFF, CONF_AREA, CONF_MANUAL, CONF_NAME,
    CONF_SUPPLY_PROVIDER, CONF_SUPPLY_TARIFF, CONF_SUPPLY_AREA,
)
SUPPLY = "supply"
NETWORK = "network"
SUPPLY_PREFIX = "supply_"
OWN_RATES = "own_rates"  # the key of the first choice label in the translations
_LOGGER = logging.getLogger(__name__)
STORE_ERRORS = (StoreError, OSError, ValueError, KeyError, TypeError)
SINGLE_AREA = "all"


def _schema(fields: dict[Any, Any]) -> Any:
    # Typed as Any: Home Assistant 2026.10 types form schemas as probatio, while the minimum
    # supported release (2026.5) still builds them with voluptuous. Both accept either at run time.
    return vol.Schema(fields)


def _choice(key: str, options: dict[str, str]) -> Any:
    items = [SelectOptionDict(value=value, label=label) for value, label in options.items()]
    return _schema({vol.Required(key): SelectSelector(SelectSelectorConfig(options=items))})


def service_data(service: str) -> dict[str, str]:
    """The service, written only when it is not the default so older entries read the same."""
    return {} if service == SERVICE_ELECTRICITY else {CONF_SERVICE: service}


def entry_data(plan: dict[str, Any], service: str, title: str, key: str) -> dict[str, Any]:
    """What an entry stores for a plan. The key fixes its entity ids, so a new plan keeps them."""
    return {**plan, **service_data(service), CONF_NAME: title, CONF_ENTITY_KEY: key}


@dataclass(frozen=True)
class _Plan:
    provider: str
    tariff: str
    provider_name: str
    tariff_name: str
    component: str | None = None  # "network" or "supply" for a plan that prices half a bill


def _choices(plans: dict[str, _Plan], own_rates: str | None) -> dict[str, _Plan | None]:
    """Readable name to plan, own rates first. A name two plans share gets the plan id added."""
    ordered = sorted(plans.values(), key=lambda p: (p.provider_name, p.tariff_name))
    names = [f"{p.provider_name} \u2013 {p.tariff_name}" for p in ordered]
    choices: dict[str, _Plan | None] = {} if own_rates is None else {own_rates: None}
    for name, plan in zip(names, ordered, strict=True):
        choices[f"{name} ({plan.tariff})" if names.count(name) > 1 else name] = plan
    return choices


def _plan_schema(names: list[str], previous: dict[str, Any] | None) -> Any:
    """A searchable list. `custom_value` is what gives the frontend its search box."""
    selector = SelectSelector(
        SelectSelectorConfig(options=names, mode=SelectSelectorMode.DROPDOWN, custom_value=True)
    )
    default = (previous or {}).get(CONF_TARIFF)
    key = vol.Required(CONF_TARIFF, description={"suggested_value": default})
    return _schema({key: selector})


def _progress(step: int) -> dict[str, str]:
    """Which step this page is. The total is not known: the area page only follows some plans."""
    return {"step": str(step)}


class PlanSteps(TimedRateSteps):
    """Country, supplier and plan together, an area where the plan has one, or own rates.

    Setup and Configure both mix this in. Each says what to do with the chosen plan in
    `_plan_ready`, and which country the plan list starts at in `_current_country`.
    """

    hass: HomeAssistant

    def __init__(self) -> None:
        self._service = SERVICE_ELECTRICITY
        self._reset_pick()

    def _reset_pick(self) -> None:
        self._chosen: dict[str, str] = {}
        self._names: dict[str, str] = {}
        self._manual: dict[str, Any] = {}
        self._prefill: dict[str, Any] = {}  # the saved own rates, while they are being edited
        self._picked_rate = 0
        self._price_unit = "kWh"  # what one typed price is for
        self._template: Template = TEMPLATES[BLANK]
        self._defaults = CountryDefaults("GB", "GBP")
        self._slot = ""  # "supply_" while the supply plan of a pair is being chosen
        self._pair_network: tuple[str, str] | None = None  # the network plan's unique id, title

    def _current_country(self) -> str | None:
        """The country the list starts at, or None to start at the home's own."""
        return None

    def _saved_rates(self) -> dict[str, Any] | None:
        """The own rates the fuel in `_service` is priced by now, or None."""
        return None

    async def _plan_ready(self, unique: str, title: str, plan: dict[str, Any]) -> ConfigFlowResult:
        raise NotImplementedError

    def _store_unreadable(self, err: Exception) -> ConfigFlowResult:
        """Say why in the log, then stop. The screen only says the store could not be read."""
        _LOGGER.warning("The tariff store could not be read for %s: %r", self._service, err)
        return self.async_abort(reason="cannot_connect")

    async def _export_plans(self, country: str) -> dict[str, str]:
        """The export tariffs sold in a country today, as `country/provider/tariff` to a name.
        None when the store cannot be read, so the rest of the menu still works."""
        access = store_access(self.hass, SERVICE_ELECTRICITY)
        try:
            sold = await access.async_export_tariffs(country, dt_util.now().date())
        except STORE_ERRORS as err:
            _LOGGER.warning("The export tariffs could not be read: %r", err)
            return {}
        return {f"{country}/{target}": name for target, name in sold.items()}

    async def async_step_country(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 2: the country. Own rates are the first choice on the next page."""
        access = store_access(self.hass, self._service)
        try:
            held = [
                code for code, row in (await access.async_countries()).items()
                if "path" in row and row.get("tariffs") != 0
            ]
        except STORE_ERRORS as err:
            return self._store_unreadable(err)
        if user_input is not None:
            self._chosen[CONF_COUNTRY] = user_input[CONF_COUNTRY]
            self._chosen.pop(CONF_REGION, None)
            return await self.async_step_region()
        return self.async_show_form(
            step_id="country",
            data_schema=self._country_schema(held),
            description_placeholders=_progress(2),
            last_step=False,
        )

    async def async_step_region(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Where the household lives, only in a country whose plans are sold by region."""
        access = store_access(self.hass, self._service)
        try:
            regions = await access.async_regions(
                self._chosen[CONF_COUNTRY], dt_util.now().date()
            )
        except STORE_ERRORS as err:
            return self._store_unreadable(err)
        if user_input is not None:
            self._chosen[CONF_REGION] = user_input[CONF_REGION]
        if not regions or CONF_REGION in self._chosen:
            return await self.async_step_plan()
        return self.async_show_form(
            step_id="region",
            data_schema=_choice(CONF_REGION, regions),
            description_placeholders={"country": self._chosen[CONF_COUNTRY]},
            last_step=False,
        )

    def _country_schema(self, held: list[str]) -> Any:
        """The country list, starting at the followed plan's country or else the home's."""
        current = self._current_country() or self.hass.config.country
        suggested = current if current in held else None
        return _schema(
            {
                vol.Required(CONF_COUNTRY, description={"suggested_value": suggested}): (
                    CountrySelector(CountrySelectorConfig(countries=held))
                )
            }
        )

    async def async_step_plan(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 2: a searchable list of every plan in force today, own rates first.

        The list allows a typed value so that the frontend shows a search box. The value of a
        choice is its readable name, and anything that is not one of the names is refused.
        """
        access = store_access(self.hass, self._service)
        try:
            plans = await self._plans(access)
            network = await self._plans(access, NETWORK)
            supply = await self._plans(access, SUPPLY)
            note = await self._country_note(access)
        except STORE_ERRORS as err:
            return self._store_unreadable(err)
        if not plans:
            return self.async_abort(reason="no_tariffs")
        split = bool(network) and bool(supply)
        if split:  # the bill is two plans: whole-bill plans and network plans are listed here
            plans = {key: plan for key, plan in plans.items() if key not in supply}
            plans = {key: replace(plan, component=NETWORK) if key in network else plan
                     for key, plan in plans.items()}
        choices = _choices(plans, await self._own_rates_label())
        errors: dict[str, str] = {}
        if user_input is not None:
            if user_input[CONF_TARIFF] in choices:
                return await self._take(choices[user_input[CONF_TARIFF]])
            errors["base"] = "unknown_plan"
        return self.async_show_form(
            step_id="plan_network" if split else "plan",
            data_schema=_plan_schema(list(choices), user_input),
            description_placeholders={**_progress(3), "country_note": note},
            errors=errors,
        )

    async def async_step_plan_network(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """The network plan, where the country sells the network and the supply apart."""
        return await self.async_step_plan(user_input)

    async def async_step_plan_supply(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """The supply plan that goes with the network plan chosen before it."""
        access = store_access(self.hass, self._service)
        try:
            plans = await self._plans(access, SUPPLY)
        except STORE_ERRORS as err:
            return self._store_unreadable(err)
        choices = _choices(plans, None)
        errors: dict[str, str] = {}
        if user_input is not None:
            plan = choices.get(user_input[CONF_TARIFF])
            if plan is not None:
                self._chosen[CONF_SUPPLY_PROVIDER] = plan.provider
                self._chosen[CONF_SUPPLY_TARIFF] = plan.tariff
                self._names[SUPPLY_PREFIX + "provider"] = plan.provider_name
                self._names[SUPPLY_PREFIX + "tariff"] = plan.tariff_name
                return await self.async_step_area()
            errors["base"] = "unknown_plan"
        return self.async_show_form(
            step_id="plan_supply",
            data_schema=_plan_schema(list(choices), user_input),
            description_placeholders=_progress(4),
            errors=errors,
        )

    async def _take(self, plan: _Plan | None) -> ConfigFlowResult:
        """Go on with the chosen plan, or to the own-rates form when none was chosen."""
        if plan is None:
            if self._saved_rates() is not None:
                return await self.async_step_manual_edit()
            return await self.async_step_manual_template()
        self._chosen[CONF_PROVIDER], self._chosen[CONF_TARIFF] = plan.provider, plan.tariff
        self._names["provider"], self._names["tariff"] = plan.provider_name, plan.tariff_name
        self._slot = ""
        for key in (CONF_SUPPLY_PROVIDER, CONF_SUPPLY_TARIFF, CONF_SUPPLY_AREA):
            self._chosen.pop(key, None)
        self._pair_network = ("", "") if plan.component == NETWORK else None
        return await self.async_step_area()

    async def _own_rates_label(self) -> str:
        """The first choice on the plan page, in the language of the home."""
        key = f"component.{DOMAIN}.selector.plan_choice.options.{OWN_RATES}"
        texts = await async_get_translations(
            self.hass, self.hass.config.language, "selector", [DOMAIN]
        )
        return texts.get(key, "Type in my own rates")

    async def _plans(
        self, access: TariffStoreAccess, component: str | None = None
    ) -> dict[str, _Plan]:
        """Plans with prices in force today, by `provider/tariff`. A *component* keeps the plans
        that price that part of a bill."""
        today = dt_util.now().date()
        country = self._chosen[CONF_COUNTRY]
        plans: dict[str, _Plan] = {}
        for provider, provider_name in (await access.async_providers(country)).items():
            sold = await access.async_tariffs(
                country, provider, today, component=component,
                region=self._chosen.get(CONF_REGION),
            )
            for tariff, name in sold.items():
                plans[f"{provider}/{tariff}"] = _Plan(
                    provider, tariff, provider_name, name, component
                )
        return plans

    async def _country_note(self, access: TariffStoreAccess) -> str:
        """What the store says is missing for this country, as a read-only line, or empty."""
        row = (await access.async_countries()).get(self._chosen[CONF_COUNTRY], {})
        reason = reason_for(row, self.hass.config.language)
        if not reason:
            return ""
        whole = {True: "whole_bill", PAIRED: "whole_bill_pair"}.get(row.get("complete_bill", ""))
        label = f"{(await async_labels(self.hass)).text(whole)} " if whole else ""
        return f"\n\n**{self._chosen[CONF_COUNTRY]}:** {label}{reason}"

    async def async_step_area(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 3, only for a plan that is priced by area. A pair asks it for each plan."""
        access = store_access(self.hass, self._service)
        slot = self._slot
        provider, tariff = self._chosen[slot + CONF_PROVIDER], self._chosen[slot + CONF_TARIFF]
        try:
            areas = await access.async_areas(
                self._chosen[CONF_COUNTRY], provider, tariff, dt_util.now().date()
            )
        except STORE_ERRORS as err:
            return self._store_unreadable(err)
        if user_input is None and len(areas) == 1:
            user_input = {CONF_AREA: next(iter(areas))}
        elif user_input is None:
            named = await self._area_of_region(access, provider, tariff)
            user_input = {CONF_AREA: named} if named in areas else None
        plan_name = f"{self._names[slot + 'provider']} {self._names[slot + 'tariff']}"
        if user_input is None:
            return self.async_show_form(
                step_id="area",
                data_schema=_choice(CONF_AREA, areas),
                description_placeholders={**_progress(4), "plan": plan_name},
            )
        self._chosen[slot + CONF_AREA] = user_input[CONF_AREA]
        suffix = "" if len(areas) == 1 else f" ({areas[user_input[CONF_AREA]]})"
        title = f"{plan_name}{suffix}"
        unique = "/".join(
            [self._chosen[CONF_COUNTRY], provider, tariff, self._chosen[slot + CONF_AREA]]
        ) if not slot else "/".join([provider, tariff, self._chosen[slot + CONF_AREA]])
        if self._pair_network is not None and not slot:
            self._pair_network = (unique, title)  # the supply plan follows
            self._slot = SUPPLY_PREFIX
            return await self.async_step_plan_supply()
        if self._pair_network is not None:
            network_unique, network_title = self._pair_network
            unique, title = f"{network_unique}+{unique}", f"{network_title} + {title}"
        if self._service != SERVICE_ELECTRICITY:
            unique = f"{self._service}/{unique}"
        return await self._plan_ready(unique, title, dict(self._chosen))

    async def _area_of_region(
        self, access: TariffStoreAccess, provider: str, tariff: str
    ) -> str | None:
        """The area the chosen region names, so a household is not asked what it already said."""
        region = self._chosen.get(CONF_REGION)
        if region is None:
            return None
        try:
            return await access.async_area_for_region(
                self._chosen[CONF_COUNTRY], provider, tariff, dt_util.now().date(), region,
            )
        except STORE_ERRORS:
            return None

    async def async_step_manual_template(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """The shape of a tariff that is not in the store. It only fills the next form."""
        if user_input is not None:
            self._price_unit = "m3" if self._service == SERVICE_WATER else "kWh"
            if self._service == SERVICE_GAS:
                self._price_unit = PRICE_UNITS[user_input[CONF_PRICE_UNIT]]
            self._prefill = {}  # rates edited earlier in this flow are not part of new ones
            self._template = TEMPLATES[user_input["template"]]
            self._defaults = await self._country_defaults()
            return await self.async_step_manual()
        return self.async_show_form(
            step_id="manual_template",
            data_schema=_schema(_template_fields(self._service)),
            last_step=False,
        )

    async def _country_defaults(self) -> CountryDefaults:
        """The chosen country with its VAT from the store, and the currency of the home, which
        typed prices are always in."""
        country = self._chosen.get(CONF_COUNTRY) or self.hass.config.country or "GB"
        vat = None
        try:
            _, vat = await store_access(self.hass, self._service).async_country_values(
                country, dt_util.now().date()
            )
        except STORE_ERRORS:
            pass  # the form still works from the home's settings
        return CountryDefaults(country, self.hass.config.currency, float(vat) if vat else 0.0)

    async def async_step_manual_edit(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """The own-rates form, starting from the saved rates."""
        self._prefill = dict(self._saved_rates() or {})
        if country := self._chosen.get(CONF_COUNTRY):
            self._prefill["country"] = country
        self._price_unit = self._prefill.get(CONF_TYPED_UNIT) or priced_in(
            {CONF_MANUAL: self._prefill, CONF_SERVICE: self._service}
        )
        self._prefill = as_typed(self._prefill)
        self._template = TEMPLATES[BLANK]
        self._defaults = CountryDefaults(
            self._prefill["country"], self.hass.config.currency,
            float(self._prefill.get("vat_rate", 0)),
        )
        return await self.async_step_manual()

    async def async_step_manual(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """The base rates of a tariff that is not in the store."""
        errors: dict[str, str] = {}
        if user_input is not None:
            typed = dict(user_input)
            timed = typed_shape(typed)
            shaped = [timed_period(self._template, timed)] if timed else []
            rates = {
                **typed, "timezone": self.hass.config.time_zone,
                "periods": [*self._prefill.get("periods", ()), *shaped],
            }
            if exports := self._prefill.get("export_periods"):
                rates["export_periods"] = exports
            if self._price_unit == "MJ":
                rates[CONF_TYPED_UNIT] = "MJ"
            elif self._price_unit != "kWh":
                rates[CONF_QUANTITY_UNIT] = self._price_unit
            errors = await self._market_problem(rates) or self._rates_problem(rates)
            if not errors:
                self._manual = rates
                return await self.async_step_manual_more()
        return self.async_show_form(
            step_id="manual",
            data_schema=_manual_schema(
                user_input or self._prefill, self._template,
                replace(self._defaults, areas=self._market_areas(self._defaults.country)),
                shown_unit(self._price_unit),
            ),
            errors=errors,
            last_step=False,
        )

    def _market_areas(self, country: str) -> tuple[DayAheadArea, ...]:
        """The day-ahead areas typed rates can follow. Only electricity is sold that way."""
        if self._service != SERVICE_ELECTRICITY:
            return ()
        return market_areas(country, self.hass.config.currency)

    async def _market_problem(self, rates: dict[str, Any]) -> dict[str, str]:
        """Why the rates cannot follow the chosen day-ahead area, as errors for the form. Puts
        the area's price series in *rates* when they can."""
        chosen = rates.get(CONF_MARKET_AREA)
        if not chosen:
            return {}
        country = rates["country"]
        area = next((a for a in self._market_areas(country) if a.area == chosen), None)
        if area is None:
            return {CONF_MARKET_AREA: "market_area_country"}
        today = dt_util.now().date()
        try:
            docs, _missing = await price_access(self.hass).async_days(
                country, area.feed, area.area, today, today
            )
        except STORE_ERRORS:
            docs = []
        if not docs:
            return {CONF_MARKET_AREA: "no_market_prices"}
        rates[CONF_MARKET_SERIES] = area.series
        return {}

    def _rates_problem(self, rates: dict[str, Any]) -> dict[str, str]:
        """Why the base rates cannot be kept with the timed ones, as errors for the form."""
        periods = rates["periods"]
        if any(p["start"] == p["end"] for p in periods):
            return {"base": "empty_period"}
        if rates["base_rate_name"] in [p["name"] for p in periods]:
            return {"base_rate_name": "rate_name_used"}
        if problem_with(rates, rates[CONF_NAME], self.hass.config.currency):
            return {"base": "invalid_tariff"}
        return {}

    async def async_step_manual_done(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        title = self._manual[CONF_NAME]
        unique = "manual" if self._service == SERVICE_ELECTRICITY else f"{self._service}/manual"
        return await self._plan_ready(unique, title, {CONF_MANUAL: as_saved(self._manual)})


def _template_choice() -> Any:
    return SelectSelector(
        SelectSelectorConfig(
            options=list(TEMPLATES), translation_key="manual_template", mode=SelectSelectorMode.LIST
        )
    )


def _template_fields(service: str) -> dict[Any, Any]:
    """The template, and for gas what the supplier's price is for one of."""
    fields: dict[Any, Any] = {vol.Required("template", default=BLANK): _template_choice()}
    if service == SERVICE_GAS:
        units = SelectSelectorConfig(
            options=list(PRICE_UNITS), translation_key=CONF_PRICE_UNIT, mode=SelectSelectorMode.LIST
        )
        fields[vol.Required(CONF_PRICE_UNIT, default="kwh")] = SelectSelector(units)
    return fields


def _manual_schema(
    previous: dict[str, Any] | None, template: Template, defaults: CountryDefaults, per: str
) -> Any:
    """The base rates. Country and VAT start from the country's values in the store, and each
    price says it is in the home's currency."""
    given = previous or {}

    def field(key: str, default: Any) -> Any:
        return vol.Required(key, default=given.get(key, default))

    def amount(unit: str | None = None, maximum: float | None = None) -> Any:
        if unit and not unit.startswith("%"):
            unit = f"{defaults.currency}/{unit.removeprefix('per ')}"
        config = NumberSelectorConfig(min=0, step="any", mode=NumberSelectorMode.BOX)
        if unit:
            config["unit_of_measurement"] = unit
        if maximum is not None:
            config["max"] = maximum
        return NumberSelector(config)

    return _schema(
        {
            field(CONF_NAME, "My tariff"): str,
            field("country", defaults.country): CountrySelector(),
            field("base_rate_name", template.base_name): str,
            **_market_field(defaults.areas, given),
            field("base_rate", 0.0): amount(f"per {per}"),
            **_timed_field(template, given, amount, per),
            field("export_rate", 0.0): amount(f"per {per}"),
            field("standing_charge", 0.0): amount("per day"),
            field("levy", 0.0): amount("per month"),
            field("discount_rate", 0.0): amount("%", 100),
            field("discount_months", 0): NumberSelector(
                NumberSelectorConfig(min=0, max=120, step=1, mode=NumberSelectorMode.BOX)
            ),
            field("vat_rate", defaults.vat_percent): amount("%", 100),
            field("vat_included", False): bool,
            field("bill_start_day", 1): NumberSelector(
                NumberSelectorConfig(min=1, max=28, step=1, mode=NumberSelectorMode.BOX)
            ),
        }
    )


def _market_field(
    areas: tuple[DayAheadArea, ...], given: dict[str, Any]
) -> dict[Any, Any]:
    """The day-ahead area the rates are paid on top of. Left empty, the rates are the price."""
    if not areas:
        return {}
    choice = SelectSelectorConfig(
        options=[SelectOptionDict(value=a.area, label=a.name) for a in areas],
        mode=SelectSelectorMode.DROPDOWN,
    )
    held = {"suggested_value": given.get(CONF_MARKET_AREA)}
    return {vol.Optional(CONF_MARKET_AREA, description=held): SelectSelector(choice)}


def _timed_field(
    template: Template, given: dict[str, Any], amount: Any, per: str
) -> dict[Any, Any]:
    """The price and the hours of the template's timed rate, when it has one."""
    if template.timed is None:
        return {}
    shape = template.timed
    return {
        vol.Required("timed_rate", default=given.get("timed_rate", 0.0)): amount(
            f"per {per}"
        ),
        vol.Required("timed_start", default=given.get("timed_start", shape.start)): TimeSelector(),
        vol.Required("timed_end", default=given.get("timed_end", shape.end)): TimeSelector(),
    }
