"""Descarga diaria de cuencas hidroeléctricas (task C.1).

Nemo CUENCAS_DHIDRAULICOS_UNIF via /pub-svc/public/especial/cuencasDatosHidraulicos.
Doc diario con `situacionCuencaComahue`, `situacionYacyretaSaltoGrande`, etc.
(dicts con llaves de texto, ej. "Turbinado Alicura": 433.27). Publicado ~10:50
del mismo dia (version/edicion) -> el doc de D-1 esta disponible a la emision
de D (ex-ante legitimo, decisiones §10).

Salida: data/raw/cammesa/cuencas_hidraulicas.parquet, una fila por dia con
los agregados del preregistro §10 (turbinados, cotas normalizadas).

python -m module1.src.ingestion.download_hydro
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from module1.src.ingestion.cammesa import CammesaClient, _iter_docs

RAW = Path("data/raw/cammesa")
DESDE = date(2019, 9, 1)   # margen de warm-up antes del frame (2019-10-01)
HASTA = date(2026, 6, 30)


def _num(v) -> float:
    try:
        x = float(v)
        return x if np.isfinite(x) else np.nan
    except (TypeError, ValueError):
        return np.nan


def parse_doc(doc: dict) -> dict:
    d = {"fecha": doc.get("fecha"), "version": doc.get("version")}
    com = doc.get("situacionCuencaComahue") or {}
    if isinstance(com, dict):
        d["turbinado_comahue_m3s"] = sum(_num(v) for k, v in com.items()
                                         if str(k).startswith("Turbinado"))
        d["vertido_comahue_m3s"] = sum(_num(v) for k, v in com.items()
                                       if str(k).startswith("Vertido"))
        # solo los 3 embalses predeclarados (Alicurá, PdA, El Chocón)
        cotas_norm = []
        for nombre in ("Alicura", "Piedra del Aguila", "El Chocon"):
            hoy, lo, hi = (_num(com.get(f"Cota Hoy {nombre}")),
                           _num(com.get(f"Cota Min {nombre}")),
                           _num(com.get(f"Cota Max {nombre}")))
            if np.isfinite(hoy) and np.isfinite(lo) and np.isfinite(hi) and hi > lo:
                cotas_norm.append((hoy - lo) / (hi - lo))
        d["cota_norm_comahue"] = float(np.mean(cotas_norm)) if cotas_norm else np.nan
    ys = doc.get("situacionYacyretaSaltoGrande") or {}
    if isinstance(ys, dict):
        d["turbinado_yacyreta_sg_m3s"] = sum(_num(v) for k, v in ys.items()
                                             if str(k).startswith("Turbinado"))
        d["cota_norm_yacyreta"] = (
            (_num(ys.get("Cota Hoy Yacyreta")) - _num(ys.get("Cota Min Yacyreta")))
            / (_num(ys.get("Cota Max Yacyreta")) - _num(ys.get("Cota Min Yacyreta")))
            if _num(ys.get("Cota Max Yacyreta")) > _num(ys.get("Cota Min Yacyreta"))
            else np.nan)
    sj = doc.get("situacionCuencaRioSanJuan") or {}
    if isinstance(sj, dict):
        d["turbinado_cuyo_m3s"] = sum(_num(v) for k, v in sj.items()
                                      if str(k).startswith("Turbinado"))
    return d


def main() -> None:
    client = CammesaClient()
    skipped: list[date] = []
    rows: list[dict] = []
    for doc in _iter_docs(client, "/pub-svc/public/especial/cuencasDatosHidraulicos",
                          DESDE, HASTA, max_days=14, skipped=skipped):
        rows.append(parse_doc(doc))
    df = pd.DataFrame(rows)
    df["fecha"] = pd.to_datetime(df["fecha"])
    df = df.sort_values("fecha").drop_duplicates(subset="fecha", keep="last")
    # saneo preregistrado (decisiones §10):
    # - cota_norm ∈ [-0.5, 1.5] (misprints de cota, ej. Hoy << Min -> -40)
    # - turbinados agregados ≥ 0 y < 50.000 m3/s (YS 2025 corrupto: 68.697)
    # - suma de turbinado = 0 es "detalle vacío", no operación real -> NaN
    #   (vertido = 0 SI es operación legítima)
    cotas = ["cota_norm_comahue", "cota_norm_yacyreta"]
    turs = ["turbinado_comahue_m3s", "turbinado_yacyreta_sg_m3s", "turbinado_cuyo_m3s"]
    for col in df.columns:
        if col not in ("fecha", "version"):
            df[col] = pd.to_numeric(df[col], errors="coerce")
            df.loc[df[col].abs() > 1e6, col] = np.nan
    for col in cotas:
        df.loc[(df[col] < -0.5) | (df[col] > 1.5), col] = np.nan
    for col in turs:
        df.loc[(df[col] < 0) | (df[col] >= 50_000), col] = np.nan
        df.loc[df[col] == 0, col] = np.nan
    RAW.mkdir(parents=True, exist_ok=True)
    out = RAW / "cuencas_hidraulicas.parquet"
    df.to_parquet(out, index=False)
    n_dias = df["fecha"].dt.date.nunique()
    print(f"saved {out} | filas={len(df)} dias={n_dias} "
          f"rango={df['fecha'].min().date()} -> {df['fecha'].max().date()}"
          f" | dias_skipped={len(set(skipped))}")
    granga = df.select_dtypes("number")
    print("nulos por col:", granga.isna().sum().to_dict())
    print(df.describe().loc[["count", "mean", "min", "max"]].to_string())


if __name__ == "__main__":
    main()
