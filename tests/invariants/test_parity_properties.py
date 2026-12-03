"""Differential testing: the fast engine must agree with the reference engine on random bonds."""
from datetime import date, timedelta
from decimal import Decimal

import numpy as np
from hypothesis import given, settings, strategies as st

from src.core.bond import Bond
from src.core.conventions import DayCount
from src.core.fast_engine import compile_batch, price_dirty, solve_yields
from src.core.pricing_reference import price_from_yield
from src.core.schedule import Frequency
from src.core.solver import robust_yield

item = st.tuples(
    st.dates(min_value=date(2000, 1, 1), max_value=date(2040, 12, 31)),
    st.integers(30, 365 * 30),
    st.integers(0, 2000).map(lambda b: Decimal(b) / 10000),
    st.sampled_from(list(Frequency)),
    st.sampled_from(list(DayCount)),
    st.integers(-100, 3000).map(lambda b: b / 10000),
)


def build(rows):
    items, yields = [], []
    for s, days, rate, freq, dc, y in rows:
        items.append((Bond(face=100, coupon_rate=rate, maturity=s + timedelta(days=days), frequency=freq, day_count=dc), s))
        yields.append(y)
    return items, yields


@settings(max_examples=60, deadline=None)
@given(st.lists(item, min_size=1, max_size=8))
def test_fast_price_matches_reference(rows):
    items, yields = build(rows)
    fast = price_dirty(compile_batch(items), np.array(yields))
    for (b, s), y, got in zip(items, yields, fast):
        ref = float(price_from_yield(b, s, str(y)).dirty)
        assert abs(got - ref) <= 1e-12 * ref


@settings(max_examples=40, deadline=None)
@given(st.lists(item, min_size=1, max_size=6))
def test_fast_solver_matches_reference_solver(rows):
    items, yields = build(rows)
    batch = compile_batch(items)
    clean = [float(price_from_yield(b, s, str(y)).clean) for (b, s), y in zip(items, yields)]
    got = solve_yields(batch, clean)
    for (b, s), c, y_fast in zip(items, clean, got):
        y_ref = float(robust_yield(b, s, repr(c)).yield_rate)
        assert abs(y_fast - y_ref) < 1e-8