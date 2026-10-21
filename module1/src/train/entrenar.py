"""Fase 3: entrenamiento y comparación de modelos (tasks 3.1-3.5) — v2.

Dos marcos temporales (ver decisiones-m1.md §2bis y §9bis):

- **frame t-24 (day-of, primario)**: emisión ~03:00 del día D con el CM de D-1
  publicado (probe 2026-10-12: 9/10 días ≤ 02:32, un día 03:15 → riesgo
  documentado de documento tardío). Lags same-hour t-24.
- **frame t-48 (conservador)**: mundo donde el CM de D-1 NO está garantizado a
  la emisión — lags t-48 (D-2, siempre publicado), mediana rolling del bloque
  relativo terminando en t-48. Cuantifica cuánto compra el supuesto de timing
  y sirve de fallback operativo (días con documento tarde).

Labels: banda rolling ex-ante (labels.py). Train hasta 2026-06-30; hold-out
jul-sep 2026 en Fase 4. CV: TimeSeriesSplit 5 folds sin shuffle, mismas filas
por marco (naive-168 incluido en ambos para comparabilidad).

Modelos por marco: naive t-24/t-48, naive t-168, logit multinomial (balanced),
Random Forest (balanced_subsample). Métricas por fold: balanced accuracy,
f1 macro, y precision/recall/f1 por clase. -> artifacts/fase3_resultados.json

python -m module1.src.train.entrenar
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
from sklearn.metrics import balanced_accuracy_score, confusion_matrix, f1_score
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from module1.src.features.dataset import TARGET, add_calendario, cargar_y_alinear
from module1.src.features.labels import SPIKE, aplicar_bandas_rolling

ART = Path("module1/artifacts")
RAW_HYDRO = Path("data/raw/cammesa/cuencas_hidraulicas.parquet")
CLASES = ["Bajo", "Medio", "Alto", SPIKE]
TRAIN_HASTA = date(2026, 6, 30)
SEED = 42
FEATS_HIDRO = ["hidro_turbinado_comahue_m3s", "hidro_turbinado_yacyreta_sg_m3s",
               "hidro_cota_norm_d1", "hidro_turbinado_comahue_rel", "hidro_cota_norm_rel"]
BASE_COLS = ["hora", "dia_semana", "mes", "es_fin_de_semana", "feriado",
             "demanda_prevista_mw", "temp_gba_c", "temp_cba_c", "temp_ros_c"]
F24 = ["dem_real_lag24", "dem_real_media168", "cm_lag24_rel", "cm_lag168_rel",
       "banda_lag24", "cm_lag24", "cm_lag168"]
CAT = {"banda_lag24", "banda_lag48"}


def construir_frame(hasta: date) -> pd.DataFrame:
    """Frame horario continuo (sin dropna) con calendario + ambos bloques de lags.

    Idéntico en mecánica a dataset.py (misma mediana rolling, mismos shifts)
    para que el frame t-24 reproduzca el dataset procesado; el bloque t-48 se
    computa igual pero con shift 48 y mediana terminando en t-48.
    """
    base = cargar_y_alinear(hasta=hasta)
    base = add_calendario(base)
    cm = base[TARGET]
    dem = base["demanda_real_mw"]
    banda = aplicar_bandas_rolling(base)

    med24 = cm.shift(24).rolling(720, min_periods=168).median().replace(0, np.nan)
    med48 = cm.shift(48).rolling(720, min_periods=168).median().replace(0, np.nan)
    base = base.assign(
        banda=banda,
        banda_lag24=banda.shift(24),
        banda_lag48=banda.shift(48),
        banda_lag168=banda.shift(168),
        cm_lag24=cm.shift(24),
        cm_lag48=cm.shift(48),
        cm_lag168=cm.shift(168),
        cm_lag24_rel=cm.shift(24) / med24,
        cm_lag48_rel=cm.shift(48) / med48,
        cm_lag168_rel_t24=cm.shift(168) / med24,
        cm_lag168_rel_t48=cm.shift(168) / med48,
        dem_real_lag24=dem.shift(24),
        dem_real_lag48=dem.shift(48),
        dem_media168_t24=dem.shift(24).rolling(168, min_periods=72).mean(),
        dem_media168_t48=dem.shift(48).rolling(168, min_periods=72).mean(),
    )
    base = base.rename(columns={"cm_lag168_rel_t24": "cm_lag168_rel",
                                "cm_lag168_rel_t48": "cm_lag168_rel_48",
                                "dem_media168_t24": "dem_real_media168",
                                "dem_media168_t48": "dem_real_media168_48"})
    return _adjuntar_hidro(base, RAW_HYDRO)


def _adjuntar_hidro(base: pd.DataFrame, ruta: Path) -> pd.DataFrame:
    """Features hidro (decisiones §10): doc diario de D-1 attach a las 24 h de D.
    Interpolación temporal ≤ 2 días en la serie diaria; gaps mayores -> NaN y
    esas filas caen por el mask del marco. Relativos: división (turbinado) y
    resta (cota_norm) contra media rolling 30 días terminando en D-1."""
    if not ruta.exists():
        return base
    d = pd.read_parquet(ruta)
    d["fecha"] = pd.to_datetime(d["fecha"]).dt.normalize()
    d = (d.sort_values("fecha")
           .set_index("fecha")
           .reindex(pd.date_range(d["fecha"].min(), d["fecha"].max(), freq="D"))
           [ ["turbinado_comahue_m3s", "turbinado_yacyreta_sg_m3s", "cota_norm_comahue"] ]
           .interpolate(method="index", limit=2))
    d["hidro_turbinado_comahue_rel"] = (d["turbinado_comahue_m3s"]
        / d["turbinado_comahue_m3s"].shift(1).rolling(30, min_periods=20).mean())
    d["hidro_cota_norm_rel"] = (d["cota_norm_comahue"]
        - d["cota_norm_comahue"].shift(1).rolling(30, min_periods=20).mean())
    prev = d.rename(columns={
        "turbinado_comahue_m3s": "hidro_turbinado_comahue_m3s",
        "turbinado_yacyreta_sg_m3s": "hidro_turbinado_yacyreta_sg_m3s",
        "cota_norm_comahue": "hidro_cota_norm_d1"})
    prev.index = prev.index + pd.Timedelta(days=1)  # doc de D-1 vale para D
    hid = prev.reindex(base["timestamp"].dt.normalize()).reset_index(drop=True)
    hid.index = base.index
    return base.join(hid)


def armar_marco(base: pd.DataFrame, feats: dict[str, str], cat_col: str
                ) -> tuple[pd.DataFrame, pd.Series, dict[str, pd.Series]]:
    """Filas completas del marco + referencias naive (t-24 o t-48, y t-168).

    feats: nombre logico -> columna del frame continuo (evita colisiones entre
    el bloque t-24 y t-48, que comparten nombres logicos con ventanas distintas).
    """
    X = base[["timestamp", *BASE_COLS]].copy()
    for logico, fuente in feats.items():
        X[logico] = base[fuente]
    y = base["banda"].copy()
    refs = {"naive_h": base[cat_col].copy(), "naive_168": base["banda_lag168"].copy()}
    mask = (X.notna().all(axis=1) & y.notna()
            & refs["naive_h"].notna() & refs["naive_168"].notna()).values
    X = X[mask].reset_index(drop=True)
    y = y[mask].reset_index(drop=True)
    refs = {k: v[mask].reset_index(drop=True) for k, v in refs.items()}
    return X, y, refs


def metricas_fold(y_true: pd.Series, y_pred: np.ndarray) -> dict:
    cm = confusion_matrix(y_true, y_pred, labels=CLASES)
    rep = {}
    for i, c in enumerate(CLASES):
        tp = cm[i, i]
        fp = cm[:, i].sum() - tp
        fn = cm[i, :].sum() - tp
        prec = tp / (tp + fp) if tp + fp else np.nan
        rec = tp / (tp + fn) if tp + fn else np.nan
        f1 = 2 * prec * rec / (prec + rec) if prec + rec else np.nan
        rep[c] = {k: None if pd.isna(v) else round(float(v), 4)
                  for k, v in (("precision", prec), ("recall", rec), ("f1", f1))}
    return {
        "balanced_accuracy": round(float(balanced_accuracy_score(y_true, y_pred)), 4),
        "f1_macro": round(float(f1_score(y_true, y_pred, labels=CLASES,
                                         average="macro", zero_division=0)), 4),
        "por_clase": rep,
    }


def media_folds(scores: list[dict]) -> dict:
    agg = {k: round(float(np.mean([s[k] for s in scores])), 4)
           for k in ("balanced_accuracy", "f1_macro")}
    agg["por_clase"] = {}
    for c in CLASES:
        agg["por_clase"][c] = {}
        for m in ("precision", "recall", "f1"):
            vals = [s["por_clase"][c][m] for s in scores
                    if s["por_clase"][c][m] is not None]
            agg["por_clase"][c][m] = round(float(np.mean(vals)), 4) if vals else None
    return agg


def folds_ts(n: int) -> list[tuple[np.ndarray, np.ndarray]]:
    idx = np.arange(n)
    return [(idx[tr], idx[te]) for tr, te in TimeSeriesSplit(n_splits=5).split(idx)]


def evaluar(nombre: str, predictor, folds, X: pd.DataFrame, y: pd.Series,
            extras: dict | None = None) -> dict:
    scores = []
    for tr, te in folds:
        scores.append(metricas_fold(y.iloc[te], predictor(tr, te)))
    out = {"nombre": nombre, "folds": scores, **media_folds(scores)}
    if extras:
        out.update(extras)
    return out


def analisis_desacuerdo(nombre: str, predictor, folds, X: pd.DataFrame, y: pd.Series,
                        naive: pd.Series) -> dict:
    """¿Le suma al modelo apartarse del ingenuo? Coincidencia con el naive y
    tasa de acierto de cada uno SOLO en las filas donde difieren."""
    n_coinc, n_dis, hits_m, hits_nv, tot = 0, 0, 0, 0, 0
    for tr, te in folds:
        p = predictor(tr, te)
        nv = naive.loc[te].to_numpy()
        yte = y.iloc[te].to_numpy()
        dis = p != nv
        n_coinc += int((~dis).sum())
        n_dis += int(dis.sum())
        hits_m += int((p == yte)[dis].sum())
        hits_nv += int((nv == yte)[dis].sum())
        tot += len(te)
    return {
        "nombre": nombre,
        "coincide_con_naive_pct": round(100 * n_coinc / tot, 1),
        "filas_desacuerdo": n_dis,
        "modelo_acierta_en_desacuerdo_pct": round(100 * hits_m / n_dis, 1) if n_dis else None,
        "naive_acierta_en_desacuerdo_pct": round(100 * hits_nv / n_dis, 1) if n_dis else None,
    }


def main() -> None:
    sin_hidro = "--sin-hidro" in sys.argv
    base = construir_frame(TRAIN_HASTA)
    # ablation predeclarada (decisiones §10): con/sin bloque hidro
    hidro = {} if sin_hidro else {h: h for h in FEATS_HIDRO}

    resultados = {}
    marcos = [
        ("t24", 24, "banda_lag24",
         {f: f for f in F24} | hidro),
        ("t48", 48, "banda_lag48",
         {"dem_real_lag48": "dem_real_lag48",
          "dem_real_media168": "dem_real_media168_48",
          "cm_lag48_rel": "cm_lag48_rel",
          "cm_lag168_rel": "cm_lag168_rel_48",
          "banda_lag48": "banda_lag48",
          "cm_lag48": "cm_lag48",
          "cm_lag168": "cm_lag168"} | hidro),
    ]
    for marco, naive_h, cat_col, feats in marcos:
        X, y, refs = armar_marco(base, feats, cat_col)
        folds = folds_ts(len(X))
        print(f"\n== marco t-{naive_h}: {X['timestamp'].min()} -> {X['timestamp'].max()} "
              f"| filas={len(X)} | balance={y.value_counts(normalize=True).round(3).to_dict()}")

        def pred_naive_h(tr, te):
            return refs["naive_h"].loc[te].to_numpy()

        def pred_naive_168(tr, te):
            return refs["naive_168"].loc[te].to_numpy()

        cat = [cat_col]
        num = [f for f in X.columns if f != "timestamp" and f not in cat]

        def estructura_logit():
            return Pipeline([("pre", ColumnTransformer([
                ("num", StandardScaler(), num),
                ("cat", OneHotEncoder(handle_unknown="ignore"), cat)])),
                ("clf", LogisticRegression(max_iter=2000, C=0.5, class_weight="balanced"))])

        def estructura_rf():
            return Pipeline([("pre", ColumnTransformer(
                [("cat", OneHotEncoder(handle_unknown="ignore"), cat)],
                remainder="passthrough")),
                ("clf", RandomForestClassifier(n_estimators=300, min_samples_leaf=5,
                                               class_weight="balanced_subsample",
                                               n_jobs=-1, random_state=SEED))])

        def predictor(estructura):
            def run(tr, te):
                m = estructura()
                m.fit(X.loc[tr, [c for c in X.columns if c != "timestamp"]],
                      y.iloc[tr])
                return m.predict(X.loc[te, [c for c in X.columns if c != "timestamp"]])
            return run

        def estructura_rf_solo_lag():
            return Pipeline([("pre", ColumnTransformer(
                [("cat", OneHotEncoder(handle_unknown="ignore"), cat)])),
                ("clf", RandomForestClassifier(n_estimators=300, min_samples_leaf=5,
                                               n_jobs=-1, random_state=SEED))])

        def predictor_solo_lag(tr, te):
            m = estructura_rf_solo_lag()
            m.fit(X.loc[tr, cat], y.iloc[tr])
            return m.predict(X.loc[te, cat])

        def sanity_solo_lag() -> dict:
            """RF entrenado SOLO con la banda rezagada vs lookup determinista de
            la moda condicional por celda del train. Si coinciden ~100%, el
            pipeline no tiene bug de encoding/alineacion; cualquier desvio del
            naive se explica por moda(train) != copia en alguna celda/fold."""
            scores_rf, scores_lk, modas, agree, tot = [], [], [], 0, 0
            for tr, te in folds:
                cell_tr = refs["naive_h"].loc[tr]
                moda = y.loc[tr].groupby(cell_tr).agg(lambda s: s.value_counts().idxmax())
                modas.append({"train_hasta": str(X["timestamp"].iloc[tr[-1]].date()),
                              "moda_por_celda": {k: v for k, v in moda.items()},
                              "copia_exacta": bool(all(moda.get(c) == c for c in moda.index))})
                p_lk = refs["naive_h"].loc[te].map(moda).to_numpy()
                p_rf = predictor_solo_lag(tr, te)
                agree += int((p_rf == p_lk).sum())
                tot += len(te)
                scores_lk.append(metricas_fold(y.iloc[te], p_lk))
                scores_rf.append(metricas_fold(y.iloc[te], p_rf))
            return {
                "nombre": "S1_rf_solo_lag_vs_moda",
                "rf_solo_lag": media_folds(scores_rf),
                "lookup_moda_condicional": media_folds(scores_lk),
                "rf_eq_lookup_pct": round(100 * agree / tot, 2),
                "moda_por_fold": modas,
                "nota": "coincidencia ~100% = pipeline sin bug; desvio vs naive = moda(train) != copia en celda Spike de algunos folds",
            }

        res = [
            evaluar(f"B1_naive_lag{naive_h}", pred_naive_h, folds, X, y,
                    {"tipo": "baseline"}),
            evaluar("B2_naive_lag168", pred_naive_168, folds, X, y,
                    {"tipo": "baseline"}),
            evaluar("M1_logit_multinomial", predictor(estructura_logit), folds, X, y,
                    {"tipo": "modelo"}),
            evaluar("M2_random_forest", predictor(estructura_rf), folds, X, y,
                    {"tipo": "modelo"}),
        ]
        sanity = [
            sanity_solo_lag(),
            analisis_desacuerdo("D1_logit_vs_naive", predictor(estructura_logit),
                                folds, X, y, refs["naive_h"]),
            analisis_desacuerdo("D2_rf_vs_naive", predictor(estructura_rf),
                                folds, X, y, refs["naive_h"]),
        ]
        resultados[marco] = {"modelos": res, "sanity": sanity}
        ganador = max(res, key=lambda r: (r["f1_macro"], r["balanced_accuracy"]))
        resultados[f"ganador_{marco}"] = ganador["nombre"]
        print(f"ganador marco t-{naive_h}: {ganador['nombre']} "
              f"(bacc={ganador['balanced_accuracy']}, f1_macro={ganador['f1_macro']})")
        for r in res:
            print(f"  {r['nombre']:24s} bacc={r['balanced_accuracy']:.4f} f1_macro={r['f1_macro']:.4f} "
                  f"| Spike P={r['por_clase'][SPIKE]['precision']} R={r['por_clase'][SPIKE]['recall']}")
        s1 = sanity[0]
        print(f"  S1 rf_solo_lag          bacc={s1['rf_solo_lag']['balanced_accuracy']:.4f} "
              f"f1={s1['rf_solo_lag']['f1_macro']:.4f} | rf==lookup {s1['rf_eq_lookup_pct']}% "
              f"| copia_exacta en {[m['copia_exacta'] for m in s1['moda_por_fold']]}")
        for s in sanity[1:]:
            print(f"  {s['nombre']:24s} coincide={s['coincide_con_naive_pct']}% | desacuerdo: "
                  f"modelo {s['modelo_acierta_en_desacuerdo_pct']}% vs naive {s['naive_acierta_en_desacuerdo_pct']}% "
                  f"({s['filas_desacuerdo']} filas)")

    ART.mkdir(parents=True, exist_ok=True)
    suffix = "_sinhidro" if sin_hidro else ""
    (ART / f"fase3_resultados{suffix}.json").write_text(
        json.dumps({
            "marco": {
                "train_hasta": str(TRAIN_HASTA),
                "cv": "TimeSeriesSplit n_splits=5 (cronologico, sin shuffle)",
                "timing_cm_probe_2026_10_12": "9/10 dias version <= 02:32 de D+1; 1 dia 03:15 -> riesgo documentado, frame t-48 como conservador",
            },
            "t24": resultados["t24"],
            "t48": resultados["t48"],
            "ganador_t24": resultados["ganador_t24"],
            "ganador_t48": resultados["ganador_t48"],
        }, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    print(f"\nartifact: {ART / f'fase3_resultados{suffix}.json'}")


if __name__ == "__main__":
    main()
