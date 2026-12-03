from datetime import date, timedelta
from decimal import Decimal

from hypothesis import given, settings, strategies as st

from src.core.bond import Bond
from src.core.conventions import DayCount
from src.core.pricing_reference import price_from_yield
from src.core.schedule import Frequency, build_schedule

settle_dates = st.dates(min_value=date(2000, 1, 1), max_value=date(2040, 12, 31))
rates = st.integers(0, 2000).map(lambda b: Decimal(b) / 10000)       # 0% .. 20%
yields = st.integers(-100, 3000).map(lambda b: Decimal(b) / 10000)    # -1% .. 30%
bond_args = st.tuples(settle_dates, st.integers(30, 9000), rates,
                      st.sampled_from(list(Frequency)), st.sampled_from(list(DayCount)))


def make(args):
    s, days, rate, freq, dc = args
    return s, Bond(face=100, coupon_rate=rate, maturity=s + timedelta(days=days), frequency=freq, day_count=dc)


@settings(max_examples=60, deadline=None)
@given(bond_args, yields, st.integers(1, 500))
def test_price_strictly_decreases_as_yield_rises(args, y, bump_bp):
    s, bond = make(args)
    low = price_from_yield(bond, s, y).dirty
    high = price_from_yield(bond, s, y + Decimal(bump_bp) / 10000).dirty
    assert high < low


@settings(max_examples=60, deadline=None)
@given(bond_args)
def test_par_on_coupon_date_when_yield_equals_coupon(args):
    s, bond = make(args)
    coupon_date = build_schedule(s, bond.maturity, bond.frequency).previous_coupon
    result = price_from_yield(bond, coupon_date, bond.coupon_rate)
    assert abs(result.dirty - 100) < Decimal("1e-30")
    assert result.accrued == 0


@settings(max_examples=60, deadline=None)
@given(bond_args, yields)
def test_dirty_price_is_positive_and_clean_never_exceeds_dirty(args, y):
    s, bond = make(args)
    r = price_from_yield(bond, s, y)
    assert r.dirty > 0
    assert r.clean <= r.dirty
    assert 0 <= r.accrued <= bond.face * bond.coupon_rate