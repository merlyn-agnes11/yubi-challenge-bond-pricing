"""Adversarial tests: inputs chosen to break the engines, not to confirm they work."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from decimal import Decimal

import numpy as np
import pytest
from fastapi.testclient import TestClient

from src.api.app import create_app
from src.core.bond import Bond
from src.core.conventions import DayCount, year_fraction
from src.core.fast_engine import compile_batch, price_dirty
from src.core.pricing_reference import price_from_yield
from src.core.schedule import Frequency, build_schedule
from src.core.solver import robust_yield

ALL_FREQ = list(Frequency)
ALL_DC = list(DayCount)
BOND = {"face": "100", "coupon_rate": "0.06", "maturity": "2035-01-15", "frequency": 2, "day_count": "30/360"}


def bond(rate="0.06", maturity=date(2035, 1, 15), freq=Frequency.SEMI_ANNUAL, dc=DayCount.ACT_ACT_ISDA, face=100):
    return Bond(face=face, coupon_rate=rate, maturity=maturity, frequency=freq, day_count=dc)


# ---------- extreme dates and schedules ----------

@pytest.mark.parametrize("freq", ALL_FREQ)
@pytest.mark.parametrize("dc", ALL_DC)
def test_bond_maturing_tomorrow(freq, dc):
    s = date(2026, 12, 3)
    b = bond(maturity=s + timedelta(days=1), freq=freq, dc=dc)
    r = price_from_yield(b, s, "0.05")
    assert 0 < r.dirty < b.face * (1 + b.coupon_rate)          # one payment, discounted a hair
    assert abs(robust_yield(b, s, r.clean).yield_rate - Decimal("0.05")) < Decimal("1e-12")


def test_hundred_year_monthly_bond_is_par_at_its_coupon():
    b = bond(maturity=date(2125, 1, 31), freq=Frequency.MONTHLY, dc=DayCount.THIRTY_360_BOND_BASIS)
    sch = build_schedule(date(2025, 1, 31), b.maturity, b.frequency)
    assert len(sch.payment_dates) == 1200
    assert abs(price_from_yield(b, date(2025, 1, 31), "0.06").dirty - 100) < Decimal("1e-30")


def test_leap_day_maturity_keeps_end_of_february_without_drift():
    s = build_schedule(date(2025, 1, 1), date(2028, 2, 29), Frequency.SEMI_ANNUAL)
    assert s.payment_dates == (date(2025, 2, 28), date(2025, 8, 29), date(2026, 2, 28), date(2026, 8, 29),
                               date(2027, 2, 28), date(2027, 8, 29), date(2028, 2, 29))


def test_century_year_2100_is_not_a_leap_year():
    assert year_fraction(date(2099, 7, 1), date(2100, 7, 1), DayCount.ACT_ACT_ISDA) == \
        year_fraction(date(2099, 7, 1), date(2100, 1, 1), DayCount.ACT_ACT_ISDA) + \
        year_fraction(date(2100, 1, 1), date(2100, 7, 1), DayCount.ACT_ACT_ISDA)
    assert year_fraction(date(2100, 1, 1), date(2101, 1, 1), DayCount.ACT_ACT_ISDA) == 1


def test_settlement_on_every_day_of_a_period_keeps_dirty_price_continuous_in_time():
    b = bond(freq=Frequency.SEMI_ANNUAL, dc=DayCount.ACT_ACT_ISDA)
    prices = [float(price_from_yield(b, date(2026, 1, 15) + timedelta(days=d), "0.06").dirty) for d in range(0, 181)]
    assert max(abs(a - c) for a, c in zip(prices, prices[1:])) < 0.1     # no jumps between adjacent days


def test_settlement_equal_to_maturity_rejected():
    with pytest.raises(ValueError):
        price_from_yield(bond(), date(2035, 1, 15), "0.05")


# ---------- extreme numbers ----------

@pytest.mark.parametrize("face", [Decimal("1e-8"), Decimal("1e30"), Decimal("123456789012345678901234567890")])
def test_extreme_face_values_scale_linearly(face):
    base = price_from_yield(bond(face=1), date(2026, 4, 3), "0.07").dirty
    big = price_from_yield(bond(face=face), date(2026, 4, 3), "0.07").dirty
    assert abs(big - base * face) <= abs(base * face) * Decimal("1e-40")


def test_fast_engine_handles_huge_face_values():
    items = [(bond(face=Decimal("1e30")), date(2026, 4, 3))]
    fast = price_dirty(compile_batch(items), 0.07)[0]
    ref = float(price_from_yield(items[0][0], items[0][1], "0.07").dirty)
    assert abs(fast - ref) / ref < 1e-12


@pytest.mark.parametrize("freq", ALL_FREQ)
def test_yield_just_above_the_minus_frequency_boundary_prices_and_boundary_itself_is_rejected(freq):
    f = Decimal(freq.value)
    b = bond(freq=freq)
    assert price_from_yield(b, date(2026, 4, 3), -f + Decimal("0.01")).dirty > 0
    with pytest.raises(ValueError):
        price_from_yield(b, date(2026, 4, 3), -f)


def test_price_outside_solver_domain_fails_cleanly_not_with_a_crash():
    b = bond()
    huge = price_from_yield(b, date(2026, 4, 3), "-1.99").clean      # yield below the solver's search floor
    with pytest.raises(ValueError):
        robust_yield(b, date(2026, 4, 3), huge)


@pytest.mark.parametrize("y", ["1e6", "1e50", "1e400"])
def test_absurdly_large_yield_gives_tiny_positive_reference_price(y):
    b, s = bond(), date(2026, 4, 3)
    ref = price_from_yield(b, s, y).dirty
    assert 0 < ref < Decimal("1e-3") * b.face


@pytest.mark.parametrize("y", ["1e6", "1e50", "1e300"])
def test_large_but_representable_yield_prices_finitely_in_the_fast_engine(y):
    b, s = bond(), date(2026, 4, 3)
    fast = price_dirty(compile_batch([(b, s)]), float(y))[0]
    assert np.isfinite(fast) and fast >= 0


def test_zero_coupon_with_zero_yield_returns_exactly_face():
    b = bond(rate="0", freq=Frequency.ANNUAL)
    assert price_from_yield(b, date(2026, 4, 3), "0").dirty == b.face


def test_determinism_same_input_same_output_bit_for_bit():
    b, s = bond(), date(2026, 4, 3)
    assert price_from_yield(b, s, "0.0733") == price_from_yield(b, s, "0.0733")
    batch = compile_batch([(b, s)] * 3)
    a, c = price_dirty(batch, 0.0733), price_dirty(batch, 0.0733)
    assert a.tobytes() == c.tobytes()


# ---------- hostile HTTP traffic ----------

@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(str(tmp_path / "runs.db")))


def post(client, **overrides):
    body = {"bond": BOND, "settlement": "2026-04-03", "yield": "0.06"}
    body.update(overrides)
    return client.post("/api/price", json=body)


@pytest.mark.parametrize("bad_yield", ["NaN", "Infinity", "-Infinity", "abc", "", None, [], {}, True])
def test_non_finite_or_garbage_yields_are_rejected(client, bad_yield):
    assert post(client, **{"yield": bad_yield}).status_code == 422


@pytest.mark.parametrize("bad_date", ["2026-13-01", "2026-02-30", "03/04/2026", "yesterday", "", None, 20260403])
def test_garbage_dates_are_rejected(client, bad_date):
    assert post(client, settlement=bad_date).status_code == 422


def test_malformed_and_wrong_shaped_bodies_are_rejected_not_crashed(client):
    assert client.post("/api/price", content=b"{not json").status_code == 422
    assert client.post("/api/price", content=b"").status_code == 422
    assert client.post("/api/price", json=[1, 2, 3]).status_code == 422
    assert client.post("/api/price", json={}).status_code == 422
    assert client.post("/api/price", content=b"\xff\xfe\x00").status_code == 422


def test_sql_injection_text_is_inert(client):
    r = client.post("/api/price", json={"bond": {**BOND, "day_count": "30/360'; DROP TABLE pricing_runs;--"},
                                        "settlement": "2026-04-03", "yield": "0.06"})
    assert r.status_code == 422
    assert client.get("/api/health").status_code == 200


def test_batch_limit_is_enforced_at_the_boundary(client):
    item = {"bond": BOND, "settlement": "2026-04-03", "yield": "0.06"}
    assert client.post("/api/batch/price", json={"items": [item] * 50_001}).status_code == 422


def test_runs_limit_parameter_is_bounded(client):
    assert client.get("/api/runs?limit=0").status_code == 422
    assert client.get("/api/runs?limit=999999").status_code == 422
    assert client.get("/api/runs?limit=abc").status_code == 422


def test_one_bad_item_rejects_the_whole_batch_and_records_nothing(client):
    good = {"bond": BOND, "settlement": "2026-04-03", "yield": "0.06"}
    bad = {"bond": BOND, "settlement": "2040-01-01", "yield": "0.06"}      # after maturity
    assert client.post("/api/batch/price", json={"items": [good, bad]}).status_code == 422
    assert client.get("/api/runs").json()["runs"] == []


def test_overflowing_yield_in_a_padded_fast_batch_is_rejected_not_returned_as_nan(client):
    """Regression: float64 overflow used to turn zero-padding into NaN and the API answered 200 'NaN'."""
    short = {**BOND, "maturity": "2027-01-15"}
    long_ = {**BOND, "maturity": "2055-01-15"}
    items = [{"bond": short, "settlement": "2026-04-03", "yield": "1e400"},
             {"bond": long_, "settlement": "2026-04-03", "yield": "1e400"}]
    r = client.post("/api/batch/price", json={"engine": "fast", "items": items})
    assert r.status_code == 422 and "reference engine" in r.json()["detail"]
    assert "nan" not in r.text.lower()
    assert client.get("/api/runs").json()["runs"] == []
    ref = client.post("/api/batch/price", json={"engine": "reference", "items": items})
    assert ref.status_code == 200 and "nan" not in ref.text.lower()      # the reference engine handles it exactly


def test_fast_engine_rejects_non_finite_yields_directly():
    a = bond(maturity=date(2027, 1, 15))
    b = bond(maturity=date(2055, 1, 15))
    batch = compile_batch([(a, date(2026, 4, 3)), (b, date(2026, 4, 3))])
    for bad in (float("inf"), float("nan"), 1e400):
        with pytest.raises(ValueError):
            price_dirty(batch, bad)


def test_two_hundred_concurrent_mixed_requests_all_succeed_and_all_are_recorded(tmp_path):
    app = create_app(str(tmp_path / "runs.db"))
    price_body = {"bond": BOND, "settlement": "2026-04-03", "yield": "0.06"}
    yield_body = {"bond": BOND, "settlement": "2026-04-03", "clean_price": "99"}
    batch_body = {"engine": "fast", "items": [price_body] * 5}

    def call(i):
        c = TestClient(app)
        kind = i % 4
        if kind == 0: return c.post("/api/price", json=price_body).status_code
        if kind == 1: return c.post("/api/yield", json=yield_body).status_code
        if kind == 2: return c.post("/api/risk", json=price_body).status_code
        return c.post("/api/batch/price", json=batch_body).status_code

    with ThreadPoolExecutor(max_workers=32) as pool:
        codes = list(pool.map(call, range(200)))
    assert codes == [200] * 200
    assert TestClient(app).get("/api/health").json()["stored_runs"] == 200