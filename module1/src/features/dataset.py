"""Construcción del dataset M1: target (CM MERCADO) + features del spec.

Marco temporal (ver docs/decisiones-m1.md §2bis, evidencia en notas-fuentes):
**emisión a las ~03:00 del día operativo D, prediciendo las 24 horas de D**
(horizonte 0-21 h), con datos publicados: CM hasta D-1 23:00 (publica ~02:00-03:00
de D) y PD del día D (publica ~02:13 de D).

Reglas anti-leakage derivadas del marco (todo disponible a las 03:00 de D):
- CM rezagado t-24 / t-168 (misma hora del día anterior = último publicado)
- demanda_prevista de la MISMA hora (programación diaria de D, publica 02:13;
  caveat: el valor archivado puede ser la última reprogramación del día)
- demanda real SOLO rezagada (t-24; media móvil 168 h terminando en t-24)
- calendario con feriados AR (lib holidays)
- temperaturas de zonas de demanda (nivel t; ERA5 reanalysis en entrenamiento,
  forecast en operación -- mismas columnas, ver decisiones-m1.md)

Rezagos relativos (RF no extrapola; hold-out 2026 está por encima del rango
de entrenamiento): cm_lag*_rel contra la mediana rolling 720 h que TERMINA en
t-24 (todo publicado), y banda_lag24 (banda de t-24 según su propia ventana).
Absolutos mantenidos para comparación en el reporte.

Gaps: interpolación lineal solo en huecos <= 3 h; el día corrupto 2025-11-10
queda NaN y esas filas se descartan.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

import holidays as holidays_ar
import pandas as pd

from module1.src.features.labels import aplicar_bandas_rolling

RAW_CM = Path("data/raw/cammesa")
RAW_WX = Path("data/raw/weather")


def cargar_y_alinear(desde: date | None = None, hasta: date | None = None) -> pd.DataFrame:
    """Merge horario: CM MERCADO (target), demanda SADI, temperaturas 3 zonas."""
    cm = pd.read_parquet(RAW_CM / "costo_marginal_operado.parquet")
    dem = pd.read_parquet(RAW_CM / "demanda_sadi_horaria.parquet")
    wx = pd.read_parquet(RAW_WX / "temp_zonas_demanda.parquet")

    cm = cm[cm.area == "MERCADO"][["timestamp", "costo_marginal_ars_mwh"]]
    base = (
        cm.merge(dem.drop(columns=["version"]), on="timestamp", how="outer")
        .merge(wx, on="timestamp", how="outer")
        .sort_values("timestamp")
        .reset_index(drop=True)
    )

    idx = pd.date_range(base.timestamp.min(), base.timestamp.max(), freq="h")
    base = base.set_index("timestamp").reindex(idx)
    base.index.name = "timestamp"

    # saneo de valores físicamente implausibles (hallados al extender a 2019):
    # 2 registros de demanda ~16,8 GW (2020-08-10, 2021-10-08) y 551 h de demanda
    # real = 0 (patrón sistemático 2019-2022, SADI entero con demanda 0 es
    # imposible) + 120 h de prevista = 0 -> NaN. CM = 0 SI es legítimo (hora con
    # unidad no térmica marginal) y se conserva.
    plausible = {
        "demanda_real_mw": (0, 50_000),
        "demanda_prevista_mw": (0, 50_000),
        "temp_gba_c": (-15, 50),
        "temp_cba_c": (-15, 50),
        "temp_ros_c": (-15, 50),
    }
    for c, (lo, hi) in plausible.items():
        base.loc[(base[c] <= lo) | (base[c] > hi), c] = pd.NA

    # interpolación solo en huecos cortos: limit=3 evita "rellenar" días corruptos
    base["costo_marginal_ars_mwh"] = base["costo_marginal_ars_mwh"].interpolate("time", limit=3)
    for c in ("demanda_real_mw", "demanda_prevista_mw", "temp_gba_c", "temp_cba_c", "temp_ros_c"):
        base[c] = base[c].interpolate("time", limit=3)

    if desde is not None:
        base = base[base.index >= pd.Timestamp(desde)]
    if hasta is not None:
        base = base[base.index <= pd.Timestamp(f"{hasta} 23:59:59")]
    return base.reset_index()


def add_calendario(df: pd.DataFrame) -> pd.DataFrame:
    """hora, dow, mes, es_fin_de_semana, feriado (calendario AR nacional)."""
    ts = df["timestamp"]
    feriados = holidays_ar.country_holidays("AR", years=range(ts.dt.year.min(), ts.dt.year.max() + 2))
    df = df.assign(
        hora=ts.dt.hour,
        dia_semana=ts.dt.dayofweek,  # 0=lunes
        mes=ts.dt.month,
        es_fin_de_semana=(ts.dt.dayofweek >= 5).astype("int8"),
        feriado=ts.dt.date.map(lambda d: int(d in feriados)).astype("int8"),
    )
    return df


def add_lags(df: pd.DataFrame) -> pd.DataFrame:
    """Lags del spec (Weron/Lago) + relativos, todos publicados a las 03:00 de D."""
    cm = df["costo_marginal_ars_mwh"]
    dem = df["demanda_real_mw"]
    # mediana del régimen previo: ventana 720 h TERMINANDO en t-24 (último publicado)
    mediana_previa = cm.shift(24).rolling(720, min_periods=168).median().replace(0, pd.NA)
    banda = aplicar_bandas_rolling(df)  # etiqueta de cada hora (feature: la de t-24)
    df = df.assign(
        cm_lag24=cm.shift(24),
        cm_lag168=cm.shift(168),
        dem_real_lag24=dem.shift(24),
        dem_real_media168=dem.shift(24).rolling(168, min_periods=72).mean(),
        cm_lag24_rel=cm.shift(24) / mediana_previa,
        cm_lag168_rel=cm.shift(168) / mediana_previa,
        banda_lag24=banda.shift(24),
    )
    return df


FEATURES_BASE = [
    # calendario
    "hora", "dia_semana", "mes", "es_fin_de_semana", "feriado",
    # demanda (programada del día D + rezagadas publicadas)
    "demanda_prevista_mw", "dem_real_lag24", "dem_real_media168",
    # CM rezagado: relativos (primarios, misma escala que el target) y absolutos (referencia)
    "cm_lag24_rel", "cm_lag168_rel", "banda_lag24",
    "cm_lag24", "cm_lag168",
    # clima zonas de demanda
    "temp_gba_c", "temp_cba_c", "temp_ros_c",
]
TARGET = "costo_marginal_ars_mwh"


def construir(desde: date | None = None, hasta: date | None = None) -> tuple[pd.DataFrame, list[str]]:
    """Dataset horario alineado con features; drop filas sin target/feature ex-ante."""
    df = cargar_y_alinear(desde, hasta)
    df = add_calendario(df)
    df = add_lags(df)
    cols_necesarias = [TARGET, "demanda_prevista_mw", *FEATURES_BASE]
    df = df.dropna(subset=cols_necesarias).reset_index(drop=True)
    return df[["timestamp", TARGET, *FEATURES_BASE]], list(FEATURES_BASE)
