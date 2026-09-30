# Proyecto Integrador — Diplomatura de Posgrado en Desarrollo de Soluciones de IA Generativa en la Nube (UNLu)

Sistema construido módulo a módulo según los 4 cursos oficiales (Detalle y prompts en `AGENTS.md`):

| Módulo | Curso oficial | Entregable | Estado |
|---|---|---|---|
| 1 | Introducción a la IA | Clasificador de banda del **costo marginal** horario del MEM (CAMMESA) + reflexión ética | 🚧 planeado |
| 2 | Infraestructura Tecnológica para IA | Despliegue del clasificador: OpenTofu + Docker + K8s + CI/CD; en paralelo conversión PSS/E → pandapower del subsistema **Centro + Cuyo** (500/220 kV completos; 132 kV solo en zonas de parques) | ⏳ |
| 3 | Aprendizaje Profundo y RNN | Predictor de generación de 5-10 **parques solares de Cuyo** conectados al subsistema (LSTM/atención), Open-Meteo + generación por central CAMMESA; AlphaEarth opcional | ⏳ |
| 4 | IA Generativa | Agente conversacional (LLM) + servidor MCP sobre el subsistema Centro + Cuyo y el predictor de parques solares; validación contra nodos saturados + curtailment (M3); LLM-as-judge | ⏳ |

## Setup

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

> **OneDrive**: excluir `.venv/`, `data/` y `.git/` de la sincronización para evitar corrupción y lentitud.

## Estructura

- `common/` — código compartido M1↔M3 (schema de features, fetch climático Open-Meteo)
- `module1/` — clasificador de banda del costo marginal (M1, sin API; el despliegue es M2). Plan: `docs/plan-modulo1.md`
- `data/` — `raw/`, `interim/`, `processed/` (no versionado)
- `docs/` — plan de módulos, notas de fuentes, decisiones documentadas

## Decisiones clave M1 (detalle en docs/)

- **Target**: costo marginal operado horario (`pub-svc/public/especial/costoMarginal`, público sin OAuth, verificado) — refleja la unidad marginal despachada, no los topes regulatorios
- Features al spec de pronóstico de precios (Weron/Lago): CM rezagado, demanda (rezagada/prevista), generación por tecnología, calendario con feriados, temperaturas GBA/Córdoba/Rosario (Open-Meteo ERA5)
- Bandas por terciles (Bajo/Medio/Alto) + Spike solo si hay casos suficientes; umbrales en `artifact thresholds.json`
- Modelos: baseline ingenuo (banda t-24) → regresión logística → Random Forest, validación cronológica
- **Sin API en M1**: el contenedor + despliegue es el trabajo del Módulo 2
- Contrato de datos parquet + pipeline climático `common/` congelados para reuso en M3
