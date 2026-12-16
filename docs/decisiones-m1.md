# Decisiones M1 — documentación v1.1 (Fase 2, post-revisión)

Registro de las decisiones metodológicas de Fase 2 (EDA:
`module1/notebooks/02_eda_bandas.ipynb`). **Fuente de verdad metodológica del M1**:
el plan (`docs/plan-modulo1.md`) referencia este documento y no repite los criterios.

## 1) Target: costo marginal operado de `MERCADO`

- Fuente: `pub-svc/public/especial/costoMarginal` (hora 1-24, publicada D+1).
- Evidencia EDA: el precio sancionado (`PRECIOS_MERCADO_DEF`) está administrado y
  plano — mediana 13.554 y máx 14.669 $/MWh (max/med ≈ 1.08), capado desde
  2026-02 — mientras el CM operado llega a 778.110 $/MWh (**33× su mediana de la
  ventana extendida, 23.576**; con la ventana 2024-2026 original era 13×) y
  correlaciona con la demanda (r=0.43 vs 0.10 del DEF).
- Consecuencia: el DEF se guarda como serie de **contexto de régimen** (no
  feature) y el target sigue al CM, según el spec del programa.
- `MERCADO` = serie nacional; los otros áreas del CM (`NOA NORTE`, `PAT. ...`,
  separación por congestión, 246 h en 24 meses) se documentan como
  potencial comparativa para el M4.

## 2) Período de análisis y hold-out

- Dataset: **2019-10-01 → 2026-09-29** (ventana extendida, ver §6): serie horaria
  continua de ~61.000 h; el dataset procesado con features completas queda en
  ~58.454 filas de train (hasta 2026-06-30) por el warm-up de los rezagos.
  Warm-up: lo fija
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

> **Actualizado 2026-10-12 (§9bis)**: probe de 10 días — 9/10 versiones ≤ 02:32
> pero **1 día 03:15** (y un PD a las 03:00 justo) → el marco sigue como
> primario pero con **fallback t-48** en días de documento tardío; el mundo
> conservador se reporta en paralelo (tabla t-48 en §9bis).

- `cm_lag24` / `dem_real_lag24` (misma hora del día anterior = D-1) **sí están
  disponibles** — tal como asume el spec (t-24/t-168).
- `demanda_prevista_mw` del día D sí está publicada (PD de D, 02:13). Caveat:
  el valor archivado puede ser la última reprogramación del día, no el primer
  programa — limitación documentada, no fuga dura.
  **Verificación (H6 de la revisión, 2026-10-28):** la comparación directa
  contra la programación diaria no es posible porque `precioMercadoPD` no
  publica demanda (solo hora/área/máquina/precio). Evidencia indirecta:
  sobre 240 h de 10 días, el error `demandaPrevista` vs `demandaReal` archivado
  es 1,82% medio / 1,55% mediana / 4,29% p95 — magnitud consistente con un
  pronóstico day-ahead, no con una revisión a posteriori (que tendería a ~0%).
  Queda como evidencia indirecta, no como prueba.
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
- Balance train (ventana extendida, 58.454 filas): Bajo 33,3% · Medio 29,2% · Alto 28,5% · Spike 9,0%.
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
- **Clima: reanalysis (ERA5) como fuente de features — medido y decidido**:
  se evaluó alternar a pronóstico archivado (historical-forecast API, 2019-10 /
  2023-06 / 2026-07 / 2017-01). Resultado medido fila a fila contra el
  reanálisis: best-match **idéntico** (MAE=0.000, 100% iguales) para
  2019-2025; por modelo: `ecmwf_ifs025` **nulo** en 2023-06, `dwd_icon` con
  datos reales (7.1 °C vs 9.1 reanálisis) pero con cobertura parcial de la
  ventana. Mezclar dos fuentes dentro de la ventana mete un salto de
  distribución; el skew irreducible (consumo por pronóstico en operación,
  ~1-2 °C MAE) no se elimina con archivos. Decisión: **reanálisis para todo
  el dataset + skew documentado**; mitigación opcional en Fase 4: test de
  sensibilidad con ruido ±2 °C en los temps del hold-out. El fetch forecast
  queda implementado en `common/weather/open_meteo.py` (parámetro `fuente`)
  para el M3 (que usa pronósticos archivados sobre su ventana propia).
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
- **Skew clima train/serve**: entrenamos con reanálisis pero en operación el
  agente (M2/M4) consumirá pronóstico (~1-2 °C MAE). Medido que el archivo de
  pronóstico archivado no dispara esto para toda la ventana (§4. clima).
  Mitigación registrada: sensibilidad con ruido ±2 °C (Fase 4, stretch) y más
  adelante en M3 con pronósticos archivados sobre su ventana.
- Error de predicción, a quién afecta: estimaciones de despacho de generadores
  y traders; el costo marginal no determina la factura de usuarios residenciales
  (tarifa plana) — la banda sirve como señal operativa, no como precio de consumo.

## 6) Decisiones resueltas post-revisión (2026-09-30)

1. **Ventana extendida a 2019-10 → 2026-09 (~7 años)**: con bandas rolling +
   features relativos absorbiendo la deriva, suman ~5 ciclos hidrológicos
   (antes: 1). Verificación: balance de bandas por año estable 2020-2026
   (Bajo 29-37% · Medio 26-32% · Alto 24-31% · Spike 4-11%) a través de
   medianas de era 15k → 300k $/MWh. 2019 es parcial (warm-up) y sesgado a
   Bajo — esperable, documentado. Alternativa 2017 descartada: incluye
   regímenes pre-crisis con posible comportamiento distinto del CM.
2. **global_ref_train se mantiene en ARS nominales** (sin conversión BCRA):
   la comparabilidad absoluta entre años queda como limitación documentada;
   el target rolling es comparable entre regímenes, que es lo que el modelo usa.

## 7) Calidad de datos encontrada al extender (añadida a §5)

- 2 registros de demanda real ~16,8 GW (2020-08-10 01:00, 2021-10-08 16:00) —
  absurdos vs prevista normal (12-14 GW) → saneados a NaN (pipeline: valores
  fuera de rango plausible → NaN → interpolate ≤3 h / drop).
