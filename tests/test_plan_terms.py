"""Plans are ranked over the next twelve months when a discount ends inside them."""

from __future__ import annotations

from datetime import date

from utility_tariffs_lib.tariff import Locale, TariffConfig, definition_from_config
from utility_tariffs_lib.tariffranking import Candidate, Ranked, SearchResult

from custom_components.utility_tariffs.labels import Labels
from custom_components.utility_tariffs.plan_search import summarise, summary
from custom_components.utility_tariffs.plan_terms import (
    blend,
    new_plan_stages,
    stage_candidates,
    stages,
)

TODAY = date(2026, 12, 1)


def _definition(price: float, discount: float = 0.0, months: int = 0):
    config = TariffConfig(
        [], price, "Day", 0.0, 0.0, 0.0, 0.0, discount, 1, discount_months=months
    )
    return definition_from_config(config, Locale("EUR", "IE", "Europe/Dublin", date(2026, 1, 1)))


def test_a_plan_with_no_discount_has_one_stage() -> None:
    plan = new_plan_stages(_definition(0.30), TODAY, ())
    assert [s.share for s in plan] == [1.0]


def test_a_discount_that_ends_inside_the_year_gives_two_stages_by_days() -> None:
    plan = new_plan_stages(_definition(0.30, 10.0, 6), TODAY, ())
    assert len(plan) == 2
    assert round(plan[0].share, 2) == 0.50
    assert round(sum(s.share for s in plan), 6) == 1.0
    assert plan[0].definition != plan[1].definition


def test_a_discount_that_ended_leaves_only_the_standard_stage() -> None:
    from utility_tariffs_lib.tariff import Revision, apply_discounts

    revisions = apply_discounts([Revision(date(2026, 1, 1), _definition(0.30, 10.0, 6))],
                                date(2026, 1, 1))
    assert [s.share for s in stages(revisions, TODAY)] == [1.0]


def _result(totals: dict[str, float]) -> SearchResult:
    order = sorted(totals, key=lambda k: totals[k])
    base = totals["current"]
    return SearchResult(
        tuple(Ranked(k, k, totals[k], totals[k] - base, i) for i, k in enumerate(order, 1)),
        order.index("current") + 1, date(2026, 11, 1), date(2026, 11, 30), 30, 30, None, 0,
    )


def test_a_plan_cheap_only_for_its_term_loses_over_the_year() -> None:
    cheap_then_dear = new_plan_stages(_definition(0.30, 30.0, 3), TODAY, ())  # a quarter, then rest
    steady = new_plan_stages(_definition(0.27), TODAY, ())
    plans = {"current": steady, "promo": cheap_then_dear}
    during = _result({"current": 100.0, "promo": 70.0})
    after = _result({"current": 100.0, "promo": 130.0})
    blended = blend([during, after], plans, "current")
    assert [r.key for r in blended.ranked] == ["current", "promo"]
    assert blended.current_rank == 1


def test_the_sentence_says_what_changes_once_discounts_end() -> None:
    plans = {"current": new_plan_stages(_definition(0.27), TODAY, ()),
             "promo": new_plan_stages(_definition(0.30, 30.0, 9), TODAY, ())}
    during = _result({"current": 100.0, "promo": 60.0})
    after = _result({"current": 100.0, "promo": 130.0})
    ranking = summarise(blend([during, after], plans, "current"), 0,
                        after="Your plan")
    said = summary(ranking, Labels())

    assert "Over the next twelve months, discounts included," in said
    assert "promo" in said
    assert "Once the discounts end, your plan is the cheapest." in said


def test_stage_candidates_use_the_last_stage_when_a_plan_has_fewer() -> None:
    one = new_plan_stages(_definition(0.27), TODAY, ())
    two = new_plan_stages(_definition(0.30, 10.0, 6), TODAY, ())
    plans = {"a": one, "b": two}
    candidates = [Candidate("a", "a", one[0].definition), Candidate("b", "b", two[0].definition)]
    staged = stage_candidates(candidates, plans, 1)
    assert staged[0].definition == one[0].definition
    assert staged[1].definition == two[1].definition
