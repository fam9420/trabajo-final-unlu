"""Confirmación en hold-out FRESCO de Octubre 2026 para los candidatos CV-only:
G (día), G2 (bloque, con valle) y G2b (bloque, sin valle).

Prerregistro (escrito ANTES de mirar Octubre):
- Entrenamiento con train hasta `TRAIN_HASTA` (2026-06-30, coincidente con la
  CV congelada; alternativa 2026-09-29 para sumar jul-sep como entrenamiento).
- Umbrales **congelados** reusados de la CV OOF (faseG_spikes_dia_cv.json /
  faseG2_spikes_bloques_cv.json / faseG2_spikes_bloques_sinvalle_cv.json).
  NO se re-tunea sobre Octubre.
- Baselines de Octubre: base-rate (predecir siempre positivo) y persistencia
  "ayer" (>=1 y >=6 spikes para G; >=1 spike en el bloque para G2/G2b).
- Un solo disparo sobre Octubre 2026. El hold-out jul-sep (usado por E) queda
  intacto: no se entrena ni se evalúa sobre él.

Salida: PR-AUC + P/R/F1 al umbral congelado + conteos, para G, G2 y G2b.
Artefacto: module1/artifacts/spikes_holdout_octubre.json

Requiere datos de Octubre 2026 (y del 30/09 para los lags de "ayer") ya
descargados con:
  python -m module1.src.ingestion.download_raw 2026-09-30 2026-10-31
  python -m module1.src.ingestion.download_weather 2026-09-30 2026-10-31

python -m module1.src.train.spikes_holdout_oct
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

from module1.src.train.entrenar import ART, construir_frame
from module1.src.train.spikes_dia_cv import construir_dataset_dia, estructuras_dia
from module1.src.train.spikes_bloques_cv import (
    BLOQUES,
    FEATS_B,
    FEATS_C,
    FEATS_N,
    construir_dataset_bloques,
)

TRAIN_HASTA = date(2026, 6, 30)   # coincidente con la CV congelada; alternativa: date(2026, 9, 29)
OCT_DESDE = date(2026, 10, 1)
OCT_HASTA = date(2026, 10, 31)


def metricas(y: np.ndarray, proba: np.ndarray, umbral: float, regla: str) -> dict:
    """PR-AUC (libre de umbral) + P/R/F1 al umbral dado + conteos."""
    y = np.asarray(y, dtype=int)
    proba = np.asarray(proba, dtype=float)
    pr_auc = round(float(average_precision_score(y, proba)), 4)
    yhat = (proba >= umbral).astype(int)
    tp = int(((yhat == 1) & (y == 1)).sum())
    fp = int(((yhat == 1) & (y == 0)).sum())
    fn = int(((yhat == 0) & (y == 1)).sum())
    prec = tp / (tp + fp) if tp + fp else None
    rec = tp / (tp + fn) if tp + fn else None
    f1 = (2 * prec * rec / (prec + rec)) if (prec and rec and (prec + rec)) else None
    return {
        "regla": regla,
        "pr_auc": pr_auc,
        "precision": None if prec is None else round(prec, 4),
        "recall": None if rec is None else round(rec, 4),
        "f1": None if f1 is None else round(f1, 4),
        "conteos": {"TP": tp, "FP": fp, "FN": fn,
                    "alarmas": int(yhat.sum()), "spikes_reales": int(y.sum())},
    }


def base_rate(y: np.ndarray) -> dict:
    """Baseline 'predecir siempre positivo': P=prevalencia, R=1.0, AP=prevalencia."""
    y = np.asarray(y, dtype=int)
    return metricas(y, np.full(len(y), float(y.mean())), 0.0, "base rate (siempre alarma)")


def _fila(nombre: str, m: dict) -> dict:
    return {
        "detector": nombre, "PR-AUC": m["pr_auc"], "precisión": m["precision"],
        "recall": m["recall"], "F1": m["f1"],
        "alarmas": m["conteos"]["alarmas"], "spikes": m["conteos"]["spikes_reales"],
    }


def evaluar_g(dia: pd.DataFrame, umb: dict[str, float]) -> dict:
    """G: clasificador de DÍA (¿habrá >=1 spike mañana?)."""
    cols = FEATS_N + FEATS_C
    tr = dia[(dia["fecha"] <= TRAIN_HASTA)][cols + ["y_dia"]].dropna()
    oc = dia[(dia["fecha"] >= OCT_DESDE) & (dia["fecha"] <= OCT_HASTA)][cols + ["y_dia"]].dropna()
    y = oc["y_dia"].astype(int).to_numpy()

    res: dict = {
        "n_dias_oct": int(len(oc)),
        "dias_spike_oct": int(y.sum()),
        "prevalencia_oct": round(float(y.mean()), 4),
        "referencias": {}, "modelos": {},
    }
    res["referencias"]["NB_base_rate"] = base_rate(y)
    res["referencias"]["NB_persist_ayer>=1"] = metricas(
        y, (oc["spikes_ayer"] >= 1).astype(float).to_numpy(), 0.5, "ayer >=1 spike")
    res["referencias"]["NB_persist_ayer>=6"] = metricas(
        y, (oc["spikes_ayer"] >= 6).astype(float).to_numpy(), 0.5, "ayer >=6 spikes")

    for nombre in ("logit", "rf"):
        est = estructuras_dia(FEATS_N, FEATS_C)[nombre]
        est.fit(tr[cols], tr["y_dia"].astype(int))
        proba = est.predict_proba(oc[cols])[:, 1]
        res["modelos"][nombre] = metricas(
            y, proba, umb[nombre], f"umbral congelado OOF ({umb[nombre]})")
    return res


def evaluar_bloques(blo: pd.DataFrame, bloques: list[str], feats_b: list[str],
                    umb: dict[str, dict[str, float]]) -> dict:
    """G2 / G2b: un binario independiente por bloque tarifario."""
    cols = FEATS_N + FEATS_C + feats_b
    y_cols = [f"y_{b}" for b in bloques]
    tr = blo[(blo["fecha"] <= TRAIN_HASTA)][cols + y_cols].dropna()
    oc = blo[(blo["fecha"] >= OCT_DESDE) & (blo["fecha"] <= OCT_HASTA)][cols + y_cols].dropna()

    out: dict = {"n_dias_oct": int(len(oc)), "bloques": {}}
    for b in bloques:
        y = oc[f"y_{b}"].astype(int).to_numpy()
        bloque = {
            "positivos_oct": int(y.sum()),
            "prevalencia_oct": round(float(y.mean()), 4),
            "referencias": {}, "modelos": {},
        }
        bloque["referencias"]["NB_base_rate"] = base_rate(y)
        bloque["referencias"][f"NB_persist_{b}_ayer"] = metricas(
            y, oc[f"{b}_ayer"].astype(float).to_numpy(), 0.5, f"ayer >=1 spike en {b}")
        for nombre in ("logit", "rf"):
            est = estructuras_dia(FEATS_N + feats_b, FEATS_C)[nombre]
            est.fit(tr[cols], tr[f"y_{b}"].astype(int))
            proba = est.predict_proba(oc[cols])[:, 1]
            bloque["modelos"][nombre] = metricas(
                y, proba, umb[b][nombre], f"umbral congelado OOF ({umb[b][nombre]})")
        base_p = bloque["referencias"][f"NB_persist_{b}_ayer"]["pr_auc"]
        bloque["delta_logit_vs_persist"] = round(bloque["modelos"]["logit"]["pr_auc"] - base_p, 4)
        bloque["delta_rf_vs_persist"] = round(bloque["modelos"]["rf"]["pr_auc"] - base_p, 4)
        out["bloques"][b] = bloque
    return out


def _print_g(res: dict) -> None:
    print(f"  días Oct={res['n_dias_oct']} | con spike={res['dias_spike_oct']} "
          f"({res['prevalencia_oct']*100:.1f}%)")
    filas = []
    for nombre, m in {**res["referencias"], **res["modelos"]}.items():
        filas.append(_fila(nombre, m))
    print(pd.DataFrame(filas).set_index("detector").to_string())


def _print_bloques(res: dict) -> None:
    print(f"  días Oct={res['n_dias_oct']}")
    for b, bl in res["bloques"].items():
        print(f"  -- bloque {b}: positivos={bl['positivos_oct']} "
              f"({bl['prevalencia_oct']*100:.1f}%) | "
              f"delta vs persist: logit {bl['delta_logit_vs_persist']:+.4f} / rf {bl['delta_rf_vs_persist']:+.4f}")
        filas = []
        for nombre, m in {**bl["referencias"], **bl["modelos"]}.items():
            filas.append(_fila(nombre, m))
        print(pd.DataFrame(filas).set_index("detector").to_string())
        print()


def main() -> None:
    base = construir_frame(OCT_HASTA)
    oct_horas = int((base["timestamp"].dt.date >= OCT_DESDE).sum())
    if oct_horas == 0:
        raise SystemExit(
            "No hay datos de Octubre 2026 en data/raw/. Ejecutá primero:\n"
            "  python -m module1.src.ingestion.download_raw 2026-09-30 2026-10-31\n"
            "  python -m module1.src.ingestion.download_weather 2026-09-30 2026-10-31")
    print(f"Horas de Octubre en el frame: {oct_horas} | train hasta {TRAIN_HASTA}")

    g = json.loads((ART / "faseG_spikes_dia_cv.json").read_text(encoding="utf-8"))
    g2 = json.loads((ART / "faseG2_spikes_bloques_cv.json").read_text(encoding="utf-8"))
    g2b = json.loads((ART / "faseG2_spikes_bloques_sinvalle_cv.json").read_text(encoding="utf-8"))
    umb_g = {m: g["modelos"][m]["umbral"] for m in ("logit", "rf")}
    umb_g2 = {b: {m: g2["bloques"][b]["modelos"][m]["umbral"] for m in ("logit", "rf")}
              for b in BLOQUES}
    umb_g2b = {b: {m: g2b["bloques"][b]["modelos"][m]["umbral"] for m in ("logit", "rf")}
               for b in ("pico", "resto")}

    dia = construir_dataset_dia(base)
    blo = construir_dataset_bloques(base)

    print("\n===== G — detector de DÍA (¿habrá >=1 spike mañana?) =====")
    res_g = evaluar_g(dia, umb_g)
    _print_g(res_g)

    print("\n===== G2 — detector por BLOQUE (con valle) =====")
    res_g2 = evaluar_bloques(blo, list(BLOQUES), FEATS_B, umb_g2)
    _print_bloques(res_g2)

    print("\n===== G2b — detector por BLOQUE (sin valle) =====")
    res_g2b = evaluar_bloques(blo, ["pico", "resto"], ["pico_ayer", "resto_ayer"], umb_g2b)
    _print_bloques(res_g2b)

    out = {
        "preregistro": "reusa umbrales congelados de la CV OOF; un solo disparo sobre Octubre 2026",
        "train_hasta": str(TRAIN_HASTA),
        "holdout": f"{OCT_DESDE} -> {OCT_HASTA} (fresco, nunca tocado)",
        "g": res_g,
        "g2": res_g2,
        "g2b": res_g2b,
    }
    ruta = ART / "spikes_holdout_octubre.json"
    ruta.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nartefacto: {ruta}")


if __name__ == "__main__":
    main()
