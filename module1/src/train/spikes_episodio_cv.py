"""Experimento F (CV-only, exploratorio — preregistro organizativo §13): el
detector binario de E + bloque de episodio (spikes_ayer, spikes_tarde_ayer).

Disciplina (a diferencia de E): NO toca el hold-out — desarrollo y lectura
solo en CV (train hasta 2026-06-30). Pregunta: ¿el bloque de episodio mejora
el PR-AUC OOF sobre E? Si no, permanece la decisión de §12 y queda como
trabajo futuro formalizado. Si sí, queda registrado como candidato para
re-evaluar (con preregistro propio y un solo disparo) en el M2.

python -m module1.src.train.spikes_episodio_cv
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, precision_recall_curve
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from module1.src.train.entrenar import ART, BASE_COLS, CAT, construir_frame
from module1.src.train.spikes_binario import MARCOS, P_OBJETIVO, SPIKE, TRAIN_HASTA

FEATS_EPISODIO = ["spikes_ayer", "spikes_tarde_ayer"]


def armar(base: pd.DataFrame, espec: dict) -> tuple[pd.DataFrame, pd.Series]:
    X = base[["timestamp", *BASE_COLS]].copy()
    for logico, fuente in espec["fuentes"].items():
        X[logico] = base[fuente]
    y = (base["banda"] == SPIKE).astype(int)
    # episodio (espina dorsal previa al preregistro): cuantos spikes hubo el
    # dia calendario anterior (D-1) y su tarde (18-23); valor de D-1 attach
    # a todas las horas de D — publicado 10:50 de D-1 (cuencas... no: deriva
    # de los PROPios CM de D-1, que salen ~02:00-02:50 de D -> disponible)
    spikes_dia = y.groupby(base["timestamp"].dt.date).sum()
    tarde = (base["banda"] == SPIKE) & (base["timestamp"].dt.hour >= 18)
    tarde_dia = tarde.groupby(base["timestamp"].dt.date).sum()
    X["spikes_ayer"] = spikes_dia.shift(1).reindex(base["timestamp"].dt.date).values
    X["spikes_tarde_ayer"] = tarde_dia.shift(1).reindex(base["timestamp"].dt.date).values
    naive = (base[espec["cat"]] == SPIKE).astype(int)
    mask = (X[["timestamp", *BASE_COLS, *espec["fuentes"], *FEATS_EPISODIO]].notna().all(axis=1)
            & naive.notna()).values
    return (X[mask].reset_index(drop=True), y[mask].reset_index(drop=True),
            naive[mask].reset_index(drop=True))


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


def pr_puntos(y: np.ndarray, proba: np.ndarray) -> dict:
    m = ~np.isnan(proba)
    y, proba = y[m], proba[m]
    prec, rec, th = precision_recall_curve(y, proba)
    ok = prec >= P_OBJETIVO
    if ok.any():
        i = int(np.argmax(np.where(ok, rec, -1)))
        regla = f"max recall OOF s.t. P_oof >= {P_OBJETIVO}"
    else:
        f1s = 2 * prec * rec / np.maximum(prec + rec, 1e-12)
        i = int(np.argmax(f1s))
        regla = "fallback: mejor F1 OOF"
    umbral = float(th[min(i, len(th) - 1)])
    a = (proba >= umbral).astype(int)
    tp = int(((a == 1) & (y == 1)).sum())
    fp = int(((a == 1) & (y == 0)).sum())
    fn = int(((a == 0) & (y == 1)).sum())
    prec_pt = tp / (tp + fp) if tp + fp else np.nan
    rec_pt = tp / (tp + fn) if tp + fn else np.nan
    f1_pt = (2 * prec_pt * rec_pt / (prec_pt + rec_pt)
             if prec_pt and rec_pt and prec_pt + rec_pt else np.nan)
    return {
        "umbral": round(umbral, 4), "regla": regla,
        "pr_auc": round(float(average_precision_score(y, proba)), 4),
        "precision": round(float(prec_pt), 4) if prec_pt == prec_pt else None,
        "recall": round(float(rec_pt), 4) if rec_pt == rec_pt else None,
        "f1": round(float(f1_pt), 4) if f1_pt == f1_pt else None,
    }


def main() -> None:
    base = construir_frame(TRAIN_HASTA.date())
    out = {"alcance": "CV-only (train hasta 2026-06-30) — no toca hold-out",
           "bloque_nuevo": FEATS_EPISODIO, "marcos": {}}
    print("== F: detector binario + bloque episodio, CV-only ==")
    for marco, espec in MARCOS.items():
        X, y, naive = armar(base, espec)
        cols = [c for c in X.columns if c != "timestamp"]
        feats_num = [c for c in cols if c not in CAT]
        folds = [(a, b) for a, b in TimeSeriesSplit(5).split(np.arange(len(y)))]
        print(f"-- {marco}: filas={len(y)} spikes={int(y.sum())} | naive P/R "
              f"(persistencia) referencia")
        r_nv = pr_pontos_naive(y.to_numpy(), naive.to_numpy())
        print(f"   {'naive(h+1)':18s} AUC={r_nv['pr_auc']:.4f} P={r_nv['precision']:.3f} R={r_nv['recall']:.3f}")
        out["marcos"][marco] = {"naive": r_nv, "modelos": {}}
        for nombre, est in estructuras(feats_num, espec["cat"]).items():
            oof = np.full(len(y), np.nan)
            for a, b in folds:
                m = est
                m.fit(X.iloc[a][cols], y.iloc[a])
                oof[b] = m.predict_proba(X.iloc[b][cols])[:, 1]
            r = pr_puntos(y.to_numpy(), oof)
            out["marcos"][marco]["modelos"][nombre] = r
            print(f"   {nombre:18s} AUC={r['pr_auc']:.4f} P={r['precision']} R={r['recall']} "
                  f"F1={r['f1']} umbral={r['umbral']} [{r['regla']}]")
    ART.mkdir(parents=True, exist_ok=True)
    (ART / "faseF_spikes_episodio_cv.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nartefacto: {ART / 'faseF_spikes_episodio_cv.json'}")


def pr_pontos_naive(y: np.ndarray, naive: np.ndarray) -> dict:
    """Persistencia (naive h+1) como alarma binaria, métricas puntuales."""
    tp = int(((naive == 1) & (y == 1)).sum())
    fp = int(((naive == 1) & (y == 0)).sum())
    fn = int(((naive == 0) & (y == 1)).sum())
    p = tp / (tp + fp) if tp + fp else np.nan
    r = tp / (tp + fn) if tp + fn else np.nan
    return {
        "pr_auc": round(float(average_precision_score(y, naive.astype(float))), 4),
        "precision": round(float(p), 4) if p == p else None,
        "recall": round(float(r), 4) if r == r else None,
        "f1": (round(float(2 * p * r / (p + r)), 4) if p and r and p + r else None),
        "alarmas": tp + fp, "spikes": int(y.sum()),
    }


if __name__ == "__main__":
    main()
