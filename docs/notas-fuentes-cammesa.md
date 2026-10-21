# Notas — Fuentes de datos CAMMESA (M1)

Fecha de verificación: 2026-09-30. Todas las llamadas accesibles sin OAuth (sección pública).

## Políticas de consulta (ante ausencia de límite documentado)

La documentación oficial **no establece rate limits** para las secciones públicas
(pub-svc y demanda-svc). La única restricción documentada es de **sesiones
simultáneas en la parte segura** (`/secure/*` con OAuth2 keycloak), que no usamos.

Política propia para los scripts de descarga (uso amable):
- Llamadas **secuenciales**, nunca paralelas
- Pausa ≥ 0.5 s entre requests
- Backoff exponencial ante 429/5xx (0 → 2 → 8 s, máx. 3 reintentos) y corte ante error persistente
- Ventanas de fechas acotadas por request (meses completos)

## pub-svc — Publicaciones (`/pub-svc/...`, Swagger: pub-svc/swagger-ui.html)

Modelo: documentos con `version` (fecha-hora de edición) + `detalle` anidado.
Sin OAuth. Profundidad histórica por NEMO según `catalogoPublicaciones`:

| NEMO | Uso en M1 | Desde | Gran. |
|---|---|---|---|
| `COSTOS_MARGINALES_OPERADOS` | **TARGET** + demanda real/prevista (detalleDemanda) | **2006-04-16** | diaria (detalle horario) |
| `PRECIOS_MERCADO_DEF` | context/regímenes (no feature) | 2003-12-06 | diaria (detalle horario) |
| `ORDENAMIENTO_RES_240` | stretch (potencia disponible) | 2003-10-01 | **horaria** |
| `CONSUMO_DIARIO_GAS` (+CD/PD) | stretch (gas) | 2006-07-27 | diaria |
| `CUENCAS_DHIDRAULICOS_UNIF` | stretch (hidro) | 2009-02-25 | diaria |
| `CAUDALES_SEMANALES` | stretch (hidro) | 2016-05-11 | semanal |
| `CUBRIMIENTO_PICO` | stretch (reservas) | 2003-10-01 | diaria |
| `DESPACHO_GENERACION_COMBUSTIBLES` | **fallback generación por tecnología** | 2002-02-01 | diaria (adjuntos) |

Estructuras verificadas con muestras reales:
- `precioMercadoDef?fechadesde=F1&fechahasta=F2` (ISO con offset -03:00): 1 doc/día, hora 99,
  serie nacional (área `MERCADO`), ítems {hora 1-24, area, maquina, precio}. Published D+1.
- `costoMarginal?fechadesde=F1&fechahasta=F2`: detalle por {hora, area, maquina, costo}
  + `detalleDemanda` {hora, minuto, demandaReal, demandaPrevista}.
- **Limitación no documentada**: costoMarginal rechaza rangos ≥ 5 días
  ("El intervalo de fechas debe ser menor a 5 dias") → los loaders fragmentan en
  bloques de 4 días (`date_chunks`), 1 request c/mes de 24 meses ≈ ~90 requests.
- **Áreas**: el costo marginal trae área `MERCADO` (nacional) y a veces `PATAGONIA`
  (zona de precio separada). El target nivel sistema se filtra por `MERCADO`.
- **Probe de profundidad ✓**: 2006-04-16/17 retornan datos completos (24h CM + demanda),
  costo ~45 $/MWh de la época → 20 años de target disponibles.
- Muestra de prueba 2025-08 descargada: 744 h demanda (0 nulos), CM 802 filas
  (0 nulos), costo min/med/max = 0 / 104.437 / 205.785 $/MWh, 74 máquinas marginales.

## demanda-svc — Demanda y Generación (`/demanda-svc/...`)

> Decisión (2026-09-30, `decisiones-m1.md` §8): los endpoints de demanda/temperatura
> por región y de generación por tipo están **descartados como input del M1**
> (sin histórico, valor contemporáneo al target, skew train/serve, redundancia).
> Reservados para M2 (observabilidad) y M4 (tool "estado actual del sistema").

