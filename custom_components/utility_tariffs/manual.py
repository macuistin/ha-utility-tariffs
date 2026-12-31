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
    PriceTier,
    RatePeriod,
    Revision,
    TariffConfig,
    TariffDefinition,
    definition_from_config,
)
from utility_tariffs_lib.tariffstore.day_ahead import DayAheadArea, day_ahead_areas

from .const import (
    CONF_AREA,
    CONF_COUNTRY,
    CONF_MANUAL,
    CONF_MARKET_AREA,
    CONF_MARKET_SERIES,
    CONF_QUANTITY_UNIT,
    CONF_RATE_CHANGES,
    CONF_SERVICE,
    MAX_RATE_CHANGES,
    SERVICE_CUSTOM,
    SERVICE_WATER,
)


@dataclass(frozen=True)
class CountryDefaults:
    """What the form starts from: the country, the home's currency and the VAT rate in force."""

    country: str
    currency: str
    vat_percent: float = 0.0
    areas: tuple[DayAheadArea, ...] = ()  # the day-ahead areas the form offers


WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
HOLIDAY_RULES = ("normal", "weekend", "sunday")
OPEN_SINCE = date(2000, 1, 1)  # a typed tariff has no start date, so it has always applied


def priced_in(data: Mapping[str, Any]) -> str:
    """What one price of a fuel is for, and so what its meter is read as."""
    rates = data.get(CONF_MANUAL) or {}
    typed = rates.get("unit") or rates.get(CONF_QUANTITY_UNIT)
    if typed:
        return str(typed)
    # Water is sold by volume. Own water rates saved before the unit was kept are per m3.
    return "m3" if data.get(CONF_SERVICE) == SERVICE_WATER else "kWh"


def market_areas(country: str, currency: str) -> tuple[DayAheadArea, ...]:
    """The day-ahead price areas of *country* that are in the home's *currency*. Rates typed on
    top of a price in another currency could not be added to it."""
    return tuple(a for a in day_ahead_areas(country) if a.currency == currency)


def feed_place(data: Mapping[str, Any]) -> tuple[str, str]:
    """The country and area whose price feeds a saved tariff or plan reads."""
    if rates := data.get(CONF_MANUAL):
        return rates["country"], rates[CONF_MARKET_AREA]
    return data[CONF_COUNTRY], data[CONF_AREA]


def _time(text: str) -> time:
    return time.fromisoformat(text).replace(second=0, microsecond=0)


def _periods(rates: Mapping[str, Any], key: str) -> list[RatePeriod]:
    """The saved timed rates under *key*."""
    return [
        RatePeriod(
            p["name"], float(p["rate"]), _time(p["start"]), _time(p["end"]),
            days=tuple(p.get("days", ())), holidays=p.get("holidays", "normal"),
        )
        for p in rates.get(key, ())
    ]


def tiers_of(rates: Mapping[str, Any]) -> tuple[PriceTier, ...]:
    """The consumption tier table of saved rates, lowest first. Empty for a price with no steps.

    A row holds `rate`, the price of one unit, and `upto`, the units used in the bill period where
    the tier ends. Both are in the unit of the utility. The last row has no `upto`.
    """
    return tuple(
        PriceTier(float(row["rate"]), None if row.get("upto") is None else float(row["upto"]))
        for row in rates.get("tiers", ())
    )


def with_changes(rates: Mapping[str, Any], changes: Mapping[str, Any]) -> dict[str, Any]:
    """*rates* with *changes* put over them, the base price kept at the first tier's.

    A new table sets the base price. A new base price alone moves the first tier. An empty table
    takes the tiers out.
    """
    merged = {**rates, **changes}
    tiers = [dict(row) for row in merged.pop("tiers", ())]
    if not tiers:
        return merged
    if "tiers" in changes:
        merged["base_rate"] = tiers[0]["rate"]
    else:
        tiers[0]["rate"] = merged["base_rate"]
    return {**merged, "tiers": tiers}


def steps_of(rates: Mapping[str, Any]) -> list[dict[str, float]]:
    """The tiers after the first as a form shows them: the units a step starts after, its price."""
    tiers = list(rates.get("tiers", ()))
    return [
        {"after": float(below["upto"]), "rate": float(row["rate"])}
        for below, row in zip(tiers, tiers[1:], strict=False)
    ]


def tiers_from(base_rate: float, steps: Sequence[Mapping[str, float]]) -> list[dict[str, float]]:
    """The tier table for a base price and the steps after it. No steps means no table."""
    ordered = sorted(steps, key=lambda step: step["after"])
    if not ordered:
        return []
    prices = [base_rate, *(step["rate"] for step in ordered)]
    closed = zip(prices, ordered, strict=False)
    return [*({"rate": p, "upto": step["after"]} for p, step in closed), {"rate": prices[-1]}]


