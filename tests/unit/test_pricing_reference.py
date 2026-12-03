from datetime import date
from decimal import Decimal
from fractions import Fraction

import pytest

from src.core.bond import Bond
from src.core.conventions import DayCount
from src.core.pricing_reference import price_from_yield
from src.core.schedule import Frequency

TOL = Decimal("1e-40")


def make_bond(rate="0.06", maturity=date(2027, 1, 15), freq=Frequency.SEMI_ANNUAL, dc=DayCount.THIRTY_360_BOND_BASIS):
    return Bond(face=100, coupon_rate=rate, maturity=maturity, frequency=freq, day_count=dc)


def test_matches_independent_exact_fraction_calculation():
    # 2-year, 6% semi-annual, priced on a coupon date at 8% yield.
    bond = make_bond()
    result = price_from_yield(bond, date(2025, 1, 15), "0.08")
    g = Fraction(104, 100)
    expected = sum(Fraction(3) / g**k for k in (1, 2, 3)) + Fraction(103) / g**4
    assert abs(result.dirty - Decimal(expected.numerator) / Decimal(expected.denominator)) < TOL
    assert result.accrued == 0


def test_par_bond_prices_at_face_when_yield_equals_coupon():
    result = price_from_yield(make_bond(), date(2025, 1, 15), "0.06")
    assert abs(result.dirty - 100) < TOL


def test_accrued_interest_quarter_period():
    # prev coupon 15 Jan 2025, settle 15 Apr 2025: 90/360 days -> 100 * 0.06 * 0.25 = 1.5
    result = price_from_yield(make_bond(), date(2025, 4, 15), "0.07")
    assert result.accrued == Decimal("1.5")
    assert abs(result.clean - (result.dirty - result.accrued)) < TOL


def test_zero_yield_returns_sum_of_cash_flows():
    result = price_from_yield(make_bond(), date(2025, 1, 15), "0")
    assert result.dirty == Decimal(112)  # 4 coupons of 3 + 100 face


def test_zero_coupon_bond():
    bond = make_bond(rate="0", maturity=date(2030, 1, 15), freq=Frequency.ANNUAL)
    result = price_from_yield(bond, date(2025, 1, 15), "0.05")
    assert abs(result.dirty - 100 / Decimal("1.05") ** 5) < TOL


def test_yield_at_or_below_minus_frequency_rejected():
    with pytest.raises(ValueError):
        price_from_yield(make_bond(), date(2025, 1, 15), "-2")


@pytest.mark.parametrize("bad", [dict(face=0), dict(face=-5), dict(coupon_rate="1.5"), dict(coupon_rate="-0.01")])
def test_invalid_bond_rejected(bad):
    base = dict(face=100, coupon_rate="0.05", maturity=date(2030, 1, 1),
                frequency=Frequency.ANNUAL, day_count=DayCount.ACT_365F)
    base.update(bad)
    with pytest.raises(ValueError):
        Bond(**base)


def test_expired_bond_rejected():
    with pytest.raises(ValueError):
        price_from_yield(make_bond(), date(2027, 1, 15), "0.05")


def test_result_does_not_depend_on_callers_decimal_precision():
    from decimal import localcontext
    bond = make_bond(rate="0.0001", freq=Frequency.MONTHLY)
    reference = price_from_yield(bond, date(2025, 3, 20), "0.0733")
    with localcontext() as ctx:
        ctx.prec = 5
        low_precision_caller = price_from_yield(bond, date(2025, 3, 20), "0.0733")
    assert low_precision_caller == reference