- 551 h con demanda real = 0 (patrón sistemático 2019-2022, ~13-25/mes) y 120 h
  de prevista = 0 — demanda 0 del SADI entero es imposible → mismo saneo.
  CM = 0 SÍ es legítimo (646 h en train: hora con unidad no térmica marginal).
- 5 días CM corruptos del lado API (2019-11-21, 2019-11-28, 2024-02-01/02/06,
  + 2025-11-10 ya conocido) y 39 días de PRECIO_DEF (2024-09 completo +
  2024-10-01..09) → quedan como gap (24 h > límite de interpolación).
- Balance train (2019-10-08 → 2026-06-30): Bajo ~30% · Medio ~30% · Alto 28,7%
  · Spike 9,0%.

## 8) Endpoints de demanda-svc (DemandaYTemperatura, Generación): descartados como input M1

Pregunta explícita antes de Fase 3: ¿usar
`demanda/ObtieneDemandaYTemperaturaRegionByFecha` y
`generacion/ObtieneGeneracioEnergiaPorRegion` como features? **No**:

1. Sin cobertura histórica (probes 2015/2020 vacías; generación solo día
   corriente, 5 min) — no hay series para la ventana de entrenamiento.
2. Serían valor **contemporáneo** del target (demanda real y generación ocurren
   después de la emisión) → fuga directa contra la regla anti-leakage.
3. Train-serve skew: entrenaría con archivo (detalleDemanda) y serviría con
   endpoints de tiempo real (definiciones/versiones distintas).
4. Redundancia: demanda prevista/real ya cubierta por `detalleDemanda` del CM
   (desde 2006, mismo documento que el target); temperatura por Open-Meteo
   (ESA5 horario > promedio de región).

Uso futuro registrado: **M2** observabilidad (sanity de datos frescos) y
**M4** tool MCP "estado actual del sistema" (endpoints de monitoreo, cousin
natural del agente). Los dos ya constan en `notas-fuentes-cammesa.md`.

Además, la base **"Renovables — Base de Datos" (xlsx mensual de CAMMESA,
ed. 2026-08)**: 23.057 registros mensuales GWh por máquina/central con región
(CUYO, CENTRO, ...) y provincia, 2011-2026. Es un **registro de censo y
capacidad, NO una serie horaria de sistema** → descartado como input M1
(mismo criterio: no feature de época estática) y registrado como **insumo
natural de M3** (selección de los 5-10 parques solares de Cuyo por potencia/
completitud + matching de nombres con la generación por central de CAMMESA;
coordenadas → puntos Open-Meteo; conecta con los nodos 132 kV del recorte
de red de M2). Estructura anotada en `notas-fuentes-cammesa.md`.

## 9) Resultados de Fase 3 (CV cronológica) — 2026-10-12, run v2

Setup: TimeSeriesSplit 5 folds sin shuffle, mismas filas por marco, labels y
features computados en el frame horario continuo (corrige el run v1, que
recomputaba las bandas sobre el parquet ya filtrado — filas con gap). Train
2019-10-08 → 2026-06-30: 58.454 filas (t-24) / 58.430 (t-48). Artefacto:
`module1/artifacts/fase3_resultados.json` (incluye folds y sanity).

### Marco t-24 (day-of, primario — supuesto de timing ver §9bis)

| Modelo | bacc | f1_macro | Spike P | Spike R |
|---|---|---|---|---|
| **B1 ingenuo t-24** | **0.5380** | **0.5380** | 0.442 | 0.442 |
| B2 ingenuo t-168 | 0.3544 | 0.3542 | 0.210 | 0.211 |
| Logit multinomial (balanced) | 0.5191 | 0.4935 | 0.403 | 0.487 |
| Random Forest (bal_subsample) | 0.5016 | 0.5072 | 0.496 | 0.271 |

**Ganador: B1 ingenuo t-24.** Nota: en el ingenuo bacc = f1_macro por
construcción (predice cada clase con su frecuencia marginal de aparición →
precisión ≈ recall por clase → f1_c ≈ recall_c); no es un bug.

**Verificación anti-bug (sanity, en el artefacto):** un RF entrenado SOLO con
banda_lag24 coincide 100,0% con un lookup determinista de la moda condicional
por celda del train → encoding y alineación de índices correctos. No copia al
ingenuo solo cuando la moda de train ≠ copia (celda Spike → Alto en el fold 4,
train hasta 2024-04: los spikes históricos revierten a Alto). Análisis de
desacuerdo: logit coincide con el ingenuo en 75,7% de filas y en las 11.836
donde difiere acierta 30,0% vs 43,7% del ingenuo (RF: 76,0%, 38,1% vs 41,9%)
→ **las features extra arrastran al modelo fuera de la persistencia para
peor**. El hallazgo "los modelos no le ganan a la persistencia" es real y con
mecanismo identificado.

**Spike — precisión y recall juntos (retira el claim v1):** el mayor recall del
logit (0.487 vs 0.442) viene de sobre-predicción (frecuencia predicha 13,3%
vs 9,4% real, medido en v1) y su precisión cae a 0.403 (ingenuo: 0.442). El
RF es conservador (R=0.271, P=0.496). Ningún trade-off justifica por sí solo
un modelo sobre el ingenuo; si Fase 4 prioriza Spike, definir el punto de
operación explícito (umbral sobre predict_proba), no aceptar el default.

Variantes probadas y descartadas en v1 (todas < f1_macro 0.54): RF sin pesos
(0.478) / min_samples_leaf=2 (0.471) / sin lags absolutos (0.477); entrenar
con últimos 24/12 meses (RF 0.466/0.455; logit 0.483/0.436 — la deriva de
régimen no es la causa); ponderación temporal exponencial 365/180 d (logit
0.498/0.495; RF 0.469/0.467).

Interpretación: la señal exógena sobre la banda de la hora t, más allá de la
banda de t-24, es débil en este feature set (coherente con la literatura: la
persistencia es el benchmark duro del EPF — Lago et al. 2021). Drivers de
oferta (generación por tecnología, gas, hidraulicidad) siguen diferidos —
candidatos naturales para batir la persistencia, documentados como trabajo
futuro.

