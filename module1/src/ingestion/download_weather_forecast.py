"""Descarga temperatura de pronóstico archivado de Open-Meteo (forecast-as-issued).

Fuente: historical-forecast-api (lo que se pronosticaba ese día para ese día).
Con esto el feature de clima deja de tener train-serve skew. Merge incremental
sobre el parquet canonico. Ejecutar:
python -m module1.src.ingestion.download_weather_forecast [desde_iso] [hasta_iso]
  default: 2019-10-01 -> hoy.
"""
from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from common.weather.open_meteo import VAR_TEMP, ZONAS_DEMANDA, fetch_hourly_series

OUT = Path("data/raw/weather")
CANONICO = OUT / "temp_zonas_demanda_fc.parquet"


def main() -> None:
    desde = date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else date(2019, 10, 1)
    hasta = date.fromisoformat(sys.argv[2]) if len(sys.argv) > 2 else date.today()
    print(f"Open-Meteo FORECAST: {desde} -> {hasta}, puntos={list(ZONAS_DEMANDA)}, var={VAR_TEMP}")

    df = fetch_hourly_series(ZONAS_DEMANDA, [VAR_TEMP], desde, hasta, fuente="forecast")

    ren = {f"{z}_{VAR_TEMP}": f"temp_{z}_c" for z in ZONAS_DEMANDA}
    df = df.rename(columns=ren)

    OUT.mkdir(parents=True, exist_ok=True)
    if CANONICO.exists():
        previo = pd.read_parquet(CANONICO)
        df = (pd.concat([previo, df], ignore_index=True)
              .drop_duplicates(subset=["timestamp"], keep="last")
              .sort_values("timestamp")
              .reset_index(drop=True))
    df.to_parquet(CANONICO, index=False)

    cols = [c for c in df.columns if c.startswith("temp_")]
    print(f"rows={len(df)} rango={df.timestamp.min()} -> {df.timestamp.max()}")
    for c in cols:
        print(f"  {c}: min={df[c].min():.1f} max={df[c].max():.1f} nulos={df[c].isna().sum()}")


if __name__ == "__main__":
    main()
