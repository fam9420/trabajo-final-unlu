# Sondeo — Base PSS/E del SADI → pandapower (M2 → M4)

Fecha: 2026-12-15. Alcance: sondeo mínimo (~2 h), **no evaluado**; sin recorte Centro+Cuyo
ni validación completa. Solo veredicto de factibilidad.

## Veredicto

**Se complica → Plan B: red IEEE para el M4.**

Se consiguió el caso real del SADI (copia pública del `.raw` de CAMMESA en el release
`v1.0-data` de PyPSA-AR) y se probó la conversión: GridCal y ANDES **parsean** el caso
completo, pero **no producen un pandapower equivalente que resuelva de forma fiel**.
GridCal parsea hasta los 636 transformadores de 3 devanados pero su flujo de carga falla
y su exportador MATPOWER está roto; ANDES convierte a pandapower con dos parches menores,
pero aplana los 3W, asigna mal el slack y pandapower **no converge** en la red principal
(ni siquiera inicializando con la solución almacenada del `.raw`). Con el criterio de
corte (~2 sesiones) se pasa al plan B (red IEEE) para el M4.

## P1 — Fuente, acceso y formato

| Ítem | Resultado |
|---|---|
| Página CAMMESA | `cammesaweb.cammesa.com/download/base-de-datos-para-estudios-electricos-en-el-sadi-formato-pss-e/` — 1 archivo, 10.91 MB, ed. 2615 (14/12/2026) |
| Acceso directo CAMMESA | **BLOQUEADO**: "Please login to download" → login SSO; probado `?wpdmdl=37838` → login (HTML 5 KB). El texto "or download free `[free_download_btn]`" es shortcode sin renderizar |
| **Copia pública usada** | **`github.com/FTDT-PyPSA/PyPSA-AR/releases/tag/v1.0-data`** → asset **`ver2526pid.raw` (3,2 MB)**. Es el caso real que usó PyPSA-AR (atribución: CAMMESA, Gerencia de Estudios Eléctricos; espejo: FTDT-PyPSA). El repo no versiona el archivo; lo publica como release externo |
| Formato | PSS/E RAW **v34.9**, `SBASE=100 MVA`, `BASFRQ=50 Hz`; título: `PICO HÁBIL DIURNO DEL VERANO 25/26 DEMANDA SADI 30960 MW`. Línea 1: `@!IC, SBASE, REV, ...` |
| Contenido del caso (sección BUS) | **4.648 barras** (132 kV: 1.409; 13 kV: 495; 33 kV: 493; 66 kV: 305; 220 kV: 211; 500 kV: 132; 326 barras IDE=4 aisladas/fuera de servicio); **1.600 cargas** (1.490 en servicio, 36.319 MW); **971 generadores**; 2 barras slack (87 `INF B1` y 2620 `ATU2NUCL`). Solución almacenada: Vm 0,796–1,157 p.u. (mediana 1,002) |
| Unifilares | **Públicos**: `cammesaweb.cammesa.com/esquemas-unifilares/` — 14 ítems (área/tensión y geográficos), 04/12/2026; PDFs vía `?wpdmdl=<id>` (verificado: PDF 1,59 MB). Incluye Cuyo y Centro |
| Planillas BNP | **Públicas pero NO sirven como datos**: `cammesaweb.cammesa.com/planillas-bnp/` — 9 `.xlsx` descargables sin login, pero son **plantillas vacías** (formularios con definición de campos que las empresas envían a `BDE@cammesa.com.ar`) |
| GeoSADI | **Público y útil, pero no alcanza**: `cammesaweb.cammesa.com/geosadi/` (FeatureServer `services8.arcgis.com/k9w4Hqqa7bCjf7Ce/.../GeoSADI_WFL1`). 1.334 líneas (geometría + Longitud, R/X/B por km, Tensión; 500 kV: 112, 220 kV: 40, 132 kV: 1.026), 1.137 estaciones, 436 centrales. **Falta** transformadores, cargas nodales, despacho por escenario, topología de barras/shunts y estado base resuelto |
| Condiciones de uso | Se deja como **fuente pública con atribución CAMMESA**; el acceso oficial sigue con login. La copia usada proviene de un release de terceros (PyPSA-AR), no del canal oficial |

## P2 — Prueba de conversión

Entorno temporal separado (Python 3.11.9), sin tocar `.venv` ni `requirements.txt`:
pandapower 3.5.6 · GridCalEngine 5.4.1 (renombrado VeraGrid) · andes 2.0.0 · numpy 2.4.6 ·
scipy 1.17.1.

### Caso real `ver2526pid.raw` (SADI)

