"""Sensibilidad al skew de temperatura (H2, revisión): el modelo se entrenó con
reanálisis ERA5 (≈ temperatura real); en operación se servirá con pronóstico,
que tiene ~1-2 °C de error. Este script acota el impacto: re-corre la CV
(marco t-24) agregando ruido gaussiano N(0, 2 °C) a las temperaturas y compara
contra el baseline sin ruido. CV-only; el hold-out NO se toca.

python -m module1.src.train.sensitivity_temp_cv
"""
from __future__ import annotations

import json
from datetime import date

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score, f1_score
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from module1.src.train.entrenar import (ART, CLASES, armar_marco,
                                        construir_frame, F24)
from module1.src.train.spikes_binario import TRAIN_HASTA

TEMPS = ["temp_gba_c", "temp_cba_c", "temp_ros_c"]
SIGMA = 2.0
SEEDS = [42, 7, 2026]
CAT_COL = "banda_lag24"


def estructuras(feats_num: list[str]) -> dict[str, Pipeline]:
    """Configs congeladas de §9 (idénticas a entrenar.py)."""
    logit = Pipeline([("pre", ColumnTransformer([
        ("num", StandardScaler(), feats_num),
        ("cat", OneHotEncoder(handle_unknown="ignore"), [CAT_COL])])),
        ("clf", LogisticRegression(max_iter=2000, C=0.5, class_weight="balanced"))])
    rf = Pipeline([("pre", ColumnTransformer(
        [("cat", OneHotEncoder(handle_unknown="ignore"), [CAT_COL])],
        remainder="passthrough")),
        ("clf", RandomForestClassifier(n_estimators=300, min_samples_leaf=5,
                                       class_weight="balanced_subsample",
                                       n_jobs=-1, random_state=42))])
    return {"logit": logit, "rf": rf}


def evaluar(X: pd.DataFrame, y: pd.Series, ruido: np.random.Generator | None,
            modo: str = "iid") -> dict:
    Xr = X.copy()
    if ruido is not None and modo == "iid":
        for t in TEMPS:
            Xr[t] = Xr[t] + ruido.normal(0, SIGMA, len(Xr))
    elif ruido is not None and modo == "sesgo_diario":
        # error correlacionado: un desvío por día y ciudad aplicado a todas sus horas
        dias = Xr["timestamp"].dt.normalize()
        for t in TEMPS:
            sesgo = pd.Series(ruido.normal(0, SIGMA, dias.nunique()), index=sorted(dias.unique()))
            Xr[t] = Xr[t] + dias.map(sesgo).to_numpy()
    cols = [c for c in Xr.columns if c != "timestamp"]
    folds = [(a, b) for a, b in TimeSeriesSplit(5).split(np.arange(len(y)))]
    out = {}
    for nombre, est in estructuras([c for c in cols if c != CAT_COL]).items():
        bacc, f1 = [], []
        for a, b in folds:
            m = est
            m.fit(Xr.iloc[a][cols], y.iloc[a])
            p = m.predict(Xr.iloc[b][cols])
            bacc.append(balanced_accuracy_score(y.iloc[b], p))
            f1.append(f1_score(y.iloc[b], p, labels=CLASES, average="macro", zero_division=0))
        out[nombre] = {"bacc": round(float(np.mean(bacc)), 4),
                       "f1_macro": round(float(np.mean(f1)), 4)}
    return out


def main() -> None:
    base = construir_frame(TRAIN_HASTA.date())
    X, y, _ = armar_marco(base, {f: f for f in F24}, "banda_lag24")
    print(f"== Sensibilidad temp (sigma={SIGMA} C) — CV t-24, n={len(X)}")

    base_res = evaluar(X, y, None)
    print("sin ruido :", base_res)
    res = {"sigma": SIGMA, "seeds": SEEDS, "n": int(len(X)), "baseline": base_res}

    for modo in ("iid", "sesgo_diario"):
        acum = {m: {"bacc": [], "f1_macro": []} for m in base_res}
        res[modo] = {}
        for s in SEEDS:
            r = evaluar(X, y, np.random.default_rng(s), modo=modo)
            res[modo][str(s)] = r
            for m in r:
                acum[m]["bacc"].append(r[m]["bacc"])
                acum[m]["f1_macro"].append(r[m]["f1_macro"])
        print(f"\nmodo {modo} — media con ruido:")
        for m, v in acum.items():
            b = round(float(np.mean(v["bacc"])), 4)
            f = round(float(np.mean(v["f1_macro"])), 4)
            res.setdefault("media_ruido", {}).setdefault(modo, {})[m] = {
                "bacc": b, "f1_macro": f,
                "dbacc": round(b - base_res[m]["bacc"], 4),
                "df1": round(f - base_res[m]["f1_macro"], 4)}
            print(f"  {m:6s} bacc={b} (Δ {res['media_ruido'][modo][m]['dbacc']:+.4f}) "
                  f"f1={f} (Δ {res['media_ruido'][modo][m]['df1']:+.4f})")

    ART.mkdir(parents=True, exist_ok=True)
    (ART / "faseH_sensibilidad_temp_cv.json").write_text(
        json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nartefacto: {ART / 'faseH_sensibilidad_temp_cv.json'}")


if __name__ == "__main__":
    main()
