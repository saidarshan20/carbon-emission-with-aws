from fastapi.testclient import TestClient
from carboniq.api import app
from carboniq import settings
from conftest import csv_bytes

client = TestClient(app)


def test_health_and_factor_metadata():
    assert client.get("/api/health").json()["mode"] == "local"
    response = client.get("/api/factors")
    assert response.status_code == 200
    assert len(response.json()["factors"]) == 9


def test_real_upload_and_reference_opt_in(grid_row):
    files = {"file": ("activities.csv", csv_bytes([grid_row]), "text/csv")}
    strict = client.post("/api/calculate", files=files)
    assert strict.status_code == 200
    assert strict.json()["summary"]["calculated_count"] == 0
    preview = client.post("/api/calculate", files=files, data={"allow_reference": "true"})
    assert preview.status_code == 200
    assert preview.json()["summary"]["reference_count"] == 1


def test_sample_endpoint_runs_complete_dataset():
    response = client.post("/api/sample", data={"allow_reference": "true"})
    assert response.status_code == 200
    assert response.json()["summary"]["record_count"] == 768
    assert response.json()["summary"]["reference_count"] == 96


def test_invalid_uploads_are_actionable():
    assert client.post("/api/calculate", files={"file": ("bad.xlsx", b"data")}).status_code == 415
    response = client.post("/api/calculate", files={"file": ("bad.csv", b"wrong,headers\n1,2")})
    assert response.status_code == 422
    assert "Missing CSV columns" in response.json()["detail"]
    assert client.post("/api/calculate").status_code == 422


def test_oversized_file_is_rejected(monkeypatch):
    monkeypatch.setattr(settings, "MAX_UPLOAD_BYTES", 5)
    assert client.post("/api/calculate", files={"file": ("big.csv", b"123456")}).status_code == 413


def test_invalid_catalog_is_service_error(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "FACTOR_PATH", tmp_path / "missing.csv")
    response = client.post("/api/sample")
    assert response.status_code == 503
    assert "Factor catalog" in response.json()["detail"]


def test_cors_allows_only_local_frontend():
    assert client.get("/api/health", headers={"Origin": "http://localhost:5173"}).headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "access-control-allow-origin" not in client.get("/api/health", headers={"Origin": "https://untrusted.example"}).headers