| Ruta | Resultado |
|---|---|
| **GridCalEngine 5.4.1** | Parseo OK en 7 s: **5.368 buses** (incluye internos de 3W), 2.918 líneas, **1.643 trafos 2W + 636 trafos 3W**, 971 gens, 1.600 loads, 262 shunts. **PF falla**: `ValueError: matmul dimension mismatch (9092 vs 9071)`. Exportador MATPOWER roto (`to_matpower` → `TypeError`; `save_file` solo escribe `.gridcal`/`.ejson`, no `.m`) |
| **ANDES 2.0.0** | Requiere quitar la línea `@!...` del header para parsear. Parsea: 5.368 buses, 6.469 líneas, 621 shunts, 1.600 PQ (110 fuera de servicio), 969 PV, 2 slack, 971 StaticGen; su PFlow reporta converged pero con 63 islas sin slack (barras aisladas). `to_pandapower(verify=False)` falla por un bug menor en `_rename` (int+str); parcheado en runtime convierte en 0,3 s a: **5.368 buses, 2.932 líneas, 3.537 trafos** (los 3W quedan aplanados a equivalente estrella: `trafo3w=0`), 971 gens (671 en servicio), 1.600 loads (1.490 = 36.319 MW), 621 shunts |
| **Pandapower sobre lo convertido** | Sin arreglos: solo resuelve una isla de 2 barras (el slack asignado cae en `INF B1`, barra 87); la componente principal de 4.712 barras queda con `res_bus = NaN`. Agregando `ext_grid` en el slack real `ATU2NUCL` (barra 2620) y resolviendo solo la componente principal: **`runpp` no converge** (100 iteraciones), tanto con arranque plano como inicializado con la solución almacenada del `.raw`. Avisos `CM=2 conversion issue: |Y|^2 < G^2` en algunas ramas. No reproduce la solución base (500 kV: 0,947–1,045; 220 kV: 0,925–1,102; 132 kV: 0,889–1,064 p.u.) |

### Casos públicos chicos (control)

| Ruta | IEEE14 | IEEE39 | Trafo 3 devanados (WSCC9) |
|---|---|---|---|
| ANDES → `to_pandapower(verify=True)` | OK, converge: 14 bus / 16 línea / 4 trafo | OK, converge: 39 bus / 34 línea / 12 trafo | Convierte (10 bus, `trafo3w=0`: 3W aplanado), pero **`runpp` no converge** |
| GridCalEngine | Parsea y PF converge (15,6 s) | Parsea y PF converge (38,3 s) | **Falla el parser** del 3W: `ValueError: not enough values to unpack (expected 17, got 16)` |

Lectura:

- La ruta operativa sin código propio es **ANDES `to_pandapower`**; sirve en casos 2W
  chicos, pero en el SADI real falla por: 3W aplanados, slack mal asignado
  (equivalente `INF B1` aislado), islas sin referencia y no convergencia de `runpp`.
- GridCal es el único que preserva los 636 trafos 3W y el modelo de líneas, pero su
  solver y su exportador MATPOWER no están utilizables en esta versión.
- Enderezar esto exige trabajo de modelado no trivial (equivalente de slack, islas,
  3W, taps/compensadores, validación contra la solución almacenada), fuera del
  presupuesto de ~2 sesiones del sondeo.

### Intentos adicionales

- Se aisló la componente principal con GridCal (4.686 barras), se dejó como referencia
  `ATU2NUCL` y se activó la inicialización con la solución almacenada: el NR devuelve
  `converged=False`. En pandapower se probaron `nr`, `iwamoto_nr`, `bfsw`, `fdbx` y `gs`
  con 300 iteraciones; ninguno resolvió la componente principal.
- Se probó el sucesor actual `VeraGridEngine 6.7.1`: el parser RAW v34 falla antes del
  flujo (`ValueError: too many values to unpack`, sección `facts.py`).
- Resultado del corte: no es un problema solucionable agregando solo otro algoritmo de
  Newton; requiere corregir el modelo importado y sus controles/topología.

## P3 — Implicancias para M4

- **M4 usa red de prueba IEEE** (plan B del spec del M4), con la misma arquitectura
  (pandapower + MCP + LLM).
- El `.raw` real ya está localizable (release `v1.0-data` de PyPSA-AR): si se decide
  invertir más tiempo, la línea a intentar es GridCal (modela 3W) + puente propio a
  pandapower, con validación contra la solución almacenada; no entra en el presupuesto
  actual.
- Unifilares y GeoSADI públicos sirven como referencia topológica y nombres legibles.

## Reproducibilidad (temporal, fuera del repo)

- venv: `%TEMP%\opencode\pp-survey\venv` (Python 3.11.9)
- pip: `pandapower==3.5.6 GridCalEngine==5.4.1 andes==2.0.0`
- caso real: `%TEMP%\opencode\pp-survey\sadi\ver2526pid.raw`
  (`github.com/FTDT-PyPSA/PyPSA-AR/releases/tag/v1.0-data`)
- scripts: `%TEMP%\opencode\pp-survey\{test_route_gridcal,test_route_andes,test_andes_sadi_patch,test_fix_ref,diag_sadi3}.py`
- casos chicos: `site-packages/andes/cases/{ieee14,ieee39,wscc9}`

## Referencias

- CAMMESA — Base de Datos para Estudios Eléctricos en el SADI (Formato PSS/E):
  `https://cammesaweb.cammesa.com/download/base-de-datos-para-estudios-electricos-en-el-sadi-formato-pss-e/`
- PyPSA-AR (FTDT) — release de datos: `https://github.com/FTDT-PyPSA/PyPSA-AR/releases/tag/v1.0-data`
- CAMMESA — Esquemas Unifilares: `https://cammesaweb.cammesa.com/esquemas-unifilares/`
- CAMMESA — GeoSADI: `https://cammesaweb.cammesa.com/geosadi/`
- ANDES: `andes.interop.pandapower.to_pandapower`; GridCalEngine/VeraGrid (parser PSS/E RAW 29–35)
