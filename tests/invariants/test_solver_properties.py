from datetime import date, timedelta
from decimal import Decimal

from hypothesis import given, settings, strategies as st

from src.core.bond import Bond
from src.core.conventions import DayCount
from src.core.pricing_reference import price_from_yield
from src.core.schedule import Frequency
from src.core.solver import robust_yield

settle_dates = st.dates(min_value=date(2000, 1, 1), max_value=date(2040, 12, 31))
rates = st.integers(0, 2000).map(lambda b: Decimal(b) / 10000)
yields = st.integers(-5000, 10000).map(lambda b: Decimal(b) / 10000)    # -50% .. +100%
bond_args = st.tuples(settle_dates, st.integers(30, 365 * 30), rates,
                      st.sampled_from(list(Frequency)), st.sampled_from(list(DayCount)))


@settings(max_examples=60, deadline=None)
@given(bond_args, yields)
def test_solver_inverts_pricing(args, y):
    s, days, rate, freq, dc = args
    b = Bond(face=100, coupon_rate=rate, maturity=s + timedelta(days=days), frequency=freq, day_count=dc)
    priced = price_from_yield(b, s, y)
    solved = robust_yield(b, s, priced.clean)
    assert abs(solved.yield_rate - y) < Decimal("1e-12")
    repriced = price_from_yield(b, s, solved.yield_rate)
    assert abs(repriced.dirty - priced.dirty) <= Decimal("1e-28") * priced.dirty