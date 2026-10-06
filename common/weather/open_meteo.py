"""Fetch de clima horario desde Open-Meteo.

Dos fuentes (reutilizables entre M1 y M3):
- `archive` (reanálisis ERA5, observado retroactivo): archive-api.../v1/archive
- `forecast` (pronóstico archivado, lo que se pronosticaba ese día — histórico
  desde ~2017): historical-forecast-api.open-meteo.com/v1/forecast

Para cualquier pipeline que después se sirva con pronósticos (M1 en operación,
M3), entrenar con la fuente `forecast` evita el train-serve skew del spec.
Gratis sin API key para uso no comercial.
Docs: https://open-meteo.com/en/docs/historical-weather-api
Docs: https://open-meteo.com/en/docs/historical-forecast-api
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

import httpx
import pandas as pd

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
FORECAST_URL = "https://historical-forecast-api.open-meteo.com/v1/forecast"
TIMEZONE_AR = "America/Argentina/Buenos_Aires"
PAUSA_S = 0.6
BACKOFFS = (0, 2, 8)

# Zonas de demanda del spec M1 (Weron/Lago): GBA + Cordoba + Rosario
ZONAS_DEMANDA = {
    "gba": (-34.60, -58.38),
    "cba": (-31.42, -64.18),
    "ros": (-32.95, -60.64),
}

VAR_TEMP = "temperature_2m"


def _get_json(url: str, params: dict) -> dict | list:
    last_exc: Exception | None = None
    with httpx.Client(timeout=60.0) as client:
        for backoff in BACKOFFS:
            if backoff:
                import time
                time.sleep(backoff)
            try:
                resp = client.get(url, params=params)
                if resp.status_code == 429 or resp.status_code >= 500:
                    last_exc = RuntimeError(f"HTTP {resp.status_code}")
                    continue
                resp.raise_for_status()
                return resp.json()
            except (httpx.HTTPError, ValueError) as exc:
                last_exc = exc
                continue
    raise RuntimeError(f"Open-Meteo agotado tras {len(BACKOFFS)} intentos") from last_exc


def fetch_hourly_series(
    puntos: dict[str, tuple[float, float]],
    variables: list[str],
    desde: date,
    hasta: date,
    fuente: str = "reanalysis",
) -> pd.DataFrame:
    """Devuelve wide: timestamp + {nombre}_{variable} por punto de `puntos`.

    fuente: 'reanalysis' (ERA5 observado) o 'forecast' (pronóstico archivado,
    lo que el modelo numérico pronosticaba ese día). 1 solo request por los N
    puntos; para ventanas largas el caller puede fragmentar por año.
    """
    url = FORECAST_URL if fuente == "forecast" else ARCHIVE_URL
    vars_param = ",".join(variables)
    lats = ",".join(str(round(lat, 4)) for lat, _ in puntos.values())
    lons = ",".join(str(round(lon, 4)) for _, lon in puntos.values())
    params = {
        "latitude": lats,
        "longitude": lons,
        "start_date": desde.isoformat(),
        "end_date": hasta.isoformat(),
        "hourly": vars_param,
        "timezone": TIMEZONE_AR,
        "cell_selection": "land",
    }
    payload = _get_json(url, params)
    items = payload if isinstance(payload, list) else [payload]
    nombres = list(puntos.keys())

    frames: list[pd.DataFrame] = []
    for nombre, item in zip(nombres, items):
        hourly = item.get("hourly") or {}
        df = pd.DataFrame(hourly)
        df["timestamp"] = pd.to_datetime(df.pop("time"))
        ren = {v: f"{nombre}_{v}" for v in variables}
        df = df.rename(columns=ren)
        frames.append(df)

    out = frames[0]
    for f in frames[1:]:
        out = out.merge(f, on="timestamp", how="outer")
    return out.sort_values("timestamp").reset_index(drop=True)
