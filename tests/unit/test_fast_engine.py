from datetime import date

import numpy as np
import pytest

from src.core.bond import Bond
from src.core.conventions import DayCount
from src.core.fast_engine import compile_batch, price_dirty, price_scenarios, solve_yields
from src.core.pricing_reference import price_from_yield
from src.core.schedule import Frequency
from src.core.solver import robust_yield


def bond(rate="0.06", maturity=date(2035, 1, 15), freq=Frequency.SEMI_ANNUAL, dc=DayCount.ACT_ACT_ISDA):
    return Bond(face=100, coupon_rate=rate, maturity=maturity, frequency=freq, day_count=dc)


ITEMS = [
    (bond(), date(2025, 1, 15)),
    (bond("0.0425", date(2031, 8, 31), Frequency.QUARTERLY, DayCount.ACT_360), date(2026, 4, 3)),
    (bond("0", date(2055, 3, 1), Frequency.ANNUAL, DayCount.THIRTY_E_360), date(2025, 12, 1)),
    (bond("0.11", date(2026, 2, 28), Frequency.MONTHLY, DayCount.ACT_365F), date(2025, 5, 17)),
]
YIELDS = [0.06, 0.071, 0.055, 0.12]


def test_known_values_match_reference():
    batch = compile_batch(ITEMS)
    fast = price_dirty(batch, np.array(YIELDS))
    for (b, s), y, got in zip(ITEMS, YIELDS, fast):
        ref = float(price_from_yield(b, s, str(y)).dirty)
        assert abs(got - ref) / ref < 1e-12


def test_scenarios_equal_repeated_single_pricing():
    batch = compile_batch(ITEMS)
    ys = np.array([0.01, 0.05, 0.09])
    grid = price_scenarios(batch, ys)
    assert grid.shape == (3, 4)
    for row, y in enumerate(ys):
        assert np.allclose(grid[row], price_dirty(batch, y), rtol=1e-13)


def test_padding_does_not_change_a_bonds_price():
    alone = price_dirty(compile_batch([ITEMS[0]]), 0.06)[0]
    padded = price_dirty(compile_batch([ITEMS[0], ITEMS[2]]), 0.06)[0]   # batch padded to the 30-year bond's length
    # Padding adds exactly 0, but NumPy sums longer rows in a different order, so allow ~1e-14.
    assert abs(alone - padded) <= 1e-14 * alone


def test_solver_matches_reference_solver():
    batch = compile_batch(ITEMS)
    clean = [float(price_from_yield(b, s, str(y)).clean) for (b, s), y in zip(ITEMS, YIELDS)]
    got = solve_yields(batch, clean)
    for (b, s), c, y_fast in zip(ITEMS, clean, got):
        y_ref = float(robust_yield(b, s, str(c)).yield_rate)
        assert abs(y_fast - y_ref) < 1e-9


def test_invalid_inputs_rejected():
    with pytest.raises(ValueError):
        compile_batch([])
    batch = compile_batch(ITEMS)
    with pytest.raises(ValueError):
        price_dirty(batch, -5.0)                      # growth <= 0
    with pytest.raises(ValueError):
        solve_yields(batch, [0.0, 100, 100, 100])     # non-positive price
    with pytest.raises(ValueError):
        solve_yields(batch, [1e300, 100, 100, 100])   # outside the fast engine's domain