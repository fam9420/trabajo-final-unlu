# Proyecto Integrador — Diplomatura en Desarrollo de Agentes con IA (UNLu)

Sistema de optimización de red eléctrica construido módulo a módulo:

| Módulo | Entregable | Estado |
|---|---|---|
| 1 | Clasificador de banda de precio spot del MEM (CAMMESA) en FastAPI | 🚧 planeado |
| 2 | Infra cloud-native: Docker + GCP + Terraform + GKE (incluye pandapower) | ⏳ |
| 3 | Predictor de generación renovable (LSTM/TFT) con AlphaEarth + SHAP | ⏳ |
| 4 | Servidor MCP: pandapower + predictor M3 expuestos a un agente LLM | ⏳ |

## Setup

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

> **OneDrive**: excluir `.venv/`, `data/` y `.git/` de la sincronización (o mover el repo fuera de OneDrive) para evitar corrupción y lentitud.

## Estructura

- `common/` — código compartido M1↔M3 (schema de features, fetch climático)
- `module1/` — clasificador de banda de precio spot (M1). Detalle del plan: `docs/plan-modulo1.md`
- `data/` — `raw/`, `interim/`, `processed/` (no versionado)
- `docs/` — plan, notas de fuentes de datos, decisiones documentadas

## Decisiones clave (detalle en docs/)

- Fuente de datos: API pública CAMMESA `pub-svc` (sin OAuth, verificada) — precios definitivos, costo marginal con demanda real/prevista
- Clima: Open-Meteo ERA5 horario, 3 puntos (AMBA / San Juan / Comodoro Rivadavia)
- Contrato de datos parquet + schema Pydantic congelados para reuso en M3
