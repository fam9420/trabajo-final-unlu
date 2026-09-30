"""Pruebas de acceso (probes) — pocas llamadas, secuenciales, ventanas mínimas.

Verifica: profundidad histórica del costo marginal, demanda+temperatura histórica
por región (demanda-svc), y ruta documental de generación (adjuntos del
DESPACHO_GENERACION_COMBUSTIBLES). Ejecutar: python -m module1.src.ingestion.probes
"""
from __future__ import annotations

from datetime import date

from module1.src.ingestion.cammesa import CammesaClient


def probe_profundidad_cm(client: CammesaClient) -> None:
    docs = client.get(
        "/pub-svc/public/especial/costoMarginal",
        params={
            "fechadesde": "2006-04-16T00:00:00.000-03:00",
            "fechahasta": "2006-04-17T00:00:00.000-03:00",
        },
    )
    docs = docs if isinstance(docs, list) else [docs]
    print("[CM 2006-04] documentos:", len(docs))
    for doc in docs[:2]:
        detalle = doc.get("detalle") or []
        dd = doc.get("detalleDemanda") or []
        print(f"  fecha={doc.get('fecha')} hora_items={len(detalle)} demanda_items={len(dd)}",
              f"costo_ej={detalle[0].get('costo') if detalle else None}")


def probe_demanda_region_historica(client: CammesaClient) -> None:
    for fecha in ("2015-06-01", "2020-01-15"):
        data = client.get(
            "/demanda-svc/demanda/ObtieneDemandaYTemperaturaRegionByFecha",
            params={"fecha": fecha, "id_region": 1002},
        )
        items = data if isinstance(data, list) else []
        print(f"[Demanda+Temp {fecha}] items:", len(items),
              "| ej:", items[0] if items else "SIN DATOS")


def probe_generacion_documentos(client: CammesaClient) -> None:
    resp = client.get(
        "/pub-svc/public/findDocumentosByNemoRango",
        params={
            "nemo": "DESPACHO_GENERACION_COMBUSTIBLES",
            "fechadesde": "2025-08-01T00:00:00.000-03:00",
            "fechahasta": "2025-08-05T00:00:00.000-03:00",
        },
    )
    docs = resp if isinstance(resp, list) else []
    print("[Despacho Gen y Comb. 2025-08:01-05] documentos:", len(docs))
    for doc in docs[:2]:
        adj = (doc.get("adjuntos") or [])
        nombres = [a.get("nombre", "") for a in adj]
        print(f"  titulo={doc.get('titulo')!r} adjuntos={nombres[:3]}")


def probe_timing_publicaciones(client: CammesaClient) -> None:
    """Evidencia del marco temporal (ver decisiones-m1.md §2bis):
    cuando se publica cada cosa respecto de su fecha de operacion."""
    casos = [
        ("costoMarginal (CM operado)", "/pub-svc/public/especial/costoMarginal"),
        ("precioMercadoPD (prog. diaria)", "/pub-svc/public/especial/precioMercadoPD"),
    ]
    for nombre, path in casos:
        docs = client.get(path, params={
            "fechadesde": "2025-09-05T00:00:00.000-03:00",
            "fechahasta": "2025-09-05T23:59:59.000-03:00",
        })
        for d in docs if isinstance(docs, list) else []:
            print(f"[{nombre}] fecha={d.get('fecha')} version={d.get('version')}")
    resp = client.get("/pub-svc/public/findDocumentosByNemoRango", params={
        "nemo": "INFORME_OPERATIVO",
        "fechadesde": "2025-09-04T00:00:00.000-03:00",
        "fechahasta": "2025-09-06T23:59:59.000-03:00",
    })
    for d in resp if isinstance(resp, list) else []:
        print(f"[INFORME_OPERATIVO] version={d.get('version')}")


def main() -> None:
    client = CammesaClient()
    probe_profundidad_cm(client)
    probe_demanda_region_historica(client)
    probe_generacion_documentos(client)
    probe_timing_publicaciones(client)


if __name__ == "__main__":
    main()