- `generacion/ObtieneGeneracioEnergiaPorRegion?id_region=1002` → **tiempo real, intervalos de 5 min, solo día actual**. Campos: sumTotal, hidraulico, termico, nuclear, renovable (agregado, sin separación eólica/solar), importacion. **No sirve para histórico** → ruta documental (`DESPACHO_GENERACION_COMBUSTIBLES`, tabla arriba) o publicación `INFORME_OPERATIVO`.
- `demanda/RegionesDemanda` → IDs de región (1002 = SADI Total)
- `demanda/ObtieneDemandaYTemperaturaRegion` + `...ByFecha` → demanda real/prevista **+ temperatura** promedio por región (real, ayer, semana anterior, prevista)
- `demanda/DiasFeriados?desde=&hasta=` → feriados oficiales CAMMESA (alternativa a lib `holidays`)
- `demanda/EmbalsesyCuencas` → caudales entrante/turbinado/vertido, cotas (stretch hidro)
- `demanda/EstacionesTransformadoras`, `TensionesNominales`, `IntercambioCorredoresGeo` (GeoJSON) → útiles para M2/M4

## Resultados de probes (tarea 1.1, 2026-09-30)

1. **Generación horaria histórica por tecnología**: el endpoint real-time
   (`ObtieneGeneracioEnergiaPorRegion`) solo devuelve el día corriente en intervalos
   de 5 min. La ruta documental `DESPACHO_GENERACION_COMBUSTIBLES` SÍ existe
   (docs diarios con adjuntos `RPF*.xls`, `dc*.wri`, `dt*.wri`) → requiere parser
   de formatos legacy → tarea en 1.2. **M1 arranca sin features de generación**
   (baseline CM + demanda + clima se sostiene solo); se reincorporan cuando el
   parser esté listo.
2. **Demanda horaria por región**: `demanda-svc ...ByFecha` NO devuelve datos
   históricos (probado 2015/2020: vacío) → demanda histórica = `detalleDemanda`
   del costoMarginal (SADI total, verificada desde 2006). La demanda por región
   histórica queda como trabajo futuro; para el spec alcanza la demanda de sistema.
3. **Límite de rango**: costoMarginal exige ventanas < 5 días — ver sección pub-svc.
4. **Timing de publicación** (probe reproducible en
   `module1/src/ingestion/probes.py::probe_timing_publicaciones`, 2026-09-30):
   `costoMarginal` fecha D → publicado **D+1 ~02:00-02:50**; `precioMercadoPD`
   (programación diaria) fecha D → publicado **D ~02:13**; `INFORME_OPERATIVO`
   fecha D → publicado D+1 ~10:00. Consecuencia (decisiones-m1.md §2bis): marco
   day-of — emisión ~03:00 de D para las 24 h de D; lags same-hour t-24
   disponibles; `demanda_prevista` del día D publicada (PD 02:13).

## Descarga completa (tarea 1.2, 2026-09-30)

Ventana 2024-10-01 → 2026-09-29 (~368×2 requests, 337 s totales con pausa):

- **CM (MERCADO)**: 728/729 días × 24 h exactos, 0 nulos. Costo 0 → 778.110 $/MWh
  (mediana 58.954) — **spikes reales ~13× la mediana**: la clase Spike es viable.
- **Separación de zonas** observable en CM: `NOA NORTE`, `PAT. NOR/SUR CON AMEG`,
  `PATAGONIA`, `RIO GALLEGOS`, `L/ESPERANZA` — eventos de congestión con precio
  por zona; el target nivel sistema queda filtrando `MERCADO`.
- **DEMANDA**: 17.472 filas (exacto), 0 nulos, rango 0-30.065 MW.
- **PRECIO_DEF (contexto, no feature)**: mediana 13.554, max 14.669 $/MWh →
  **confirmado precio sancionado administrado/plano** (ratio max/med ≈ 1.08 mientras
  CM llega a 13×) → valida la decisión del spec de usar CM como target.
  9 días corruptos del lado API al inicio (2024-10-01..09, "For input string"),
  serie arranca 2024-10-10; para contexto es aceptable.
- **Corrección de estimación**: por el límite <5 días, 24 meses ocupan ~184
  bloques por serie (~368×2 GETs), no ~90 como estimado antes.

