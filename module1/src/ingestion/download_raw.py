"""Descarga del histórico CAMMESA para M1 (task 1.2) con merge incremental.

python -m module1.src.ingestion.download_raw [desde_iso] [hasta_iso]
  default: 2024-10-01 -> ayer. El segmento descargado se MERGEA con el parquet
  canonico existente (dedupe por version mas reciente), permitiendo extender
  la ventana sin re-descargar lo ya bajado.
"""
from __future__ import annotations

import sys
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from module1.src.ingestion.cammesa import CammesaClient, fetch_costo_marginal, fetch_precio_mercado_def

OUT = Path("data/raw/cammesa")


def _merge_existente(nuevo: pd.DataFrame, path: Path, keys: list[str]) -> pd.DataFrame:
    if path.exists():
        previo = pd.read_parquet(path)
        df = pd.concat([previo, nuevo], ignore_index=True)
        df = df.sort_values("version").drop_duplicates(subset=keys, keep="last")
        return df.sort_values(keys).reset_index(drop=True)
    return nuevo


def main() -> None:
    desde = date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else date(2024, 10, 1)
    hasta = date.fromisoformat(sys.argv[2]) if len(sys.argv) > 2 else date.today() - timedelta(days=1)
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

    cm = _merge_existente(cm, OUT / "costo_marginal_operado.parquet", ["timestamp", "area", "maquina"])
    dem = _merge_existente(dem, OUT / "demanda_sadi_horaria.parquet", ["timestamp"])
    precio = _merge_existente(precio, OUT / "precio_mercado_def.parquet", ["timestamp", "area", "maquina"])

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
