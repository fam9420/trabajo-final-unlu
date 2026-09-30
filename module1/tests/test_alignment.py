"""Test de alineación horaria CAMMESA ↔ Open-Meteo (verificación del punto 3).

Convención asumida: CAMMESA hora 1..24 -> timestamp de INICIO (hora 1 = 00:00-01:00,
mapeada a 00:00). Open-Meteo marca el inicio del período (temperature_2m es
instantánea en la marca; radiation es media de la hora PREVIA). Si el merge
estuviera corrido una hora, el pico de demanda veraniega aparecería desalineado
respecto del pico de temperatura.

Sanity físico (SADI): el pico veraniego de demanda es de aire acondicionado,
casi coincidente con el pico de temperatura (lag mediano ~0-2 h, con secundario
vespertino). Un desfase sistemático de -1 h (demanda picando ANTES de la
temperatura) delataría la convención hora-fin vs hora-inicio en el merge.
Requiere data/ (gitignored): se salta automáticamente si no existe.
"""
from pathlib import Path

import pandas as pd
import pytest

ROOT = next(
    (p for p in [Path.cwd(), *Path.cwd().parents] if (p / "data" / "raw").exists()),
    Path("."),
)
DEM = ROOT / "data/raw/cammesa/demanda_sadi_horaria.parquet"
WX = ROOT / "data/raw/weather/temp_zonas_demanda.parquet"
CM = ROOT / "data/raw/cammesa/costo_marginal_operado.parquet"

pytestmark = pytest.mark.skipif(
    not (DEM.exists() and WX.exists() and CM.exists()),
    reason="data/raw no disponible (descargar con module1.src.ingestion.download_raw)",
)


def _lag_circular(h_dem: pd.Series, h_temp: pd.Series) -> float:
    diff = ((h_dem - h_temp + 12) % 24 - 12).astype(float)
    return float(diff.median())


def test_pico_demanda_verano_posterior_al_pico_de_temperatura() -> None:
    dem = pd.read_parquet(DEM)
    wx = pd.read_parquet(WX)
    df = dem.merge(wx, on="timestamp", how="inner")
    verano = df[df.timestamp.dt.month.isin([12, 1, 2])].copy()
    assert len(verano) > 30 * 24, "esperable al menos un mes de verano"
    verano["fecha"] = verano.timestamp.dt.date
    verano["hora_num"] = verano.timestamp.dt.hour

    filas = []
    for _fecha, g in verano.groupby("fecha"):
        filas.append(
            {
                "h_dem": int(g.loc[g.demanda_real_mw.idxmax(), "hora_num"]),
                "h_temp": int(g.loc[g.temp_gba_c.idxmax(), "hora_num"]),
            }
        )
    diario = pd.DataFrame(filas)

    lag = _lag_circular(diario.h_dem, diario.h_temp)
    assert -0.5 <= lag <= 3, (
        f"pico de demanda {lag:.1f} h respecto del pico de temperatura: "
        "negativo sistemático delataría convención hora-fin vs hora-inicio; "
        ">3 h sería implausible para un pico estival de aire acondicionado"
    )


def test_cm_mercado_horas_completas_por_dia() -> None:
    cm = pd.read_parquet(CM)
    m = cm[cm.area == "MERCADO"]
    horas_por_dia = m.groupby(m.timestamp.dt.date).size()
    # 40 h faltantes conocidas (DST 23:00 + dia corrupto) sobre 729 dias -> >=97%
    assert (horas_por_dia == 24).mean() > 0.97
    assert horas_por_dia.max() <= 24, "mas de 24 h por dia: convencion horaria rota"
