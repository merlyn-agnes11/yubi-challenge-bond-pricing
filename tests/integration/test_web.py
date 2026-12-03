import pytest
from fastapi.testclient import TestClient

from src.api.app import create_app


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(str(tmp_path / "runs.db")))


def test_home_page_and_assets_are_served(client):
    home = client.get("/")
    assert home.status_code == 200 and "text/html" in home.headers["content-type"]
    assert "Bond Pricing Engine" in home.text
    assert client.get("/styles.css").status_code == 200
    js = client.get("/app.js")
    assert js.status_code == 200 and "pctToFraction" in js.text


def test_api_routes_take_priority_over_the_static_mount(client):
    assert client.get("/api/health").json()["status"] == "ok"
    assert client.get("/api/runs").status_code == 200


def test_unknown_paths_are_404_not_the_home_page(client):
    assert client.get("/api/does-not-exist").status_code == 404
    assert client.get("/nope.js").status_code == 404


def test_path_traversal_cannot_escape_the_web_folder(client):
    for path in ("/../../etc/passwd", "/%2e%2e/%2e%2e/etc/passwd", "/..%2f..%2fsrc/api/app.py", "/src/api/app.py"):
        assert client.get(path).status_code == 404, path


def test_sample_endpoint_feeds_the_batch_endpoint_exactly_as_the_ui_does(client):
    sample = client.get("/api/sample").json()
    assert len(sample["items"]) == 10
    items = [{k: v for k, v in row.items() if k != "name"} for row in sample["items"]]   # the UI strips "name"
    r = client.post("/api/batch/price", json={"engine": "fast", "items": items})
    assert r.status_code == 200 and r.json()["results"][0]["dirty"] == "100.0000000000"
    assert client.post("/api/batch/price", json={"items": sample["items"]}).status_code == 422   # "name" is rejected