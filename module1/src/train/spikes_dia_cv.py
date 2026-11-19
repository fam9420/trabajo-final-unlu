"""Experimento G (CV-only, exploratorio, §14): clasificador de DÍA —
"¿habrá al menos un Spike en algún horario de mañana?" (emisión ~03:00 de D).

Motivo: colapsar las 24 horas en un evento binario diario mejora la
prevalencia (mejor potencia estadística) y es la formulación estándar de la
literatura (spike days). NO toca hold-out; mismas configs congeladas; mismo
punto de operación (P >= 0.40, máximo recall).

Target: y_day(D) = 1 si alguna hora de D es Spike (label p95 rolling §3).
Features (todas disponibles a la emisión):
- episodio: spikes_ayer (n), spikes_tarde_ayer (n 18-23), spikes_7d
- nivel: cm_max_ayer_rel, cm_tarde_ayer_rel (vs mediana rolling 720 h)
- demanda: dem_prev_max del dia D (PD de D, publica 02:13)
- clima: max de temp GBA/CBA/Ros de D-1 (H2: la máxima de D no se conoce a
  las 03:00; antes se usaba la de D y eso era información futura)
- calendario: dow, mes, feriado, es_fin_de_semana

Referencias: reglas dia-naive ("ayer >=1 spike", "ayer >=6") + agregación
del detector horarío F (RF/logit OOF max por dia) para comparar nivel vs hora.

python -m module1.src.train.spikes_dia_cv
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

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

from module1.src.train.entrenar import ART, CAT, construir_frame, FEATS_HIDRO
from module1.src.train.spikes_binario import P_OBJETIVO, SPIKE, TRAIN_HASTA


def estructuras_dia(feats_num: list[str], cat: list[str]) -> dict[str, Pipeline]:
    logit = Pipeline([("pre", ColumnTransformer([
        ("num", StandardScaler(), feats_num),
        ("cat", OneHotEncoder(handle_unknown="ignore"), cat)])),
        ("clf", LogisticRegression(max_iter=2000, C=0.5, class_weight="balanced"))])
    rf = Pipeline([("pre", ColumnTransformer(
        [("cat", OneHotEncoder(handle_unknown="ignore"), cat)],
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
        "n_dias": int(len(y)),
        "dias_spike": int(y.sum()),
    }


def construir_dataset_dia(base: pd.DataFrame) -> pd.DataFrame:
    base = base.copy()
    base["es_spike"] = (base["banda"] == SPIKE).astype(float)
    base["tarde"] = (base["timestamp"].dt.hour >= 18).astype(float)
    base["es_spike_tarde"] = base["es_spike"] * base["tarde"]
    mediana_diaria = base["costo_marginal_ars_mwh"].shift(24).rolling(720, min_periods=168).median().replace(0, np.nan)

    # mediana_diaria esta indexada por fila horaria; la llevo a dia (valor de D-1 23:00)
    mediana_dia = mediana_diaria.groupby(base["timestamp"].dt.date).last()
    g = base.groupby(base["timestamp"].dt.date)
    dia = pd.DataFrame(index=pd.Index(sorted(set(g.groups)), name="fecha"))
    dia["y_dia"] = g["es_spike"].max()
    dia["spikes_ayer"] = g["es_spike"].sum().shift(1)
    dia["spikes_tarde_ayer"] = g["es_spike_tarde"].sum().shift(1)
    dia["spikes_del_dia"] = g["es_spike"].sum()
    dia["cm_max_ayer_rel"] = g["costo_marginal_ars_mwh"].max().shift(1) / mediana_dia
    dia["dem_prev_max"] = g["demanda_prevista_mw"].max()
    dia["temp_gba_max"] = g["temp_gba_c"].max()
    dia["temp_cba_max"] = g["temp_cba_c"].max()
    dia["temp_ros_max"] = g["temp_ros_c"].max()
    # H2 (revisión): a las 03:00 de D no se conoce la temp máxima de D (es
    # información futura). El modelo usa la máxima de D-1, disponible.
    for c in ("temp_gba_max", "temp_cba_max", "temp_ros_max"):
        dia[f"{c}_ayer"] = dia[c].shift(1)
    dia["feriado"] = g["feriado"].max()
    dia["es_fin_de_semana"] = g["es_fin_de_semana"].max()
    primeros = g["timestamp"].min()
    dia["dow"] = primeros.dt.dayofweek
    dia["mes"] = primeros.dt.month
    cotas = base["costo_marginal_ars_mwh"] / mediana_diaria
    dia["cm_tarde_ayer_rel"] = (cotas[base["tarde"] == 1]
                                .groupby(base["timestamp"].dt.date).mean()
                                .shift(1).reindex(dia.index))
    dia["spikes_7d"] = dia["spikes_del_dia"].rolling(7, min_periods=7).sum().shift(1)
    dia = dia.drop(columns=["spikes_del_dia"]).reset_index(drop=False)
    return dia


def main() -> None:
    base = construir_frame(TRAIN_HASTA.date())
    dia = construir_dataset_dia(base)
    dia = dia[dia["fecha"] <= date(2026, 6, 30)].reset_index(drop=True)

    FEATS_N = ["spikes_ayer", "spikes_tarde_ayer", "spikes_7d",
               "cm_max_ayer_rel", "cm_tarde_ayer_rel", "dem_prev_max",
               "temp_gba_max_ayer", "temp_cba_max_ayer", "temp_ros_max_ayer"]
    FEATS_C = ["dow", "mes", "feriado", "es_fin_de_semana"]
    cols_full = FEATS_N + FEATS_C
    mask = dia[cols_full].notna().all(axis=1) & dia["y_dia"].notna()
    D = dia[mask].reset_index(drop=True)
    y = D["y_dia"].astype(int)
    print(f"== G: dataset dia n={len(D)} dias ({D['fecha'].min()} -> {D['fecha'].max()}) "
          f"| dias con >=1 spike: {int(y.sum())} ({y.mean()*100:.1f}%)")

    folds = [(a, b) for a, b in TimeSeriesSplit(5).split(np.arange(len(y)))]
    out = {"marco": "dia (emision 03:00, pronostica D)", "p_objetivo": P_OBJETIVO,
           "n_dias": int(len(D)), "dias_spike": int(y.sum()),
           "prevalencia_dia": round(float(y.mean()), 4), "referencias": {}, "modelos": {}}

    for nombre, score in [("NB_base_rate", np.full(len(y), y.mean())),
                          ("NB_persist_ayer>=1", (D["spikes_ayer"] >= 1).astype(float).to_numpy()),
                          ("NB_persist_ayer>=6", (D["spikes_ayer"] >= 6).astype(float).to_numpy())]:
        r = leer_pr(y.to_numpy(), score)
        r["regla"] = "regla fija, sin umbral"
        out["referencias"][nombre] = r
        print(f"   {nombre:22s} AUC={r['pr_auc']:.4f} P={r['precision']:.3f} R={r['recall']:.3f} F1={r['f1']:.3f}")

    for nombre, est in estructuras_dia(FEATS_N, FEATS_C).items():
        oof = np.full(len(y), np.nan)
        for a, b in folds:
            m = est
            m.fit(D.iloc[a][cols_full], y.iloc[a])
            oof[b] = m.predict_proba(D.iloc[b][cols_full])[:, 1]
        r = leer_pr(y.to_numpy(), oof)
        r["regla"] += " (umbral OOF)"
        out["modelos"][nombre] = r
        print(f"   {nombre:22s} AUC={r['pr_auc']:.4f} P={r['precision']:.3f} "
              f"R={r['recall']:.3f} F1={r['f1']:.3f} umbral={r['umbral']:.3f}")

    ART.mkdir(parents=True, exist_ok=True)
    (ART / "faseG_spikes_dia_cv.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nartefacto: {ART / 'faseG_spikes_dia_cv.json'}")


if __name__ == "__main__":
    main()
