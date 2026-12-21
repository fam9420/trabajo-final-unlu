# Módulo 2 — Despliegue de un servicio de ML sobre la red eléctrica argentina

Trabajo Final — Diplomatura de Posgrado en Desarrollo de Soluciones de IA Generativa en la Nube (UNLu)
Curso 2 — Infraestructura Tecnológica para Inteligencia Artificial
Autor: Agustín Murillo · Repo: fam9420/trabajo-final-unlu · Proyecto GCP: unlu-ia-murillo

## Contexto

El Mercado Eléctrico Mayorista (MEM) argentino publica, hora a hora, el **costo marginal
operativo**: el costo de producir un MWh adicional, fijado por la unidad marginal
despachada. Es una señal que mueve decisiones reales —despacho de generación, uso de
combustibles, importación/exportación y comercialización— aunque no determina la tarifa
del usuario residencial (que es plana). En el Módulo 1 se entrenó un **detector de
spikes**: días con horas de costo inusualmente alto respecto de su propio régimen
reciente.

Este Módulo 2 lleva ese detector a **producción en Google Cloud**. El objetivo no es
solo servir el modelo, sino montar la **plataforma reutilizable** del proyecto
integrador: infraestructura como código, contenedores, Kubernetes, CI/CD con OIDC,
ciclo de vida versionado del modelo y una base de datos para analizar el comportamiento
del sistema. El Módulo 4 reutilizará esta misma plataforma para el agente conversacional
(LLM + MCP).

Fuentes: **CAMMESA** (costo marginal operado y demanda del SADI) y **Open-Meteo**
(temperatura de GBA, Córdoba y Rosario), ambas públicas.

**Qué se desplegó.** El servicio responde una pregunta concreta para cada día: ¿cuál es
la probabilidad de que mañana haya un pico de precio, y en qué franja del día (pico de
18 a 23 h o resto de 5 a 18 h)? Son tres modelos chicos de scikit-learn —dos Random
Forest y una regresión logística— que combinan 15 datos conocidos a la hora de
pronosticar: el precio y la demanda de los días previos, la temperatura de las tres
zonas, el calendario y cuántos picos hubo en los últimos días.

**Entrenamiento local.** El modelo se entrenó en la computadora local (no en la nube)
sobre ~7 años de historia del MEM (2019–2026, ~61.000 horas), en unos 18 segundos, y el
resultado es un único archivo de 6,95 MB. Ese archivo se incluye dentro de la imagen
del servicio al construirla, y el contenedor lo carga al arrancar: la nube solo lo
sirve, no lo reentrena. Los umbrales de decisión se fijaron una sola vez con datos de
validación, antes de mirar el período de prueba.

La decisión metodológica central está en `docs/decisiones-m1.md`: validación
**cronológica** (nunca mezcla aleatoria de fechas), baseline de persistencia, y un
**hold-out honesto** (invierno 2026) preregistrado que el detector supera en PR-AUC.

## 1. Caso de estudio y objetivo

El Módulo 1 construyó un **detector de spikes del costo marginal operativo horario del
MEM** (CAMMESA): a partir de datos históricos disponibles ex-ante (costo marginal
rezagado, demanda prevista/rezagada, temperaturas de GBA/Córdoba/Rosario, calendario y
episodios recientes de spikes), estima la probabilidad de que el día D tenga al menos
un spike de costo en algún horario y en los bloques tarifarios **pico** (18-23 h) y
**resto** (5-18 h). Los modelos son Random Forest (total y pico) y Regresión Logística
(resto), con 15 features.

El objetivo del Módulo 2 es llevar ese modelo a **producción en Google Cloud**:
infraestructura como código (OpenTofu/Terraform), contenedores, Kubernetes en GKE,
CI/CD con GitHub Actions y OIDC, un servicio de entrenamiento/versionado y una base de
datos para el ciclo de vida, con el foco puesto en la reproducibilidad y en la
evaluación honesta del modelo.

## 2. Arquitectura

```
GitHub (repo) ── Actions (OIDC, sin claves) ──▶ GCP
  ├─ ci.yml   : pytest + build model/jobs + smoke /healthz + push a Artifact Registry
  └─ deploy.yml (manual): terraform apply (env dev/prod) + helm upgrade --install

GCP unlu-ia-murillo (us-central1 / us-central1-a)
  ├─ Artifact Registry trabajo-final : imágenes model y jobs
  ├─ GCS unlu-ia-murillo-m2-models   : modelos versionados + metadata.json
  ├─ GCS unlu-ia-murillo-tfstate     : state remoto de Terraform (prefix m2/dev)
  ├─ IAM: WIF github-pool/github-provider; SAs ci-artifact-writer y gh-deployer
  ├─ Budgets: alerta-unlu (100 USD) + M2 monthly budget (30 USD)
  └─ GKE zonal m2-dev-gke (1 nodo e2-medium; node pool autoscaling 1..3)
       ├─ Deployment model (FastAPI, :8081) + Service + HPA (2..8, CPU 60%)
       ├─ StatefulSet postgres + PVC (6 tablas + vista prediction_accuracy)
       ├─ CronJobs jobs-ingest / jobs-actuals + PVC cammesa-data
       └─ Deployment jobs-exporter (:8090, /metrics) para frescura y precisión rodante
```

