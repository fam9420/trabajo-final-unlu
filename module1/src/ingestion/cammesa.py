"""Descarga de datos CAMMESA (pub-svc / demanda-svc, sección pública).

Política amable (docs/notas-fuentes-cammesa.md): llamadas secuenciales, pausa
entre requests, backoff exponencial ante 429/5xx, ventanas mensuales.
"""
from __future__ import annotations

import time
from datetime import date, datetime, timedelta

import httpx
import pandas as pd

BASE_URL = "https://api.cammesa.com"
ISO_FORMAT = "%Y-%m-%dT%H:%M:%S.000-03:00"
PAUSA_S = 0.6
BACKOFFS = (0, 2, 8)


class CammesaClient:
    """Cliente HTTP secuencial con backoff. Reutilizable entre loaders."""

    def __init__(self, base_url: str = BASE_URL, timeout_s: float = 60.0):
        self.base_url = base_url
        self._client = httpx.Client(base_url=base_url, timeout=timeout_s, follow_redirects=True)

    def get(self, path: str, params: dict | None = None) -> dict | list:
        last_exc: Exception | None = None
        for i, backoff in enumerate(BACKOFFS):
            if backoff:
                time.sleep(backoff)
            try:
                resp = self._client.get(path, params=params)
                if resp.status_code == 429 or resp.status_code >= 500:
                    last_exc = RuntimeError(f"HTTP {resp.status_code} en {path}")
                    continue
                resp.raise_for_status()
                time.sleep(PAUSA_S)
                return resp.json()
            except (httpx.HTTPError, ValueError) as exc:
                last_exc = exc
                continue
        raise RuntimeError(f"AGOTADO tras {len(BACKOFFS)} intentos: {path}") from last_exc


def date_chunks(desde: date, hasta: date, max_days: int = 4) -> list[tuple[date, date]]:
    """Fragmenta en bloques cerrados de <= max_days.

    costoMarginal responde 'El intervalo de fechas debe ser menor a 5 dias'
    (limitacion no documentada); usamos bloques de 4 por margen.
    """
    chunks = []
    cursor = desde
    while cursor <= hasta:
        end = min(cursor + timedelta(days=max_days - 1), hasta)
        chunks.append((cursor, end))
        cursor = end + timedelta(days=1)
    return chunks


def month_windows(desde: date, hasta: date) -> list[tuple[date, date]]:
    """Fragmenta el rango en ventanas mensuales (primer/último día de mes)."""
    windows = []
    cursor = date(desde.year, desde.month, 1)
    while cursor < hasta:
        y, m = cursor.year, cursor.month
        first_next = date(y + (m == 12), (m % 12) + 1, 1)
        end = min(hasta, first_next - timedelta(days=1))
        windows.append((cursor, end))
        cursor = first_next
    if not windows and desde <= hasta:
        windows.append((desde, hasta))
    return windows


def _iso(d: date) -> str:
    return d.strftime(ISO_FORMAT)


def _doc_fecha(doc: dict) -> date:
    raw = doc.get("fecha") or doc.get("id") or ""
    for fmt in ("%Y-%m-%d", "%Y-%m-%dV%H"):
        try:
            return datetime.strptime(str(raw)[:10], fmt).date()
        except ValueError:
            continue
    raise ValueError(f"fecha no parseable en doc: {raw!r}")


def _dedupe_ultimo_version(df: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    if df.empty:
        return df
    df = df.sort_values("version").drop_duplicates(subset=keys, keep="last")
    return df.reset_index(drop=True)


def fetch_costo_marginal(client: CammesaClient, desde: date, hasta: date) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Devuelve (costo_marginal_horario, demanda_horaria).

    Fuente: pub-svc/public/especial/costoMarginal. Detalle por máquina marginal
    (hora/area/costo) + detalleDemanda (demandaReal/demandaPrevista del SADI).
    hora 1..24 -> timestamp local (hora 1 = 00:00-01:00, índice al inicio).
    """
    cm_rows: list[dict] = []
    dem_rows: list[dict] = []
    for w_desde, w_hasta in date_chunks(desde, hasta, max_days=4):
        docs = client.get(
            "/pub-svc/public/especial/costoMarginal",
            params={"fechadesde": _iso(w_desde), "fechahasta": _iso(w_hasta)},
        )
        if isinstance(docs, dict) and docs.get("error_code"):
            raise RuntimeError(f"API devolvio error: {dict(docs)}")
        for doc in docs:
            fecha = _doc_fecha(doc)
            version = doc.get("version", "")
            for it in doc.get("detalle") or []:
                cm_rows.append(
                    {"fecha": fecha, "hora": it["hora"], "area": it.get("area", ""),
                     "maquina": it.get("maquina", ""), "costo_marginal_ars_mwh": it.get("costo"),
                     "version": str(version)}
                )
            for it in doc.get("detalleDemanda") or []:
                dem_rows.append(
                    {"fecha": fecha, "hora": it["hora"],
                     "demanda_real_mw": it.get("demandaReal"),
                     "demanda_prevista_mw": it.get("demandaPrevista"),
                     "version": str(version)}
                )

    cm = pd.DataFrame(cm_rows)
    dem = pd.DataFrame(dem_rows)
    for df in (cm, dem):
        if df.empty:
            continue
        df["timestamp"] = pd.to_datetime(df["fecha"]) + pd.to_timedelta(df["hora"] - 1, unit="h")
        df.drop(columns=["fecha", "hora"], inplace=True)

    cm = _dedupe_ultimo_version(cm, ["timestamp", "area", "maquina"])
    dem = _dedupe_ultimo_version(dem, ["timestamp"])
    cm = cm.sort_values(["timestamp", "area", "maquina"]).reset_index(drop=True)
    dem = dem.sort_values("timestamp").reset_index(drop=True)
    return cm, dem
