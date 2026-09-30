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


class Http4xxError(RuntimeError):
    """Error HTTP 4xx no recuperable (datos corruptos del lado API, rango invalido)."""


class CammesaClient:
    """Cliente HTTP secuencial con backoff. Reutilizable entre loaders."""

    def __init__(self, base_url: str = BASE_URL, timeout_s: float = 60.0):
        self.base_url = base_url
        self._client = httpx.Client(base_url=base_url, timeout=timeout_s, follow_redirects=True)

    def get(self, path: str, params: dict | None = None) -> dict | list:
        last_exc: Exception | None = None
        for backoff in BACKOFFS:
            if backoff:
                time.sleep(backoff)
            try:
                resp = self._client.get(path, params=params)
                if resp.status_code == 429 or resp.status_code >= 500:
                    last_exc = RuntimeError(f"HTTP {resp.status_code} en {path}")
                    continue
                if resp.status_code >= 400:
                    raise Http4xxError(f"HTTP {resp.status_code} en {path}: {resp.text[:200]}")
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


def _iter_docs(client: CammesaClient, path: str, desde: date, hasta: date,
               max_days: int = 4, skipped: list[date] | None = None):
    """Itera documentos de una publicación especial en bloques de fechas.

    Si un bloque falla con 4xx (dato corrupto del lado API - detectado
    2025-11-10), reintenta día a día y registra los días que persisten en fallar.
    """
    for w_desde, w_hasta in date_chunks(desde, hasta, max_days=max_days):
        try:
            docs = client.get(path, params={"fechadesde": _iso(w_desde), "fechahasta": _iso(w_hasta)})
            if isinstance(docs, dict) and docs.get("error_code"):
                raise RuntimeError(f"API devolvio error: {dict(docs)}")
            for doc in docs:
                yield doc
        except (Http4xxError, RuntimeError) as exc:
            if "intervalo de fechas" in str(exc):
                raise  # error semantico de rango: no tiene sentido el fallback diario
            d = w_desde
            while d <= w_hasta:
                try:
                    docs = client.get(path, params={"fechadesde": _iso(d), "fechahasta": _iso(d)})
                    if isinstance(docs, dict) and docs.get("error_code"):
                        raise RuntimeError(f"API devolvio error: {dict(docs)}")
                    for doc in docs:
                        yield doc
                except (Http4xxError, RuntimeError):
                    print(f"AVISO: dia {d} sin datos (error API persistente)", flush=True)
                    if skipped is not None:
                        skipped.append(d)
                d += timedelta(days=1)


def _horario_a_timestamp(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    df["timestamp"] = pd.to_datetime(df["fecha"]) + pd.to_timedelta(df["hora"] - 1, unit="h")
    df.drop(columns=["fecha", "hora"], inplace=True)
    return df


def _cm_doc_rows(doc: dict) -> tuple[list[dict], list[dict]]:
    """Fila desestructuradas de un doc costoMarginal: (cm_rows, dem_rows)."""
    fecha = _doc_fecha(doc)
    version = str(doc.get("version", ""))
    cm_rows: list[dict] = []
    dem_rows: list[dict] = []
    for it in doc.get("detalle") or []:
        cm_rows.append(
            {"fecha": fecha, "hora": it["hora"], "area": it.get("area", ""),
             "maquina": it.get("maquina", ""), "costo_marginal_ars_mwh": it.get("costo"),
             "version": version}
        )
    for it in doc.get("detalleDemanda") or []:
        dem_rows.append(
            {"fecha": fecha, "hora": it["hora"],
             "demanda_real_mw": it.get("demandaReal"),
             "demanda_prevista_mw": it.get("demandaPrevista"),
             "version": version}
        )
    return cm_rows, dem_rows


def fetch_costo_marginal(client: CammesaClient, desde: date, hasta: date, skipped: list[date] | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Devuelve (costo_marginal_horario, demanda_horaria).

    Fuente: pub-svc/public/especial/costoMarginal. Detalle por máquina marginal
    (hora/area/costo) + detalleDemanda (demandaReal/demandaPrevista del SADI).
    hora 1..24 -> timestamp local (hora 1 = 00:00-01:00, índice al inicio).
    """
    cm_rows: list[dict] = []
    dem_rows: list[dict] = []
    for doc in _iter_docs(client, "/pub-svc/public/especial/costoMarginal", desde, hasta, skipped=skipped):
        r_cm, r_dem = _cm_doc_rows(doc)
        cm_rows.extend(r_cm)
        dem_rows.extend(r_dem)

    cm = _horario_a_timestamp(pd.DataFrame(cm_rows))
    dem = _horario_a_timestamp(pd.DataFrame(dem_rows))
    cm = _dedupe_ultimo_version(cm, ["timestamp", "area", "maquina"])
    dem = _dedupe_ultimo_version(dem, ["timestamp"])
    cm = cm.sort_values(["timestamp", "area", "maquina"]).reset_index(drop=True)
    dem = dem.sort_values("timestamp").reset_index(drop=True)
    return cm, dem


def fetch_precio_mercado_def(client: CammesaClient, desde: date, hasta: date, skipped: list[date] | None = None) -> pd.DataFrame:
    """Precio definitivo horario (hora 99) - contexto de regímenes regulatorios.

    Misma estructura que costoMarginal pero campo `precio`; serie nacional
    (área MERCADO) salvo zonas separadas (ej. PATAGONIA).
    """
    rows: list[dict] = []
    for doc in _iter_docs(client, "/pub-svc/public/especial/precioMercadoDef", desde, hasta, skipped=skipped):
        rows.extend(_def_doc_rows(doc))
    df = _horario_a_timestamp(pd.DataFrame(rows))
    df = _dedupe_ultimo_version(df, ["timestamp", "area", "maquina"])
    return df.sort_values(["timestamp", "area", "maquina"]).reset_index(drop=True)


def _def_doc_rows(doc: dict) -> list[dict]:
    """Filas de un doc precioMercadoDef."""
    fecha = _doc_fecha(doc)
    version = str(doc.get("version", ""))
    rows: list[dict] = []
    for it in doc.get("detalle") or []:
        rows.append(
            {"fecha": fecha, "hora": it["hora"], "area": it.get("area", ""),
             "maquina": it.get("maquina", ""), "precio_spot_ars_mwh": it.get("precio"),
             "version": version}
        )
    return rows
