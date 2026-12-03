from datetime import date
from decimal import Decimal

import pytest

from src.core.bond import Bond
from src.core.cashflows import build_cash_flows
from src.core.conventions import DayCount
from src.core.pricing_reference import dirty_and_slope, price_from_yield
from src.core.schedule import Frequency
from src.core.solver import ConvergenceError, naive_newton_yield, robust_yield

TOL = Decimal("1e-25")


def bond(rate="0.06", maturity=date(2035, 1, 15), freq=Frequency.SEMI_ANNUAL, dc=DayCount.THIRTY_360_BOND_BASIS):
    return Bond(face=100, coupon_rate=rate, maturity=maturity, frequency=freq, day_count=dc)


def test_par_bond_yield_equals_coupon():
    result = robust_yield(bond(), date(2025, 1, 15), 100)
    assert abs(result.yield_rate - Decimal("0.06")) < TOL


def test_round_trip_between_coupon_dates():
    b, s = bond(), date(2026, 4, 3)
    clean = price_from_yield(b, s, "0.0825").clean
    assert abs(robust_yield(b, s, clean).yield_rate - Decimal("0.0825")) < TOL


def test_analytic_slope_matches_finite_difference():
    b, s = bond(), date(2026, 4, 3)
    cf = build_cash_flows(b, s)
    y, h = Decimal("0.07"), Decimal("1e-10")
    _, slope = dirty_and_slope(cf, b.frequency, y)
    up, _ = dirty_and_slope(cf, b.frequency, y + h)
    down, _ = dirty_and_slope(cf, b.frequency, y - h)
    numeric = (up - down) / (2 * h)
    assert abs(slope - numeric) / abs(slope) < Decimal("1e-12")


@pytest.mark.parametrize("bad_price", [0, -5])
def test_non_positive_price_rejected(bad_price):
    with pytest.raises(ValueError):
        robust_yield(bond(), date(2025, 1, 15), bad_price)


def test_impossibly_high_price_rejected():
    with pytest.raises(ValueError):
        robust_yield(bond(), date(2025, 1, 15), Decimal("1e300"))


def test_deep_discount_long_zero_coupon_solves_where_naive_newton_fails():
    b = bond(rate="0", maturity=date(2085, 12, 5), freq=Frequency.QUARTERLY)
    s = date(2025, 12, 5)
    clean = price_from_yield(b, s, "1.7545").clean
    assert abs(robust_yield(b, s, clean).yield_rate - Decimal("1.7545")) < Decimal("1e-15")
    with pytest.raises(ConvergenceError):
        naive_newton_yield(b, s, clean)


def test_extreme_negative_yield_solves_where_naive_newton_fails():
    b = bond(rate="0.0013", maturity=date(2063, 1, 22), freq=Frequency.QUARTERLY)
    s = date(2025, 1, 22)
    clean = price_from_yield(b, s, "-0.4581").clean
    assert abs(robust_yield(b, s, clean).yield_rate - Decimal("-0.4581")) < Decimal("1e-15")
    with pytest.raises(ConvergenceError):
        naive_newton_yield(b, s, clean)