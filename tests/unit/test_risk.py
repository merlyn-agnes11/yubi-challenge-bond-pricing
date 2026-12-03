from datetime import date
from decimal import Decimal

import pytest

from src.core.bond import Bond
from src.core.conventions import DayCount
from src.core.pricing_reference import price_from_yield
from src.core.risk import risk_measures
from src.core.schedule import Frequency

TOL = Decimal("1e-30")


def make(rate="0.06", maturity=date(2035, 1, 15), freq=Frequency.SEMI_ANNUAL):
    return Bond(face=100, coupon_rate=rate, maturity=maturity, frequency=freq, day_count=DayCount.THIRTY_360_BOND_BASIS)


def test_zero_coupon_macaulay_duration_equals_time_to_maturity():
    bond = make(rate="0", maturity=date(2030, 1, 15), freq=Frequency.ANNUAL)
    r = risk_measures(bond, date(2025, 1, 15), "0.05")
    assert abs(r.macaulay_duration - 5) < TOL


def test_zero_coupon_closed_form_values():
    bond = make(rate="0", maturity=date(2030, 1, 15), freq=Frequency.ANNUAL)
    r = risk_measures(bond, date(2025, 1, 15), "0.05")
    assert abs(r.modified_duration - Decimal(5) / Decimal("1.05")) < TOL
    assert abs(r.convexity - Decimal(30) / Decimal("1.05") ** 2) < TOL
    assert abs(r.yield_elasticity - (-r.modified_duration * Decimal("0.05"))) < TOL


def test_modified_equals_macaulay_over_growth():
    r = risk_measures(make(), date(2026, 4, 3), "0.07")
    assert abs(r.modified_duration - r.macaulay_duration / Decimal("1.035")) < TOL


def test_dv01_matches_central_finite_difference():
    b, s = make(), date(2026, 4, 3)
    up = price_from_yield(b, s, "0.0701").dirty
    down = price_from_yield(b, s, "0.0699").dirty
    r = risk_measures(b, s, "0.07")
    assert abs(r.dv01 - (down - up) / 2) / r.dv01 < Decimal("1e-6")


def test_convexity_matches_second_difference():
    b, s, h = make(), date(2026, 4, 3), Decimal("1e-8")
    mid = price_from_yield(b, s, "0.07").dirty
    up = price_from_yield(b, s, Decimal("0.07") + h).dirty
    down = price_from_yield(b, s, Decimal("0.07") - h).dirty
    numeric = (up + down - 2 * mid) / (h * h) / mid
    assert abs(risk_measures(b, s, "0.07").convexity - numeric) / numeric < Decimal("1e-10")


def test_longer_bond_has_larger_duration():
    short = risk_measures(make(maturity=date(2028, 1, 15)), date(2025, 1, 15), "0.06")
    long_ = risk_measures(make(maturity=date(2045, 1, 15)), date(2025, 1, 15), "0.06")
    assert long_.modified_duration > short.modified_duration