"""Experimento secundario E: detección binaria de Spikes (preregistro §12).

Label binaria Spike-vs-resto (misma definición p95 rolling de §3, sin
redefinir); features congeladas de §9 (sin hidro); configs congeladas
(logit C=0.5 balanced; RF 300/leaf5 balanced_subsample). Probabilidades
out-of-fold (TimeSeriesSplit 5 sobre train) -> curva PR -> umbral congelado
por la regla preregistrada (máximo recall s.t. precisión OOF >= 0.40;
fallback declarado: mejor F1 OOF). UN solo disparo al hold-out
2026-07-01..2026-09-29: PR-AUC primaria, P/R/F1 al umbral congelado.
Salvedad pre-registrada: prevalencia 9.0% train vs 4.8% hold-out — la
precisión puede caer por prevalencia, no como degradación del modelo.

Marcos: t-24 (primario), t-48 (secundario). Salida:
artifacts/fase5_spikes_binario.json + artifacts/pr_curvas_spikes.png

python -m module1.src.train.spikes_binario
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, confusion_matrix,
                             f1_score, precision_recall_curve,
                             precision_score, recall_score)
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from module1.src.train.entrenar import ART, BASE_COLS, CAT, construir_frame

HOLDOUT_DESDE = pd.Timestamp("2026-07-01")
TRAIN_HASTA = pd.Timestamp("2026-06-30 23:59:59")
SEED = 42
P_OBJETIVO = 0.40
SPIKE = "Spike"

MARCOS = {
    "t24": {"cat": "banda_lag24", "naive_lag": 24,
            "fuentes": {"dem_real_lag24": "dem_real_lag24",
                        "dem_real_media168": "dem_real_media168",
                        "cm_lag24_rel": "cm_lag24_rel",
                        "cm_lag168_rel": "cm_lag168_rel",
                        "banda_lag24": "banda_lag24",
                        "cm_lag24": "cm_lag24",
                        "cm_lag168": "cm_lag168"}},
    "t48": {"cat": "banda_lag48", "naive_lag": 48,
            "fuentes": {"dem_real_lag48": "dem_real_lag48",
                        "dem_real_media168": "dem_real_media168_48",
                        "cm_lag48_rel": "cm_lag48_rel",
                        "cm_lag168_rel": "cm_lag168_rel_48",
                        "banda_lag48": "banda_lag48",
                        "cm_lag48": "cm_lag48",
                        "cm_lag168": "cm_lag168"}},
}


def armar(base: pd.DataFrame, espec: dict) -> tuple[pd.DataFrame, pd.Series, pd.Series]:
    X = base[["timestamp", *BASE_COLS]].copy()
    for logico, fuente in espec["fuentes"].items():
        X[logico] = base[fuente]
    y = (base["banda"] == SPIKE).astype(int)
    naive = (base[espec["cat"]] == SPIKE).astype(int)
    mask = (X.notna().all(axis=1) & naive.notna()).values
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
                                       n_jobs=-1, random_state=SEED))])
    return {"logit": logit, "rf": rf}


def pr_puntos(y: np.ndarray, proba: np.ndarray) -> dict:
    """Métricas binarias al umbral por la regla preregistrada (§12).
    Ignora filas sin probabilidad (primer bloque del ts-split sin fold)."""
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
    yhat = (proba >= umbral).astype(int)
    tp = int(((yhat == 1) & (y == 1)).sum())
    fp = int(((yhat == 1) & (y == 0)).sum())
    fn = int(((yhat == 0) & (y == 1)).sum())
    return {
        "umbral": round(umbral, 4), "regla": regla,
        "pr_auc": round(float(average_precision_score(y, proba)), 4),
        "precision": round(tp / (tp + fp), 4) if tp + fp else None,
        "recall": round(tp / (tp + fn), 4) if tp + fn else None,
        "f1": round(float(f1_score(y, yhat, zero_division=0)) if tp + fp or tp + fn else 0.0, 4),
        "conteos": {"TP": tp, "FP": fp, "FN": fn, "alarmas": int(yhat.sum()),
                    "spikes_reales": int(y.sum())},
    }


def main() -> None:
    base = construir_frame(date(2026, 9, 29))
    out = {"preregistro": "decisiones-m1.md §12",
           "metrica_primaria": "PR-AUC (umbral-free)",
           "regla_umbral": f"max recall OOF s.t. P_oof >= {P_OBJETIVO}; fallback declarado: mejor F1 OOF",
           "un_disparo_holdout": True,
           "salvedad_prevalencia": "train 9.0% Spike vs hold-out 4.8%: la precisión al umbral puede caer por prevalencia",
           "marcos": {}}
    fig, axes = plt.subplots(1, 2, figsize=(12, 5), sharey=True)

    for ax, (marco, espec) in zip(axes, MARCOS.items()):
        X, y, naive = armar(base, espec)
        ts = X["timestamp"]
        tr = (ts <= TRAIN_HASTA).values
        ho = (ts >= HOLDOUT_DESDE).values
        y_ho = y[ho].to_numpy()
        X_tr, y_tr, naive_tr = X[tr].reset_index(drop=True), y[tr].reset_index(drop=True), naive[tr].reset_index(drop=True)
        folds = [(a, b) for a, b in TimeSeriesSplit(5).split(np.arange(len(y_tr)))]
        cols = [c for c in X.columns if c != "timestamp"]
        feats_num = [c for c in cols if c not in CAT]
        print(f"== {marco}: train={len(y_tr)} spikes={int(y_tr.sum())} "
              f"| holdout={len(y_ho)} spikes={int(y_ho.sum())}")

        m_ho: dict[str, dict] = {}
        m_oof: dict[str, dict] = {}
        curvas = []

        for nombre, proba in [(f"B1_naive_lag{espec['naive_lag']}", naive[ho].to_numpy().astype(float)),
                              ("B0_base_rate", np.full(ho.sum(), y_tr.mean()))]:
            p = pr_puntos(y_ho, proba)
            p["regla"] = "persistencia/base-rate, sin umbral"
            m_ho[nombre] = p
            curvas_p, curvas_r = precision_recall_curve(y_ho, proba)[:2]
            curvas.append((nombre, curvas_r, curvas_p))

        for nombre, est in estructuras(feats_num, espec["cat"]).items():
            oof = np.full(len(y_tr), np.nan)
            for a, b in folds:
                m = est
                m.fit(X_tr.iloc[a][cols], y_tr.iloc[a])
                oof[b] = m.predict_proba(X_tr.iloc[b][cols])[:, 1]
            r_oof = pr_puntos(y_tr.to_numpy(), oof)
            m_oof[nombre] = r_oof
            m_fit = est
            m_fit.fit(X_tr[cols], y_tr)
            proba_ho = m_fit.predict_proba(X[ho][cols])[:, 1]
            r_ho = pr_puntos(y_ho, proba_ho)
            r_ho["umbral"] = r_oof["umbral"]
            r_ho["regla"] = f"umbral congelado de OOF ({r_oof['regla']})"
            m_ho[nombre] = r_ho
            curvas_p, curvas_r = precision_recall_curve(y_ho, proba_ho)[:2]
            curvas.append((nombre, curvas_r, curvas_p))
            print(f"   {nombre:18s} umbral={r_ho['umbral']:.4f} | OOF P={r_oof['precision']} "
                  f"R={r_oof['recall']} AUC={r_oof['pr_auc']} | HO P={r_ho['precision']} "
                  f"R={r_ho['recall']} AUC={r_ho['pr_auc']} F1={r_ho['f1']}")
            print(f"                        conteos: {r_ho['conteos']}")

        for nombre, rec_c, prec_c in curvas:
            ax.plot(rec_c, prec_c, label=nombre)
        ax.set_title(f"marco {marco} — hold-out")
        ax.set_xlabel("recall"); ax.set_ylabel("precisión"); ax.legend(); ax.grid(alpha=.3)
        out["marcos"][marco] = {"holdout": m_ho, "oof": m_oof}

    ART.mkdir(parents=True, exist_ok=True)
    (ART / "fase5_spikes_binario.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    fig.savefig(ART / "pr_curvas_spikes.png", dpi=150, bbox_inches="tight")
    print(f"\nartefacto: {ART / 'fase5_spikes_binario.json'}")
    print(f"figura: {ART / 'pr_curvas_spikes.png'}")


if __name__ == "__main__":
    main()
