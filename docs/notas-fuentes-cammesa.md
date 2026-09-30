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

## Referencias

- `Documentacion API Web.pdf` (reposado en el repo) — doc oficial v1.2
- Swagger pub-svc y demanda-svc (v2/api-docs)
