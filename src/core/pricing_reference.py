
"""Reference pricing engine: slow, high-precision, easy to verify by hand.

dirty = sum_i  CF_i / (1 + y/f) ** (w + i)      i = 0, 1, ..., n-1
clean = dirty - accrued_interest
slope = d(dirty)/dy = - sum_i  CF_i * (w + i) / (f * (1 + y/f) ** (w + i + 1))
"""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext

from src.core.bond import Bond
from src.core.cashflows import CashFlows, build_cash_flows
from src.core.numeric import PRECISION, to_decimal
from src.core.schedule import Frequency


@dataclass(frozen=True)
class PriceResult:
    dirty: Decimal
    accrued: Decimal
    clean: Decimal


def discounted_terms(cf: CashFlows, frequency: Frequency, y: Decimal):
    """Return (f, growth, terms) where terms is a list of (k, present_value); k = w + i periods."""
    f = Decimal(frequency.value)
    growth = 1 + y / f
    if growth <= 0:
        raise ValueError(f"yield {y} is below the minimum allowed for this frequency (-{f})")
    w = Decimal(cf.first_period_fraction.numerator) / Decimal(cf.first_period_fraction.denominator)
    discount = growth ** w          # growth^(w+0); later terms multiply by growth once per period
    terms = []
    for i, amount in enumerate(cf.amounts):
        terms.append((w + i, amount / discount))
        discount *= growth
    return f, growth, terms


def dirty_and_slope(cf: CashFlows, frequency: Frequency, y: Decimal):
    """Dirty price and its derivative with respect to yield, for precomputed cash flows."""
    with localcontext() as ctx:
        ctx.prec = PRECISION
        f, growth, terms = discounted_terms(cf, frequency, y)
        dirty = sum((pv for _, pv in terms), Decimal(0))
        slope = -sum((pv * k for k, pv in terms), Decimal(0)) / (f * growth)
        return dirty, slope


def price_from_yield(bond: Bond, settlement: date, yield_rate) -> PriceResult:
    y = to_decimal(yield_rate)
    cf = build_cash_flows(bond, settlement)
    dirty, _ = dirty_and_slope(cf, bond.frequency, y)
    with localcontext() as ctx:
        ctx.prec = PRECISION
        return PriceResult(dirty=dirty, accrued=cf.accrued_interest, clean=dirty - cf.accrued_interest)