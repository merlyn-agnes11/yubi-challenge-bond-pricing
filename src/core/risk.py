"""Interest-rate risk measures, all derived from the same discounted cash flows as the price.

With k_i = w + i periods, PV_i the present value of cash flow i, g = 1 + y/f, P = sum PV_i:

  Macaulay duration  = sum( PV_i * k_i / f ) / P                  (years)
  Modified duration  = -(1/P) dP/dy = Macaulay / g
  Convexity          = (1/P) d2P/dy2 = sum( PV_i * k_i * (k_i + 1) ) / (f^2 * g^2 * P)
  DV01               = -dP/dy * 0.0001   (price change for a 1 basis point rise in yield)
  Yield elasticity   = (dP/P) / (dy/y) = -Modified duration * y
"""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext

from src.core.bond import Bond
from src.core.cashflows import build_cash_flows
from src.core.numeric import PRECISION, to_decimal
from src.core.pricing_reference import discounted_terms

ONE_BASIS_POINT = Decimal("0.0001")


@dataclass(frozen=True)
class RiskMeasures:
    dirty_price: Decimal
    macaulay_duration: Decimal
    modified_duration: Decimal
    convexity: Decimal
    dv01: Decimal
    yield_elasticity: Decimal


def risk_measures(bond: Bond, settlement: date, yield_rate) -> RiskMeasures:
    y = to_decimal(yield_rate)
    cf = build_cash_flows(bond, settlement)
    with localcontext() as ctx:
        ctx.prec = PRECISION
        f, g, terms = discounted_terms(cf, bond.frequency, y)
        price = sum((pv for _, pv in terms), Decimal(0))
        macaulay = sum((pv * k / f for k, pv in terms), Decimal(0)) / price
        modified = macaulay / g
        convexity = sum((pv * k * (k + 1) for k, pv in terms), Decimal(0)) / (f * f * g * g * price)
        return RiskMeasures(
            dirty_price=price,
            macaulay_duration=macaulay,
            modified_duration=modified,
            convexity=convexity,
            dv01=modified * price * ONE_BASIS_POINT,
            yield_elasticity=-modified * y,
        )