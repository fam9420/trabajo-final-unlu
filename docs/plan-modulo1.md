# Plan Módulo 1 — Clasificador de Banda del Costo Marginal (MEM) — v2.1

v2.1: alcance del proyecto actualizado a subsistema **Centro + Cuyo** y M3 solo solar
(Cuyo, parques conectados al subsistema). **No afecta el scope del M1** (sigue a nivel
sistema nacional); solo cambia el contexto de los módulos 2-4.

v2.0 conforme al AGENTS.md actualizado (programas oficiales UNLu + ~20 h de
presupuesto). Cambios clave vs v1.0: **target = costo marginal operativo** (no el
precio sancionado), **sin API en este módulo** (FastAPI pasa a M2), features de
generación por tecnología rezagada, temperatura GBA/Córdoba/Rosario, bandas por
terciles con Spike condicional, modelos baseline ingenuo + logit + **Random Forest**,
y reflexión ética como entrega obligatoria.

Proyecto: clasificador de banda del costo marginal horario del MEM (Bajo/Medio/Alto,
Spike solo si el histórico tiene casos suficientes). Base para reuso en M3.

## Entorno (ya resuelto en Fase 0)

- Repo único + venv compartido (`venv + pip`, Python 3.11). M3 abre venv propio solo si hay conflictos.
- `requirements.txt` seccionado por módulo.
- OneDrive: excluir de sync `.venv/`, `data/` y `.git/`.
- Repo remoto: github.com/fam9420/trabajo-final-unlu (main).

## Fuentes (verificado end-to-end salvo donde se indique)

- **Target**: `GET /pub-svc/public/especial/costoMarginal` → costo marginal operado hora a hora ($/MWh, con máquina marginal) + `detalleDemanda` con **demanda real y prevista horaria del SADI**. Verificado ✓
- **Contexto regulatorio (no feature)**: `precioMercadoDef` (precio definitivo, hora 99, serie nacional única área `MERCADO`). Verificado ✓ — sirve para documentar regímenes regulatorios (muestra con precio administrado `PSMSR` plano vs CM variable). Guardar ambas series.
- **Generación por tecnología horaria**: endpoint `generation-ws` / otro NEMO del catálogo — **PENDIENTE de verificación** (no estaba en el Swagger de pub-svc). Tarea 1.1.
- **Clima**: Open-Meteo ERA5 horario — temperatura en **GBA / Córdoba / Rosario** (zonas de demanda del spec). (Los puntos de los propios parques solares de Cuyo — irradiancia, nubosidad, temp, viento — quedan para M3; esa lista de parques debe definirse temprano porque condiciona el recorte de 132 kV del M2.)
- **Calendario**: feriados AR con `holidays`.
- Swagger: https://api.cammesa.com/pub-svc/swagger-ui.html · PDFs (Documentación API Web + Manual Margo) como referencia; Margo = plan B de backfill bulk.

## Contrato M1↔M3 (congelar en Fase 2)

- **Schema parquet canónico**: `timestamp` (hora local America/Argentina/Buenos_Aires) · `costo_marginal_ars_mwh` (target) · `demanda_real_mw` · `demanda_prevista_mw` · `gen_termica_mw` · `gen_hidraulica_mw` · `gen_nuclear_mw` · `gen_eolica_mw` · `gen_solar_mw` · `temp_gba_c` · `temp_cba_c` · `temp_ros_c` · (contexto: `precio_spot_ars_mwh` para el análisis de regímenes)
- Pipeline climático compartido en `common/` (mismo fetch/parse; M3 define sus propios puntos)
- Documentado: en entrenamiento el clima es reanalysis (ERA5); en inferencia (M2/M4) será forecast — misma estructura de features.

## Checklist por fases (~15-19 h, entra en las ~20 h del módulo)

### Fase 0 — Setup (hecha)
- [x] 0.1 git init + .gitignore + README + repo remoto origin (main publicado en GitHub)
- [x] 0.2 Estructura + pyproject + venv (Python 3.11) + editable install + commit inicial

### Fase 1 — Ingesta (4-5 h)
- [x] 1.0 (0.5 h) `catalogoPublicaciones` → `docs/notas-fuentes-cammesa.md` (NEMO, granularidad, vigencia; identificar dónde vive la generación horaria)
- [x] 1.1 (1 h) **Verificar acceso a la serie horaria de generación por tecnología** (generation-ws y alternativas del catálogo) + probe de profundidad histórica (CM, demanda, generación). Muestra 1 mes → parquet
  - Resultado: real-time solo "hoy" (5 min); histórico generación = adjuntos xls/wri de DESPACHO_GENERACION_COMBUSTIBLES (parser en 1.2, feature opcional); demanda histórica via detalleDemanda de CM (desde 2006); costoMarginal exige ventanas <5 días (loader fragmenta en bloques de 4)
