"""Fase 4: evaluación en hold-out honesto (tasks 4.1-4.2).

Hold-out: 2026-07-01 → 2026-09-29 (3 meses, jamás vistos; invierno —
temporada de restricción de gas, ver decisiones §2). Todo lo que corre acá
está congelado (decisiones §9/§10): misma configuración, sin re-tuning,
sin iteraciones sobre el hold-out. Dos marcos (t-24 primario, t-48
conservador).

Espíritu (§2bis): emisión a las ~03:00 del día D prediciendo las 24 h de D;
en production, la ventana de hold-out replica ese momento con datos ya
publicados (los targets del hold-out son histórico congelado).

Salida: artifacts/fase4_holdout.json (métricas + matrices de confusión por
modelo/marco) + impresión. El reporte final (Fase 5) los redacta.

python -m module1.src.train.holdout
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
from sklearn.metrics import confusion_matrix
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from module1.src.features.labels import SPIKE
from module1.src.train.entrenar import (ART, CAT, BASE_COLS, CLASES, FEATS_HIDRO, TARGET,
                                        armar_marco, construir_frame, metricas_fold)
from module1.src.features.dataset import TARGET as TARGET_CONTRACT

HOLDOUT_DESDE = pd.Timestamp("2026-07-01")
TRAIN_HASTA = pd.Timestamp("2026-06-30 23:59:59")
SEED = 42


def main() -> None:
    base = construir_frame(date(2026, 9, 29))
    art = {}
    for marco, naive_h, cat_col, feats in [
        ("t24", 24, "banda_lag24",
         {f: f for f in ["dem_real_lag24", "dem_real_media168", "cm_lag24_rel",
                          "cm_lag168_rel", "banda_lag24", "cm_lag24", "cm_lag168"]}),
        ("t48", 48, "banda_lag48",
         {"dem_real_lag48": "dem_real_lag48",
          "dem_real_media168": "dem_real_media168_48",
          "cm_lag48_rel": "cm_lag48_rel",
          "cm_lag168_rel": "cm_lag168_rel_48",
          "banda_lag48": "banda_lag48",
          "cm_lag48": "cm_lag48",
          "cm_lag168": "cm_lag168"}),
    ]:
        X, y, refs = armar_marco(base, feats, cat_col)
        tr_mask = (X["timestamp"] <= TRAIN_HASTA)
        te_mask = (X["timestamp"] >= HOLDOUT_DESDE)
        idx_tr = np.flatnonzero(tr_mask.values)
        idx_te = np.flatnonzero(te_mask.values)
        print(f"\n== marco t-{naive_h}: filas train={len(idx_tr)} holdout={len(idx_te)} | "
              f"h.out {X['timestamp'].iloc[idx_te[0]]} -> {X['timestamp'].iloc[idx_te[-1]]}")
        print(f"   balance holdout: {y.iloc[idx_te].value_counts(normalize=True).round(3).to_dict()}")

        num = [f for f in X.columns if f != "timestamp" and f not in CAT]
        logit = Pipeline([("pre", ColumnTransformer([
            ("num", StandardScaler(), num),
            ("cat", OneHotEncoder(handle_unknown="ignore"), [cat_col])])),
            ("clf", LogisticRegression(max_iter=2000, C=0.5, class_weight="balanced"))])
        rf = Pipeline([("pre", ColumnTransformer(
            [("cat", OneHotEncoder(handle_unknown="ignore"), [cat_col])],
            remainder="passthrough")),
            ("clf", RandomForestClassifier(n_estimators=300, min_samples_leaf=5,
                                           class_weight="balanced_subsample",
                                           n_jobs=-1, random_state=SEED))])
        y_te = y.iloc[idx_te]
        preds = {
            f"B1_naive_lag{naive_h}": refs["naive_h"].iloc[idx_te].to_numpy(),
            "B2_naive_lag168": refs["naive_168"].iloc[idx_te].to_numpy(),
        }
        for nombre, est in (("M1_logit", logit), ("M2_rf", rf)):
            m = est
            m.fit(X.loc[idx_tr, [c for c in X.columns if c != "timestamp"]], y.iloc[idx_tr])
            preds[nombre] = m.predict(X.loc[idx_te, [c for c in X.columns if c != "timestamp"]])

        res = []
        for nombre, p in preds.items():
            mm = metricas_fold(y_te, p)
            mm["confusion"] = confusion_matrix(y_te, p, labels=CLASES).tolist()
            res.append({"nombre": nombre, **mm})
        art[marco] = res
        ganador = max(res, key=lambda r: (r["f1_macro"], r["balanced_accuracy"]))
        print(f"   ganador t-{naive_h}: {ganador['nombre']} bacc={ganador['balanced_accuracy']:.4f} f1={ganador['f1_macro']:.4f}")
        for r in res:
            print(f"   {r['nombre']:20s} bacc={r['balanced_accuracy']:.4f} f1={r['f1_macro']:.4f} "
                  f"| Spike P={r['por_clase'][SPIKE]['precision']} R={r['por_clase'][SPIKE]['recall']}")

    ART.mkdir(parents=True, exist_ok=True)
    out = ART / "fase4_holdout.json"
    out.write_text(json.dumps({
        "holdout": "2026-07-01 -> 2026-09-29 (invierno)",
        "congelado": "config Fase 3 sin re-tuning; set sin hidro (decisiones §10)",
        "t24": art["t24"],
        "t48": art["t48"],
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nartefacto: {out}")


if __name__ == "__main__":
    main()
