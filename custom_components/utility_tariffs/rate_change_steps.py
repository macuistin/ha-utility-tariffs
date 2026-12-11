"""The pages that add, edit and remove the dated rates of a utility of your own.

  rate_changes   a menu with the prices in force now, the next change and the earlier ones
  rate_add       a start day and the prices, which start from the latest ones
  rate_pick      one dated change, picked from a list (the menu's "edit" option)
  rate_edit      its start day and prices, with a switch to remove it
  rate_timed     a menu of the timed rates of the change, reached by a switch on the two forms
  rate_timed_add one timed rate, with the same fields as the timed rate page of a utility
  rate_check     what the change rebuilds, before it is saved

At first setup the changes are kept in the flow until the utility is made. When a utility is
changed they are saved at once by `rate_changes`, which rebuilds the history, with no reload.
"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING, Any

import voluptuous as vol
from homeassistant.data_entry_flow import FlowHandler
from homeassistant.helpers.selector import (
    BooleanSelector,
    DateSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)
from homeassistant.util import dt as dt_util

from . import rate_changes
from .const import CONF_MANUAL, CONF_RATE_CHANGES, CONF_UNIT, MAX_RATE_CHANGES
from .manual import (
    RateChangeError,
    changes_of,
    problem_with,
    rates_in_force,
    with_change,
    without_change,
)
from .plan_steps import _period_schema, _schema
from .units import shown_unit

if TYPE_CHECKING:
    from .coordinator import TariffCoordinator

CHANGE_FIELDS = (
    "base_rate_name", "base_rate", "standing_charge", "levy", "vat_rate", "vat_included",
    "periods",
)
SHOWN = 5  # how many earlier changes the summary lists


class RateChangeSteps(FlowHandler[Any, Any, Any]):
    """Pages for the dated rates. A flow with `_editing` set changes a utility that exists."""

    hass: Any
    _rates: dict[str, Any]
    _changes: list[dict[str, Any]]
    _editing: str | None
    _picked: date | None
    _asked: dict[str, Any]
    _timed: list[dict[str, Any]]
    _timed_ask: dict[str, Any]

    def _coordinator_of_utility(self) -> TariffCoordinator | None:
        raise NotImplementedError

    async def async_step_utility_more(self, user_input: dict[str, Any] | None = None) -> Any:
        raise NotImplementedError

    def _data_so_far(self) -> dict[str, Any]:
        """The utility's own rates and dated changes as they stand, live or still in the flow."""
        coordinator = self._coordinator_of_utility()
        if coordinator is not None:
            return dict(coordinator.fuel.data)
        return {CONF_MANUAL: self._rates, CONF_RATE_CHANGES: self._changes}

    def _unit(self) -> str:
        return shown_unit(self._data_so_far()[CONF_MANUAL][CONF_UNIT])

    def _summary(self) -> str:
        data = self._data_so_far()
        today = dt_util.now().date()
        currency, unit = self.hass.config.currency, self._unit()
        now = rates_in_force(data, today)
        rows = changes_of(data)
        lines = [f"In force now: {now['base_rate']:g} {currency}/{unit}"]
        later = [day for day, _ in rows if day > today]
        if later:
            day = later[0]
            price = dict(rows)[day]["base_rate"]
            lines.append(f"Next: {price:g} {currency}/{unit} on {day.isoformat()}")
        lines.append(f"Price changes used: {len(rows)} of {MAX_RATE_CHANGES}")
        return "\n".join(lines)

    async def async_step_rate_changes(self, user_input: dict[str, Any] | None = None) -> Any:
        options = ["rate_add"]
        if changes_of(self._data_so_far()):
            options.append("rate_pick")
        return self.async_show_menu(
            step_id="rate_changes", menu_options=options,
            description_placeholders={"summary": self._summary()},
        )

    def _latest(self) -> dict[str, Any]:
        rows = changes_of(self._data_so_far())
        return dict(rows[-1][1]) if rows else dict(self._data_so_far()[CONF_MANUAL])

    def _fields(self, given: dict[str, Any], *, remove: bool = False) -> Any:
        def field(key: str, default: Any) -> Any:
            return vol.Required(key, default=given.get(key, default))

        number = NumberSelectorMode.BOX
        price = NumberSelector(NumberSelectorConfig(min=0, step="any", mode=number))
        fields: dict[Any, Any] = {
            vol.Required("start", default=given.get("start", dt_util.now().date().isoformat())):
                DateSelector(),
            field("base_rate_name", "Standard"): str,
            field("base_rate", 0.0): price,
            field("standing_charge", 0.0): price,
            field("levy", 0.0): price,
            field("vat_rate", 0.0): NumberSelector(
                NumberSelectorConfig(min=0, max=100, step="any", mode=number)
            ),
            field("vat_included", False): BooleanSelector(),
        }
        fields[vol.Required("edit_timed", default=False)] = BooleanSelector()
        if remove:
            fields[vol.Required("remove", default=False)] = BooleanSelector()
        return _schema(fields)

    async def async_step_rate_add(self, user_input: dict[str, Any] | None = None) -> Any:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = self._problem(date.fromisoformat(user_input["start"]), user_input, None)
            if not errors:
                return await self._after_form(
                    date.fromisoformat(user_input["start"]), user_input, None,
                    list(self._latest().get("periods", [])),
                )
        return self.async_show_form(
            step_id="rate_add",
            data_schema=self._fields(user_input or self._latest()),
            errors=errors,
        )

    async def async_step_rate_pick(self, user_input: dict[str, Any] | None = None) -> Any:
        rows = changes_of(self._data_so_far())
        if user_input is not None:
            self._picked = date.fromisoformat(user_input["day"])
            return await self.async_step_rate_edit()
        currency, unit = self.hass.config.currency, self._unit()
        options = [
            SelectOptionDict(
                value=day.isoformat(),
                label=f"{day.isoformat()} · {r['base_rate']:g} {currency}/{unit}",
            )
            for day, r in reversed(rows)
        ]
        schema = _schema({vol.Required("day"): SelectSelector(
            SelectSelectorConfig(options=options, mode=SelectSelectorMode.DROPDOWN)
        )})
        return self.async_show_form(step_id="rate_pick", data_schema=schema)

    async def async_step_rate_edit(self, user_input: dict[str, Any] | None = None) -> Any:
        picked = self._picked
        assert picked is not None
        errors: dict[str, str] = {}
        if user_input is not None:
            start = date.fromisoformat(user_input["start"])
            if user_input.get("remove"):
                return await self._checked(picked, {}, picked, remove=True)
            errors = self._problem(start, user_input, picked)
            if not errors:
                return await self._after_form(
                    start, user_input, picked,
                    list(dict(changes_of(self._data_so_far()))[picked].get("periods", [])),
                )
        held = dict(dict(changes_of(self._data_so_far()))[picked])
        given = user_input or {**held, "start": picked.isoformat()}
        return self.async_show_form(
            step_id="rate_edit", data_schema=self._fields(given, remove=True), errors=errors
        )

    async def _after_form(
        self, day: date, given: dict[str, Any], old: date | None, held: list[dict[str, Any]]
    ) -> Any:
        """The check page, or the timed rates first when the form asked to change them."""
        if given.get("edit_timed"):
            self._timed_ask = {"day": day, "given": given, "old": old}
            self._timed = held
            return await self.async_step_rate_timed()
        return await self._checked(day, given, old, remove=False)

    def _timed_text(self) -> str:
        return "\n".join(
            f"{p['name']}: {p['rate']:g}, {p['start'][:5]} to {p['end'][:5]}" for p in self._timed
        ) or "None"

    async def async_step_rate_timed(self, user_input: dict[str, Any] | None = None) -> Any:
        options = ["rate_timed_add", "rate_timed_done"]
        if self._timed:
            options.insert(1, "rate_timed_clear")
        return self.async_show_menu(
            step_id="rate_timed", menu_options=options,
            description_placeholders={"timed": self._timed_text()},
        )

    async def async_step_rate_timed_clear(self, user_input: dict[str, Any] | None = None) -> Any:
        self._timed = []
        return await self.async_step_rate_timed()

    async def async_step_rate_timed_add(self, user_input: dict[str, Any] | None = None) -> Any:
        errors: dict[str, str] = {}
        if user_input is not None:
            period = {k: v for k, v in user_input.items() if v not in ("", [], None)}
            ask = self._timed_ask
            rates = {
                **rates_in_force(self._data_so_far(), ask["day"]), **self._changed(ask["given"]),
                "periods": [*self._timed, period],
            }
            if user_input["start"] == user_input["end"]:
                errors["base"] = "empty_period"
            elif problem_with(rates, "check", self.hass.config.currency):
                errors["base"] = "invalid_tariff"
            else:
                self._timed = [*self._timed, period]
                return await self.async_step_rate_timed()
        return self.async_show_form(
            step_id="rate_timed_add", data_schema=_period_schema(user_input), errors=errors,
            last_step=False,
        )

    async def async_step_rate_timed_done(self, user_input: dict[str, Any] | None = None) -> Any:
        ask = self._timed_ask
        given = {**ask["given"], "periods": self._timed}
        return await self._checked(ask["day"], given, ask["old"], remove=False)

    def _problem(
        self, day: date, given: dict[str, Any], moved_from: date | None
    ) -> dict[str, str]:
        """Why the form cannot be taken as it is, as an error key for the form."""
        held = dict(changes_of(self._data_so_far()))
        if day in held and day != moved_from:
            return {"start": "day_used"}
        if moved_from is None and len(held) >= MAX_RATE_CHANGES:
            return {"base": "too_many"}
        rates = {**rates_in_force(self._data_so_far(), day), **self._changed(given)}
        if problem_with(rates, "check", self.hass.config.currency):
            return {"base": "invalid_tariff"}
        return {}

    @staticmethod
    def _changed(given: dict[str, Any]) -> dict[str, Any]:
        return {key: given[key] for key in CHANGE_FIELDS if key in given}

    async def _checked(
        self, day: date, given: dict[str, Any], old: date | None, *, remove: bool
    ) -> Any:
        """Show what the change rebuilds, or apply it at once while a utility is being made."""
        self._asked = {"day": day, "given": given, "old": old, "remove": remove}
        if self._coordinator_of_utility() is None:
            await self._apply()
            return await self.async_step_utility_more()
        first = min(day, old) if old else day
        today = dt_util.now().date()
        days = max((today - first).days + 1, 0)
        where = (
            f"This rebuilds {days} days of prices and bills, from {first.isoformat()}."
            if days else "It starts on a later day, so nothing is rebuilt now."
        )
        return self.async_show_form(
            step_id="rate_check", data_schema=_schema({}),
            description_placeholders={"where": where},
        )

    async def async_step_rate_check(self, user_input: dict[str, Any] | None = None) -> Any:
        try:
            await self._apply()
        except RateChangeError as err:
            return self.async_abort(reason=str(err))
        return await self.async_step_rate_changes()

    async def _apply(self) -> None:
        change = self._asked
        day, old, remove = change["day"], change["old"], change["remove"]
        coordinator = self._coordinator_of_utility()
        if coordinator is not None:
            if remove:
                await rate_changes.async_remove(coordinator, day)
            else:
                await rate_changes.async_set(
                    coordinator, day, self._changed(change["given"]), moved_from=old
                )
            return
        data = self._data_so_far()
        rates = {**rates_in_force(data, day), **self._changed(change["given"])}
        self._changes = (
            without_change(data, day) if remove else with_change(data, day, rates)
        )
