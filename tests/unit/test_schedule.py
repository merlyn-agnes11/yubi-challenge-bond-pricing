from datetime import date

import pytest

from src.core.schedule import Frequency, add_months, build_schedule


def test_semi_annual_basic():
    s = build_schedule(date(2025, 1, 10), date(2030, 6, 15), Frequency.SEMI_ANNUAL)
    assert s.previous_coupon == date(2024, 12, 15)
    assert s.payment_dates[0] == date(2025, 6, 15)
    assert s.payment_dates[-1] == date(2030, 6, 15)
    assert len(s.payment_dates) == 11


def test_settlement_on_coupon_date_has_zero_accrual_period():
    s = build_schedule(date(2025, 6, 15), date(2030, 6, 15), Frequency.SEMI_ANNUAL)
    assert s.previous_coupon == date(2025, 6, 15)
    assert s.payment_dates[0] == date(2025, 12, 15)
    assert len(s.payment_dates) == 10


def test_end_of_month_does_not_drift():
    s = build_schedule(date(2029, 1, 1), date(2030, 8, 31), Frequency.SEMI_ANNUAL)
    assert s.payment_dates == (date(2029, 2, 28), date(2029, 8, 31), date(2030, 2, 28), date(2030, 8, 31))


def test_leap_year_february():
    s = build_schedule(date(2028, 1, 1), date(2028, 8, 31), Frequency.SEMI_ANNUAL)
    assert s.payment_dates[0] == date(2028, 2, 29)


def test_short_bond_single_period():
    s = build_schedule(date(2025, 1, 1), date(2025, 3, 1), Frequency.ANNUAL)
    assert s.payment_dates == (date(2025, 3, 1),)
    assert s.previous_coupon == date(2024, 3, 1)


@pytest.mark.parametrize("settle", [date(2030, 6, 15), date(2031, 1, 1)])
def test_settlement_not_before_maturity_rejected(settle):
    with pytest.raises(ValueError):
        build_schedule(settle, date(2030, 6, 15), Frequency.SEMI_ANNUAL)


def test_add_months_backwards_across_year():
    assert add_months(date(2030, 1, 31), -2, 31) == date(2029, 11, 30)