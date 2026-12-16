"""Fase 4.5 — exporter de alertas: frescura de ingesta + precisión rodante.

Expone /metrics (Prometheus) y /healthz. Se scrapea con el ServiceMonitor
`jobs-exporter` de observability/.

Métricas:
  m2_up                                   exporter vivo
  m2_ingest_lag_hours                     horas desde la última ingesta/dato
  m2_ingest_stale                         1 si lag > MAX_LAG_HOURS
  m2_rolling_accuracy{target="..."}       acierto a 0.5 sobre la vista prediction_accuracy
  m2_rolling_brier{target="..."}          Brier score (calibración) de las probabilidades
  m2_rolling_samples                      pares predicho/real considerados

Sin DATABASE_URL: la frescura sale del parquet de CM y la precisión rodante queda vacía.
Fuente de "real": vista `prediction_accuracy` (predictions JOIN actuals).

  python model/lifecycle/monitor.py --print     # imprime las métricas una vez
  python model/lifecycle/monitor.py             # sirve en :8090
"""

from __future__ import annotations

import argparse
import os
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pandas as pd

DATABASE_URL = os.environ.get("DATABASE_URL", "")
CM_PARQUET = Path(os.environ.get("CM_PARQUET", "data/raw/cammesa/costo_marginal_operado.parquet"))
MAX_LAG_H = float(os.environ.get("MAX_LAG_HOURS", "30"))
DEFAULT_DAYS = int(os.environ.get("ROLLING_DAYS", "30"))
TARGETS = ("total", "pico", "resto")


def _aggregate(rows: list[dict]) -> dict:
    """Acierto@0.5 + Brier por target a partir de filas de prediction_accuracy."""
    out = {"n": len(rows), "targets": {}}
    for t in TARGETS:
        pk, ak = f"p_spike_{t}", f"spike_{t}"
        pairs = [
            (float(r[pk]), float(bool(r[ak])))
            for r in rows
            if r.get(pk) is not None and r.get(ak) is not None
        ]
        if not pairs:
            out["targets"][t] = {"n": 0, "accuracy": None, "brier": None}
            continue
        n = len(pairs)
        acc = sum((p >= 0.5) == (a >= 0.5) for p, a in pairs) / n
        brier = sum((p - a) ** 2 for p, a in pairs) / n
        out["targets"][t] = {"n": n, "accuracy": round(acc, 4), "brier": round(brier, 4)}
    return out


def compute_rolling(days: int = DEFAULT_DAYS) -> dict:
    if not DATABASE_URL:
        return {"n": 0, "targets": {t: {"n": 0, "accuracy": None, "brier": None} for t in TARGETS}}
    import psycopg
    from psycopg.rows import dict_row

    with psycopg.connect(DATABASE_URL) as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            "SELECT target_date, p_spike_total, spike_total, p_spike_pico, spike_pico, "
            "p_spike_resto, spike_resto FROM prediction_accuracy "
            "WHERE target_date >= current_date - %s",
            (int(days),),
        )
        rows = cur.fetchall()
    return _aggregate([dict(r) for r in rows])


def _freshness_from_db() -> float | None:
    if not DATABASE_URL:
        return None
    import psycopg

    with psycopg.connect(DATABASE_URL) as conn, conn.cursor() as cur:
        cur.execute("SELECT max(ts) FROM ingestions")
        ts = cur.fetchone()[0]
    if ts is None:
        return None
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - ts).total_seconds() / 3600


def _freshness_from_parquet() -> float | None:
    if not CM_PARQUET.exists():
        return None
    ts = pd.read_parquet(CM_PARQUET, columns=["timestamp"])["timestamp"].max()
    if ts is None or pd.isna(ts):
        return None
    # timestamps del raw son hora local (UTC-3) naive
    local_now = (datetime.now(timezone.utc) - pd.Timedelta(hours=3)).replace(tzinfo=None)
    return (local_now - ts.to_pydatetime()).total_seconds() / 3600


def compute_freshness() -> float | None:
    lag = _freshness_from_db()
    if lag is None:
        lag = _freshness_from_parquet()
    return lag


def render(rolling: dict, lag_h: float | None) -> str:
    lines = [
        "# HELP m2_up Exporter vivo",
        "# TYPE m2_up gauge",
        "m2_up 1",
        "# HELP m2_ingest_lag_hours Horas desde la última ingesta/dato",
        "# TYPE m2_ingest_lag_hours gauge",
        f"m2_ingest_lag_hours {lag_h:.2f}" if lag_h is not None else "m2_ingest_lag_hours NaN",
        "# HELP m2_ingest_stale 1 si la ingesta supera el umbral",
        "# TYPE m2_ingest_stale gauge",
        f"m2_ingest_stale {1 if (lag_h is not None and lag_h > MAX_LAG_H) else 0}",
        "# HELP m2_rolling_samples Pares predicho/real (ventana)",
        "# TYPE m2_rolling_samples gauge",
        f"m2_rolling_samples {rolling['n']}",
        "# HELP m2_rolling_accuracy Acierto@0.5 (ventana)",
        "# TYPE m2_rolling_accuracy gauge",
        "# HELP m2_rolling_brier Brier score (ventana)",
        "# TYPE m2_rolling_brier gauge",
    ]
    for t, m in rolling["targets"].items():
        acc = "NaN" if m["accuracy"] is None else f"{m['accuracy']:.4f}"
        brier = "NaN" if m["brier"] is None else f"{m['brier']:.4f}"
        lines.append(f'm2_rolling_accuracy{{target="{t}"}} {acc}')
        lines.append(f'm2_rolling_brier{{target="{t}"}} {brier}')
    return "\n".join(lines) + "\n"


def build_metrics(days: int = DEFAULT_DAYS) -> str:
    return render(compute_rolling(days), compute_freshness())


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/healthz":
            body = b'{"status":"ok"}'
            ctype = "application/json"
            self.send_response(200)
        elif self.path == "/metrics":
            body = build_metrics().encode()
            ctype = "text/plain; version=0.0.4"
            self.send_response(200)
        else:
            body = b"not found"
            ctype = "text/plain"
            self.send_response(404)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args) -> None:  # silenciar logs por request
        return


def main() -> None:
    parser = argparse.ArgumentParser(description="Exporter de alertas del detector")
    parser.add_argument("--print", action="store_true", help="imprime métricas y sale")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8090")))
    parser.add_argument("--days", type=int, default=DEFAULT_DAYS)
    args = parser.parse_args()

    if args.print:
        print(build_metrics(args.days), end="")
        return
    print(f"exporter escuchando en :{args.port}", flush=True)
    HTTPServer(("0.0.0.0", args.port), _Handler).serve_forever()


if __name__ == "__main__":
    main()
