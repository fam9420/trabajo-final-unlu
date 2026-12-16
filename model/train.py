"""Entrena el detector de spikes (G + G2b) y lo empaqueta en model.joblib.

Precedencia de fuentes:
  1. artifacts/spike_detector.joblib  -> bundle real producido por el pipeline M1
     (module1/src/train/export_detector.py). Se copia tal cual.
  2. data/spike_train.csv             -> snapshot con FEATURE_ORDER + y_total,y_pico,y_resto.
  3. dataset sintético determinista   -> SOLO para que el build y los tests de CI
     funcionen sin datos (marcado en model_version como dev-synthetic-fallback).

El bundle guarda los clasificadores (total/pico/resto), el orden de features, los
umbrales OOF congelados y la versión del modelo.
"""

from __future__ import annotations

import os
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

from features import FEATURE_ORDER

TARGETS = ("total", "pico", "resto")
MODEL_PATH = Path(os.environ.get("MODEL_PATH", "model.joblib"))
ARTIFACT = Path("artifacts/spike_detector.joblib")
CSV = Path("data/spike_train.csv")


def _fit_logits(df: pd.DataFrame, ys: dict[str, np.ndarray]) -> dict[str, object]:
    models: dict[str, object] = {}
    for name in TARGETS:
        clf = LogisticRegression(max_iter=1000, class_weight="balanced")
        clf.fit(df[FEATURE_ORDER], ys[name])
        models[name] = clf
    return models


def _synthetic() -> tuple[pd.DataFrame, dict[str, np.ndarray]]:
    rng = np.random.default_rng(42)
    n = 400
    data = {f: rng.normal(size=n) for f in FEATURE_ORDER}
    df = pd.DataFrame(data)
    score = 0.8 * df["spikes_ayer"] + 0.5 * df["spikes_tarde_ayer"] + 0.3 * df["spikes_7d"]
    noise = rng.normal(scale=1.0, size=n)
    ys = {
        "total": (score + noise > 1.0).astype(int),
        "pico": (score + noise > 1.5).astype(int),
        "resto": (score + noise > 0.8).astype(int),
    }
    return df, ys


def _from_csv() -> tuple[pd.DataFrame, dict[str, np.ndarray]]:
    df = pd.read_csv(CSV)
    ys = {name: df[f"y_{name}"].to_numpy().astype(int) for name in TARGETS}
    return df, ys


def main() -> None:
    if ARTIFACT.exists():
        bundle = joblib.load(ARTIFACT)
        joblib.dump(bundle, MODEL_PATH)
        print(f"bundle copiado desde artefacto M1 -> {MODEL_PATH}")
        return

    if CSV.exists():
        df, ys = _from_csv()
        source = "csv"
    else:
        df, ys = _synthetic()
        source = "synthetic-fallback"

    bundle = {
        "models": _fit_logits(df, ys),
        "features": FEATURE_ORDER,
        "thresholds": {"total": 0.5, "pico": 0.5, "resto": 0.5},
        "model_version": os.environ.get("MODEL_VERSION", "dev-" + source),
        "source": source,
    }
    joblib.dump(bundle, MODEL_PATH)
    print(f"detector de spikes entrenado ({source}) -> {MODEL_PATH}")


if __name__ == "__main__":
    main()
