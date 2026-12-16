"""Fase 4.4 — job diario: ingesta, predicción y comparación predicho vs real.

Subcomandos:
  ingest   [--days N]  refresca CAMMESA + Open-Meteo (reusa module1 ingestion) y
                       registra frescura en `ingestions`.
  predict  --date D    arma las features G2b de D (ex-ante), corre el bundle y
                       guarda en `predictions`.
  actuals  --date D    calcula los spikes reales de D (banda rolling) y guarda
                       en `actuals`.

Sin DATABASE_URL corre en dry-run (imprime la fila). La ingesta real requiere red
y que `module1`/`common`/`data` estén montados (ver jobs Dockerfile/CronJob).

Uso:
  python model/lifecycle/daily.py predict --date 2026-07-03
  python model/lifecycle/daily.py actuals --date 2026-07-03
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

_LIFECYCLE = Path(__file__).resolve().parent
_ROOT = _LIFECYCLE.parents[1]
for _p in (_LIFECYCLE, _ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import joblib  # noqa: E402
import pandas as pd  # noqa: E402

from module1.src.features.labels import SPIKE  # noqa: E402
from module1.src.train.entrenar import construir_frame  # noqa: E402
from module1.src.train.spikes_bloques_cv import (FEATS_C, FEATS_N,  # noqa: E402
                                                 construir_dataset_bloques)

BUNDLE = Path(os.environ.get("BUNDLE_PATH", "model/artifacts/spike_detector.joblib"))
DATABASE_URL = os.environ.get("DATABASE_URL", "")
MAX_LAG_H = float(os.environ.get("MAX_LAG_HOURS", "30"))

FEATS_B = ["pico_ayer", "resto_ayer"]
COLS = FEATS_N + FEATS_B + FEATS_C


def _conn():
    import psycopg

    return psycopg.connect(DATABASE_URL)


def _upsert_prediction(rec: dict) -> None:
    if not DATABASE_URL:
        print("dry-run predictions:", rec)
        return
    with _conn() as conn, conn.cursor() as cur:
        cur.execute(
            "INSERT INTO predictions (target_date, p_spike_total, p_spike_pico, "
            "p_spike_resto, model_version) VALUES (%s, %s, %s, %s, %s) "
            "ON CONFLICT (target_date, model_version) DO UPDATE SET "
            "p_spike_total = EXCLUDED.p_spike_total, "
            "p_spike_pico = EXCLUDED.p_spike_pico, "
            "p_spike_resto = EXCLUDED.p_spike_resto",
            (
                rec["target_date"],
                rec["p_spike_total"],
                rec["p_spike_pico"],
                rec["p_spike_resto"],
                rec["model_version"],
            ),
        )


def _upsert_actual(rec: dict) -> None:
    if not DATABASE_URL:
        print("dry-run actuals:", rec)
        return
    with _conn() as conn, conn.cursor() as cur:
        cur.execute(
            "INSERT INTO actuals (target_date, cm_operado_max, spike_total, "
            "spike_pico, spike_resto) VALUES (%s, %s, %s, %s, %s) "
            "ON CONFLICT (target_date) DO UPDATE SET "
            "cm_operado_max = EXCLUDED.cm_operado_max, "
            "spike_total = EXCLUDED.spike_total, "
            "spike_pico = EXCLUDED.spike_pico, "
            "spike_resto = EXCLUDED.spike_resto",
            (
                rec["target_date"],
                rec["cm_operado_max"],
                rec["spike_total"],
                rec["spike_pico"],
                rec["spike_resto"],
            ),
        )


def _log_ingestion(source: str, status: str, lag_h: float | None) -> None:
    if not DATABASE_URL:
        print(f"dry-run ingestion: source={source} status={status} lag_h={lag_h}")
        return
    with _conn() as conn, conn.cursor() as cur:
        cur.execute(
            "INSERT INTO ingestions (source, status, lag_hours) VALUES (%s, %s, %s)",
            (source, status, lag_h),
        )


def cmd_predict(d: date) -> dict:
    base = construir_frame(d)
    dia = construir_dataset_bloques(base)
    row = dia[dia["fecha"] == d]
    if row.empty:
        raise RuntimeError(f"sin fila de features para {d}")
    row = row.iloc[0]
    missing = [c for c in COLS if pd.isna(row.get(c))]
    if missing:
        raise RuntimeError(f"features faltantes para {d}: {missing}")

    x = pd.DataFrame([{c: row[c] for c in COLS}], columns=COLS)
    bundle = joblib.load(BUNDLE)
    probs = {t: float(m.predict_proba(x)[0, 1]) for t, m in bundle["models"].items()}
    rec = {
        "target_date": d.isoformat(),
        "model_version": bundle["model_version"],
        "p_spike_total": round(probs["total"], 4),
        "p_spike_pico": round(probs["pico"], 4),
        "p_spike_resto": round(probs["resto"], 4),
    }
    _upsert_prediction(rec)
    return rec


def cmd_actuals(d: date) -> dict:
    base = construir_frame(d)
    b = base[base["timestamp"].dt.date == d]
    if b.empty:
        raise RuntimeError(f"sin datos reales para {d}")
    spike = (b["banda"] == SPIKE).to_numpy()
    hora = b["timestamp"].dt.hour.to_numpy()
    rec = {
        "target_date": d.isoformat(),
        "cm_operado_max": round(float(b["costo_marginal_ars_mwh"].max()), 1),
        "spike_total": bool(spike.any()),
        "spike_pico": bool((spike & (hora >= 18) & (hora < 23)).any()),
        "spike_resto": bool((spike & (hora >= 5) & (hora < 18)).any()),
    }
    _upsert_actual(rec)
    return rec


def cmd_replay(start: date, end: date) -> dict:
    d = start
    n = 0
    hits_total = hits_pico = hits_resto = 0
    while d <= end:
        pred = cmd_predict(d)
        act = cmd_actuals(d)
        n += 1
        hits_total += int((pred["p_spike_total"] >= 0.5) == act["spike_total"])
        hits_pico += int((pred["p_spike_pico"] >= 0.5) == act["spike_pico"])
        hits_resto += int((pred["p_spike_resto"] >= 0.5) == act["spike_resto"])
        d += timedelta(days=1)
    out = {
        "start": start.isoformat(), "end": end.isoformat(), "dias": n,
        "acierto_total@0.5": round(hits_total / n, 4) if n else None,
        "acierto_pico@0.5": round(hits_pico / n, 4) if n else None,
        "acierto_resto@0.5": round(hits_resto / n, 4) if n else None,
    }
    print(out)
    return out


def cmd_ingest(days: int) -> None:
    import subprocess

    hoy = date.today()
    desde = hoy - timedelta(days=days)
    hasta = hoy - timedelta(days=1)
    subprocess.run(
        [sys.executable, "-m", "module1.src.ingestion.download_raw",
         desde.isoformat(), hasta.isoformat()],
        check=True,
    )
    subprocess.run(
        [sys.executable, "-m", "module1.src.ingestion.download_weather_forecast",
         (hoy - timedelta(days=7)).isoformat(), hoy.isoformat()],
        check=True,
    )
    cm_path = Path("data/raw/cammesa/costo_marginal_operado.parquet")
    if cm_path.exists():
        max_ts = pd.read_parquet(cm_path, columns=["timestamp"])["timestamp"].max()
        lag_h = (datetime.now(timezone.utc) - max_ts.tz_localize(timezone.utc)).total_seconds() / 3600
        status = "ok" if lag_h <= MAX_LAG_H else "stale"
        _log_ingestion("cammesa+openmeteo", status, round(lag_h, 1))
        print(f"ingesta CM max={max_ts} lag_h={lag_h:.1f} status={status}")
    else:
        _log_ingestion("cammesa+openmeteo", "missing", None)
        print("sin parquet de CM tras la ingesta")


def main() -> None:
    parser = argparse.ArgumentParser(description="Job diario del detector de spikes")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_pred = sub.add_parser("predict")
    p_pred.add_argument("--date", type=date.fromisoformat, default=None)
    p_act = sub.add_parser("actuals")
    p_act.add_argument("--date", type=date.fromisoformat, default=None)
    p_ing = sub.add_parser("ingest")
    p_ing.add_argument("--days", type=int, default=3)
    p_rep = sub.add_parser("replay")
    p_rep.add_argument("--start", required=True, type=date.fromisoformat)
    p_rep.add_argument("--end", required=True, type=date.fromisoformat)
    args = parser.parse_args()

    if args.cmd == "predict":
        print(cmd_predict(args.date or date.today()))
    elif args.cmd == "actuals":
        print(cmd_actuals(args.date or (date.today() - timedelta(days=1))))
    elif args.cmd == "ingest":
        cmd_ingest(args.days)
    elif args.cmd == "replay":
        cmd_replay(args.start, args.end)


if __name__ == "__main__":
    main()
