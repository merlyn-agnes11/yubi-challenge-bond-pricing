from datetime import date
from fractions import Fraction

import pytest

from src.core.conventions import DayCount, day_count, is_leap_year, year_fraction


def test_leap_years():
    assert is_leap_year(2020) and is_leap_year(2000)
    assert not is_leap_year(1900) and not is_leap_year(2023)


def test_30_360_end_of_month():
    assert day_count(date(2020, 1, 31), date(2020, 3, 31), DayCount.THIRTY_360_BOND_BASIS) == 60


def test_bond_basis_and_eurobond_differ():
    a, b = date(2020, 1, 29), date(2020, 3, 31)
    assert day_count(a, b, DayCount.THIRTY_360_BOND_BASIS) == 62
    assert day_count(a, b, DayCount.THIRTY_E_360) == 61


def test_act_360_and_365f():
    a, b = date(2020, 1, 1), date(2020, 7, 1)
    assert year_fraction(a, b, DayCount.ACT_360) == Fraction(182, 360)
    assert year_fraction(a, b, DayCount.ACT_365F) == Fraction(182, 365)


def test_act_act_isda_full_leap_year_is_exactly_one():
    assert year_fraction(date(2020, 1, 1), date(2021, 1, 1), DayCount.ACT_ACT_ISDA) == 1


def test_act_act_isda_spanning_leap_boundary():
    got = year_fraction(date(2019, 7, 1), date(2020, 7, 1), DayCount.ACT_ACT_ISDA)
    assert got == Fraction(184, 365) + Fraction(182, 366)


@pytest.mark.parametrize("conv", list(DayCount))
def test_same_day_is_zero(conv):
    assert year_fraction(date(2024, 5, 5), date(2024, 5, 5), conv) == 0


@pytest.mark.parametrize("conv", list(DayCount))
def test_reversed_dates_rejected(conv):
    with pytest.raises(ValueError):
        year_fraction(date(2024, 5, 6), date(2024, 5, 5), conv)