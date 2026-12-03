"""Coupon schedule generation: which dates does a bond pay on, counted back from maturity."""
import calendar
from dataclasses import dataclass
from datetime import date
from enum import Enum


class Frequency(int, Enum):
    """Coupon payments per year."""
    ANNUAL = 1
    SEMI_ANNUAL = 2
    QUARTERLY = 4
    MONTHLY = 12


@dataclass(frozen=True)
class Schedule:
    previous_coupon: date         # last coupon date on or before settlement
    payment_dates: tuple          # future coupon dates, strictly after settlement, ending at maturity


def add_months(d: date, months: int, anchor_day: int) -> date:
    """Move d by `months`, using anchor_day, clamped to the length of the target month."""
    total = d.year * 12 + (d.month - 1) + months
    year, month0 = divmod(total, 12)
    month = month0 + 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(anchor_day, last_day))


def build_schedule(settlement: date, maturity: date, frequency: Frequency) -> Schedule:
    if settlement >= maturity:
        raise ValueError(f"settlement {settlement} must be before maturity {maturity}")
    step = 12 // frequency.value
    anchor = maturity.day
    dates = [maturity]
    k = 1
    while True:
        # Always count back from maturity (not from the previous date) so
        # end-of-month clamping never drifts, e.g. 31 Aug -> 28 Feb -> 31 Aug.
        d = add_months(maturity, -k * step, anchor)
        if d <= settlement:
            previous = d
            break
        dates.append(d)
        k += 1
    dates.reverse()
    return Schedule(previous_coupon=previous, payment_dates=tuple(dates))