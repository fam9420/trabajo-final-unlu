"""Exporta el bundle del detector de spikes (G + G2b) para el Módulo 2.

Entrena los modelos FINALES sobre todo el train (hasta 2026-06-30) reusando la
misma construcción de features y las mismas pipelines de la CV del M1
(`spikes_dia_cv` / `spikes_bloques_cv`). NO toca el hold-out.

Modelo por target (decisión §14/§14bis): total=RF, pico=RF, resto=logit.
Umbrales: los OOF congelados por la regla P>=0.40, leídos de los artefactos de
la CV (faseG_spikes_dia_cv.json, faseG2_spikes_bloques_sinvalle_cv.json).

Salida: model/artifacts/spike_detector.joblib (+ .metadata.json)

python -m module1.src.train.export_detector
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import joblib

from module1.src.train.entrenar import ART, construir_frame
from module1.src.train.spikes_binario import TRAIN_HASTA
from module1.src.train.spikes_bloques_cv import (FEATS_C, FEATS_N,
                                                 construir_dataset_bloques)
from module1.src.train.spikes_dia_cv import estructuras_dia

CKPT = Path("model/artifacts")
MODEL_VERSION = "detector-G2b-2026-06-30"
OUT_NAME = "spike_detector"

CHOICE = {"total": "rf", "pico": "rf", "resto": "logit"}
FEATS_B = ["pico_ayer", "resto_ayer"]
FEATS_NUM = FEATS_N + FEATS_B
COLS = FEATS_NUM + FEATS_C
TARGET_COL = {"total": "y_dia", "pico": "y_pico", "resto": "y_resto"}


def _umbrales() -> dict[str, float]:
    g = json.loads((ART / "faseG_spikes_dia_cv.json").read_text(encoding="utf-8"))
    g2 = json.loads(
        (ART / "faseG2_spikes_bloques_sinvalle_cv.json").read_text(encoding="utf-8")
    )
    return {
        "total": g["modelos"][CHOICE["total"]]["umbral"],
        "pico": g2["bloques"]["pico"]["modelos"][CHOICE["pico"]]["umbral"],
        "resto": g2["bloques"]["resto"]["modelos"][CHOICE["resto"]]["umbral"],
    }


def main() -> None:
    base = construir_frame(TRAIN_HASTA.date())
    dia = construir_dataset_bloques(base)
    dia = dia[dia["fecha"] <= date(2026, 6, 30)].reset_index(drop=True)

    y_cols = list(TARGET_COL.values())
    mask = dia[COLS].notna().all(axis=1) & dia[y_cols].notna().all(axis=1)
    D = dia[mask].reset_index(drop=True)
    print(f"== dataset dia (G2b) n={len(D)} ({D['fecha'].min()} -> {D['fecha'].max()})")

    ests = estructuras_dia(FEATS_NUM, FEATS_C)
    models = {}
    for target, col in TARGET_COL.items():
        est = ests[CHOICE[target]]
        est.fit(D[COLS], D[col].astype(int))
        models[target] = est
        print(f"   {target:5s} <- {CHOICE[target]:5s} | positivos={int(D[col].sum())}/{len(D)}")

    bundle = {
        "models": models,
        "features": COLS,
        "feats_num": FEATS_NUM,
        "feats_cat": FEATS_C,
        "thresholds": _umbrales(),
        "choice": CHOICE,
        "model_version": MODEL_VERSION,
        "trained_until": "2026-06-30",
        "n_dias": int(len(D)),
        "source": "M1-pipeline",
    }

    CKPT.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, CKPT / f"{OUT_NAME}.joblib")
    (CKPT / f"{OUT_NAME}.metadata.json").write_text(
        json.dumps(
            {k: v for k, v in bundle.items() if k != "models"},
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    print(f"\nbundle: {CKPT / (OUT_NAME + '.joblib')}")
    print(f"umbrales: {bundle['thresholds']}")


if __name__ == "__main__":
    main()
