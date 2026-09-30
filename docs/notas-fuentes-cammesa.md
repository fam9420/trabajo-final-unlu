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
  serie nacional (área `MERCADO`), ítems {hora 1-24, area, maquina, precio}. Publish D+1.
- `costoMarginal?fechadesde=F1&fechahasta=F2` (requiere fechahasta): detalle por
  {hora, area, maquina, costo} + `detalleDemanda` {hora, minuto, demandaReal, demandaPrevista}.

## demanda-svc — Demanda y Generación (`/demanda-svc/...`)

- `generacion/ObtieneGeneracioEnergiaPorRegion?id_region=1002` → **tiempo real, intervalos de 5 min, solo día actual**. Campos: sumTotal, hidraulico, termico, nuclear, renovable (agregado, sin separación eólica/solar), importacion. **No sirve para histórico** → ruta documental (`DESPACHO_GENERACION_COMBUSTIBLES`, tabla arriba) o publicación `INFORME_OPERATIVO`.
- `demanda/RegionesDemanda` → IDs de región (1002 = SADI Total)
- `demanda/ObtieneDemandaYTemperaturaRegion` + `...ByFecha` → demanda real/prevista **+ temperatura** promedio por región (real, ayer, semana anterior, prevista)
- `demanda/DiasFeriados?desde=&hasta=` → feriados oficiales CAMMESA (alternativa a lib `holidays`)
- `demanda/EmbalsesyCuencas` → caudales entrante/turbinado/vertido, cotas (stretch hidro)
- `demanda/EstacionesTransformadoras`, `TensionesNominales`, `IntercambioCorredoresGeo` (GeoJSON) → útiles para M2/M4

## Decisiones abiertas (→ tarea 1.1)

1. **Generación horaria histórica por tecnología**: probar filtros de fecha del endpoint
   real-time (probablemente no), y si no, plan B: parsear adjuntos de
   `DESPACHO_GENERACION_COMBUSTIBLES` (machine-level por día desde 2002) o
   `PARTE_POST_OPERATIVO_UNIF`/`INFORME_OPERATIVO`.
2. Demanda horaria: `detalleDemanda` de costoMarginal (verificada) vs endpoints de
   demanda-svc (probar rango de fechas para el histórico por región).
3. Granularidad de la generación: el spec da térmica/hidráulica/nuclear/**renovable
   agregada** — sin corte eólica/solar → tratar "renovable" como feature única y
   documentar limitación (el corte eólica/solar es de M3, que usa generación por central).

## Referencias

- `Documentacion API Web.pdf` (reposado en el repo) — doc oficial v1.2
- Swagger pub-svc y demanda-svc (v2/api-docs)
