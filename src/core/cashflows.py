"""Turn a Bond and a settlement date into dated cash flows plus accrual information."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from fractions import Fraction

from src.core.bond import Bond
from src.core.conventions import day_count, year_fraction
from src.core.numeric import PRECISION, to_decimal
from src.core.schedule import build_schedule


@dataclass(frozen=True)
class CashFlows:
    dates: tuple              # future payment dates
    amounts: tuple            # Decimal amount paid on each date (last includes face value)
    first_period_fraction: Fraction   # "w": share of the current coupon period still to run
    accrued_interest: Decimal


def build_cash_flows(bond: Bond, settlement: date) -> CashFlows:
    schedule = build_schedule(settlement, bond.maturity, bond.frequency)
    prev, nxt = schedule.previous_coupon, schedule.payment_dates[0]
    w = Fraction(day_count(settlement, nxt, bond.day_count), day_count(prev, nxt, bond.day_count))
    # Fix the precision here, so results never depend on the caller's global Decimal settings.
    with localcontext() as ctx:
        ctx.prec = PRECISION
        coupon = bond.face * bond.coupon_rate / Decimal(bond.frequency.value)
        amounts = [coupon] * len(schedule.payment_dates)
        amounts[-1] += bond.face
        accrued = bond.face * bond.coupon_rate * to_decimal(year_fraction(prev, settlement, bond.day_count))
    return CashFlows(schedule.payment_dates, tuple(amounts), w, accrued)