"""Etiquetado de bandas del CM.

Decisión (2.4, docs/decisiones-m1.md):
- Esquema primario: **rolling ex-ante** — la banda de la hora t se define contra
  cuantiles de la ventana de 30 días (720 h) TERMINANDO en t-1, todo dato
  disponible al momento de predecir. Robusto ante inflación/cambio de régimen
  (el nivel mensual del CM se multiplicó x4-5 en 2026), computable en
  operación para etiquetar el presente con su ventana previa.
- Esquema de referencia (global): terciles + spike p95 sobre train — lectura
  absoluta; sufre deriva con el nivel económico (documentado como limitación).

Clases: Bajo (<= q33), Medio (q33..q67], Alto (> q67 y < spike), Spike (>= spike).
"""
from __future__ import annotations

import pandas as pd

SPIKE = "Spike"


def aplicar_bandas_rolling(
    df: pd.DataFrame,
    ventana_h: int = 720,
    qs: tuple[float, float, float] = (0.33, 0.67, 0.95),
    min_periodos: int = 168,
    col_target: str = "costo_marginal_ars_mwh",
) -> pd.Series:
    """Banda de cada hora contra cuantiles de la ventana previa (ex-ante)."""
    cm = df[col_target]
    q33 = cm.shift(1).rolling(ventana_h, min_periods=min_periodos).quantile(qs[0])
    q67 = cm.shift(1).rolling(ventana_h, min_periods=min_periodos).quantile(qs[1])
    spike = cm.shift(1).rolling(ventana_h, min_periods=min_periodos).quantile(qs[2])

    banda = pd.Series("Medio", index=df.index, dtype="object")
    banda[cm > q67] = "Alto"
    banda[cm <= q33] = "Bajo"
    banda[cm >= spike] = SPIKE
    return banda


def aplicar_bandas_global(
    df: pd.DataFrame, th: dict, col_target: str = "costo_marginal_ars_mwh"
) -> pd.Series:
    cm = df[col_target]
    banda = pd.Series("Medio", index=df.index, dtype="object")
    banda[cm > th["p67"]] = "Alto"
    banda[cm <= th["p33"]] = "Bajo"
    banda[cm >= th["spike"]] = SPIKE
    return banda
