"""Day-count conventions: how many days / what fraction of a year lies between two dates."""
from datetime import date
from enum import Enum
from fractions import Fraction


class DayCount(str, Enum):
    THIRTY_360_BOND_BASIS = "30/360"
    THIRTY_E_360 = "30E/360"
    ACT_360 = "ACT/360"
    ACT_365F = "ACT/365F"
    ACT_ACT_ISDA = "ACT/ACT ISDA"


def is_leap_year(year: int) -> bool:
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def _days_in_year(year: int) -> int:
    return 366 if is_leap_year(year) else 365


def _thirty_360_days(d1: date, d2: date, european: bool) -> int:
    day1, day2 = min(d1.day, 30), d2.day
    if european:
        day2 = min(day2, 30)
    elif day2 == 31 and day1 == 30:
        day2 = 30
    return 360 * (d2.year - d1.year) + 30 * (d2.month - d1.month) + (day2 - day1)


def day_count(d1: date, d2: date, convention: DayCount) -> int:
    """Number of counted days from d1 to d2 under the convention."""
    if d2 < d1:
        raise ValueError(f"end date {d2} is before start date {d1}")
    if convention is DayCount.THIRTY_360_BOND_BASIS:
        return _thirty_360_days(d1, d2, european=False)
    if convention is DayCount.THIRTY_E_360:
        return _thirty_360_days(d1, d2, european=True)
    return (d2 - d1).days


def year_fraction(d1: date, d2: date, convention: DayCount) -> Fraction:
    """Exact year fraction (a Fraction, so there is no floating-point error)."""
    days = day_count(d1, d2, convention)
    if convention in (DayCount.THIRTY_360_BOND_BASIS, DayCount.THIRTY_E_360, DayCount.ACT_360):
        return Fraction(days, 360)
    if convention is DayCount.ACT_365F:
        return Fraction(days, 365)
    # ACT/ACT ISDA: split the period at each 1 January.
    if d1 == d2:
        return Fraction(0)
    if d1.year == d2.year:
        return Fraction(days, _days_in_year(d1.year))
    first = (date(d1.year + 1, 1, 1) - d1).days
    last = (d2 - date(d2.year, 1, 1)).days
    whole_years = d2.year - d1.year - 1
    return Fraction(first, _days_in_year(d1.year)) + whole_years + Fraction(last, _days_in_year(d2.year))