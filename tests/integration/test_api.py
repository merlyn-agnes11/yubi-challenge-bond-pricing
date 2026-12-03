from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from src.api.app import create_app

BOND = {"face": "100", "coupon_rate": "0.06", "maturity": "2035-01-15", "frequency": 2, "day_count": "30/360"}


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(str(tmp_path / "runs.db")))


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_par_bond_prices_at_100(client):
    r = client.post("/api/price", json={"bond": BOND, "settlement": "2025-01-15", "yield": "0.06"})
    assert r.status_code == 200
    assert r.json() == {"dirty": "100.0000000000", "clean": "100.0000000000", "accrued": "0.0000000000"}


def test_yield_round_trip_through_api(client):
    priced = client.post("/api/price", json={"bond": BOND, "settlement": "2026-04-03", "yield": "0.0825"}).json()
    solved = client.post("/api/yield", json={"bond": BOND, "settlement": "2026-04-03", "clean_price": priced["clean"]})
    assert solved.status_code == 200
    assert abs(float(solved.json()["yield"]) - 0.0825) < 1e-9


def test_risk_endpoint_zero_coupon(client):
    zero = {**BOND, "coupon_rate": "0", "maturity": "2030-01-15", "frequency": 1}
    r = client.post("/api/risk", json={"bond": zero, "settlement": "2025-01-15", "yield": "0.05"})
    assert r.status_code == 200
    assert r.json()["macaulay_duration"] == "5.0000000000"


@pytest.mark.parametrize("patch", [
    {"day_count": "ACT/999"}, {"face": "-5"}, {"coupon_rate": "1.5"}, {"frequency": 3}, {"surprise": 1},
])
def test_invalid_bond_fields_rejected(client, patch):
    r = client.post("/api/price", json={"bond": {**BOND, **patch}, "settlement": "2025-01-15", "yield": "0.06"})
    assert r.status_code == 422


def test_settlement_after_maturity_gives_clear_error(client):
    r = client.post("/api/price", json={"bond": BOND, "settlement": "2036-01-01", "yield": "0.06"})
    assert r.status_code == 422 and "before maturity" in r.json()["detail"]


def test_batch_fast_and_reference_agree(client):
    items = [
        {"bond": BOND, "settlement": "2025-01-15", "yield": "0.06"},
        {"bond": {**BOND, "frequency": 4, "day_count": "ACT/360"}, "settlement": "2026-04-03", "yield": "0.0711"},
        {"bond": {**BOND, "coupon_rate": "0", "frequency": 1, "day_count": "ACT/ACT ISDA"}, "settlement": "2025-12-01", "yield": "0.05"},
    ]
    fast = client.post("/api/batch/price", json={"engine": "fast", "items": items}).json()["results"]
    ref = client.post("/api/batch/price", json={"engine": "reference", "items": items}).json()["results"]
    for f, r in zip(fast, ref):
        assert abs(float(f["dirty"]) - float(r["dirty"])) < 1e-8


def test_empty_batch_and_unknown_engine_rejected(client):
    assert client.post("/api/batch/price", json={"items": []}).status_code == 422
    item = {"bond": BOND, "settlement": "2025-01-15", "yield": "0.06"}
    assert client.post("/api/batch/price", json={"engine": "gpu", "items": [item]}).status_code == 422


def test_runs_are_recorded(client):
    client.post("/api/price", json={"bond": BOND, "settlement": "2025-01-15", "yield": "0.06"})
    runs = client.get("/api/runs").json()["runs"]
    assert len(runs) == 1 and runs[0]["endpoint"] == "/api/price"


def test_failed_requests_are_not_recorded(client):
    client.post("/api/price", json={"bond": BOND, "settlement": "2036-01-01", "yield": "0.06"})
    assert client.get("/api/runs").json()["runs"] == []


def test_concurrent_requests_all_recorded_with_no_lost_writes(tmp_path):
    app = create_app(str(tmp_path / "runs.db"))
    body = {"bond": BOND, "settlement": "2025-01-15", "yield": "0.06"}

    def call(_):
        return TestClient(app).post("/api/price", json=body).status_code

    with ThreadPoolExecutor(max_workers=16) as pool:
        codes = list(pool.map(call, range(60)))
    assert codes == [200] * 60
    assert TestClient(app).get("/api/health").json()["stored_runs"] == 60