![Diagrama de arquitectura](arquitectura.png)

## 3. Decisiones de diseño

- **Qué se sirve**: el detector G+G2b (3 probabilidades día-level) en lugar del
  clasificador de banda de 4 clases, porque en el M1 los modelos que superan a la
  persistencia de forma clara son los detectores de spike (PR-AUC ~0.6 frente a ~0.4).
  El artefacto es un bundle `spike_detector.joblib` con los tres modelos y los umbrales
  OOF congelados.
- **Entrenamiento local + artefacto horneado en la imagen**: el entrenamiento final
  (`module1/src/train/export_detector.py`) corre local en ~18 s sobre 2448 días y el
  `Dockerfile` del servicio copia el bundle; en runtime el contenedor solo carga
  `model.joblib`. Los datos crudos (`data/raw`) son locales y no se versionan; entrenar
  en un Job de GKE no aportaría beneficio para este tamaño de modelo.
- **GKE zonal con node pool e2-medium**: se empezó con e2-small, pero los pods de
  sistema de GKE consumen ~800 MB por nodo y no alcanzaba para postgres + modelo × N
  (pods Pending por memoria). Se subió a e2-medium (4 GB) y el pool queda acotado
  (autoscaling 1..3) para no quemar presupuesto.
- **Stateful en el clúster**: Postgres en un chart propio (StatefulSet + PVC) en lugar
  de Cloud SQL, para mantener costo bajo y apagar todo con el clúster. El schema cubre
  `models`, `predictions`, `actuals`, `requests`, `ingestions`, `evaluations` y la vista
  `prediction_accuracy` (predicho vs real).
- **CI/CD con OIDC**: Workload Identity Federation, sin claves JSON. Un SA
  `ci-artifact-writer` publica imágenes y un `gh-deployer` aplica Terraform/Helm. Los
  tags son el SHA del commit (y semver `vX.Y.Z` en release), nunca `latest`.
- **Presupuesto**: se conserva el budget de cuenta `alerta-unlu` (100 USD) y se agrega
  uno propio del proyecto por IaC (`M2 monthly budget`, 30 USD, umbrales 50/90/100 %).
- **Ciclo de vida**: versionado `vYYYYMMDD_HHMMSS` en GCS con `metadata.json`, registro
  en Postgres y regla de promoción: una versión nueva reemplaza a la activa solo si
  mejora estrictamente el PR-AUC promedio (un empate no promociona).
- **Evaluación honesta**: preregistro del hold-out (invierno 2026-07-01 a 2026-09-29) en
  `docs/decisiones-m1.md` §17, un solo disparo, sin re-tuning.

## 4. Ciclo de vida del modelo y datos

- **Datos**: CAMMESA (costo marginal operado y demanda del SADI) y Open-Meteo
  (temperatura de GBA, Córdoba y Rosario), públicas. Ventana 2019-10-09 a 2026-06-30
  para entrenar (2448 días con features completas).
- **Features (15)**: `spikes_ayer`, `spikes_tarde_ayer`, `spikes_7d`,
  `cm_max_ayer_rel`, `cm_tarde_ayer_rel`, `dem_prev_max`, `temp_gba_max_ayer`,
  `temp_cba_max_ayer`, `temp_ros_max_ayer`, `pico_ayer`, `resto_ayer`, `dow`, `mes`,
  `feriado`, `es_fin_de_semana`. Todas disponibles a la emisión (~03:00 de D).
- **Hold-out honesto** (91 días): PR-AUC modelo vs persistencia — total 0.577 vs 0.493,
  pico 0.609 vs 0.471, resto 0.462 vs 0.253. El modelo supera a la persistencia en la
  métrica primaria en los tres targets. Al umbral congelado la precisión cae por cambio
  de prevalencia (documentado; el umbral debe recalibrarse rolling/OOF en producción).
- **Artefacto**: `spike_detector.joblib` (6.95 MB), `model_version` =
  `detector-G2b-2026-06-30`; entrenamiento ~18 s.
- **Versionado ejecutado**: versión `v20261216_000944` subida a
  `gs://unlu-ia-murillo-m2-models/models/v20261216_000944/` (model.joblib +
  metadata.json) y registrada en Postgres (`models.active = true`,
  `evaluations.promoted = true`, score 0.5494).
