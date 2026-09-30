"""Descarga completa del histórico CAMMESA para M1 (task 1.2).

Descarga costoMarginal (target + demanda) y precioMercadoDef (contexto de
regímenes), en bloques de 4 días (limite del endpoint), y guarda parquet en
data/raw/cammesa/. Uso amable: secuencial, pausa y backoff en CammesaClient.

Ejecutar: python -m module1.src.ingestion.download_raw [anio_inicio]
"""
from __future__ import annotations

import sys
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from module1.src.ingestion.cammesa import CammesaClient, fetch_costo_marginal, fetch_precio_mercado_def

OUT = Path("data/raw/cammesa")


def main() -> None:
    anio_inicio = int(sys.argv[1]) if len(sys.argv) > 1 else 2024
    desde = date(anio_inicio, 10, 1)
    hasta = date.today() - timedelta(days=1)  # definitivos publican D+1
    n_dias = (hasta - desde).days
    n_requests_est = (n_dias // 4 + 2) * 2
    print(f"Ventana: {desde} -> {hasta} ({n_dias} dias, ~{n_requests_est} requests x2 series)")
    OUT.mkdir(parents=True, exist_ok=True)
    client = CammesaClient()

    t0 = time.time()
    cm_skipped: list = []
    def_skipped: list = []
    cm, dem = fetch_costo_marginal(client, desde, hasta, skipped=cm_skipped)
    precio = fetch_precio_mercado_def(client, desde, hasta, skipped=def_skipped)
    dur = time.time() - t0
    if cm_skipped:
        print(f"Dias CM sin datos (error API): {[str(d) for d in cm_skipped]}")
    if def_skipped:
        print(f"Dias PRECIO sin datos (error API): {[str(d) for d in def_skipped]}")

    cm.to_parquet(OUT / "costo_marginal_operado.parquet", index=False)
    dem.to_parquet(OUT / "demanda_sadi_horaria.parquet", index=False)
    precio.to_parquet(OUT / "precio_mercado_def.parquet", index=False)

    print(f"Descarga: {dur:.0f}s")
    for name, df in (("CM", cm), ("DEMANDA", dem), ("PRECIO_DEF", precio)):
        if df.empty:
            print(f"{name}: VACIO")
            continue
        dias = df.timestamp.dt.date.nunique()
        line = f"{name}: rows={len(df)} dias={dias}/{n_dias + 1} rango={df.timestamp.min()} -> {df.timestamp.max()}"
        for c in df.columns:
            if c.endswith("_ars_mwh") or c.endswith("_mw"):
                line += (f" | {c}: min={df[c].min():.0f} med={df[c].median():.0f} max={df[c].max():.0f} "
                         f"nulos={df[c].isna().sum()}")
        print(line, "| areas=", sorted(df.area.unique()) if "area" in df.columns else "n/a")


if __name__ == "__main__":
    main()
