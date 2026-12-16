"""Fase 4.1 — Hold-out honesto del detector (G + G2b). Preregistro: §17 decisiones-m1.md.

UN solo disparo. Config congelada (total=RF, pico=RF, resto=logit), umbrales OOF
congelados (total 0.227, pico 0.3173, resto 0.4271). Métrica primaria PR-AUC;
secundaria P/R/F1 al umbral congelado + conteos; baselines persistencia y base rate.

No se re-entrena ni se re-ajustan umbrales con el hold-out.

python -m module1.src.train.holdout_detector
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import (average_precision_score, f1_score,
                             precision_score, recall_score)

from module1.src.train.entrenar import construir_frame
from module1.src.train.spikes_bloques_cv import (FEATS_C, FEATS_N,
                                                 construir_dataset_bloques)
from module1.src.train.spikes_dia_cv import estructuras_dia

OUT = Path("model/artifacts")
HOLDOUT_DESDE = date(2026, 7, 1)
TRAIN_HASTA = date(2026, 6, 30)
FEATS_B = ["pico_ayer", "resto_ayer"]
FEATS_NUM = FEATS_N + FEATS_B
COLS = FEATS_NUM + FEATS_C
CHOICE = {"total": "rf", "pico": "rf", "resto": "logit"}
THR = {"total": 0.227, "pico": 0.3173, "resto": 0.4271}
TARGET_COL = {"total": "y_dia", "pico": "y_pico", "resto": "y_resto"}


def _prf(y: np.ndarray, yhat: np.ndarray) -> dict:
    tp = int(((y == 1) & (yhat == 1)).sum())
    fp = int(((y == 0) & (yhat == 1)).sum())
    fn = int(((y == 1) & (yhat == 0)).sum())
    return {
        "precision": round(float(precision_score(y, yhat, zero_division=0)), 4),
        "recall": round(float(recall_score(y, yhat, zero_division=0)), 4),
        "f1": round(float(f1_score(y, yhat, zero_division=0)), 4),
        "tp": tp, "fp": fp, "fn": fn,
    }


def main() -> None:
    base = construir_frame(date(2026, 9, 29))
    dia = construir_dataset_bloques(base)
    dia = dia[(dia["fecha"] >= date(2019, 10, 1)) & (dia["fecha"] <= date(2026, 9, 29))]
    tr = dia[(dia["fecha"] <= TRAIN_HASTA)]
    ho = dia[(dia["fecha"] >= HOLDOUT_DESDE)]
    print(f"== train dias={len(tr)} | holdout dias={len(ho)} "
          f"({ho['fecha'].min()} -> {ho['fecha'].max()})")

    out = {
        "holdout": "2026-07-01 -> 2026-09-29 (invierno)",
        "preregistro": "docs/decisiones-m1.md §17",
        "choices": CHOICE,
        "thresholds": THR,
        "targets": {},
    }

    for t, col in TARGET_COL.items():
        trm = tr[COLS].notna().all(axis=1) & tr[col].notna()
        hom = ho[COLS].notna().all(axis=1) & ho[col].notna()
        Dtr, Dho = tr[trm], ho[hom]
        y = Dho[col].to_numpy().astype(int)

        est = estructuras_dia(FEATS_NUM, FEATS_C)[CHOICE[t]]
        est.fit(Dtr[COLS], Dtr[col].astype(int))
        proba = est.predict_proba(Dho[COLS])[:, 1]
        yhat = (proba >= THR[t]).astype(int)

        model = {
            "pr_auc": round(float(average_precision_score(y, proba)), 4),
            **_prf(y, yhat),
            "n": int(len(y)), "positivos": int(y.sum()),
            "freq_predicha": round(float(yhat.mean()), 4),
        }

        persist = (
            (Dho["spikes_ayer"] >= 1).to_numpy().astype(int)
            if t == "total"
            else Dho[f"{t}_ayer"].to_numpy().astype(int)
        )
        baseline_persist = {
            "pr_auc": round(float(average_precision_score(y, persist)), 4),
            **_prf(y, persist),
            "n": int(len(y)), "positivos": int(y.sum()),
        }
        always = np.ones(len(y), dtype=int)
        baseline_base = {
            "prevalencia": round(float(y.mean()), 4),
            **_prf(y, always),
            "n": int(len(y)), "positivos": int(y.sum()),
        }

        out["targets"][t] = {
            "estimador": CHOICE[t],
            "umbral_congelado": THR[t],
            "n_train": int(len(Dtr)), "positivos_train": int(Dtr[col].sum()),
            "modelo": model,
            "baseline_persistencia": baseline_persist,
            "baseline_base_rate": baseline_base,
        }

        print(f"\n-- {t} ({CHOICE[t]}) | holdout n={model['n']} pos={model['positivos']} "
              f"({model['positivos']/max(model['n'],1)*100:.1f}%)")
        print(f"   modelo     AUC={model['pr_auc']:.4f} P={model['precision']:.3f} "
              f"R={model['recall']:.3f} F1={model['f1']:.3f} freq_pred={model['freq_predicha']:.3f}")
        print(f"   persist    AUC={baseline_persist['pr_auc']:.4f} P={baseline_persist['precision']:.3f} "
              f"R={baseline_persist['recall']:.3f} F1={baseline_persist['f1']:.3f}")
        print(f"   base rate  prev={baseline_base['prevalencia']:.3f} "
              f"P={baseline_base['precision']:.3f} R={baseline_base['recall']:.3f}")

    OUT.mkdir(parents=True, exist_ok=True)
    ruta = OUT / "holdout_detector.json"
    ruta.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nartefacto: {ruta}")


if __name__ == "__main__":
    main()