## 9bis) Disponibilidad del t-24: probe de timing + marco conservador t-48

**El supuesto "CM de D-1 publicado a las ~03:00 de D" no está garantizado.**
Probe reproducible 2026-10-12 (últimos 10 días de `costoMarginal`, versión =
timestamp de publicación): 9/10 días entre 01:19 y 02:32 de D+1, **1 día
(2026-10-05) a las 03:15** — después de la emisión. Además un doc con hora 24
de CM faltante (2026-10-06, 23/24 h). El PD de ayer salió 03:00 justo (el de
hoy, 02:17). Conclusión: ~10% de días con documento tardío → el marco day-of
de §2bis sigue siendo el primario, pero **el sistema operativo necesita
fallback t-48** y el resultado debe reportarse también en el mundo
conservador.

### Marco t-48 (D-2 siempre publicado; mediana relativa terminando en t-48)

| Modelo | bacc | f1_macro | Spike P | Spike R |
|---|---|---|---|---|
| B1 ingenuo t-48 | 0.4433 | 0.4433 | 0.313 | 0.313 |
| B2 ingenuo t-168 | 0.3552 | 0.3550 | 0.212 | 0.214 |
| **Logit multinomial** | **0.4611** | 0.4329 | 0.363 | 0.424 |
| Random Forest | 0.4288 | 0.4262 | 0.409 | 0.215 |

En el mundo conservador la historia cambia parcialmente: el logit **supera al
ingenuo en balanced accuracy** (+1,8 pts) aunque no en f1_macro. Coherente
con el sanity: con lag t-48 la moda condicional de train ya no es "copiar" en
ningún fold (copia_exacta = False 5/5) — la persistencia es débil y las
features empiezan a aportar. El costo de comprar el supuesto de timing es
~9,5 pts de f1_macro para el ingenuo (0.538 → 0.443).

### Impacto M2

Servir el ganador del t-24 (ingenuo: lookup trivial) con **fallback t-48**
(la logit es la candidata natural del mundo conservador por bacc) si a la
emisión el doc de D-1 no está publicado. Fase 4 decide en hold-out con ambos
marcos; los umbrales/elección se congelan antes de abrir el hold-out.

## 10) Preregistro Fase C — features hidráulicas (escrito ANTES de correr CV)

Única señal de oferta con cobertura completa en la ventana (probes 2026-10-15,
ver `notas-fuentes-cammesa.md`): `cuencasDatosHidraulicos`, diaria. Gas
(CONSUMO_DIARIO_GAS) y potencia disponible (ORDENAMIENTO_RES_240) mueren en
2020/2021 → descartados como features; quedan documentados.

**Features predeclaradas** (valor del doc de **D-1**, publicado ~10:50 de D-1;
attach al día D; lógica relativa: los desvíos contra la media rolling 30 d de
D-1 son la señal, no el nivel absoluto):

1. `hidro_turbinado_comahue_m3s` — suma de `Turbinado *` de `situacionCuencaComahue` (Alicurá, El Chocón, PdA, Arroyito, PP Leufú, Mari Menuco...)
2. `hidro_turbinado_yacyreta_sg_m3s` — suma de `Turbinado *` de `situacionYacyretaSaltoGrande`
3. `hidro_cota_norm_d1` — media de cota normalizada `Cota Hoy X` ∈ [0,1] contra par (cotaMin, cotaMax) del mismo dict, embalses principales: Alicurá, El Chocón, PdA (Gral. Gutiérrez si aparece)
4. `hidro_turbinado_comahue_rel` — (1) / media rolling 30 d de (1) terminando en D-1
5. `hidro_cota_norm_rel` — (3) − media rolling 30 d de (3) terminando en D-1

Saneo: valores fuera de rango plausible → NaN (turbinado ≥ 0 y < 50.000;
cota_norm ∈ [-0.5, 1.5]); interpolar tiempo ≤ 2 días; gaps mayores quedan NaN
y esas filas se descartan (mask existente).

**Criterio de éxito (CV, una sola pasada con este set + una ablation
predeclarada con/sin bloque hidro):** ENTRA si f1_macro del mejor modelo t-24
supera al ingenuo t-24 (0.5380) en ≥ 0.01 **y** f1 Spike no cae > 0.02. Si no:
test negativo documentado, el set congelado queda como en §9, y a Fase 4.

**Correcciones tras la descarga, antes de la primera corrida (2.441 días,
2019-09-01 → 2026-06-30, sin días skipped persistentes; nota: en una
descarga previa la API devolvió error persistente en 12 días de abril 2022
que se resolvieron en una segunda pasada — API inestable, retriable):**
- Cotización normalizada: solo los 3 embalses del punto (3) (Alicurá, PdA,
  El Chocón); el resto (Arroyito, PP Leufú, Mari Menuco, Planicie) son
  regulación/represa pequeña con bandas rígidas y meten ruido.
- `turbinado_cuyo_m3s` excluido del set de features: 664/2.441 días (27%)
  vienen sin detalle de la cuenca San Juan y con 100+ días/año con suma 0
  ("detalle vacío") — completitud insuficiente. Queda en el parquet como
  insumo de M2/M4 (es la cuenca relevante para Cuyo).
- Suma de turbinado = 0 → NaN (detalle vacío, no operación); vertido 0
  legítimo y conservado.
- Resultado del saneo: turbinado_comahue 0 nulos · turbinado YS 2 nulos
  (68.697 m³/s corrupto 2025 + 1 día) · cota_norm comahue 5 · cota_norm
  Yacyretá 2.

**Set final de features hidro (5):** `hidro_turbinado_comahue_m3s`,
`hidro_turbinado_yacyreta_sg_m3s`, `hidro_cota_norm_d1`,
`hidro_turbinado_comahue_rel`, `hidro_cota_norm_rel`.

**Freeze:** con el resultado de C se cierra el feature set; Fase 4 (hold-out
jul-sep 2026, ambos marcos) evalúa congelado, sin más iteraciones.

**Resultado de Fase C (2026-10-15, corrida única + ablation sin-hidro,
mismo código — `fase3_resultados.json` / `fase3_resultados_sinhidro.json`):**