- **Jobs diarios** (`model/lifecycle/daily.py`, imagen `jobs`): `ingest` refresca
  CAMMESA/Open-Meteo y registra frescura; `predict` y `actuals` escriben en
  `predictions`/`actuals`; `replay` puebla el histórico predicho-vs-real. Caveat de
  timing: el predict del día D en vivo requiere la PD de D (se archiva en D+1), por eso
  el CronJob `predict` va apagado y `replay` cubre el histórico.
- **Alertas** (`model/lifecycle/monitor.py` + `observability/alert-rules.yaml`):
  `m2_ingest_lag_hours`, `m2_ingest_stale`, `m2_rolling_accuracy`, `m2_rolling_brier`;
  reglas `M2ExporterDown`, `M2IngestStale` (lag > 30 h), `M2RollingBrierHigh` (> 0.25).

## 5. Especificación de endpoints

### POST /predict (servicio `model`, puerto 8081)

Entrada: JSON con las 15 features (todas opcionales con default; rangos validados).

| Campo | Tipo | Default | Rango |
|---|---|---|---|
| spikes_ayer | int | 0 | >= 0 |
| spikes_tarde_ayer | int | 0 | >= 0 |
| spikes_7d | int | 0 | >= 0 |
| cm_max_ayer_rel | float | 1.0 | abierto |
| cm_tarde_ayer_rel | float | 1.0 | abierto |
| dem_prev_max | float | 15000 | abierto |
| temp_gba_max_ayer | float | 20 | abierto |
| temp_cba_max_ayer | float | 20 | abierto |
| temp_ros_max_ayer | float | 20 | abierto |
| dow | int | 0 | 0..6 |
| mes | int | 1 | 1..12 |
| feriado | int | 0 | 0..1 |
| es_fin_de_semana | int | 0 | 0..1 |
| pico_ayer | int | 0 | 0..1 |
| resto_ayer | int | 0 | 0..1 |

Salida: probabilidades y flags al umbral congelado, más la versión del modelo.

Ejemplo:
```
POST /predict
{"spikes_ayer": 3, "spikes_tarde_ayer": 1, "spikes_7d": 6, "pico_ayer": 1}

200 OK
{"p_spike_total": 0.391, "p_spike_pico": 0.391, "p_spike_resto": 0.146,
 "spike_total": true, "spike_pico": true, "spike_resto": false,
 "model_version": "detector-G2b-2026-06-30"}
```
Errores: 422 si un campo no valida; 503 si el modelo no está cargado. Si
`DATABASE_URL` está seteado, cada petición se registra (best-effort, no
bloqueante) en la tabla `requests` con endpoint, status, latencia y versión.

### GET /healthz
- 200 `{"status":"ok"}` cuando el modelo está cargado; 503 antes (readiness de Kubernetes).

### GET /metrics
- Formato de exposición de Prometheus: `model_predictions_total`,
  `model_predict_seconds` (histograma de latencia).

### GET /versions
- Lista las versiones registradas en Postgres (o la del bundle en memoria si no hay DB).

### POST /promote
- Body `{"version": "..."}`; marca esa versión como activa en Postgres (404 si no existe).

### GET / (índice)
- Texto con servicio y lista de endpoints.

### jobs-exporter (`/metrics` y `/healthz`, puerto 8090)
- `m2_up`, `m2_ingest_lag_hours`, `m2_ingest_stale`, `m2_rolling_accuracy{target}`,
  `m2_rolling_brier{target}`, `m2_rolling_samples`. Lo scrapea el ServiceMonitor
  `jobs-exporter`.

## 6. Despliegue reproducible

1. Prerrequisitos: cuenta GCP con billing, `gcloud` autenticado (owner), OpenTofu >= 1.6,
   Docker, `helm`, `kubectl`.
2. Bootstrap (una vez): `PROJECT_ID=... GITHUB_REPO=owner/repo \
   BILLING_ACCOUNT=... ./scripts/bootstrap-gcp.sh --apply` (sin `--apply` es plan-only).
   Crea APIs, bucket de state, WIF, SAs, budget y el entorno dev (red + GKE + AR).
   En este proyecto el WIF de los labs se importó y su condición se actualizó al repo
   `fam9420/trabajo-final-unlu`.
3. Imágenes: `docker build -t $AR/model:v2 ./model` y
   `docker build -f model/lifecycle/Dockerfile -t $AR/jobs:v2 .`; `docker push` a
   `us-central1-docker.pkg.dev/unlu-ia-murillo/trabajo-final`.
