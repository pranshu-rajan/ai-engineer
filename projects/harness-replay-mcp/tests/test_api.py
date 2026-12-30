from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from harness_replay.api import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def _isolated_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("HARNESS_DB_PATH", str(tmp_path / "api_test.db"))


def test_health_endpoint():
    res = client.get("/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert "default_model" in data


def test_verify_endpoint_on_sample_workspace():
    sample = Path(__file__).resolve().parents[1] / "sample_workspace"
    res = client.post("/api/verify", json={"workspace": str(sample), "test_cmd": "pytest -q"})
    assert res.status_code == 200
    data = res.json()
    assert data["passed"] is False
    assert data["signature_id"] != ""


def test_similarity_and_clusters_endpoints():
    sim = client.post(
        "/api/similarity",
        json={"snippet_a": "def f(x): return x + 1", "snippet_b": "def f(x): return x + 1"},
    )
    assert sim.status_code == 200
    assert sim.json()["similarity"] == 1.0

    clusters = client.get("/api/clusters")
    assert clusters.status_code == 200
    assert isinstance(clusters.json(), list)


def test_api_key_guard(monkeypatch):
    monkeypatch.setenv("HARNESS_API_KEY", "secret-token")
    unauth = client.get("/api/clusters")
    assert unauth.status_code == 401
    auth = client.get("/api/clusters", headers={"X-API-Key": "secret-token"})
    assert auth.status_code == 200