| Modelo | f1_macro t-24 | bacc t-48 |
|---|---|---|
| Ingenuo (t-24 / t-48) | 0.5380 (sin cambio) | 0.4433 (sin cambio) |
| Logit | 0.4928 (incluye hidro) vs 0.4935 | 0.4502 con hidro vs **0.4611** |
| RF | 0.4972 con hidro vs 0.5072 | 0.4258 vs 0.4262 |

**Criterio preregistrado no cumplido** (requería ≥ 0.5480): el bloque hidro es
neutro-negativo (neutro en logit t-24, resta ~1 pt de bacc en logit t-48 y de
f1 en RF t-24). **Test negativo — freeze: el set congelado es el de §9 (sin
hidro)**. Interpretación: la variación diaria del turbinado/cotas es
operativa (despacho hidrotérmico compensando), no predictor del nivel del CM
del día siguiente más allá de lo que su estacionalidad ya aporta — el CM
2025-2026 está dominado por restricciones de gas/regulación, no de hidrología,
y los drivers de gas no tienen serie pública con cobertura completa en la
ventana (§10, probes). Queda documentado como trabajo futuro: disponibilidad
de gas (sin serie completa), estimación de hidraulicidad desde reanálisis
(caudales esperados) y parser xls/wri del despacho por tecnología backfill.

## 11) Resultados de Fase 4 — hold-out honesto (2026-10-15)

> **Caveat H2 (revisión):** las features de temperatura son de la misma hora
> (reanálisis ERA5 ≈ temperatura real), no disponibles a las 03:00 de D. En
> operación se serviría con pronóstico (~1-2 °C de error). La sensibilidad
> medida en CV (§16) muestra que ese error **no altera materialmente** las
> métricas (±0,005); aun así, los números de este §11 se leen como "con
> temperatura perfecta" (levemente optimistas). El hold-out **no se re-corrió**
> (disciplina de un solo uso).

Hold-out: 2026-07-01 → 2026-09-29 (2.184 h, invierno — temporada de
restricción de gas). Configuración congelada de Fase 3 (sin re-tuning), set
**sin hidro** (decisión §10). Artefacto: `fase4_holdout.json` (incluye
matrices de confusión por modelo/marco). Balance del hold-out: Bajo 52,9% ·
Medio 29,6% · Alto 12,7% · Spike 4,8% — invierno con CM moderado: el hold-out
es MÁS difícil que la CV media (Alto/Spike escasos) y está dominado por Bajo,
que la CV (jul-jun) casi no ve como clase dominante.

### Marco t-24 (day-of, primario)

| Modelo | bacc | f1_macro | Spike P | Spike R |
|---|---|---|---|---|
| B1 ingenuo t-24 | 0.5080 | **0.5080** | **0.438** | 0.438 |
| B2 ingenuo t-168 | 0.3504 | 0.3481 | 0.170 | 0.181 |
| **M1 logit (balanced)** | **0.5218** | 0.4815 | 0.305 | 0.610 |
| M2 RF (bal_subsample) | 0.5127 | 0.5047 | 0.419 | 0.371 |

### Marco t-48 (conservador)

| Modelo | bacc | f1_macro | Spike P | Spike R |
|---|---|---|---|---|
| B1 ingenuo t-48 | 0.4307 | 0.4302 | 0.327 | 0.333 |
| B2 ingenuo t-168 | 0.3504 | 0.3481 | 0.170 | 0.181 |
| **M1 logit (balanced)** | **0.5261** | 0.4582 | 0.293 | 0.752 |
| M2 RF (bal_subsample) | 0.4841 | 0.4770 | 0.383 | 0.343 |

### Lectura honesta

1. **t-24: el ingenuo sigue siendo una referencia legítima** — RF la
   empata (bacc +0,5 pt / f1 −0,3) y el logit la supera solo en bacc (+1,4)
   al costo de ~2,7 pts de f1 macro. La conclusión v1 "los modelos no le
   ganan a la persistencia" es demasiado fuerte para el hold-out: la
   correcta es *empate técnico con ventajas según la métrica*.
2. **t-48: el modelo gana con claridad** — la logit supera al ingenuo t-48 en
   +9,5 pts de bacc (0.526 vs 0.431) y su bacc es incluso mayor al del
   ingenuo t-24 (0.526 vs 0.508). El fallback conservador **con logit** es
   defendible: cuando no hay doc de D-1, un modelo entrenado decae menos que
   un ingenuo sin su insumo.
3. **Alto recall de Spike del logit = trade-off, no magia** (coherente con lo
   corregido en §9): P Spike 0,29-0,30 → sobre-predicción (~2,4× la
   frecuencia real, frecuencias predichas en el artefacto). Sirve SOLO si el
   caso de uso tolera sugerir Spikes falsos; si no, RF/ingenuo son el
   punto de operación correcto. Reporte final: citar P y R juntos siempre.
4. **La diagonal Bajo/Medio/Alto (matrices en el artefacto)** muestra que la
   confusión se concentra en vecinos contiguos de banda (Bajo↔Medio,
   Medio↔Alto) — el error es de "frontera", no de régimen: operativamente
   son los errores menos costosos del clasificador.
5. Desempeño estacional: el hold-out es invierno; en §2 se aclaró que los
   resultados miden desempeño inviernal. El balance del hold-out (52,9%
   Bajo) difiere del train (33,4%) — los pesos balanceados ayudan al logit
   en este dominio.

### Impacto M2 (decisión final del M1)

- **Path predefinido**: a) ingenuo t-24 (lookup) como clasificador primario;
  b) fallback t-48 con logit cuando el doc de CM de D-1 no esté publicado
  (~10% de días, probe §9bis); c) banda_lag24 en el schema como feature de
  trazabilidad. Los tres artefactos quedan en la salida de Fase 4 y los modelos
  reentrenan con la misma config en el pipeline CI de M2.
- Métrica de plaza: bacc + f1_macro + P/R de Spike por clase, en hold-out.
  Criterio de éxito del despliegue M2: no regredir vs estos números (mismo
  artefacto de referencia).

## 12) Preregistro Notebook 03 — detección binaria de Spikes (experimento secundario, escrito ANTES de correr)

