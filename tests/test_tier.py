"""Where a bill period stands on the steps of a tier table."""

from __future__ import annotations

from decimal import Decimal

from utility_tariffs_lib.tariff import PriceStep

from custom_components.utility_tariffs.tier import tier_attributes, tier_position

D = Decimal
STEPS = (PriceStep(D(0), D("0.14")), PriceStep(D(1000), D("0.19")), PriceStep(D(3000), D("0.25")))


def test_a_bill_with_some_kwh_is_in_the_first_step_until_the_limit() -> None:
    found = tier_position(STEPS, D(412))
    assert found is not None
    assert (found.number, found.count, found.price) == (1, 3, D("0.14"))
    assert (found.left, found.next_price) == (D(588), D("0.19"))


def test_the_limit_itself_belongs_to_the_next_step() -> None:
    found = tier_position(STEPS, D(1000))
    assert found is not None and found.number == 2 and found.left == D(2000)


def test_the_last_step_has_nothing_after_it() -> None:
    found = tier_position(STEPS, D(5000))
    assert found is not None and found.left is None and found.next_price is None


def test_a_price_that_never_steps_has_no_position() -> None:
    assert tier_position(STEPS[:1], D(10)) is None
    assert tier_attributes(None) == {}