- [x] 1.2 Descarga completa 2024-10-01 -> 2026-09-29 (~337 s): CM MERCADO 728/729 dias x 24 h exactos (solo fallo el dia corrupto 2025-11-10), costo 0 -> 778.110 ARS/MWh (spikes ~13x mediana); DEMANDA 17.472 filas 0 nulos; PRECIO_DEF (contexto) confirma administracion (mediana 13.554, max 14.669 plano) + 9 dias corruptos del lado API (2024-10-01..09)
- [x] 1.3 Open-Meteo GBA/Córdoba/Rosario en `common/` (1 GET, 17.520 filas × 24 h, 0 nulos; temp_gba_c/temp_cba_c/temp_ros_c)
- [ ] 1.4 (1 h) Validación (gaps, duplicados, rangos) + loaders con tests sobre muestras congeladas (golden files)

### Fase 2 — Features, EDA y decisión de bandas (3-4 h)
- [ ] 2.1 Merge CAMMESA + clima → dataset unificado con schema del contrato
- [ ] 2.2 Features al spec (Weron/Lago): CM rezagado t-24/t-168 · demanda rezagada y demanda prevista (programada) · generación por tecnología rezagada (hidráulica como proxy de hidraulicidad) · calendario (hora, dow, mes, **feriados**, fin de semana) · temps GBA/CBA/Ros (o promedio ponderado por demanda)
- [ ] 2.3 EDA: distribución del CM (¿regímenes administrados?), formas horarias, años hidrológicos distintos, comparación CM vs precio definitivo (contexto de régimen regulatorio)
- [ ] 2.4 **Decisión documentada en `docs/decisiones-m1.md`**: período (si hay cambio de régimen regulatorio, acotar o marcarlo explícitamente) + bandas por terciles (Bajo/Medio/Alto) + Spike solo si hay casos suficientes en el histórico → `thresholds.json`
- [ ] 2.5 Features congelados (contrato M1↔M3)

### Fase 3 — Entrenamiento (3-4 h)
- [ ] 3.1 **Baseline ingenuo**: banda observada a la misma hora del día anterior (piso obligatorio del spec)
- [ ] 3.2 Split temporal (TimeSeriesSplit, sin shuffle)
- [ ] 3.3 Regresión logística multinomial (baseline lineal interpretable, del programa)
- [ ] 3.4 **Random Forest** (modelo principal, captura interacciones no lineales), con pesos de clase por desbalance
- [ ] 3.5 Comparación en el mismo split → ganador

### Fase 4 — Evaluación honesta (2-3 h)
- [ ] 4.1 Hold-out temporal final (últimos 2-3 meses no vistos)
- [ ] 4.2 Métricas por clase: balanced accuracy, F1 macro, F1/recall por clase, matriz de confusión; tabla comparativa de los 3 modelos mostrando cuánto aporta cada paso de complejidad
- [ ] 4.3 Reporte markdown con resultados reales, sin maquillaje

### Fase 5 — Reflexión ética + reporte final (2-3 h)
- [ ] 5.1 Reflexión específica del dominio (spec): a quién afecta un error de predicción · sesgo por años hidrológicos distintos · drivers omitidos (embalses, gas/GNL, intercambios, cambios regulatorios) · diferencia con los modelos fundamentales de despacho hidrotérmico
- [ ] 5.2 Limitaciones y trabajo futuro documentadas
- [ ] 5.3 Cierre del módulo: reporte final + demo del clasificador (sin API)

> **Fuera de este módulo**: FastAPI (M2 la containeriza y despliega), spike AlphaEarth (AlphaEarth es opcional en M3; se retoma allí), Pyomo, reproducción horaria del SADI.

## Reglas anti-leakage (no negociables)

Nunca contemporáneos al target: CM de la misma hora, demanda real de la misma hora,
generación de la misma hora. Ex-ante legítimos: demanda prevista/programada,
calendario, clima, lags (t-24/t-168).

## Riesgos

1. **Generación por tecnología sin endpoint verificado** → probe en 1.1; plan B: derivar desde reportes de despacho, o descartar esas features con documentación (el baseline CM + demanda + clima se sostiene solo)
2. **Desbalance de clases (Spike escasa)** → terciles + Spike condicional; recall por clase como métrica primaria; máxima historia disponible
3. **Regímenes regulatorios en el histórico** → acotar período o marcarlo en `decisiones-m1.md` (spec)
4. **Tiempo variable (full-time)** → tareas ≤2 h con commit por tarea; funciona con dataset mínimo

## Simplificaciones si el tiempo aprieta

12 meses de ventana de análisis · 1 punto climático (GBA) · sin feature de feriados ·
sin ponderación de temps por demanda · sin tuning de hiperparámetros.
**Nunca se simplifica**: split temporal, hold-out final, métricas por clase, baseline ingenuo, reflexión ética.

## Stretch (solo si sobra tiempo)

Embalses/caudales · consumo gas · potencia disponible (`ordenamientoRes240`) · derivados de `cubrimientoPico` · tuning ligero de RF.

## Cronograma (5-8 h/sem ≈ 3 semanas)

- **Semana 1**: Fase 1 completa
- **Semana 2**: Fase 2 + Fase 3
- **Semana 3**: Fase 4 + Fase 5 + buffer

## Nota de uso (AGENTS.md)

Pasá cada fase de este checklist a un agente de codificación tarea por tarea, no el módulo completo de una sola vez.
