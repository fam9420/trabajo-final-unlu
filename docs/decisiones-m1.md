# Decisiones M1 — documentación v1.1 (Fase 2, post-revisión)

Registro de las decisiones metodológicas de Fase 2 (EDA:
`module1/notebooks/02_eda_bandas.ipynb`). **Fuente de verdad metodológica del M1**:
el plan (`docs/plan-modulo1.md`) referencia este documento y no repite los criterios.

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

- Dataset: 2024-10-08 → 2026-09-29, 17.242 h (722 días). Warm-up: lo fija
  `cm_lag168` (7 días) y `banda_lag24` (~8 días: ventana mínima de 168 h + 24);
  la media de demanda usa min_periods=72 (3 días) pero no es la restricción
  vinculante.
- **Hold-out final: 2026-07-01 → 2026-09-29** (3 meses, jamás vistos en entrenamiento).
  **Es un hold-out de invierno** (temporada de restricción de gas: concentra
  Spikes y niveles altos) — los resultados miden desempeño invernal, no anual.
- **Train: hasta 2026-06-30**.
- Regímenes regulatorios: el DEF capado y el salto del CM de 2026 (medianas
  mensuales x4-5 entre 2025 e mayo-junio 2026) marcan un cambio de régimen
  dentro de la ventana; se documenta y NO se acota: el esquema rolling de
  bandas + features relativos (§4) absorben la deriva y el clasificador debe
  operar igual bajo ambos regímenes.

## 2bis) Momento de la predicción (marco temporal) — resuelve la disponibilidad de los lags

Evidencia de timestamps de publicación (probe reproducible en
`module1/src/ingestion/probes.py::probe_timing_publicaciones`):

| Publicación | fecha de operación | publicada |
|---|---|---|
| `costoMarginal` (CM operado) | D | **D+1 ~02:00-02:50** |
| `precioMercadoPD` (programación diaria) | D | **D ~02:13** |
| `INFORME_OPERATIVO` | D | D+1 ~10:00 |

**Marco adoptado: emisión a las ~03:00 del día operativo D, prediciendo las 24
horas de D** (horizonte 0-21 h). A esa hora está publicado: el CM de D-1
(~02:00-02:50 de D) y la programación diaria de D (02:13). Consecuencias:

- `cm_lag24` / `dem_real_lag24` (misma hora del día anterior = D-1) **sí están
  disponibles** — tal como asume el spec (t-24/t-168).
- `demanda_prevista_mw` del día D sí está publicada (PD de D, 02:13). Caveat:
  el valor archivado puede ser la última reprogramación del día, no el primer
  programa — limitación documentada, no fuga dura.
- **Baseline ingenuo: banda(t-24)** ("la banda de ayer a la misma hora", como
  dice el spec) y **banda(t-168)** reportada como segunda referencia
  (mismo día de la semana anterior).

Alternativa descartada — marco day-ahead (emisión vespertina de D para D+1): la
programación diaria de D+1 no es públicamente verificable antes de ~02:13 de
D+1 (la `demanda_prevista` de D+1 no estaría disponible), y el CM más reciente
sería D-1 → los rezagos same-hour pasarían a t-48. Con la evidencia pública
disponible, ese marco no es defendible; el day-of sí.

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
- Balance train: Bajo 30.3% · Medio 30.4% · Alto 28.5% · Spike 10.8%.
- Regla + referencias congeladas en `module1/config/thresholds.json` (es regla +
  referencias, no valores únicos — consultable por M2/M4 en runtime).

## 4) Features congelados (contrato M1↔M3)

16 features, todas disponibles a las 03:00 del día D (§2bis):
`hora, dia_semana, mes, es_fin_de_semana, feriado, demanda_prevista_mw,
dem_real_lag24, dem_real_media168, cm_lag24_rel, cm_lag168_rel, banda_lag24,
cm_lag24, cm_lag168, temp_gba_c, temp_cba_c, temp_ros_c`

- **Relativos (primarios)**: el target es relativo (banda contra ventana previa)
  pero los lags absolutos están en ARS/MWh nominales. Random Forest **no
  extrapola**: el hold-out (jul-sep 2026) tiene niveles de costo por encima de
  todo el train → los árboles clipean al máximo conocido y el modelo rendiría
  peor por una razón que no es la que se quiere medir. Solución: `cm_lag24_rel`
  y `cm_lag168_rel` = lag / mediana rolling 720 h **terminando en t-24**
  (todo publicado), y `banda_lag24` (en qué banda cayó t-24 según su propia
  ventana) — la feature más directa.
- **Absolutos mantenidos** (`cm_lag24`, `cm_lag168`) para la comparación
  absoluta-vs-relativo en el reporte (párrafo obligatorio de Fase 4).
- Feriados: calendario AR de la lib `holidays` (el endpoint `DiasFeriados` de
  CAMMESA no devuelve histórico; comparación descartada).
- Clima: ERA5 reanalysis por hora — en entrenamiento es observado; en operación
  (M2/M4) sería forecast. Documentado como limitación conocida (del spec).
  Convención horaria verificada: `tests/test_alignment.py` (pico veraniego de
  demanda ~coincidente con el pico de temperatura, lag mediano 0-2 h; un
  desfase sistemático -1 h delataría hora-fin vs hora-inicio).
- Generación por tecnología rezagada: **diferida** (parser xls/wri de
  `DESPACHO_GENERACION_COMBUSTIBLES` pendiente; se re-agrega como 1.2-bis sin
  tocar el resto — el schema en `features.json` se regenera).
- Esquema parquet canónico en `module1/config/features.json` (fuente de verdad
  del schema; el plan la referencia).

## 5) Limitaciones conocidas (para la reflexión ética, Fase 5)

- 40 h CM faltantes de formato DST (23:00 en cambios de horario) + 1 día
  corrupto del lado CAMMESA (2025-11-10) → filas descartadas (≤ 0.2% de la ventana).
- Gaps horarios DEF (2024-10-01..09) aceptables (solo contexto, no feature).
- Nivel del CM atraviesa inflación/cambios regulatorios: la lectura absoluta
  queda solo vía `global_ref_train`; no garantiza comparabilidad temporal entre
  años (el target rolling sí es comparable entre regímenes).
- **Hold-out = invierno** (§2): los resultados miden desempeño en la temporada
  de restricción de gas, no en todo el año.
- Ventana de 2 años con un solo ciclo hidrológico fuerte cada año: los años
  hidrológicos distintos quedan como limitación (ver §6).
- Error de predicción, a quién afecta: estimaciones de despacho de generadores
  y traders; el costo marginal no determina la factura de usuarios residenciales
  (tarifa plana) — la banda sirve como señal operativa, no como precio de consumo.

## 6) Pendientes de decisión (antes de Fase 3)

1. **Extensión de la ventana** (2017-2026 o 2019-2026 en vez de 2024-2026):
   hay 20 años de target disponibles y la descarga cuesta ~20-30 min. Con las
   bandas rolling absorbiendo la deriva, sumaría años hidrológicos distintos
   (limitación que hoy queda documentada). Riesgo: regímenes regulatorios muy
   distintos (2017-2019 previos a la crisis) podrían cambiar el comportamiento
   del CM. Decisión a justificar, no obligatoria.
2. **Lectura absoluta en USD/MWh** para `global_ref_train` con tipo de cambio
   oficial BCRA (dato público): haría los umbrales absolutos comparables entre
   años. Requiere fuente de serie cambiaria (API BCRA con registro).