## Base de Datos Renovables (xlsx mensual de CAMMESA, ed. 2026-08)

Archivo: `Energía Renovables - Base de Datos 2026-08.xlsx` (en el repo, no versionado — binario/dataset público).

- Hojas: `Base de Datos` (principal), `Tabla Resumen Global`, `Seguimiento Gen RENOVAR`, `Tabla Resumen x Central`.
- Principal (`header=1`): 23.057 filas × 11 cols — `AÑO, CENTRAL (nemo), CENTRAL DESCRIPCIÓN, MAQUINA, FUENTE DE ENERGÍA, REGIÓN, PROVINCIA, MES, ENERGÍA GENERADA [GWh], Nueva Generación, (Unnamed)`.
- Cobertura: 2011 → 2026 (mensual), 22 provincias; fuentes: EOLICO, SOLAR, HIDRO <=50MW, BIOMASA, BIOGAS, BIODIESEL (+ filas de resumen "Demanda MEM" a limpiar).
- **Rol: M3** — candidatos a parque solar de Cuyo (potencia proxy por generación mensual, completitud de histórico por central, matching de nombres con CAMMESA, puntos Open-Meteo) + apoyo M4.
- **No es input del M1** (granularidad mensual por máquina, no serie horaria de sistema — `decisiones-m1.md` §8).

## Referencias

- `Documentacion API Web.pdf` (reposado en el repo) — doc oficial v1.2
- Swagger pub-svc y demanda-svc (v2/api-docs)

## Features de oferta (probes Fase C, 2026-10-15 — decisiones-m1.md §10)

Verificación sistemática: día muestra por mes, 2019-10 → 2026-09, ~84 requests/fuente,
secuenciales (política de arriba). Nombres de endpoint correcto (swagger pub-svc):

- **`/pub-svc/public/especial/cuencasDatosHidraulicos`** (Nemo `CUENCAS_DHIDRAULICOS_UNIF`,
  diaria): **VIABLE** — 81/84 meses con doc diarios; ~2.441 días consecutivos
  2019-09→2026-06 (par de huecos aislados; una primera pasada falló 12 días de abril
  2022 y una segunda los resolvió: API inestable, retriable). Estructura: dict por
  cuenca (`situacionCuencaComahue`, `situacionYacyretaSaltoGrande`,
  `situacionCuencaRioSanJuan` (Cuyo: Ullum/Los Caracoles/Punta Negra — útil M2/M3),
  Patagónica, Río Grande) con llaves de texto: `Turbinado X`, `Vertido X`,
  `Cota Hoy/Min/Max X`, caudales de río. Publicado ~10:50 del mismo día → el doc de
  D-1 está disponible a la emisión de D (ex-ante). Lado API:
  `/demanda-svc/demanda/EmbalsesyCuencas` exige `ids_cuencas` (List param).
  Rol M1: features hidro preregistradas y descartadas por CV (test negativo, §10).
  Parquet: `data/raw/cammesa/cuencas_hidraulicas.parquet` (agregados by cuenca;
  `turbinado_cuyo` incompleto 27% — insumo M2/M4).
- **`/pub-svc/public/especial/consumoGas`** (Nemo CONSUMO_DIARIO_GAS): **MUERTA
  para la ventana** — cubre 2019-10→~2020-04, 0 docs desde 2021. Además es
  nominación por máquina con resoluciones (RES 599/659/6866/7584), no consumo
  agregado; parseo complejo y semántica incierta.
- **`/pub-svc/public/especial/ordenamientoRes240`** (ORDENAMIENTO_RES_240,
  **horaria**, `potenciaDisponible`/`potenciaAcumulada` por máquina + cubrimiento
  de pico por área MERCADO): **MUERTA para la ventana** — solo 2020 (24 docs/día),
  0 desde 2021. En 2020 habría sido insumo ideal (potencia disponible); quedan
  los xls de CAMMESA o el INFORME_OPERATIVO como futura ruta.
- `consumoGasCD` (CONSUMO_GAS_CD) y `consumoGasPD`: nominaciones por máquina
  (prog. diaria/contrato) — mismo patrón de cobertura, sin uso como serie.
## ILLEGIBLE (a limpiar del endpoint progr.)