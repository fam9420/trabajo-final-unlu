"""Fase 4.3 — versionado del detector: sube el bundle a GCS y registra en Postgres.

- Versión: vYYYYMMDD_HHMMSS (UTC).
- GCS: gs://<GCS_BUCKET>/models/<version>/model.joblib + metadata.json.
- Postgres: inserta en `models` y `evaluations`; promociona según `promotion.py`
  (score = PR-AUC promedio del hold-out), desactivando la anterior si gana.

Modo dry-run: si GCS_BUCKET / DATABASE_URL no están seteados, imprime lo que haría
(útil para probar sin cloud).

Variables:
  BUNDLE_PATH, BUNDLE_METADATA, HOLDOUT_METRICS, GCS_BUCKET, DATABASE_URL, MIN_GAIN
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

_LIFECYCLE = Path(__file__).resolve().parent
if str(_LIFECYCLE) not in sys.path:
    sys.path.insert(0, str(_LIFECYCLE))

from promotion import mean_pr_auc, should_promote

BUNDLE = Path(os.environ.get("BUNDLE_PATH", "model/artifacts/spike_detector.joblib"))
METADATA = Path(os.environ.get("BUNDLE_METADATA", "model/artifacts/spike_detector.metadata.json"))
HOLDOUT = Path(os.environ.get("HOLDOUT_METRICS", "model/artifacts/holdout_detector.json"))
BUCKET = os.environ.get("GCS_BUCKET", "")
DATABASE_URL = os.environ.get("DATABASE_URL", "")
MIN_GAIN = float(os.environ.get("MIN_GAIN", "0.0"))


def new_version(now: datetime | None = None) -> str:
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    return now.strftime("v%Y%m%d_%H%M%S")


def build_metrics() -> dict:
    ho = json.loads(HOLDOUT.read_text(encoding="utf-8"))
    return {t: ho["targets"][t]["modelo"] for t in ho["targets"]}


def upload_gcs(version: str, metadata: dict) -> str:
    from google.cloud import storage

    client = storage.Client()
    bucket = client.bucket(BUCKET)
    bucket.blob(f"models/{version}/model.joblib").upload_from_filename(str(BUNDLE))
    bucket.blob(f"models/{version}/metadata.json").upload_from_string(
        json.dumps(metadata, ensure_ascii=False), content_type="application/json"
    )
    return f"gs://{BUCKET}/models/{version}/model.joblib"


def register_db(version: str, metadata: dict, metrics: dict, artifact_uri: str) -> dict:
    import psycopg

    score = mean_pr_auc(metrics)
    with psycopg.connect(DATABASE_URL) as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT version, metrics FROM models WHERE active ORDER BY created_at DESC LIMIT 1"
        )
        row = cur.fetchone()
        prev_version, prev_metrics = (row[0], row[1]) if row else (None, None)
        prev_score = mean_pr_auc(prev_metrics) if prev_metrics else None
        promote = should_promote(score, prev_score, MIN_GAIN)

        cur.execute(
            "INSERT INTO models (version, model_type, artifact_uri, metadata, metrics, active) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (
                version,
                "spike-detector-G2b",
                artifact_uri,
                json.dumps(metadata, ensure_ascii=False),
                json.dumps(metrics, ensure_ascii=False),
                promote,
            ),
        )
        cur.execute(
            "INSERT INTO evaluations (version, metrics, compared_to, promoted) "
            "VALUES (%s, %s, %s, %s)",
            (version, json.dumps(metrics, ensure_ascii=False), prev_version, promote),
        )
        if promote and prev_version:
            cur.execute("UPDATE models SET active = false WHERE version = %s", (prev_version,))
    return {"score": score, "prev_version": prev_version, "prev_score": prev_score, "promoted": promote}


def main() -> None:
    metadata = json.loads(METADATA.read_text(encoding="utf-8"))
    metrics = build_metrics()
    version = os.environ.get("MODEL_VERSION") or new_version()
    record = {"version": version, "metrics": metrics}

    print(f"== version: {version} | score (mean PR-AUC): {mean_pr_auc(metrics)}")

    if not BUCKET:
        print("dry-run: GCS_BUCKET no seteado; no se sube artefacto.")
        artifact_uri = f"bundled://{BUNDLE.name}"
    else:
        artifact_uri = upload_gcs(version, metadata)
        print(f"subido: {artifact_uri}")

    if not DATABASE_URL:
        print("dry-run: DATABASE_URL no seteado; no se registra en Postgres.")
    else:
        res = register_db(version, metadata, metrics, artifact_uri)
        print(
            f"registrado: promovido={res['promoted']} "
            f"(score {res['score']} vs prev {res['prev_score']} from {res['prev_version']})"
        )

    print(json.dumps(record, ensure_ascii=False))


if __name__ == "__main__":
    main()
