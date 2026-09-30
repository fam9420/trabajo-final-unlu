"""Congela los umbrales de bandas (task 2.4) en module1/config/thresholds.json.

Los cuantiles exactos de referencia se computan SOLO sobre el período de
entrenamiento (excluye hold-out de los últimos 3 meses). El esquema primario
de bandas es rolling ex-ante (la regla), y se guarda además la referencia
global de train para lectura absoluta.

python -m module1.src.features.freeze_thresholds
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pandas as pd

from module1.src.features.labels import aplicar_bandas_rolling

DS = Path("data/processed/m1_dataset.parquet")
CFG = Path("module1/config")
HOLDOUT_DESDE = pd.Timestamp("2026-07-01")


def main() -> None:
    df = pd.read_parquet(DS)
    train = df[df.timestamp < HOLDOUT_DESDE]
    c = train["costo_marginal_ars_mwh"]

    global_ref = {
        "p33": round(c.quantile(0.33)),
        "p67": round(c.quantile(0.67)),
        "p95": round(c.quantile(0.95)),
        "p99": round(c.quantile(0.99)),
    }

    regla = {
        "esquema_primario": "rolling_ex_ante",
        "ventana_h": 720,
        "min_periodos": 168,
        "qs": [0.33, 0.67, 0.95],
        "clases": ["Bajo", "Medio", "Alto", "Spike"],
        "criterio_spike": "p95 rolling (>=5% de casos en train; p99 descartado por escasez)",
    }

    # chequeo del esquema primario sobre TODO dataset (solo para el resumen)
    banda = aplicar_bandas_rolling(df)
    dist = banda.value_counts(normalize=True).round(4).to_dict()

    balance_train = df.loc[df.timestamp < HOLDOUT_DESDE].pipe(aplicar_bandas_rolling).value_counts(normalize=True).round(4).to_dict()
    niveles_frecuencia = banda[
        (df.timestamp >= pd.Timestamp("2025-07-01")) & (df.timestamp < HOLDOUT_DESDE)
    ].value_counts(normalize=True).round(4).to_dict()

    CFG.mkdir(parents=True, exist_ok=True)
    out = {
        **regla,
        "global_ref_train": global_ref,
        "periodo_calculo": f"{train.timestamp.min().date()} -> {train.timestamp.max().date()}",
        "holdout": f"{HOLDOUT_DESDE.date()} -> 2026-09-29",
        "calculado": str(date.today()),
        "balance_train_global": balance_train,
        "balance_ult12m_global": niveles_frecuencia,
    }
    (CFG / "thresholds.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