Encuadre: **análisis secundario exploratorio** (notebook
`module1/notebooks/03_spikes_binario.ipynb`) — la entrega principal del M1
sigue siendo la banda 4-clases de §9/§11; lo que sigue NO la reemplaza ni la
modifica, y la descripción del caso de estudio no cambia.

- **Label binaria**: Spike-vs-resto con la MISMA definición de §3 (CM ≥ p95
  rolling 720 h terminando en t-1) — sin redefinir.
- **Features y configs congelados** de §9 (sin hidro, sesión §10 — test
  negativo): logit `C=0.5, class_weight=balanced`; RF `n_estimators=300,
  min_samples_leaf=5, balanced_subsample`. Sin tuning nuevo.
- **Marcos**: t-24 PRIMARIO (camino de despliegue); t-48 secundario; ambos
  pre-declarados y se reportan los dos (code reuse: mismas matrices que §9).
- **Métrica primaria: PR-AUC** (umbral-free; insensible a la prevalencia).
  Secundaria: P/R/F1 al umbral congelado + conteos absolutos (105 spikes
  en hold-out → potencia limitada, se reporta el n).
- **Regla de umbral, fijada antes de ver resultados**: sobre predicciones
  out-of-fold de la CV (TimeSeriesSplit 5), **máximo recall sujeto a
  precisión out-of-fold ≥ 0.40**. Fallback pre-declarado: si el mejor punto
  del PR out-of-fold no alcanza P ≥ 0.40 con recall útil (> 0.10), se
  reporta la curva y el punto de mejor F1 out-of-fold, y el experimento se
  documenta como no concluyente.
- **Salvedad de prevalencia (pre-registrada)**: train 9,0% Spike (5.242 h)
  vs hold-out 4,8% (105 h) — la precisión al umbral congelado puede caer por
  prevalencia y NO se interpreta como degradación del modelo. PR-AUC es la
  lectura que sobrevive ese shift.
- **Un solo disparo al hold-out** con el umbral congelado. Ninguna métrica
  del hold-out alimenta decisiones de selección. Baselines binarios (ya
  medidos de §11): naive t-24 P=R=F1=0.438 (hold-out); naive t-48 P=R=F1
  0.33; frecuencia base (nunca alarma): reporte 0.

### Resultado del experimento E (2026-10-15, corrida única — sin fallback activado)

Regla preregistrada cumplida: el punto de operación se alcanzó en los 4
configs por la regla principal (P OOF ≥ 0.40), **sin fallback**. Artefacto:
`module1/artifacts/fase5_spikes_binario.json` + curvas PR
(`pr_curvas_spikes.png`); reproduce `notebooks/03_spikes_binario.ipynb` /
`module1/src/train/spikes_binario.py`.

| Detector (hold-out) | P | R | F1 | PR-AUC | conteos (TP/FP/FN) |
|---|---|---|---|---|---|
| t-24: base rate | 0.048 | 1.000 | 0.092 | 0.048 | 105/2079/0 |
| t-24: naive t-24 | 0.438 | 0.438 | 0.438 | 0.219 | 46/59/59 |
| t-24: logit | 0.400 | **0.533** | **0.457** | 0.419 | 56/84/49 |
| t-24: RF | 0.402 | 0.505 | 0.447 | **0.427** | 53/79/52 |
| t-48: naive t-48 | 0.327 | 0.333 | 0.330 | 0.141 | 35/72/70 |
| t-48: logit | 0.401 | **0.581** | **0.475** | **0.446** | 61/91/44 |
| t-48: RF | 0.402 | 0.505 | 0.447 | 0.413 | 53/79/52 |

Lectura:
1. **El binario SÍ aporta lo que la multiclase no mostró**: en PR-AUC los
   modelos dominan a la persistencia en ambos marcos (t-24: 0.42-0.43 vs
   0.22; t-48: 0.41-0.45 vs 0.14) — un detector tunable por umbral extrae
   señal que el argmax de 4 clases disipaba. El OOF AUC de la logit t-24
   (0.35) queda por debajo del RF (0.42) pero sobre el naive (0.22).
2. En el hold-out la precisión se sostuvo ~0.40 (la salvedad de prevalencia
   registrada no hizo falta activarse como excusa — capacidad insuficiente
   para garantizarla, queda como observación).
3. El punto de operación con el mejor trade-off del hold-out (dentro de la
   regla): **logit t-48, umbral 0.782 → P 0.40 / R 0.58 / F1 0.475** —
   candidata para el tool de M4 ("probabilidad de spike por hora").
4. Potencia limitada: n=105 spikes (TP+FN); ±9 pts de ruido en P/R — las
   diferencias intra-modelo de este cuadro NO son concluyentes; la
   comparación moda-vs-naive en AUC sí lo es (2-3× ambos marcos).

## 13) Experimento F (.CV-only, exploratorio, 2026-10-15 — NO toca hold-out)

Pregunta: ¿el bloque de episodio (`spikes_ayer` = nº de spikes de D-1,
`spikes_tarde_ayer` = nº de spikes 18-23 h de D-1, ambos disponibles a la
emisión porque derivan del CM ya publicado de D-1) mejora el detector binario
de §12? Disciplina distinta de E: desarrollo y lectura **solo en CV**
(train), hold-out intacto. Artefacto: `faseF_spikes_episodio_cv.json`;
script `module1/src/train/spikes_episodio_cv.py`.

PR-AUC OOF (vs los OOF de E y el naive como persistencia):

| | naive | E logit | E RF | **F logit** | **F RF** |
|---|---|---|---|---|---|
| t-24 | 0.260 | 0.351 | 0.424 | **0.403** | **0.487** |
| t-48 | 0.162 | 0.337 | 0.334 | **0.444** | **0.476** |

Recall al punto de operación (umbral OOF congelado, P ≥ 0.40): RF t-24
0.51 → **0.65**; logit t-48 0.31 → **0.57**.

Resultado: **el bloque de episodio mejora sustancialmente** — la hipótesis
redundante estaba mal (banda_lag24 solo mira la misma hora; el episodio
cubre las rachas completas de días de escasez). Con el bloque, los F1 OOF
alcanzan 0.49-0.50 (RF t-24). Interpretación operativa: los spikes vienen
por episodios de escasez (gas/hidro) que duran días — "¿cuántos spikes hubo
ayer?" es la feature nueva con más señal descubierta en el M1.

