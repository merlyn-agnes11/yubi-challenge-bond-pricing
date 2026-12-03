"""Fast pricing engine: NumPy float64, many bonds and many yields at once.

Step 1 (compile_batch) turns bonds into padded arrays using the SAME cash-flow builder as the
reference engine, so dates, coupons and accrued interest cannot differ between the two engines.
Step 2 (price_dirty / price_scenarios / solve_yields) only does vectorised arithmetic.

Padding: bonds have different numbers of cash flows. Shorter ones are padded with amount 0 and
k = 0, which adds exactly 0 to the price and the slope. Floating-point sums depend on order, so a
padded row can differ from an unpadded one by about 1e-16 (relative), never more.
"""
from dataclasses import dataclass
from datetime import date
from typing import Sequence

import numpy as np

from src.core.bond import Bond
from src.core.cashflows import build_cash_flows
from src.core.solver import ConvergenceError

DOMAIN_FLOOR = -0.5   # fast solver searches yields above DOMAIN_FLOOR * frequency (reference allows -0.99)


@dataclass(frozen=True)
class CompiledBatch:
    k: np.ndarray          # (n, m) periods from settlement to each cash flow (w + i), padded with 0
    amounts: np.ndarray    # (n, m) cash amounts, padded with 0
    freq: np.ndarray       # (n,) coupons per year
    accrued: np.ndarray    # (n,) accrued interest

    @property
    def size(self) -> int:
        return self.k.shape[0]


def compile_batch(items: Sequence[tuple]) -> CompiledBatch:
    """items: sequence of (Bond, settlement_date)."""
    if len(items) == 0:
        raise ValueError("batch must contain at least one bond")
    flows = [build_cash_flows(bond, settle) for bond, settle in items]
    n, m = len(items), max(len(cf.amounts) for cf in flows)
    k = np.zeros((n, m))
    amounts = np.zeros((n, m))
    for row, cf in enumerate(flows):
        w = float(cf.first_period_fraction)
        count = len(cf.amounts)
        k[row, :count] = w + np.arange(count)
        amounts[row, :count] = [float(a) for a in cf.amounts]
    freq = np.array([float(bond.frequency.value) for bond, _ in items])
    accrued = np.array([float(cf.accrued_interest) for cf in flows])
    return CompiledBatch(k, amounts, freq, accrued)


def _growth(batch: CompiledBatch, y: np.ndarray) -> np.ndarray:
    growth = 1.0 + y / batch.freq
    if not np.all(np.isfinite(growth)):
        raise ValueError("a yield is too large for the fast engine (float64 overflow); use the reference engine")
    if np.any(growth <= 0):
        raise ValueError("a yield is at or below the minimum allowed for its coupon frequency")
    return growth


def price_dirty(batch: CompiledBatch, y) -> np.ndarray:
    """Dirty price of every bond at yields y (shape (n,) or a scalar)."""
    y = np.broadcast_to(np.asarray(y, dtype=float), (batch.size,))
    growth = _growth(batch, y)
    return (batch.amounts * np.exp(-batch.k * np.log(growth)[:, None])).sum(axis=1)


def price_scenarios(batch: CompiledBatch, ys) -> np.ndarray:
    """Dirty prices for S yield scenarios applied to every bond: result shape (S, n).

    Memory is S * n * m floats, so callers with huge S should process scenarios in chunks."""
    ys = np.asarray(ys, dtype=float)[:, None]                       # (S, 1)
    growth = 1.0 + ys / batch.freq[None, :] 
    if not np.all(np.isfinite(growth)):
        raise ValueError("a yield is too large for the fast engine (float64 overflow); use the reference engine")                         # (S, n)
    if np.any(growth <= 0):
        raise ValueError("a yield is at or below the minimum allowed for its coupon frequency")
    discount = np.exp(-batch.k[None, :, :] * np.log(growth)[:, :, None])   # (S, n, m)
    return (batch.amounts[None, :, :] * discount).sum(axis=2)


def _price_and_slope(batch: CompiledBatch, y: np.ndarray):
    growth = _growth(batch, y)
    pv = batch.amounts * np.exp(-batch.k * np.log(growth)[:, None])
    price = pv.sum(axis=1)
    slope = -(pv * batch.k).sum(axis=1) / (batch.freq * growth)
    return price, slope


def solve_yields(batch: CompiledBatch, clean_prices, rel_tol: float = 1e-13, max_iter: int = 200) -> np.ndarray:
    """Vectorised bracketed Newton: every bond keeps its own bracket [lo, hi], bisecting when needed."""
    target = np.broadcast_to(np.asarray(clean_prices, dtype=float), (batch.size,)) + batch.accrued
    if np.any(target <= 0):
        raise ValueError("prices must be positive")
    lo = DOMAIN_FLOOR * batch.freq
    if np.any(price_dirty(batch, lo) < target):
        raise ValueError("a price lies outside the fast engine's yield domain; use the reference solver")
    hi = np.full(batch.size, 0.1)
    for _ in range(80):
        need = price_dirty(batch, hi) >= target
        if not need.any():
            break
        hi = np.where(need, hi * 2, hi)
    else:
        raise ValueError("a price is too low to match any yield")

    y = np.clip(np.full(batch.size, 0.05), lo, hi)
    done = np.zeros(batch.size, dtype=bool)
    for _ in range(max_iter):
        price, slope = _price_and_slope(batch, y)
        error = price - target
        done |= np.abs(error) <= rel_tol * target
        done |= (hi - lo) <= 1e-15 * np.maximum(1.0, np.abs(y))
        if done.all():
            return y
        lo = np.where((error > 0) & ~done, y, lo)
        hi = np.where((error <= 0) & ~done, y, hi)
        with np.errstate(divide="ignore", invalid="ignore"):
            newton = y - error / slope
        usable = np.isfinite(newton) & (newton > lo) & (newton < hi)
        y = np.where(done, y, np.where(usable, newton, 0.5 * (lo + hi)))
    raise ConvergenceError(f"{int((~done).sum())} bond(s) did not converge")