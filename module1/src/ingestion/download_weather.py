"""Descarga temperatura de zonas de demanda (M1) -> parquet (task 1.3).

Series en hora local America/Argentina/Buenos_Aires, con merge incremental
(dedupe por timestamp). Ejecutar:
python -m module1.src.ingestion.download_weather [desde_iso] [hasta_iso]
  default: 2024-10-01 -> hoy.
"""
from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from common.weather.open_meteo import VAR_TEMP, ZONAS_DEMANDA, fetch_hourly_series

OUT = Path("data/raw/weather")


def main() -> None:
    desde = date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else date(2024, 10, 1)
    hasta = date.fromisoformat(sys.argv[2]) if len(sys.argv) > 2 else date.today()
    print(f"Open-Meteo: {desde} -> {hasta}, puntos={list(ZONAS_DEMANDA)}, var={VAR_TEMP}")

    df = fetch_hourly_series(ZONAS_DEMANDA, [VAR_TEMP], desde, hasta)

    ren = {f"{z}_{VAR_TEMP}": f"temp_{z}_c" for z in ZONAS_DEMANDA}
    df = df.rename(columns=ren)

    OUT.mkdir(parents=True, exist_ok=True)
    canonico = OUT / "temp_zonas_demanda.parquet"
    if canonico.exists():
        previo = pd.read_parquet(canonico)
        df = (pd.concat([previo, df], ignore_index=True)
              .drop_duplicates(subset=["timestamp"], keep="last")
              .sort_values("timestamp")
              .reset_index(drop=True))
    df.to_parquet(canonico, index=False)

    cols = [c for c in df.columns if c.startswith("temp_")]
    print(f"rows={len(df)} rango={df.timestamp.min()} -> {df.timestamp.max()}")
    for c in cols:
        nulos = df[c].isna().sum()
        print(f"  {c}: min={df[c].min():.1f} max={df[c].max():.1f} nulos={nulos}")


if __name__ == "__main__":
    main()