**Estatus (freeze vigente):** F queda como **candidato preferente del
detector** para M2/M4 (prob-spike por hora), con la salvedad de que su
evaluación honesta final (hold-out, umbral fijo por la misma regla)
pertenece al despliegue M2 con re-entrenamiento y preregistro propio — es
la decisión de despliegue, no una iteración del backtest del M1 (congelado
con los resultados de §11/§12).

## 13bis) F+H: ¿la hidro aporta al DETECTOR binario? (CV-only, 2026-10-15)

En §10 los caudales se descartaron para la **banda 4-clases** (test negativo),
pero quedaron sin probar para el detector. Ablación CV-only de bloques sobre
el detector binario (E = lags congelados; H = +hidro; F = +episodio; F+H =
+ambos). Artefacto `faseF_hidro_ablation_cv.json`, script
`spikes_hidro_cv.py`. PR-AUC OOF:

| variante | t-24 logit | t-24 RF | t-48 logit | t-48 RF |
|---|---|---|---|---|
| E (lags) | 0.351 | 0.424 | 0.337 | 0.334 |
| **H** (+hidro) | **0.398** (+0.05) | 0.403 (−0.02) | **0.373** (+0.04) | 0.324 (−0.01) |
| F (+episodio) | 0.403 | **0.487** | 0.444 | 0.476 |
| **F+H** (+ambos) | **0.464** (+0.06) | 0.469 (−0.02) | **0.486** (+0.04) | 0.460 (−0.02) |

Doble conclusión:

1. **La hidro SÍ aporta al detector — pero solo al modelo lineal**: 4 de 4
   comparaciones positivas para la logit (+0.02 a +0.06 de PR-AUC OOF) y
   4 de 4 neutras-negativas para el RF (−0.02). Plausible causal y
   estadísticamente: el turbinado relativo y las cotas son señales
   monotónicas (hidráulica disponible → menos térmica marginal → menos
   spike) que la logit incorpora como gradiente; el RF, dentro del
   bootstrap sample y con features que subsumen el nivel del CM, la ignora.
2. Con episodio+hidro, **la logit t-48 llega a F1 OOF 0.480 con AUC 0.486**
   — el modelo interpretable del programa iguala casi al Random Forest
   (0.489/0.476). Para el reporte: interpretabilidad SIN ceder rendimiento.

Estatus: el **candidato preferente pasa a ser "F+H logit"** (detector t-48
con episodio+hidro; en t-24 su complemento), siempre como decisión de
despliegue M2 — el backtest del M1 NO se reabre (§11/§12 quedan congelados),
y la confirmación del F+H en hold-out corre por el mismo camino de
preregistro propio que §13.

## 14) Experimento G (CV-only, 2026-10-15; **re-corrido el 2026-10-28 por H2**): clasificador de DÍA — "¿habrá ≥1 Spike mañana?"

Formulación estándar de la literatura (spike days): colapsar las 24 horas
en un evento binario diario. Motivo medido: mejora la prevalencia (27,9%
de los 2.448 días de train tuvieron ≥1 Spike — vs 9,0% horario) → mucho
mejor potencia estadística. Target emitido a las ~03:00 de D (misma física
de publicación); features agregadas al día: episodio (spikes_ayer,
spikes_tarde_ayer, spikes_7d), nivel (cm_max_ayer_rel, cm_tarde_ayer_rel
vs mediana rolling), demanda prevista máx de D, **temps máx de D-1** (H2:
la máxima del propio día D no se conoce a las 03:00; la corrida original usaba
la de D y quedó archivada en `faseG_spikes_dia_cv_tempdia.json`) y calendario.
Misma disciplina que F/F+H: CV-only, configs congeladas, hold-out intacto.
Artefacto `faseG_spikes_dia_cv.json`, script `spikes_dia_cv.py`.

| detector de día (OOF) | PR-AUC | P | R | F1 |
|---|---|---|---|---|
| base rate | 0.279 | 0.279 | 1.000 | 0.436 |
| persist "ayer ≥1 spike" | 0.469 | **0.597** | 0.597 | **0.597** |
| persist "ayer ≥6 spikes" | 0.436 | 0.715 | 0.360 | 0.479 |
| logit | 0.673 | 0.400 | 0.855 | 0.545 |
| RF | **0.675** | 0.400 | 0.894 | 0.553 |

Lectura:
1. **Mejor resultado de todo el M1**: AUC 0.67 vs 0.47 del naive diario
   (+0.20) — el day-level es la formulación con más señal aprovechable del
   conjunto de features disponible. Corregido el look-ahead de temperatura
   (de 0.689 con temp máx de D a 0.675 con temp de D-1): **la señal no
   dependía de ese atajo**.
2. Nuance honesto de coeficiente: el F1 OOF del punto P≥0.40 (0.55) queda
   DEBAJO del F1 del naive (0.597) porque la regla prioriza recall (0.90);
   a precisión ~0.7 la curva del modelo debe seguir evaluándose (que la
   curva PR del artefacto muestre el trade-off completo; ningún umbral
   "elegido a mano" entra al reporte).
3. Coherencia con F: la señal de episodio es la que empuja el day-level
   (los spikes andan en rachas de días); es la misma feature que ganó en F.
4. Estatus: candidato preferente para M4 como tool "¿tendrá spikes
   mañana?" (un número por día, explicable) con la misma salvedad de
   prevalencia y consecución de hold-out en M2.

## 14bis) Preregistro G2 — detector multietiqueta de spikes por BLOQUE (escrito ANTES de correr)

Pregunta: dado que G detecta el día con spike, ¿se puede anticipar en qué
bloque tarifario ocurrirá? **No** es una clasificación 3-clases de un solo
bloque: el 57,6% de los días con spike (291 de 686 "puros") tocan 2-3 bloques,
y Valle domina apenas 26 días (3.8%) → un argmax sería forzado. Se formula como
**3 binarios independientes (multietiqueta)**, uno por bloque.

