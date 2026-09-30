"""Tests golden del parser de CAMMESA (sin HTTP: docs congelados en golden/)."""
import json
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from module1.src.ingestion.cammesa import (
    _cm_doc_rows,
    _def_doc_rows,
    _horario_a_timestamp,
    _doc_fecha,
    date_chunks,
    month_windows,
)

GOLDEN = Path(__file__).parent / "golden"


def load_docs() -> list[dict]:
    raw = (GOLDEN / "costo_marginal_2025-09-01_03.json").read_text(encoding="utf-8")
    return json.loads(raw)


def test_parse_golden_costo_marginal() -> None:
    docs = load_docs()
    assert len(docs) == 3
    cm_total = dem_total = 0
    for doc in docs:
        cm_rows, dem_rows = _cm_doc_rows(doc)
        cm_total += len(cm_rows)
        dem_total += len(dem_rows)
    # 3 dias x 24 horas
    assert cm_total == 72
    assert dem_total == 72


def test_filas_golden_valores() -> None:
    docs = load_docs()
    cm_rows, dem_rows = _cm_doc_rows(docs[0])
    assert sorted(r["hora"] for r in cm_rows) == list(range(1, 25))
    costo_h1 = [r["costo_marginal_ars_mwh"] for r in cm_rows if r["hora"] == 1]
    assert len(costo_h1) == 1 and costo_h1[0] > 0
    assert all(r["demanda_real_mw"] > 0 for r in dem_rows)


def test_rango_chunks_sin_huecos() -> None:
    desde, hasta = date(2025, 8, 1), date(2025, 9, 30)
    chunks = date_chunks(desde, hasta, max_days=4)
    assert all((b - a).days <= 3 for a, b in chunks)
    cursor = desde
    for a, b in chunks:
        assert a == cursor
        cursor = b + timedelta(days=1)
    assert cursor > hasta
    windows = month_windows(desde, hasta)
    assert all(windows[i][1] < windows[i + 1][0] for i in range(len(windows) - 1))


def test_doc_fecha_formatos() -> None:
    assert date(2023, 2, 1) == _doc_fecha({"fecha": "2023-02-01", "id": "x"})
    assert date(2023, 2, 1) == _doc_fecha({"id": "2023-02-01V1"})


def test_horario_a_timestamp_hora1_es_cero_horas() -> None:
    df = pd.DataFrame([{"fecha": "2025-09-01", "hora": 1}])
    out = _horario_a_timestamp(df)
    assert out["timestamp"].iloc[0] == pd.Timestamp("2025-09-01 00:00:00")


def test_parser_def_sin_nulos() -> None:
    """_def_doc_rows espera estructura de precioMercadoDef (campo `precio`)."""
    doc = {
        "id": "test", "fecha": "2025-09-01", "hora": "99", "nota": 0,
        "version": "2025-09-02T02:51:00.000-03:00",
        "detalle": [
            {"hora": h, "area": "MERCADO", "maquina": "PSMSR", "precio": 13554.0}
            for h in range(1, 25)
        ],
    }
    df = pd.DataFrame(_def_doc_rows(doc))
    assert len(df) == 24
    assert df["precio_spot_ars_mwh"].notna().all()
    assert df["precio_spot_ars_mwh"].eq(13554.0).all()
    assert date(2025, 9, 1) == _doc_fecha(doc)
