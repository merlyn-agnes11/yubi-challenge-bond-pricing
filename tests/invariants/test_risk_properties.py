from datetime import date, timedelta
from decimal import Decimal

from hypothesis import given, settings, strategies as st

from src.core.bond import Bond
from src.core.cashflows import build_cash_flows
from src.core.conventions import DayCount
from src.core.pricing_reference import price_from_yield
from src.core.risk import risk_measures
from src.core.schedule import Frequency

settle_dates = st.dates(min_value=date(2000, 1, 1), max_value=date(2040, 12, 31))
rates = st.integers(0, 2000).map(lambda b: Decimal(b) / 10000)
yields = st.integers(-100, 3000).map(lambda b: Decimal(b) / 10000)
bond_args = st.tuples(settle_dates, st.integers(30, 365 * 30), rates,
                      st.sampled_from(list(Frequency)), st.sampled_from(list(DayCount)))


def make(args):
    s, days, rate, freq, dc = args
    return s, Bond(face=100, coupon_rate=rate, maturity=s + timedelta(days=days), frequency=freq, day_count=dc)


@settings(max_examples=60, deadline=None)
@given(bond_args, yields)
def test_duration_and_convexity_signs_and_bounds(args, y):
    s, bond = make(args)
    r = risk_measures(bond, s, y)
    cf = build_cash_flows(bond, s)
    f = Decimal(bond.frequency.value)
    w = Decimal(cf.first_period_fraction.numerator) / Decimal(cf.first_period_fraction.denominator)
    last_time = (w + len(cf.amounts) - 1) / f
    assert 0 < r.macaulay_duration <= last_time + Decimal("1e-40")   # average of payment times; tiny slack for rounding
    assert r.modified_duration > 0
    assert r.convexity > 0
    assert r.dv01 > 0


@settings(max_examples=60, deadline=None)
@given(bond_args, yields)
def test_second_order_approximation_predicts_a_one_bp_move(args, y):
    s, bond = make(args)
    r = risk_measures(bond, s, y)
    cf = build_cash_flows(bond, s)
    horizon = len(cf.amounts) / Decimal(bond.frequency.value) + 1       # years, a safe upper bound
    dy = Decimal("0.0001")
    actual = price_from_yield(bond, s, y + dy).dirty
    approx = r.dirty_price * (1 - r.modified_duration * dy + r.convexity * dy * dy / 2)
    # The first neglected term of the Taylor series is of order horizon^3 * dy^3 / 6.
    assert abs(actual - approx) / actual < horizon ** 3 * dy ** 3