- **Bloques (Res. 55/93 y 161/2008, invierno; sin DST desde 2009):** Pico
  18-23 (horas 18-22), Resto 5-18 (horas 5-17), Valle 23-5 (horas 23 y 0-4).
- **Targets por día D:** `y_pico`, `y_resto`, `y_valle` = 1 si D tiene ≥1 hora
  Spike (§3) en ese bloque. Prevalencia día observada en train (todas las
  horas por bloque): 76,5% / 70,3% / 33,7% de los días con spike; 21,3% /
  19,6% / 9,4% sobre el total de días.
- **Features:** el set de G (`spikes_ayer`, `spikes_tarde_ayer`, `spikes_7d`,
  `cm_max_ayer_rel`, `cm_tarde_ayer_rel`, `dem_prev_max`, temps máx,
  calendario) **+ 3 lags de presencia de bloque** `pico_ayer`, `resto_ayer`,
  `valle_ayer` (0/1, ¿D-1 tuvo ≥1 spike en ese bloque?; disponible a la
  emisión ~03:00 de D).
- **Modelos (configs congeladas de §9/§12):** logit `C=0.5, balanced` y RF
  `300/leaf5, balanced_subsample`, un clasificador independiente por bloque.
- **Baselines por bloque:** `base rate` (prevalencia) y `persist "ayer ≥1
  spike en el bloque"`.
- **Métrica primaria:** PR-AUC out-of-fold (TimeSeriesSplit 5, sin shuffle).
  Secundaria: P/R/F1 al umbral congelado por la regla `máx recall s.t.
  P ≥ 0.40` (fallback mejor F1) + conteos. Baselines y modelos se evalúan
  sobre **las mismas filas OOF** (para un delta comparable; a diferencia de
  la tabla de G, que reporta referencias sobre el total).
- **Criterios de decisión (antes de ver resultados):**
  1. Por bloque, reportar `PR-AUC modelo − PR-AUC persist`.
  2. Pico y Resto son candidatos primarios del tool M4 si superan claramente
     a la persistencia del bloque (referencia G: +0.22 sobre el naive diario).
  3. Valle: n bajo (231 días con spike en valle); si logit/RF no baten al
     persist, se documenta como **negativo** y queda fuera del tool M4 (se
     conservan Pico/Resto); la distribución de horas sí se reporta.
- **Disciplina:** CV-only, hold-out 2026-07-01→2026-09-29 intacto; no reabre
  el backtest de §11/§12. Artefacto `faseG2_spikes_bloques_cv.json`, script
  `spikes_bloques_cv.py`.

### Resultado G2 (2026-11-17; **re-corrido el 2026-10-28 por H2 con temps de D-1** — sin re-tuneo)

Artefacto `faseG2_spikes_bloques_cv.json`; reproduce
`module1/src/train/spikes_bloques_cv.py`. OOF `TimeSeriesSplit(5)`, n=2.040 días
(mismas filas para referencias y modelos), regla de umbral congelada P≥0.40.

| bloque | positivos OOF | base rate | persist ayer | logit | RF | Δ vs persist |
|---|---|---|---|---|---|---|
| Pico | 468 (22,9%) | 0.229 | 0.417 | 0.572 | **0.590** | logit +0.156 / RF +0.173 |
| Resto | 420 (20,6%) | 0.206 | 0.377 | **0.604** | 0.585 | logit +0.226 / RF +0.208 |
| Valle | 196 (9,6%) | 0.096 | 0.284 | 0.404 | **0.472** | logit +0.120 / RF +0.188 |

Lectura:
1. **Los tres bloques baten a su persistencia** (+0.12 a +0.23 de PR-AUC): el
   bloque tarifario sí tiene señal anticipable más allá de "ayer hubo spike en
   el bloque". La formulación multietiqueta era la correcta (el argmax 3-clases
   habría quedado dominado por el 57,6% de días mixtos).
2. **Pico y Resto**: PR-AUC 0.57-0.60, del orden de G (0.67) pero con target
   más específico → candidatos primarios del tool M4. RF gana en Pico; logit en
   Resto (no hay un modelo único dominante; para M4 se puede usar RF en
   pico/valle y logit en resto, o mantener ambos).
3. **Valle**: el criterio preregistrado no lo descarta (bate a persist, +0.20),
   pero su PR-AUC absoluta (0.48) y prevalencia (9,6%) lo dejan como **tercer
   binario débil**, a reportar sin prometer precisión operativa alta.
4. **Comparación entre bloques**: la PR-AUC cruda no es comparable entre
   bloques (su baseline es la prevalencia); la lectura válida es el **Δ contra
   persistencia**, que es positivo en los tres.
5. **Salida para M4**: `P(spike en pico)`, `P(spike en resto)`, `P(spike en
   valle)` por día + `P(spike total)` de G (`faseG_spikes_dia_cv.json`). El
   hold-out de G2 queda, como en F/G, para el preregistro propio de M2.
6. Salvedad de potencia: Valle n=196 positivos OOF; sus deltas tienen ruido y
   no se leen como señal fuerte. Sin tuning nuevo, sin tocar hold-out.

### Variante G2b — "sacando valle" (2026-11-17, misma corrida `--sin-valle`)

Ablation para cerrar la decisión: solo Pico y Resto, y **sin `valle_ayer`** en
el set de features. Artefacto `faseG2_spikes_bloques_sinvalle_cv.json`; mismo
script con `python -m module1.src.train.spikes_bloques_cv --sin-valle`.

| bloque | G2 (con valle) logit/RF | G2b (sin valle) logit/RF | Δ |
|---|---|---|---|
| Pico | 0.572 / 0.590 | 0.578 / 0.592 | +0.005 / +0.002 |
| Resto | 0.604 / 0.585 | 0.604 / 0.586 | +0.001 / +0.001 |

Conclusión: **sacar valle es neutro** (|Δ| < 0.01 en los cuatro casos). La
información de valle no aporta a Pico/Resto, y el bloque Valle tampoco mejora
su propio F1 operativo frente a persistir (0.49 vs 0.485). **Decisión: el tool
M4 usa solo Pico y Resto (config sin valle); Valle queda documentado como
distribución y negativo operativo**, no como clasificador.

