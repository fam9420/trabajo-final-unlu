"""Servidor de inferencia del detector de spikes (G + G2b).

Endpoints:
  - POST /predict -> probabilidad de spike mañana: total, pico y resto.
  - GET  /healthz -> 200 cuando el modelo está cargado, 503 antes (readiness).
  - GET  /metrics -> formato de exposición de Prometheus.
  - GET  /versions -> versiones registradas en Postgres (o la del bundle en memoria).
  - POST /promote  -> marca una versión como activa en Postgres.
  - GET  /        -> ayuda corta.

El modelo (model.joblib) se hornea en la imagen al construirla (train.py) y se
carga UNA vez al arrancar: hasta entonces /healthz responde 503, así Kubernetes
no manda tráfico a un pod cuyos pesos todavía no están listos.

Si DATABASE_URL está seteado, cada /predict registra (best-effort, no bloqueante)
una fila en `requests` con endpoint, status, latencia y versión, para el historial
de peticiones que pide la consigna (2.4).
"""

from __future__ import annotations

import os
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path

import joblib
import pandas as pd
from fastapi import FastAPI, HTTPException, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field

MODEL_PATH = Path(os.environ.get("MODEL_PATH", "model.joblib"))
PORT = int(os.environ.get("PORT", "8081"))
DATABASE_URL = os.environ.get("DATABASE_URL", "")

PREDICTIONS = Counter("model_predictions_total", "Predicciones servidas")
PREDICT_LATENCY = Histogram("model_predict_seconds", "Latencia de /predict (s)")

_bundle = None


def _load_bundle():
    global _bundle
    if _bundle is None:
        if not MODEL_PATH.exists():
            raise RuntimeError(f"modelo no encontrado en {MODEL_PATH}; correr train.py")
        _bundle = joblib.load(MODEL_PATH)
        _freeze_n_jobs(_bundle)
    return _bundle


def _freeze_n_jobs(bundle) -> None:
    for m in bundle.get("models", {}).values():
        clf = getattr(m, "named_steps", {}).get("clf", m)
        if hasattr(clf, "n_jobs"):
            clf.n_jobs = 1


def _db():
    import psycopg

    return psycopg.connect(DATABASE_URL, connect_timeout=3)


def _log_request(endpoint: str, status: int, latency_ms: float, model_version: str) -> None:
    if not DATABASE_URL:
        return

    def _run() -> None:
        try:
            with _db() as conn, conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO requests (endpoint, status, latency_ms, model_version) "
                    "VALUES (%s, %s, %s, %s)",
                    (endpoint, status, round(latency_ms, 2), model_version),
                )
        except Exception:
            pass

    threading.Thread(target=_run, daemon=True).start()


class PredictRequest(BaseModel):
    spikes_ayer: int = Field(0, ge=0)
    spikes_tarde_ayer: int = Field(0, ge=0)
    spikes_7d: int = Field(0, ge=0)
    cm_max_ayer_rel: float = 1.0
    cm_tarde_ayer_rel: float = 1.0
    dem_prev_max: float = 15000.0
    temp_gba_max_ayer: float = 20.0
    temp_cba_max_ayer: float = 20.0
    temp_ros_max_ayer: float = 20.0
    dow: int = Field(0, ge=0, le=6)
    mes: int = Field(1, ge=1, le=12)
    feriado: int = Field(0, ge=0, le=1)
    es_fin_de_semana: int = Field(0, ge=0, le=1)
    pico_ayer: int = Field(0, ge=0, le=1)
    resto_ayer: int = Field(0, ge=0, le=1)


class PromoteRequest(BaseModel):
    version: str


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        _load_bundle()
    except Exception as exc:  # /healthz queda en 503 para que la causa sea visible
        print(f"modelo no cargado: {exc}", flush=True)
    yield


app = FastAPI(title="spike-detector", version="1.0.0", lifespan=lifespan)


@app.get("/")
def index() -> dict[str, object]:
    return {
        "service": "spike-detector",
        "endpoints": ["POST /predict", "GET /healthz", "GET /metrics",
                      "GET /versions", "POST /promote", "GET /docs"],
        "example": {"spikes_ayer": 2, "spikes_tarde_ayer": 1, "spikes_7d": 6, "pico_ayer": 1},
    }


@app.get("/healthz")
def healthz() -> Response:
    if _bundle is None:
        return Response('{"status":"loading"}', status_code=503, media_type="application/json")
    return Response('{"status":"ok"}', media_type="application/json")


@app.get("/metrics")
def metrics() -> Response:
    PREDICTIONS.inc(0)
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/predict")
def predict(req: PredictRequest) -> dict[str, object]:
    if _bundle is None:
        raise HTTPException(503, "modelo no cargado; ver /healthz y los logs")

    start = time.time()
    bundle = _bundle
    row = {name: getattr(req, name) for name in bundle["features"]}
    x = pd.DataFrame([row], columns=bundle["features"])
    probs = {
        name: float(model.predict_proba(x)[0][1])
        for name, model in bundle["models"].items()
    }
    thr = bundle["thresholds"]
    lat_ms = (time.time() - start) * 1000
    PREDICTIONS.inc()
    PREDICT_LATENCY.observe(lat_ms / 1000)
    _log_request("/predict", 200, lat_ms, bundle["model_version"])
    return {
        "p_spike_total": probs["total"],
        "p_spike_pico": probs["pico"],
        "p_spike_resto": probs["resto"],
        "spike_total": probs["total"] >= thr["total"],
        "spike_pico": probs["pico"] >= thr["pico"],
        "spike_resto": probs["resto"] >= thr["resto"],
        "model_version": bundle["model_version"],
    }


@app.get("/versions")
def versions() -> dict[str, object]:
    if not DATABASE_URL:
        version = _bundle["model_version"] if _bundle else None
        return {"versions": [{"version": version, "active": True, "source": "in-memory"}]}
    try:
        with _db() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT version, active, model_type, created_at FROM models "
                "ORDER BY created_at DESC LIMIT 100"
            )
            rows = [
                {
                    "version": r[0], "active": r[1], "model_type": r[2],
                    "created_at": r[3].isoformat() if r[3] else None,
                }
                for r in cur.fetchall()
            ]
        return {"versions": rows}
    except Exception as exc:
        raise HTTPException(500, f"db error: {exc}")


@app.post("/promote")
def promote(req: PromoteRequest) -> dict[str, object]:
    if not DATABASE_URL:
        raise HTTPException(503, "DATABASE_URL no configurado")
    try:
        with _db() as conn, conn.cursor() as cur:
            cur.execute("SELECT 1 FROM models WHERE version = %s", (req.version,))
            if cur.fetchone() is None:
                raise HTTPException(404, f"version {req.version} no existe")
            cur.execute("UPDATE models SET active = false WHERE active")
            cur.execute("UPDATE models SET active = true WHERE version = %s", (req.version,))
        return {"version": req.version, "active": True}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(500, f"db error: {exc}")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=PORT)
