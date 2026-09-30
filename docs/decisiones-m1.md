# Decisiones M1 — documentación v1.0 (Fase 2)

Registro de las decisiones metodológicas tomadas en Fase 2, con el EDA de
`module1/notebooks/02_eda_bandas.ipynb` de base. Referencia obligatoria de
la entrega y del reuso en M3.

## 1) Target: costo marginal operado de `MERCADO`

- Fuente: `pub-svc/public/especial/costoMarginal` (hora 1-24, publicada D+1).
- Evidencia EDA: el precio sancionado (`PRECIOS_MERCADO_DEF`) está administrado y
  plano — mediana 13.554 y máx 14.669 $/MWh (max/med ≈ 1.08), capado desde
  2026-02 — mientras el CM operado llega a 778.110 $/MWh (13× su mediana) y
  correlaciona con la demanda (r=0.43 vs 0.10 del DEF).
- Consecuencia: el DEF se guarda como serie de **contexto de régimen** (no
  feature) y el target sigue al CM, según el spec del programa.
- `MERCADO` = serie nacional; los otros áreas del CM (`NOA NORTE`, `PAT. ...`,
  separación por congestión, 246 h en 24 meses) se documentan como
  potencial comparativa para el M4.

## 2) Período de análisis y hold-out

- Dataset: 2024-10-08 → 2026-09-29, 17.265 h (722 días; descarte ~7 días de
  warm-up de la media movil por min_periods=72).
- **Hold-out final: 2026-07-01 → 2026-09-29** (3 meses, jamás vistos en entrenamiento).
- **Train: hasta 2026-06-30**.
- Regímenes regulatorios: el DEF capado y el salto del CM de 2026 (medianas
  mensuales x4-5 entre 2025 e mayo-junio 2026) marcan un cambio de régimen
  dentro de la ventana; se documenta y NO se acota (los lags/Spike cambian de
  escala, y el clasificador debe operar igual bajo ambos; el esquema rolling de
  bandas absorbe la deriva).

## 3) Bandas: esquema primario rolling ex-ante

- **Regla**: banda(t) ~ cuantiles q33/q67/p95 de la ventana de 720 h
  (30 días) terminando en t-1 (min_periods=168 para las primeras semanas).
- Por qué no global: los cuantiles globales harían que en 2026 casi todas las
  horas "equivalentes" a 2025 queden en otra banda por el nivel económico — el
  clasificador podría acertar solo mirando la fecha (deriva), falseando el valor
  del modelo. El rolling mide cada hora contra su propio régimen previo (el que
  la operación conoce) y es computable ex-ante (ventana anterior).
- Costo: la banda deja de tener lectura en $/MWh absoluto; la lectura absoluta
  queda disponible vía `global_ref_train` en `thresholds.json`.
- **Spike**: p95 rolling (≥5% de casos en train; p99 descartado: 1%/152 h débil).
- Balance train: Bajo 30.4% · Medio 30.4% · Alto 28.7% · Spike 10.6%.
- Traces registradas en `module1/config/thresholds.json` (es regla + referencias,
  no valores únicos — para consultarlo en M2/M4 en runtime).

## 4) Features congelados (contrato M1↔M3)

Ex-ante (no contemporáneos al target):
`hora, dia_semana, mes, es_fin_de_semana, feriado, demanda_prevista_mw,
dem_real_lag24, dem_real_media168, cm_lag24, cm_lag168, temp_gba_c,
temp_cba_c, temp_ros_c`

- Feriados: calendario AR de la lib `holidays` (el endpoint `DiasFeriados` de
  CAMMESA no devuelve histórico; comparación descartada).
- Clima: ERA5 reanalysis por hora — en entrenamiento es observado; en operación
  (M2/M4) sería forecast. Documentado como limitación conocida (del spec).
- Generación por tecnología rezagada: **fuera por ahora** (parser xls/wri
  pendiente; el esquema la re-add en una versión 1.2-bis sin tocar nada más).
- Esquema parquet canónico en `module1/config/features.json`.

## 5) Limitaciones conocidas (para la reflexión ética, Fase 5)

- 40 h CM faltantes de formato DST (23:00 en cambios de horario) + 1 día
  corrupto del lado CAMMESA (2025-11-10) → filas descartadas (≤ 0.2% de la ventana).
- Gaps horarios DEF (2024-10-01..09 no hablan de features) aceptables (contexto).
- Nivel del CM atraviesa inflación/cambios regulatorios: la lectura de bandas absolutas es solo vía
  absolutas solo vía `global_ref_train` (es una limitación conocida y no
  comparabilidad temporal).
- Error de predicción impacto: estimaciones de despacho por parte de generadores
  y traders; el costo marginal no determina factura de residenciales (grupo en
  tarifa plana) — la lectura de bandas sirve como señal operativa, no determina
  precio de consumo residencial.
