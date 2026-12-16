# Fase 5 — Pruebas y análisis (Módulo 2)

## 1. Arquitectura desplegada (la que se midió)

- **GCP `unlu-ia-murillo`**, región/zona `us-central1` / `us-central1-a`.
- **GKE zonal `m2-dev-gke`**, 1 nodo **e2-medium** (2 vCPU / 4 GB). Se subió de
  e2-small a e2-medium porque los pods de sistema de GKE consumen ~800 MB por
  nodo y e2-small no alcanzaba para postgres + modelo × N (los pods quedaban
  Pending por "Insufficient memory").
- **Servicio `model`**: FastAPI + uvicorn, imagen `model:v2` (bundle
  `spike_detector.joblib` 6.95 MB horneado). Modelos: RandomForest (total, pico)
  + LogisticRegression (resto), 15 features. Se fijó `n_jobs=1` al cargar.
  Deployment + Service `:8081` + HPA (2→8 réplicas, objetivo CPU 60%).
- **Postgres** (StatefulSet + PVC) con el esquema del ciclo de vida.
- **`jobs-exporter`** (`/metrics`) + CronJobs `jobs-ingest` / `jobs-actuals`.
- **Generador de carga**: k6 (`grafana/k6:2.3.0`) como **Job dentro del clúster**,
  escenario `constant-vus`, `SLEEP=0`, `DURATION=20s`, contra
  `http://model:8081/predict`. Se fijaron las réplicas (1/3/5) desactivando el
  HPA durante la prueba y restaurándolo al final.
- Herramienta: `scripts/loadtest-matrix.ps1` (matriz réplicas × VUs).

## 2. Resultados (réplicas × carga concurrente)

| Réplicas | VUs | avg (ms) | p95 (ms) | rps | fail % |
|---|---|---|---|---|---|
| 1 | 1 | 150.5 | 190.8 | 6.63 | 0.00 |
| 1 | 2 | 566.1 | 624.5 | 3.53 | 0.00 |
| 1 | 5 | 1610 | 1950 | 3.05 | 0.00 |
| 1 | 10 | 3230 | 3880 | 3.02 | 0.00 |
| 3 | 1 | 150.0 | 194.0 | 6.65 | 0.00 |
| 3 | 2 | 152.5 | 199.9 | 13.06 | 0.00 |
| 3 | 5 | 366.9 | 869.0 | 13.46 | 0.00 |
| 3 | 10 | 1500 | 1740 | 6.57 | 0.00 |
| 5 | 1 | 149.8 | 194.3 | 6.65 | 0.00 |
| 5 | 2 | 181.6 | 244.6 | 10.97 | 0.00 |
| 5 | 5 | 375.7 | 610.5 | 13.23 | 0.00 |
| 5 | 10 | 642.8 | 1400 | 15.23 | 0.00 |

## 3. Análisis

1. **Cero errores en las 12 celdas** (0.00% `http_req_failed`): el servicio no
   tira requests ni a 10 VUs con 1 réplica; las respuestas se degradan en
   latencia, no en disponibilidad.
2. **Latencia base por request ≈ 150 ms** (p95 ≈ 190 ms), **independiente de las
   réplicas y del fix `n_jobs=1`**. Se probó la hipótesis de que el overhead de
   hilos de joblib explicaba la latencia; el fix se desplegó (`model:v2`) y **la
   latencia no bajó** → el costo está en el camino de la petición (construcción
   del DataFrame + 3 `predict_proba` de sklearn en Python sobre el vCPU
   compartido) y no en `n_jobs`. Queda documentado como limitación/optimización
   futura (p. ej. evitar pandas en el camino caliente).
3. **1 réplica satura con poca concurrencia**: con 2 VUs el throughput cae a
   ~3.5 rps y la latencia sube a 566 ms; con 10 VUs llega a 3.2 s (cola). El
   servidor serializa el trabajo CPU-bound por request.
4. **Más réplicas sí agregan capacidad** en carga concurrente: a 2–5 VUs pasa de
   ~3 rps (1 réplica) a **~13 rps** (3 y 5 réplicas) manteniendo p95 en
   200–870 ms. Con 10 VUs, 5 réplicas dan el mejor resultado (~15 rps, p95
   1.4 s) frente a 1 réplica (3.2 s / 3 rps).
5. **A 1 VU el throughput es ~6.6 rps con cualquier cantidad de réplicas**:
   el límite es el cliente (1 VU = 1 request cada ~150 ms), no el servidor.
   La ganancia de réplicas aparece cuando hay concurrencia.
6. **El HPA aporta bajo carga concurrente, no en la operación normal**: el caso
   de uso real es ~24 predicciones/día + 3 números de spike, con el servicio
   prácticamente ocioso; el escalado por CPU sirve para absorbers picos y
   disponibilidad, pero el trabajo pesado del sistema es batch (ingesta y
   reentrenamiento), no el plano HTTP. (Coincide con la observación del
   profesor: "¿qué le da trabajo al HPA?" — casi nada en régimen normal.)

## 4. Ciclo de entrenamiento (5.3)

- `python -m module1.src.train.export_detector`: fit final de 3 modelos sobre
  2448 días (2019-10-09 → 2026-06-30) en **~18 s**, bundle de **6.95 MB**.
- Hold-out honesto (`docs/decisiones-m1.md` §17): PR-AUC total 0.577 / pico
  0.609 / resto 0.462; supera a la persistencia en los 3 targets (métrica
  primaria). Al umbral congelado cae la precisión por cambio de prevalencia
  (documentado; el umbral se recalibra en producción).
- Versionado: `vYYYYMMDD_HHMMSS` + `metadata.json`; la promoción reemplaza la
  versión activa solo si mejora estrictamente el PR-AUC promedio (empate no
  promociona). Esquema y regla en `model/lifecycle/`.

## 5. Limitaciones / trabajo futuro

- Reducir la latencia por request (evitar pandas/DataFrame en el camino caliente;
  cachear/transformar numéricamente) — bajaría el ~150 ms base.
- Ajustar `resources.requests` del modelo (256Mi está holgado) y permitir
  `node_count`/tamaño según réplicas objetivo.
- Medir con carga más larga y con HPA activo para ver el escalado automático
  real (acá se midió con réplicas fijas).
- No es un estudio de acceso ni de capacidad de producción: es sobre un caso
  base público y una configuración de cátedra.
