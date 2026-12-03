"""Yield solver: given a market price, find the yield that reproduces it.

Price is strictly decreasing in yield, so f(y) = price(y) - target has exactly one root.
robust_yield keeps a bracket [lo, hi] around that root, tries a Newton step, and falls back
to bisection whenever Newton would leave the bracket. It therefore always converges.
naive_newton_yield is the unprotected baseline we benchmark against.
"""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext

from src.core.bond import Bond
from src.core.cashflows import build_cash_flows
from src.core.numeric import PRECISION, to_decimal
from src.core.pricing_reference import dirty_and_slope

RELATIVE_TOLERANCE = Decimal("1e-30")   # on price, relative to the target price
WIDTH_TOLERANCE = Decimal("1e-35")      # stop if the bracket on the yield is this narrow
MAX_ITERATIONS = 200


class ConvergenceError(RuntimeError):
    """Raised when a solver cannot find a yield."""


@dataclass(frozen=True)
class YieldResult:
    yield_rate: Decimal
    iterations: int
    bisection_steps: int


def _target_dirty(cf, clean_price) -> Decimal:
    target = to_decimal(clean_price) + cf.accrued_interest
    if target <= 0:
        raise ValueError("price must be positive")
    return target


def robust_yield(bond: Bond, settlement: date, clean_price) -> YieldResult:
    cf = build_cash_flows(bond, settlement)
    f = Decimal(bond.frequency.value)
    with localcontext() as ctx:
        ctx.prec = PRECISION
        target = _target_dirty(cf, clean_price)

        lo = -f * Decimal("0.99")                      # price is huge here
        p_lo, _ = dirty_and_slope(cf, bond.frequency, lo)
        if p_lo < target:
            raise ValueError("price is too high for any admissible yield")
        hi = Decimal("0.1")
        for _ in range(80):                            # grow hi until the price falls below target
            p_hi, _ = dirty_and_slope(cf, bond.frequency, hi)
            if p_hi < target:
                break
            hi *= 2
        else:
            raise ValueError("price is too low to match any yield")

        y = min(max(bond.coupon_rate, lo), hi) if bond.coupon_rate > 0 else Decimal("0.05")
        step = old_step = hi - lo
        iterations = bisections = 0
        while iterations < MAX_ITERATIONS:
            iterations += 1
            price, slope = dirty_and_slope(cf, bond.frequency, y)
            error = price - target
            if abs(error) <= RELATIVE_TOLERANCE * target or hi - lo < WIDTH_TOLERANCE:
                return YieldResult(y, iterations, bisections)
            if error > 0:
                lo = y                                  # price too high -> yield must rise
            else:
                hi = y
            newton_y = y - error / slope if slope != 0 else None
            # Bisect if Newton leaves the bracket or is not shrinking the step fast enough.
            if newton_y is None or not (lo < newton_y < hi) or abs(error / slope) > abs(old_step) / 2:
                old_step, step = step, (hi - lo) / 2
                y = lo + step
                bisections += 1
            else:
                old_step, step = step, error / slope
                y = newton_y
    raise ConvergenceError("robust solver did not converge")  # not expected for valid input


def naive_newton_yield(bond: Bond, settlement: date, clean_price, start="0.05") -> YieldResult:
    """Baseline: plain Newton from a fixed start. Fails when a step lands outside the valid range."""
    cf = build_cash_flows(bond, settlement)
    with localcontext() as ctx:
        ctx.prec = PRECISION
        target = _target_dirty(cf, clean_price)
        y = to_decimal(start)
        for iteration in range(1, 51):
            try:
                price, slope = dirty_and_slope(cf, bond.frequency, y)
            except ValueError as exc:
                raise ConvergenceError(f"naive Newton left the valid yield range: {exc}") from exc
            error = price - target
            if abs(error) <= RELATIVE_TOLERANCE * target:
                return YieldResult(y, iteration, 0)
            if slope == 0:
                raise ConvergenceError("zero slope")
            y = y - error / slope
        raise ConvergenceError("naive Newton did not converge in 50 iterations")