4. Clúster: `helm upgrade --install postgres helm/charts/postgres --wait`;
   `helm upgrade --install model helm/charts/model --set image.repository=$AR/model
   --set image.tag=v2 --set env.DATABASE_URL=postgresql://m2:changeme@postgres:5432/m2 --wait`;
   `helm upgrade --install jobs helm/charts/jobs --set image.repository=$AR/jobs
   --set image.tag=v2 --set env.DATABASE_URL=... --wait`.
5. Schema: `kubectl exec -i postgres-0 -- psql -U m2 -d m2 < model/lifecycle/schema.sql`.
6. Versionado: pod con la imagen `jobs`, `GCS_BUCKET=unlu-ia-murillo-m2-models`,
   `DATABASE_URL=...`, comando `python -m lifecycle.versionar`.
7. CI/CD: variables de GitHub `GCP_PROJECT_ID`, `GCP_WORKLOAD_IDENTITY_PROVIDER`,
   `GCP_SERVICE_ACCOUNT` (`ci-artifact-writer@...`), `GCP_DEPLOY_SERVICE_ACCOUNT`
   (`gh-deployer@...`), `GCP_REGION`, `GCP_ZONE`, `AR_REPOSITORY=trabajo-final`.
   `ci.yml` testea/buildea/publica en cada push; `deploy.yml` es manual (env + image tag).
8. Apagado: `tofu -chdir=terraform/envs/dev apply -var=... -var="enable_gke=false"`
   destruye el clúster y conserva red, AR, WIF/SAs y budgets.

## 7. Resultados de las pruebas

La matriz se corrió con k6 como Job dentro del clúster (constant-vus, 20 s, contra
`http://model:8081/predict`), con réplicas fijas 1/3/5 (HPA desactivado durante la
prueba). Detalle completo en `docs/fase5-resultados.md`.

| Réplicas | VUs | avg (ms) | p95 (ms) | rps |
|---|---|---|---|---|
| 1 | 1 | 150.5 | 190.8 | 6.63 |
| 1 | 5 | 1610 | 1950 | 3.05 |
| 1 | 10 | 3230 | 3880 | 3.02 |
| 3 | 2 | 152.5 | 199.9 | 13.06 |
| 3 | 5 | 366.9 | 869.0 | 13.46 |
| 3 | 10 | 1500 | 1740 | 6.57 |
| 5 | 5 | 375.7 | 610.5 | 13.23 |
| 5 | 10 | 642.8 | 1400 | 15.23 |

Lectura: **0 % de errores** en las 12 celdas. La latencia base es ~150 ms por request e
independiente de las réplicas (y no bajó al fijar `n_jobs=1`: el costo está en el camino
de la petición —DataFrame + 3 predict_proba en Python—, no en joblib). Una réplica
satura con concurrencia (~3 rps y latencia hasta 3.2 s); 3–5 réplicas agregan capacidad
(~13–15 rps). El HPA aporta bajo carga concurrente; en la operación normal (24
predicciones/día) el servicio está ocioso y el trabajo real es batch (ingesta y
reentrenamiento). Entrenamiento del bundle: ~18 s.

## 8. Reflexión crítica

- **Alcances**: se desplegó un servicio real, reproducible, con IaC, CI/CD, ciclo de
  vida versionado, base de datos, evaluación honesta en hold-out y pruebas de carga.
- **Limitaciones del modelo**: el PR-AUC supera a la persistencia, pero al umbral
  congelado la precisión cae por cambio de prevalencia (hold-out invernal); los drivers
  de oferta (gas, generación por tecnología) siguen omitidos; el hold-out mide una
  estación, no el año. El detector es una **señal operativa**, no una predicción de
  despacho ni de tarifas.
- **Ética y uso**: un error de predicción impacta decisiones de despacho/trading, no la
  factura residencial (tarifa plana); existe riesgo de sobreconfianza si se usa sin
  contexto. Las fuentes son públicas con atribución (CAMMESA, Open-Meteo); no se
  almacenan secretos en el repo ni en la imagen (OIDC). El sistema **no** es un estudio
  de acceso ante CAMMESA o el ENRE.
- **Qué falta para producción real**: ingesta de la PD del día D para el predict en vivo,
  reentrenamiento automático con datos frescos, calibración rolling del umbral,
  entrega de alertas (Alertmanager está apagado en los values de observabilidad),
  endurecer red/seguridad, alta disponibilidad de Postgres y pruebas de carga con el
  HPA activo en ventanas largas.
- **Sondeo pandapower (M4)**: se probó convertir la base PSS/E del SADI a pandapower.
  GridCal y ANDES parsean el caso completo, pero el equivalente en pandapower no
  resuelve de forma fiel (3W aplanados, slack mal asignado, no convergencia). Veredicto:
  **plan B, red IEEE para el M4** (detalle en `docs/sondeo-pandapower.md`).