def config_from(rates: dict[str, Any]) -> TariffConfig:
    """The saved rates as the tariff configuration the bill maths reads."""
    return TariffConfig(
        rate_periods=_periods(rates, "periods"),
        export_periods=tuple(_periods(rates, "export_periods")),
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
        tiers=tiers_of(rates),
        market_series=rates.get(CONF_MARKET_SERIES, ""),
    )


def definition_from(rates: dict[str, Any], name: str, currency: str) -> TariffDefinition:
    """The definition for saved rates, their prices in *currency*, which is the home's.

    Raises DefinitionError when they cannot be written down.
    """
    locale = Locale(currency, rates["country"], rates["timezone"], OPEN_SINCE)
    config = config_from(rates)
    unit = rates.get("unit")  # a custom utility says what its prices are for one of
    if unit is None and rates.get(CONF_QUANTITY_UNIT, "kWh") != "kWh":
        unit = rates[CONF_QUANTITY_UNIT]  # own gas or water rates priced by volume
    if unit is not None:
        built = definition_from_config(config, locale, SERVICE_CUSTOM, unit)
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
    timed = [*rates.get("periods", ()), *rates.get("export_periods", ())]
    return any(p.get("holidays", "normal") != "normal" for p in timed)


def changes_of(data: Mapping[str, Any]) -> list[tuple[date, dict[str, Any]]]:
    """The dated changes of own rates after the first set, the earliest first."""
    rows = [
        (date.fromisoformat(r["from"]), dict(r["rates"])) for r in data.get(CONF_RATE_CHANGES, ())
    ]
    return sorted(rows, key=lambda row: row[0])


def revisions_of(data: Mapping[str, Any], name: str, currency: str) -> list[Revision]:
    """Every set of own rates as a revision, the earliest first. The first applies since always."""
    first = data[CONF_MANUAL]
    # A later set is priced in the same unit as the first, whatever it was saved with.
    unit = {} if "unit" in first else {CONF_QUANTITY_UNIT: priced_in(data)}
    found = [Revision(OPEN_SINCE, definition_from({**first, **unit}, name, currency))]
    for day, rates in changes_of(data):
        found.append(Revision(day, definition_from({**rates, **unit}, name, currency)))
    return found


def revisions_between(revisions: Sequence[Revision], first: date, last: date) -> list[Revision]:
    """The revision in force on *first*, then each one that starts after it up to *last*."""
    held = [r for r in revisions if r.first_day <= first]
    head = held[-1] if held else revisions[0]
    later = [r for r in revisions if first < r.first_day <= last]
    return [Revision(first, head.definition), *later]


def rates_in_force(data: Mapping[str, Any], day: date) -> dict[str, Any]:
    """The saved rates in force on *day*."""
    rates = dict(data[CONF_MANUAL])
    for start, changed in changes_of(data):
        if start <= day:
            rates = changed
    return rates


class RateChangeError(ValueError):
    """A change to the dated rates that cannot be made. The message is a translation key."""


def rates_to_change(
    data: Mapping[str, Any], day: date, moved_from: date | None = None
) -> dict[str, Any]:
    """The rates a change starting on *day* is made from.

    A change being edited starts from its own rates, wherever it moves to, so it keeps its timed
    rates and price steps. *moved_from* is the day it started on. A new change starts from the
    rates in force on *day*.
    """
    if moved_from is None:
        return rates_in_force(data, day)
    held = dict(changes_of(data))
    if moved_from not in held:
        raise RateChangeError("no_such_change")
    return held[moved_from]


def with_change(
    data: Mapping[str, Any], day: date, rates: dict[str, Any], *, replace_day: bool = False
) -> list[dict[str, Any]]:
    """The saved changes with one set of rates starting on *day* added, or replaced."""
    rows = dict(changes_of(data))
    if day in rows and not replace_day:
        raise RateChangeError("change_exists")
    if day not in rows and len(rows) >= MAX_RATE_CHANGES:
        raise RateChangeError("too_many_changes")
    rows[day] = rates
    return _saved(rows)


def without_change(data: Mapping[str, Any], day: date) -> list[dict[str, Any]]:
    """The saved changes with the one starting on *day* taken out."""
    rows = dict(changes_of(data))
    if day not in rows:
        raise RateChangeError("no_such_change")
    del rows[day]
    return _saved(rows)


def _saved(rows: Mapping[date, dict[str, Any]]) -> list[dict[str, Any]]:
    return [{"from": day.isoformat(), "rates": rows[day]} for day in sorted(rows)]
