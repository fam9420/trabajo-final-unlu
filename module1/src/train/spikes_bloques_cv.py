"""Experimento G2 (CV-only, exploratorio, §14bis): detector multietiqueta de
spikes por BLOQUE tarifario (Pico / Resto / Valle).

NO toca hold-out; mismas configs congeladas de §9/§12; misma disciplina que
F/G. No es una clasificación 3-clases: son 3 binarios independientes, porque
el 57,6% de los días con spike tocan 2-3 bloques y Valle domina apenas 26
días (3,8%).

Targets por día D (emisión ~03:00): y_pico / y_resto / y_valle = 1 si D tuvo
>=1 hora Spike (label p95 rolling §3) en ese bloque.

Bloques (Res. 55/93 y 161/2008, invierno; sin DST desde 2009):
- Pico:  18-23 h (horas 18..22)
- Resto: 5-18 h  (horas 5..17)
- Valle: 23-5 h  (horas 23, 0..4)

Features: set de G + lags de presencia de bloque (pico_ayer, resto_ayer,
valle_ayer). Modelos por bloque: logit + RF. Baselines por bloque: base rate
+ persist "ayer >=1 spike en el bloque". Métrica primaria PR-AUC OOF;
secundaria P/R/F1 al umbral congelado (máx recall s.t. P >= 0.40, fallback
mejor F1). Baselines y modelos se evalúan sobre las MISMAS filas OOF.

python -m module1.src.train.spikes_bloques_cv
"""
from __future__ import annotations

import json
import sys
from datetime import date

import numpy as np
import pandas as pd
from sklearn.model_selection import TimeSeriesSplit

from module1.src.train.entrenar import ART, construir_frame
from module1.src.train.spikes_binario import P_OBJETIVO, SPIKE, TRAIN_HASTA
from module1.src.train.spikes_dia_cv import (construir_dataset_dia,
                                             estructuras_dia, leer_pr)

BLOQUES = ["pico", "resto", "valle"]

# Set de G (con temps de D-1 por H2: la máxima de D no se conoce a las 03:00)
# + 3 lags de presencia de bloque
FEATS_N = ["spikes_ayer", "spikes_tarde_ayer", "spikes_7d",
           "cm_max_ayer_rel", "cm_tarde_ayer_rel", "dem_prev_max",
           "temp_gba_max_ayer", "temp_cba_max_ayer", "temp_ros_max_ayer"]
FEATS_C = ["dow", "mes", "feriado", "es_fin_de_semana"]
FEATS_B = ["pico_ayer", "resto_ayer", "valle_ayer"]


def bloque_de(hora: pd.Series) -> pd.Series:
    """Bloques tarifarios oficiales del MEM (invierno, sin DST desde 2009)."""
    b = pd.Series("resto", index=hora.index, dtype="object")
    b[(hora >= 18) & (hora < 23)] = "pico"
    b[(hora >= 23) | (hora < 5)] = "valle"
    return b


def construir_dataset_bloques(base: pd.DataFrame) -> pd.DataFrame:
    """Extiende la agregación diaria de G con los 3 targets por bloque y sus
    lags de presencia (0/1 del día previo)."""
    dia = construir_dataset_dia(base)

    fecha = base["timestamp"].dt.date
    es_spike = (base["banda"] == SPIKE).to_numpy()
    bloque = bloque_de(base["timestamp"].dt.hour).to_numpy()

    tab = (pd.DataFrame({"fecha": fecha.to_numpy(), "bloque": bloque,
                         "spike": es_spike})
           .query("spike == True")
           .groupby(["fecha", "bloque"]).size().unstack(fill_value=0))
    # calendario diario completo: los días sin spike valen 0 y el shift(1) es
    # por día de calendario, no por "día anterior con spike"
    todos = pd.Index(sorted(fecha.unique()), name="fecha")
    tab = tab.reindex(todos, fill_value=0).reindex(columns=BLOQUES, fill_value=0)
    pres = (tab > 0).astype(int)

    pres = pres.reset_index()
    for b in BLOQUES:
        pres[f"{b}_ayer"] = pres[b].shift(1)

    dia = dia.merge(pres, on="fecha", how="left")
    dia = dia.rename(columns={b: f"y_{b}" for b in BLOQUES})
    for b in BLOQUES:
        dia[f"y_{b}"] = dia[f"y_{b}"].fillna(0).astype(int)
    return dia


