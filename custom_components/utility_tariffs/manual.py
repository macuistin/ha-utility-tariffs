"""A tariff typed in by the household, held in the config entry and priced like a store plan.

The rates are saved as plain values. They are written as a definition document through the same
compile step the store's plans pass, so the document is checked the same way and every sensor and
bill reads it as it would any other tariff. Nothing typed here is ever sent to the store.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, time
from typing import Any

from utility_tariffs_lib.tariff import (
    DefinitionError,
    Locale,
    RatePeriod,
    Revision,
    TariffConfig,
    TariffDefinition,
    definition_from_config,
)

from .const import CONF_MANUAL, CONF_RATE_CHANGES, MAX_RATE_CHANGES, SERVICE_CUSTOM


@dataclass(frozen=True)
class CountryDefaults:
    """What the form starts from: the country, the home's currency and the VAT rate in force."""

    country: str
    currency: str
    vat_percent: float = 0.0


WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
HOLIDAY_RULES = ("normal", "weekend", "sunday")
OPEN_SINCE = date(2000, 1, 1)  # a typed tariff has no start date, so it has always applied


def _time(text: str) -> time:
    return time.fromisoformat(text).replace(second=0, microsecond=0)


def config_from(rates: dict[str, Any]) -> TariffConfig:
    """The saved rates as the tariff configuration the bill maths reads."""
    return TariffConfig(
        rate_periods=[
            RatePeriod(
                p["name"], float(p["rate"]), _time(p["start"]), _time(p["end"]),
                days=tuple(p.get("days", ())), holidays=p.get("holidays", "normal"),
            )
            for p in rates.get("periods", [])
        ],
        base_rate=float(rates["base_rate"]),
        base_rate_name=rates["base_rate_name"],
        export_rate=float(rates.get("export_rate", 0)),
        standing_charge=float(rates.get("standing_charge", 0)),
        pso_levy=float(rates.get("levy", 0)),
        vat_rate=float(rates.get("vat_rate", 0)),
        discount_rate=float(rates.get("discount_rate", 0)),
        discount_months=int(rates.get("discount_months", 0)),
        bill_start_day=int(rates.get("bill_start_day", 1)),
        vat_included=bool(rates.get("vat_included", False)),
    )


def definition_from(rates: dict[str, Any], name: str, currency: str) -> TariffDefinition:
    """The definition for saved rates, their prices in *currency*, which is the home's.

    Raises DefinitionError when they cannot be written down.
    """
    locale = Locale(currency, rates["country"], rates["timezone"], OPEN_SINCE)
    config = config_from(rates)
    if "unit" in rates:  # a custom utility says what its prices are for one of
        built = definition_from_config(config, locale, SERVICE_CUSTOM, rates["unit"])
    else:
        built = definition_from_config(config, locale)
    return replace(built, name=name)


def problem_with(rates: dict[str, Any], name: str, currency: str) -> str | None:
    """Why the rates cannot be used, or None when they can."""
    try:
        definition_from(rates, name, currency)
    except (DefinitionError, ValueError, KeyError) as err:
        return str(err)
    return None


def uses_holidays(rates: dict[str, Any]) -> bool:
    """Whether any timed rate treats a public holiday as a weekend day or a Sunday."""
    return any(p.get("holidays", "normal") != "normal" for p in rates.get("periods", []))


def changes_of(data: Mapping[str, Any]) -> list[tuple[date, dict[str, Any]]]:
    """The dated changes of own rates after the first set, the earliest first."""
    rows = [(date.fromisoformat(r["from"]), dict(r["rates"])) for r in data.get(CONF_RATE_CHANGES, ())]
    return sorted(rows, key=lambda row: row[0])


def revisions_of(data: Mapping[str, Any], name: str, currency: str) -> list[Revision]:
    """Every set of own rates as a revision, the earliest first. The first applies since always."""
    found = [Revision(OPEN_SINCE, definition_from(data[CONF_MANUAL], name, currency))]
    for day, rates in changes_of(data):
        found.append(Revision(day, definition_from(rates, name, currency)))
    return found


def revisions_between(revisions: Sequence[Revision], first: date, last: date) -> list[Revision]:
    """The revision in force on *first*, then each one that starts after it up to *last*."""
    held = [r for r in revisions if r.first_day <= first]
    head = held[-1] if held else revisions[0]
    return [Revision(first, head.definition), *[r for r in revisions if first < r.first_day <= last]]


def rates_in_force(data: Mapping[str, Any], day: date) -> dict[str, Any]:
    """The saved rates in force on *day*."""
    rates = dict(data[CONF_MANUAL])
    for start, changed in changes_of(data):
        if start <= day:
            rates = changed
    return rates


class RateChangeError(ValueError):
    """A change to the dated rates that cannot be made. The message is a translation key."""


def with_change(
    data: Mapping[str, Any], day: date, rates: dict[str, Any], *, replace_day: bool = False
) -> list[dict[str, Any]]:
    """The saved changes with one set of rates starting on *day* added, or replaced."""
    rows = {start: changed for start, changed in changes_of(data)}
    if day in rows and not replace_day:
        raise RateChangeError("change_exists")
    if day not in rows and len(rows) >= MAX_RATE_CHANGES:
        raise RateChangeError("too_many_changes")
    rows[day] = rates
    return _saved(rows)


def without_change(data: Mapping[str, Any], day: date) -> list[dict[str, Any]]:
    """The saved changes with the one starting on *day* taken out."""
    rows = {start: changed for start, changed in changes_of(data)}
    if day not in rows:
        raise RateChangeError("no_such_change")
    del rows[day]
    return _saved(rows)


def _saved(rows: Mapping[date, dict[str, Any]]) -> list[dict[str, Any]]:
    return [{"from": day.isoformat(), "rates": rows[day]} for day in sorted(rows)]
