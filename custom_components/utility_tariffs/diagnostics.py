"""What a bug report needs: the entry, the state of the held prices and the tariff in force."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.components.diagnostics import async_redact_data

from .const import CONF_AREA, CONF_BATTERY_SOC, CONF_MANUAL, METER_TARGETS, SERVICE_CUSTOM
from .priced import bill_now, import_price_now

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .coordinator import TariffConfigEntry, TariffCoordinator

# Enough days to hold the bill period and the four weeks the insights read.
DAYS_OF_ENERGY = 62

# The area is a coarse place, and the energy sensors are named by the household.
TO_REDACT = {CONF_AREA, CONF_BATTERY_SOC, *METER_TARGETS}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: TariffConfigEntry
) -> dict[str, Any]:
    """Each followed fuel with the household's own details removed, and what it holds."""
    return {
        "fuels": {
            _name(coordinator): {
                "settings": async_redact_data(dict(coordinator.fuel.data), TO_REDACT),
                "coordinator": _held(coordinator),
            }
            for coordinator in entry.runtime_data.values()
        }
    }


def _name(coordinator: TariffCoordinator) -> str:
    """The service, with the subentry id for a custom utility, as a home can have several."""
    if coordinator.service == SERVICE_CUSTOM:
        return f"{SERVICE_CUSTOM}_{coordinator.fuel.subentry_id}"
    return coordinator.service


def _held(coordinator: TariffCoordinator) -> dict[str, Any]:
    data = coordinator.data
    held: dict[str, Any] = {"last_update_success": coordinator.last_update_success}
    if data is None:
        return held
    definition = data.definition
    return held | {
        "tariff": definition.id,
        "revision": definition.revision,
        "provider": definition.provider.name,
        "currency": definition.currency,
        "timezone": definition.timezone_name,
        "own_rates": CONF_MANUAL in coordinator.fuel.data,
        "slots": len(data.slots),
        "first_slot": data.slots[0].start.isoformat() if data.slots else None,
        "last_slot": data.slots[-1].end.isoformat() if data.slots else None,
        "horizon_end": data.horizon_end.isoformat() if data.horizon_end else None,
        "price_feeds": list(data.feeds),
        "holidays_known": data.holidays_known,
        "revisions": len(data.revisions),
        "store_offline": coordinator.access.offline,
        "bill_kept": coordinator.accountant is not None,
        "backfilled_half_hours": (
            coordinator.accountant.last_backfill.slots if coordinator.accountant else 0
        ),
        "meter_readings_left_out": (
            coordinator.accountant.excluded() if coordinator.accountant else []
        ),
        "energy_without_price_kwh": (
            round(coordinator.cost_stats.unpriced_kwh, 3) if coordinator.cost_stats else 0.0
        ),
        **_bill_figures(coordinator),
        "energy_by_day": (
            coordinator.accountant.store.history.summary(DAYS_OF_ENERGY)
            if coordinator.accountant
            else []
        ),
    }


def _bill_figures(coordinator: TariffCoordinator) -> dict[str, Any]:
    """Where the bill period stands, for a report on a tier price."""
    bill = bill_now(coordinator)
    price = import_price_now(coordinator)
    return {
        "bill_period_start": None if bill is None else bill.first_day.isoformat(),
        "bill_kwh_counted": (
            None if bill is None else float(sum(bill.import_kwh_by_band.values()))
        ),
        "price_of_next_kwh": None if price is None else float(price),
    }
