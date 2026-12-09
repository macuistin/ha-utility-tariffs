"""Add a custom utility beside the others, or change one. A home can have several."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigSubentryFlow, SubentryFlowResult

from .const import CONF_ENTITY_KEY, CONF_NAME, SERVICE_CUSTOM
from .utility_steps import UtilitySteps


class CustomUtilityFlow(UtilitySteps, ConfigSubentryFlow):
    """The utility pages, run from the integration's page."""

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        self._start_utility()
        result: SubentryFlowResult = await self.async_step_utility()
        return result

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        subentry = self._get_reconfigure_subentry()
        self._start_utility(dict(subentry.data))
        self._editing = subentry.subentry_id
        menu: SubentryFlowResult = self.async_show_menu(
            step_id="reconfigure", menu_options=["utility", "rate_changes"]
        )
        return menu

    def _coordinator_of_utility(self) -> Any:
        """The running utility being changed, or None while one is being made."""
        if self._editing is None:
            return None
        return self._get_entry().runtime_data.get(self._editing)

    async def _utility_ready(self, data: dict[str, Any]) -> SubentryFlowResult:
        if self._editing is None:
            return self.async_create_entry(
                title=data[CONF_NAME],
                data=data,
                unique_id=f"{SERVICE_CUSTOM}/{data[CONF_ENTITY_KEY]}",
            )
        entry = self._get_entry()
        done = self.async_update_and_abort(
            entry, self._get_reconfigure_subentry(), title=data[CONF_NAME], data=data
        )
        self.hass.config_entries.async_schedule_reload(entry.entry_id)
        return done
