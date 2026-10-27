"""Experimento F+H (CV-only, exploratorio): detección binaria de Spike con
ablation de bloques — E (lags congelados de §9), F (+episodio, §13),
H (lags+hidro), F+H (+episodio+hidro). NO toca hold-out.

Pregunta: los caudales no sirvieron para la banda 4-clases (§10, test
negativo); ¿aportan al detector binario, donde la causalidad hidro ->
escasez es más directa? Lectura: PR-AUC OOF y recall al punto de operación
(P >= 0.40, máximo recall) contra F como referencia. Si H/F+H <= F: el
bloque hidro queda cerrado también para el detector (trabajo futuro).

python -m module1.src.train.spikes_hidro_cv
"""
from __future__ import annotations

import json
from typing import Callable

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, precision_recall_curve,
                             precision_score, recall_score, f1_score)
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from module1.src.train.entrenar import ART, BASE_COLS, CAT, construir_frame, FEATS_HIDRO
from module1.src.train.spikes_binario import MARCOS, P_OBJETIVO, SPIKE, TRAIN_HASTA

FEATS_EPISODIO = ["spikes_ayer", "spikes_tarde_ayer"]

VARIANTES = {
    "E": [],
    "H": ["hidro"],
    "F": ["episodio"],
    "F+H": ["episodio", "hidro"],
}


def armar(base: pd.DataFrame, espec: dict, bloques: tuple[str, ...]) -> tuple[pd.DataFrame, pd.Series]:
    X = base[["timestamp", *BASE_COLS]].copy()
    fuente_por_marco = espec["fuentes"]
    for logico in fuente_por_marco:
        X[logico] = base[fuente_por_marco[logico]]
    if "episodio" in bloques:
        spikes_dia = (base["banda"] == SPIKE).groupby(base["timestamp"].dt.date).sum()
        tarde = (base["banda"] == SPIKE) & (base["timestamp"].dt.hour >= 18)
        tarde_dia = tarde.groupby(base["timestamp"].dt.date).sum()
        X["spikes_ayer"] = spikes_dia.shift(1).reindex(base["timestamp"].dt.date).values
        X["spikes_tarde_ayer"] = tarde_dia.shift(1).reindex(base["timestamp"].dt.date).values
    if "hidro" in bloques:
        for f in FEATS_HIDRO:
            X[f] = base[f]
    y = (base["banda"] == SPIKE).astype(int)
    mask = (X.drop(columns="timestamp").notna().all(axis=1) & y.notna()).values
    return X[mask].reset_index(drop=True), y[mask].reset_index(drop=True)


def estructuras(feats_num: list[str], cat: str) -> dict[str, Pipeline]:
    logit = Pipeline([("pre", ColumnTransformer([
        ("num", StandardScaler(), feats_num),
        ("cat", OneHotEncoder(handle_unknown="ignore"), [cat])])),
        ("clf", LogisticRegression(max_iter=2000, C=0.5, class_weight="balanced"))])
    rf = Pipeline([("pre", ColumnTransformer(
        [("cat", OneHotEncoder(handle_unknown="ignore"), [cat])],
        remainder="passthrough")),
        ("clf", RandomForestClassifier(n_estimators=300, min_samples_leaf=5,
                                       class_weight="balanced_subsample",
                                       n_jobs=-1, random_state=42))])
    return {"logit": logit, "rf": rf}


def leer_pr(y: np.ndarray, proba: np.ndarray) -> dict:
    m = ~np.isnan(proba)
    y, proba = y[m], proba[m]
    prec, rec, th = precision_recall_curve(y, proba)
    ok = prec >= P_OBJETIVO
    if ok.any():
        i = int(np.argmax(np.where(ok, rec, -1)))
        regla = "max recall s.t. P>=0.40"
    else:
        i = int(np.argmax(2 * prec * rec / np.maximum(prec + rec, 1e-12)))
        regla = "fallback mejor F1"
    umbral = float(th[min(i, len(th) - 1)])
    yhat = (proba >= umbral).astype(int)
    return {
        "pr_auc": round(float(average_precision_score(y, proba)), 4),
        "umbral": round(umbral, 4), "regla": regla,
        "precision": round(float(precision_score(y, yhat, zero_division=0)), 4),
        "recall": round(float(recall_score(y, yhat, zero_division=0)), 4),
        "f1": round(float(f1_score(y, yhat, zero_division=0)), 4),
    }


def main() -> None:
    base = construir_frame(TRAIN_HASTA.date())
    out = {"alcance": "CV-only (train) — hold-out intacto",
           "variantes": list(VARIANTES), "marcos": {}}
    print("== F+H: ablation CV-only del detector binario ==")
    for marco, espec in MARCOS.items():
        cats = espec["cat"]
        res_marco = {}
        out["marcos"][marco] = res_marco
        for nombre_var, bloques in VARIANTES.items():
            X, y = armar(base, espec, tuple(bloques))
            cols = [c for c in X.columns if c != "timestamp"]
            feats_num = [c for c in cols if c not in CAT]
            folds = [(a, b) for a, b in
                     TimeSeriesSplit(5).split(np.arange(len(y)))]
            res_var = {}
            for nombre, est in estructuras(feats_num, cats).items():
                oof = np.full(len(y), np.nan)
                for a, b in folds:
                    m = est
                    m.fit(X.iloc[a][cols], y.iloc[a])
                    oof[b] = m.predict_proba(X.iloc[b][cols])[:, 1]
                r = leer_pr(y.to_numpy(), oof)
                res_var[nombre] = r
                print(f"  {marco} {nombre_var:4s} {nombre:5s} AUC={r['pr_auc']:.4f} "
                      f"P={r['precision']:.3f} R={r['recall']:.3f} F1={r['f1']:.3f} "
                      f"umbral={r['umbral']:.3f} [{r['regla']}] n_filas={len(y)}")
            res_marco[nombre_var] = res_var
    ART.mkdir(parents=True, exist_ok=True)
    (ART / "faseF_hidro_ablation_cv.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nartefacto: {ART / 'faseF_hidro_ablation_cv.json'}")


if __name__ == "__main__":
    main()