def main() -> None:
    sin_valle = "--sin-valle" in sys.argv
    bloques = ["pico", "resto"] if sin_valle else BLOQUES
    feats_b = ["pico_ayer", "resto_ayer"] if sin_valle else FEATS_B

    base = construir_frame(TRAIN_HASTA.date())
    dia = construir_dataset_bloques(base)
    dia = dia[dia["fecha"] <= date(2026, 6, 30)].reset_index(drop=True)

    cols_full = FEATS_N + FEATS_C + feats_b
    y_cols = [f"y_{b}" for b in bloques]
    mask = dia[cols_full].notna().all(axis=1) & dia[y_cols].notna().all(axis=1)
    D = dia[mask].reset_index(drop=True)
    etiqueta = "G2b (sin valle)" if sin_valle else "G2"
    print(f"== {etiqueta}: dataset dia n={len(D)} ({D['fecha'].min()} -> {D['fecha'].max()})")

    folds = list(TimeSeriesSplit(5).split(np.arange(len(D))))
    feats_num = FEATS_N + feats_b
    out = {
        "marco": "dia-por-bloque (emision 03:00, pronostica D)",
        "variante": "sin_valle" if sin_valle else "con_valle",
        "p_objetivo": P_OBJETIVO,
        "bloques_def": {"pico": "18-23 h", "resto": "5-18 h", "valle": "23-5 h"},
        "features_bloque": feats_b,
        "n_dias": int(len(D)),
        "bloques": {},
    }

    for b in bloques:
        y = D[f"y_{b}"].astype(int)
        # OOF por modelo (mismas filas/ folds)
        oofs = {}
        for nombre in ("logit", "rf"):
            oof = np.full(len(y), np.nan)
            for a, te in folds:
                est = estructuras_dia(feats_num, FEATS_C)[nombre]
                est.fit(D.iloc[a][cols_full], y.iloc[a])
                oof[te] = est.predict_proba(D.iloc[te][cols_full])[:, 1]
            oofs[nombre] = oof
        cob = ~np.isnan(oofs["logit"])
        yv = y.to_numpy()[cob]

        res = {
            "n_dias_oof": int(cob.sum()),
            "dias_positivos_oof": int(yv.sum()),
            "prevalencia_oof": round(float(yv.mean()), 4),
            "referencias": {}, "modelos": {},
        }

        print(f"\n-- bloque {b}: positivos {int(y.sum())}/{len(y)} "
              f"({y.mean()*100:.1f}%) | OOF n={int(cob.sum())}")
        for nombre, score in [
            ("NB_base_rate", np.full(len(y), y.mean())),
            (f"NB_persist_{b}_ayer", D[f"{b}_ayer"].astype(float).to_numpy()),
        ]:
            r = leer_pr(yv, score[cob])
            r["regla"] = "regla fija, sin umbral"
            res["referencias"][nombre] = r
            print(f"   {nombre:22s} AUC={r['pr_auc']:.4f} P={r['precision']:.3f} "
                  f"R={r['recall']:.3f} F1={r['f1']:.3f}")

        for nombre, oof in oofs.items():
            r = leer_pr(yv, oof[cob])
            r["regla"] += " (umbral OOF)"
            res["modelos"][nombre] = r
            print(f"   {nombre:22s} AUC={r['pr_auc']:.4f} P={r['precision']:.3f} "
                  f"R={r['recall']:.3f} F1={r['f1']:.3f} umbral={r['umbral']:.3f}")

        base_persist = res["referencias"][f"NB_persist_{b}_ayer"]["pr_auc"]
        res["delta_logit_vs_persist"] = round(res["modelos"]["logit"]["pr_auc"] - base_persist, 4)
        res["delta_rf_vs_persist"] = round(res["modelos"]["rf"]["pr_auc"] - base_persist, 4)
        print(f"   delta vs persist: logit {res['delta_logit_vs_persist']:+.4f} "
              f"| rf {res['delta_rf_vs_persist']:+.4f}")
        out["bloques"][b] = res

    ART.mkdir(parents=True, exist_ok=True)
    sufijo = "_sinvalle" if sin_valle else ""
    ruta = ART / f"faseG2_spikes_bloques{sufijo}_cv.json"
    ruta.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nartefacto: {ruta}")


if __name__ == "__main__":
    main()
