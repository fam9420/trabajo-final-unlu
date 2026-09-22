# Plan Módulo 1 — Clasificador de Banda de Precio Spot (MEM) — v1.0 final

Proyecto: clasificador de banda de precio spot del MEM (Bajo/Medio/Alto/Spike) con
datos de CAMMESA + clima Open-Meteo, servido vía FastAPI. Base para reuso en M3.

## Entorno y estructura (decisiones tomadas)

- Repo único en "Trabajo Final", **un venv compartido** (`venv + pip`, Python 3.11).
  M3 abre venv propio solo si hay conflictos (TF/SHAP vs pandapower).
- `requirements.txt` con secciones comentadas por módulo (no monolítico).
- **OneDrive**: excluir/pausar sincronización de `.venv/`, `data/` y `.git/` (o mover el repo a `C:\dev\`).

```
Trabajo Final/
├── AGENTS.md · README.md · .gitignore · requirements.txt · pyproject.toml
├── .venv/
├── common/                   # schema de features + fetch clima (M1↔M3)
├── data/                     # raw/ interim/ processed/ (no versionado)
├── module1/                  # config/ src/ notebooks/ tests/ artifacts/
├── module2/ module3/ module4/
└── docs/                     # este plan · notas-fuentes-cammesa.md · decisiones-m1.md · notas-alphaearth.md
```

## Contrato M1↔M3 (congelado)

- **Schema parquet canónico**: `timestamp` (hora, America/Argentina/Buenos_Aires) ·
  `precio_spot_ars_mwh` · `costo_marginal_ars_mwh` · `demanda_real_mw` ·
  `demanda_prevista_mw` · `temp_amba_c` · `rad_solar_wm2` · `viento_crd_kmh`
- **Fuentes únicas**: CAMMESA `pub-svc` (público, sin OAuth, **verificado end-to-end
  2025-09-22**) + Open-Meteo ERA5 horario, 3 puntos (AMBA, San Juan/Salta, Comodoro).
- Endpoints verificados:
  - `GET /pub-svc/public/especial/precioMercadoDef?fechadesde=&fechahasta=` (hora 99 = definitivos, serie nacional área `MERCADO`, se publica D+1)
  - `GET /pub-svc/public/especial/costoMarginal` (costo marginal operado por máquina + `detalleDemanda` con demanda real/prevista horaria del SADI)
  - `GET /pub-svc/public/catalogoPublicaciones` (NEMO, granularidad, vigencia)
  - Swagger: https://api.cammesa.com/pub-svc/swagger-ui.html
- **Contrato Pydantic de API** que M3 replica; umbrales en `thresholds.json` versionado.
- **Documentado**: en entrenamiento el clima es reanalysis (ERA5, 5 días de delay);
  en inferencia (M2/M4) será forecast — misma estructura de features.

## Checklist por fases (~25-30 h ≈ 4-5 semanas a 5-8 h/sem)

### Fase 0 — Setup (2-3 h)
- [x] 0.1 git init + .gitignore + README (pendiente: crear repo remoto privado en GitHub y asociarlo - requiere tu cuenta)
- [x] 0.2 Estructura + pyproject + venv (Python 3.11) + editable install + commit inicial

### Fase 1 — Ingesta (4-6 h)
- [ ] 1.0 (0.5-1 h) `catalogoPublicaciones` → `docs/notas-fuentes-cammesa.md` (NEMO, granularidad, vigencia). PDFs + Manual Margo = referencia y plan B de backfill bulk
- [ ] 1.1 (1-1.5 h) Probe de profundidad histórica (`precioMercadoDef`/`costoMarginal`) + script `httpx` → parquet, muestra 1 mes
- [ ] 1.2 (1-1.5 h) Descarga de **todo lo que la API dé** (la ventana de análisis se decide en Fase 2), con retry/rate-limit amable
- [ ] 1.3 (1 h) Open-Meteo 3 puntos (en `common/`)
- [ ] 1.4 (0.5-1 h) Validación + loaders con tests sobre muestras congeladas (golden files)

### Fase 2 — Features, EDA y decisión de target (5-7 h)
- [ ] 2.1 Merge CAMMESA + clima → dataset unificado
- [ ] 2.2 Features calendario (hora, dow, mes, fin de semana)
- [ ] 2.3 Lags: demanda real t-24h, MA 168h; precio t-24, t-168
- [ ] 2.4 **Decisión documentada en `docs/decisiones-m1.md`**: target (DEF vs costo marginal vs DEF+CM robustez) + bandas (cuantiles p25/p75/p95 o alternativa si hay compresión por administración) → `thresholds.json`
- [ ] 2.5 EDA obligatorio: distribución del precio (¿PSMSR/administrado?), estacionalidad, correlación DEF vs costo marginal

**⛔ CHECKPOINT post-Fase 2**: si la distribución del DEF está comprimida → target =
costo marginal operado (DEF como robustez). Re-scope acá, no después.

### Fase 3 — Entrenamiento (4-6 h)
- [ ] 3.1 Baseline dummy (piso honesto)
- [ ] 3.2 Split temporal (TimeSeriesSplit, sin shuffle)
- [ ] 3.3 Regresión logística multinomial
- [ ] 3.4 `HistGradientBoosting` con pesos de clase
- [ ] 3.5 Comparación en el mismo split → ganador

### Fase 4 — Evaluación honesta (3-4 h)
- [ ] 4.1 Hold-out temporal final (últimos 3 meses no vistos)
- [ ] 4.2 Balanced accuracy, F1 macro, **recall de Spike**, matriz de confusión
- [ ] 4.3 Reporte markdown con resultados reales

### Fase 5 — API FastAPI + spike (6-9 h)
- [ ] 5.1 Schemas Pydantic (reutilizan el schema de features)
- [ ] 5.2 `POST /predict` · `GET /health` · `GET /metadata`
- [ ] 5.3 Carga de modelo al startup (joblib)
- [ ] 5.4 Tests pytest con TestClient
- [ ] 5.5 README de ejecución (uvicorn)
- [ ] 5.6 **Spike AlphaEarth (opcional, 1-2 h)**: verificar acceso + 1 tile/embedding sobre un punto (ej. Cauchari) → `docs/notas-alphaearth.md`

## Reglas anti-leakage (no negociables)

Nunca contemporáneos al target: costo marginal, `ordenamientoRes240`, demanda real
de la misma hora. Ex-ante legítimos: demanda prevista, calendario, clima, lags.

## Riesgos

1. ~~Acceso a datos~~ → **resuelto y verificado**. Residual: profundidad histórica de la API → probe 1.1 + VMargo backfill
2. **Precio administrado (PSMSR)** → checkpoint post-Fase 2 con re-scope previsto
3. **Desbalance Spike (~5%)** → recall por clase como métrica primaria + pesos de clase + máxima historia disponible
4. **Tiempo variable (trabajo full-time)** → tareas ≤2 h con commit por tarea; el sistema funciona con el dataset mínimo

## Simplificaciones si el tiempo aprieta

12 meses de ventana de análisis · 1 punto climático · sin tuning de hiperparámetros ·
sin feature de feriados · sin auth ni Docker en la API.
**Nunca se simplifica**: split temporal, hold-out final, métricas por clase, checkpoint de target.

## Stretch (solo si sobra tiempo)

Embalses/caudales (`cuencasDatosHidraulicos`) · consumo gas (`consumoGas*`) ·
potencia disponible (`ordenamientoRes240`) · reservas (`cubrimientoPico`).

## Cronograma (5-8 h/sem ≈ 4-5 semanas)

- **Semanas 1**: Fase 0 (hecha) + Fase 1 (1.0-1.2)
- **Semana 2**: Fase 1 (1.3-1.4) + Fase 2 + checkpoint
- **Semana 3**: Fase 3 + Fase 4
- **Semana 4-5**: Fase 5 + spike AlphaEarth + buffer

## Nota de uso (AGENTS.md)

Pasá cada fase de este checklist a un agente de codificación tarea por tarea, no el módulo completo de una sola vez.
