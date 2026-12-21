import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

MODEL_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def trained_model(tmp_path_factory):
    tmp_dir = tmp_path_factory.mktemp("model")
    model_path = tmp_dir / "model.joblib"
    subprocess.run(
        [sys.executable, str(MODEL_DIR / "train.py")],
        cwd=tmp_dir,
        check=True,
    )
    return model_path


@pytest.fixture()
def client(trained_model, monkeypatch):
    monkeypatch.setenv("MODEL_PATH", str(trained_model))
    import importlib

    already_imported = "serve" in sys.modules
    import serve as serve_module

    if already_imported:
        importlib.reload(serve_module)
    with TestClient(serve_module.app) as test_client:
        yield test_client


def test_healthz(client):
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_healthz_is_503_without_a_model(tmp_path, monkeypatch):
    monkeypatch.setenv("MODEL_PATH", str(tmp_path / "missing.joblib"))
    import importlib

    import serve as serve_module

    importlib.reload(serve_module)
    with TestClient(serve_module.app) as c:
        assert c.get("/healthz").status_code == 503
        assert c.post("/predict", json={}).status_code == 503


def test_index_lists_endpoints(client):
    assert "POST /predict" in client.get("/").json()["endpoints"]


def test_predict_returns_probabilities(client):
    r = client.post("/predict", json={"spikes_ayer": 3, "pico_ayer": 1})
    assert r.status_code == 200
    body = r.json()
    for key in ("p_spike_total", "p_spike_pico", "p_spike_resto"):
        assert 0.0 <= body[key] <= 1.0
    assert "model_version" in body


def test_predict_validates_ranges(client):
    r = client.post("/predict", json={"spikes_ayer": -1})
    assert r.status_code == 422


def test_metrics(client):
    client.post("/predict", json={"spikes_ayer": 1})
    r = client.get("/metrics")
    assert b"model_predictions_total" in r.content


def test_versions_inmemory(client):
    r = client.get("/versions")
    assert r.status_code == 200
    assert r.json()["versions"][0]["source"] == "in-memory"


def test_promote_requires_db(client):
    r = client.post("/promote", json={"version": "vX"})
    assert r.status_code == 503