**Estatus (freeze, 2026-11-17):** la versión que pasa a M2/M4 es **G2b** —
detector por día con dos binarios (Pico 18-23, Resto 5-18), features de G +
`pico_ayer`/`resto_ayer`, sin valle (deja sin efecto el punto 5 de la lectura
de G2). Salida del tool M4: `P(spike en pico)` + `P(spike en resto)` +
`P(spike total)` de G. Umbral operativo: el congelado OOF por la regla
P≥0.40. El hold-out de G2/G2b y la confirmación de G2b corren, como en F/G,
en el despliegue M2 con preregistro propio y re-entrenamiento — el backtest
del M1 NO se reabre.

## 16) Sensibilidad a la temperatura (H2 de la revisión, 2026-10-28)

El modelo (y G/G2) se entrenó con reanálisis ERA5 (≈ temperatura real) y en
operación se servirá con pronóstico. Para acotar ese skew se re-corrió la CV
(marco t-24, n=58.454) con ruido en las tres temperaturas, en dos modos:
(i) i.i.d. por hora, (ii) **sesgo diario** por ciudad aplicado a todas las
horas del día (modelo más realista de sesgo de pronóstico). σ = 2 °C, 3 seeds.
Artefacto `faseH_sensibilidad_temp_cv.json`, script `sensitivity_temp_cv.py`.
CV-only; hold-out intacto.

| modelo | baseline bacc / f1 | i.i.d. Δbacc / Δf1 | sesgo diario Δbacc / Δf1 |
|---|---|---|---|
| logit | 0.5192 / 0.4935 | +0.0005 / +0.0019 | +0.0008 / +0.0020 |
| RF | 0.5016 / 0.5072 | +0.0032 / +0.0048 | +0.0022 / +0.0035 |

Conclusión: **el error de pronóstico de temperatura (±2 °C) no degrada las
métricas** (Δ ≤ 0,005, del orden del ruido). La temperatura aporta poco (lo
consistente con el balance de features y con que la persistencia domine): el
skew train/serve queda **acotado y no invalida** los resultados reportados.
La mitigación prometida en §4/§10.2.3 queda así **ejecutada y documentada**.

## 17) Hold-out honesto del detector (G + G2b) — preregistro de despliegue M2 (2026-12-03)

**Escrito ANTES de correr la evaluación.** Cierra la deuda de §13/§14/§14bis: la
confirmación en hold-out del detector day-level, como decisión de despliegue M2.

- **Hold-out**: 2026-07-01 → 2026-09-29 (invierno; ~91 días), jamás usado en CV ni en
  la selección de features/estimadores.
- **Config congelada (sin re-tuning)**: features G2b sin valle (`FEATS_N` +
  `pico_ayer`/`resto_ayer` + `FEATS_C`); estimadores de `estructuras_dia`:
  **total=RF, pico=RF, resto=logit** (§14/§14bis).
- **Umbrales OOF congelados** (regla máx recall s.t. P≥0.40): total **0.227** (RF),
  pico **0.3173** (RF), resto **0.4271** (logit). NO se recalculan en hold-out.
- **Métrica primaria**: PR-AUC por target (total/pico/resto).
- **Secundaria**: P/R/F1 al umbral congelado + conteos TP/FP/FN + frecuencia predicha.
- **Baselines**: base rate (siempre alarma) y persistencia (`spikes_ayer>=1` para total;
  `pico_ayer`/`resto_ayer` para los bloques).
- **Disciplina**: UN solo disparo; ningún resultado del hold-out se usa para re-entrenar,
  re-elegir modelo ni re-tunear umbrales. Artefacto: `model/artifacts/holdout_detector.json`.
- **Salvedad de prevalencia**: el hold-out es invierno (más difícil; menos Spike que el
  train medio). PR-AUC es la lectura que sobrevive el shift; P/R al umbral puede caer por
  prevalencia y NO se interpreta como degradación.
- **Si no supera a la persistencia**: se documenta como negativo y NO se reabre el
  backtest; el despliegue de ese target pasa a persistencia.

### Resultado del hold-out (2026-12-03, un solo disparo)

Artefacto: `model/artifacts/holdout_detector.json`. Hold-out: 91 días
(2026-07-01 → 2026-09-29). Configuración congelada de §17; umbrales OOF fijos
(no recalculados).

| target (modelo) | PR-AUC modelo | PR-AUC persist | P | R | F1 | freq_pred |
|---|---|---|---|---|---|---|
| total (RF) | **0.5767** | 0.4929 | 0.356 | 0.955 | 0.518 | 0.648 |
| pico (RF) | **0.6093** | 0.4711 | 0.444 | 0.952 | 0.606 | 0.494 |
| resto (logit) | **0.4622** | 0.2525 | 0.296 | 0.889 | 0.444 | 0.297 |

Prevalencia en hold-out: total 24,2% · pico 23,1% · resto 9,9%. Persistencia
(P/R/F1): total 0.636/0.636/0.636 · pico 0.619/0.619/0.619 · resto 0.444/0.444/0.444.

Lectura:
1. **Métrica primaria (PR-AUC): el modelo le gana a la persistencia en los tres
   targets** (+0.084 total, +0.138 pico, +0.210 resto). El criterio preregistrado
   ("supera a la persistencia") se cumple en la métrica primaria.
2. **Al umbral congelado la precisión cae por prevalencia** (total P=0.356 < 0.40):
   el umbral 0.227 se fijó en CV y en el hold-out invernal el modelo sobre-predice
   (freq_pred 0.648 vs prevalencia 0.242). Es exactamente la salvedad registrada:
   P/R a umbral fijo no es la lectura que sobrevive el shift; PR-AUC sí.
3. En F1 al umbral congelado, total queda debajo de la persistencia (0.518 vs 0.636);
   pico/resto quedan a la par (0.606 vs 0.619 · 0.444 vs 0.444), con mucho más
   recall y menos precisión.
4. **Consecuencia operativa (sin re-tuning en hold-out)**: el detector queda
   validado por PR-AUC, pero el umbral de operación debe recalibrarse de forma
   rolling/out-of-fold en producción (nunca sobre este hold-out). El tool de M4
   reporta la probabilidad y, si se necesita un corte, el umbral recalibrado.
