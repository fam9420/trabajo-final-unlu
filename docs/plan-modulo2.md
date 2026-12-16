# Plan Módulo 2 — Infraestructura Cloud-Native + Sondeo de Conversión SADI (v2)

v2: implementación alineada al **repo template de la cátedra** (`infra-cloud-template`):
GKE **zonal con node pool** (no Autopilot), `terraform/` con módulos + `envs/{dev,prod}`,
`helm/charts/`, CI/CD con OIDC, observabilidad y load test con k6. La consigna oficial y
la propuesta aprobada se mantienen; cambia la forma de implementarlo.

## 0. Objetivo y alcance

Desplegar en Google Cloud un servicio de ML propio —el **detector de spikes del costo
marginal** entrenado en el M1— con infraestructura y ciclo de vida automatizados
(entrenar → evaluar → versionar → servir), sobre GKE, con Terraform/OpenTofu, Helm y
CI/CD (OIDC). Plataforma base reutilizable en el M4.

**Modelo a servir:** detector day-level de spike **G + G2b** (logit) → tres
probabilidades por día: `P(spike total)`, `P(spike pico)`, `P(spike resto)`.

Nota: G y G2b solo se evaluaron en CV (OOF) en el M1. Su hold-out honesto quedó diferido
como "decisión de despliegue M2" (`docs/decisiones-m1.md` §13/§14bis).

## 1. Decisiones de diseño (v2, alineadas a los laboratorios)

| Decisión | Elección |
|---|---|
| Modelo | G + G2b (3 probabilidades) + umbrales OOF congelados |
| Repo | Mismo repo, layout del template de la cátedra |
| GKE | **Zonal + node pool** (e2-small, min 1 / max 3) — barato y acotado |
| IaC | `terraform/modules/{network,gke,artifact-registry,ci-oidc}` + `envs/{dev,prod}`; state en GCS |
| Contenedores | `model/` con Dockerfile multi-etapa liviano, dependencias fijadas, sin secretos |
| Orquestación | `helm/charts/model` (Deployment + HPA + Service) y `helm/charts/postgres` (StatefulSet + PVC) |
| Stateful | **Postgres en el clúster** (chart propio) |
| CI/CD | GitHub Actions + Workload Identity Federation (OIDC, sin claves) |
| Bootstrap | `scripts/bootstrap-gcp.sh` crea APIs, bucket de state, OIDC/SAs/budget y entorno dev |
| Región/zona | `us-central1` / `us-central1-a` |

## 2. Qué se entrena / qué se sube / qué se sirve

- **Entrenar:** `model/train.py` arma el bundle del detector. Precedencia: artefacto real
  del M1 (`model/artifacts/spike_detector.joblib`) → snapshot `model/data/spike_train.csv`
  → dataset sintético determinista (solo para que CI/build funcione sin datos).
- **Subir:** imagen `model` a Artifact Registry; bundle horneado en la imagen. (La
  versión en GCS + registro en Postgres es la capa de ciclo de vida a completar en la
  Fase 4, ya con el artefacto real.)
- **Servir:** `POST /predict` con las features del detector; `/healthz` (503 hasta cargar
  el modelo), `/metrics` (Prometheus).

## 3. Arquitectura

```
GitHub ── CI (ci.yml, OIDC) ──▶ Artifact Registry
       └─ CD (deploy.yml, manual) ──▶ terraform (red + GKE + AR) ──▶ helm (postgres + model)

GKE (m2-dev-gke, zonal us-central1-a)
  ├─ Deployment model + Service :8081 + HPA (2→8, CPU 60%)
  ├─ StatefulSet postgres + PVC (historial/versiones)
  └─ kube-prometheus-stack + ServiceMonitor(model)

GCS: bucket <project>-tfstate (state de Terraform)
Budget alert en GCP (obligatorio)
```

## 4. Estructura (creada)

```
model/                     servidor de inferencia (train.py, serve.py, Dockerfile, tests)
terraform/
  modules/{network,gke,artifact-registry,ci-oidc}/
  envs/{dev,prod}/         backend GCS + main + outputs + *.tfvars.example
  bootstrap/               OIDC + SAs + budget (una vez, local)
helm/charts/model/         Deployment + Service + HPA + values(-k3s)
helm/charts/postgres/      StatefulSet + Service + Secret + PVC
observability/             servicemonitors.yaml + kube-prometheus-stack-values.yaml
loadtest/                  k6-script.js + k6-job.yaml
scripts/                   bootstrap-gcp.sh + compute-tags.sh
.github/workflows/         ci.yml + deploy.yml
Makefile                   test, build-model, tf-validate, helm-lint, k3d, loadtest
```

## 5. Checklist por fases

### Fase 0 — Setup (hecha)
- [x] 0.1 Layout alineado al template de la cátedra
- [x] 0.2 `docs/plan-modulo2.md`

### Fase 1 — Terraform / GCP (código hecho, validado offline)
- [x] 1.1 Módulos `network`, `gke` (zonal + node pool), `artifact-registry`, `ci-oidc`
- [x] 1.2 `envs/dev` y `envs/prod` con backend GCS
- [x] 1.3 Workload Identity Federation (GitHub OIDC) + SAs + budget alert (módulo `ci-oidc`)
- [x] 1.4 `tofu fmt` + `validate` en los 7 roots → OK
- [x] 1.5 `scripts/bootstrap-gcp.sh` contra el proyecto real — **APLICADO** en
      `unlu-ia-murillo` (repo `fam9420/trabajo-final-unlu`): WIF reutilizado de los
      labs (pool `github-pool`, provider `github-provider`, importado y con la
      condición actualizada al repo nuevo), SAs `ci-artifact-writer` y `gh-deployer`,
      budget `M2 monthly budget` (30 USD, además del `alerta-unlu` de 100 USD), red
      `m2-dev-vpc`, GKE zonal `m2-dev-gke` (1 nodo Ready) y Artifact Registry
      `trabajo-final`. Nota: el provider WIF ahora autoriza solo el repo nuevo (el
      repo viejo de labs ya no federaría).

### Fase 2 — Docker + K8s (hecho, validado)
- [x] 2.1 `model/Dockerfile` liviano (python:3.12-slim, deps fijadas, sin secretos)
- [x] 2.2 `model/serve.py`: `/predict`, `/healthz`, `/metrics` (prometheus_client)
- [x] 2.3 `helm/charts/model`: Deployment + Service + HPA + probes
- [x] 2.4 `helm/charts/postgres`: StatefulSet + PVC + Secret
- [x] 2.5 `helm lint` + `helm template` de ambos charts → OK
- [x] 2.6 Deploy real en GKE — **APLICADO** en `m2-dev-gke`: imágenes `model:v1` y
      `jobs:v1` en Artifact Registry `trabajo-final`; Helm instaló `postgres`
      (fix `PGDATA=/var/lib/postgresql/data/pgdata` por `lost+found` del PVC),
      `model` (2 pods, HPA 2→8, `/healthz` ok, `/predict` responde
      `detector-G2b-2026-06-30`) y `jobs` (exporter + CronJobs + PVC `cammesa-data`).
      `schema.sql` aplicado a Postgres (6 tablas + vista `prediction_accuracy`).

### Fase 3 — CI/CD (hecho)
- [x] 3.1 `ci.yml`: pytest + build + smoke `/healthz` + push a Artifact Registry (OIDC)
- [x] 3.2 `deploy.yml`: terraform apply + `helm upgrade --install` (OIDC)
- [x] 3.3 `scripts/compute-tags.sh` (sha / semver, sin `latest`)

### Fase 4 — Ciclo de vida + hold-out honesto (código completo; pendiente correr en GCP)
- [x] 4.1 Preregistro + hold-out (G y G2b): `docs/decisiones-m1.md` §17 y §17-resultado.
      PR-AUC modelo > persistencia en los 3 targets (+0.084/+0.138/+0.210); al umbral
      congelado la precisión cae por prevalencia (documentado). Artefacto
      `model/artifacts/holdout_detector.json`.
- [x] 4.2 Generar `model/artifacts/spike_detector.joblib` real desde el M1
      (`python -m module1.src.train.export_detector`; 2448 días, total=RF@p0.227,
      pico=RF@p0.3173, resto=logit@p0.4271; 6.95 MB, horneado en la imagen)
- [x] 4.3 Versionado en GCS (`vYYYYMMDD_HHMMSS` + `metadata.json`) y registro en Postgres
      — **Corrido en el clúster**: bucket `unlu-ia-murillo-m2-models` (IaC, en
      `envs/dev/main.tf`), pod `versionar` con `jobs:v2`; versión
      `v20261216_000944` subida a `gs://.../models/v20261216_000944/` y registrada
      en `models` (active=true) y `evaluations` (promoted=true; score 0.5494).
- [x] 4.4 Job de ingesta diaria + comparación predicho vs real (tabla `actuals`)
      — `model/lifecycle/daily.py` (ingest / predict / actuals / replay), imagen
      `model/lifecycle/Dockerfile` (contexto raíz), chart `helm/charts/jobs` (PVC +
      CronJobs), CI (build/push `jobs`) y CD (instala `jobs`). Validado en dry-run:
      replay 2026-07-01..07 con acierto@0.5 total 0.714. **Caveat**: el `predict`
      en vivo del día D necesita la PD de D ya ingerida (follow-up); por eso el
      CronJob `predict` va apagado y `replay` puebla el histórico. Docker build no
      ejecutado (Docker Desktop apagado).
- [x] 4.5 Alertas: frescura de ingesta y precisión rodante
      — `model/lifecycle/monitor.py` (exporter HTTP `/metrics` + `/healthz`):
      `m2_up`, `m2_ingest_lag_hours`, `m2_ingest_stale`, `m2_rolling_accuracy`,
      `m2_rolling_brier` (desde la vista `prediction_accuracy`). Deployment
      `jobs-exporter` en el chart `jobs`, `ServiceMonitor` `jobs-exporter` y
      `observability/alert-rules.yaml` (M2ExporterDown / M2IngestStale /
      M2RollingBrierHigh). Alertmanager está apagado en los values: las reglas
      quedan en Prometheus; para avisos, habilitar Alertmanager o usar Grafana.

> **Caveat de timing (predict en vivo):** el modelo del día D usa la demanda
> prevista de D (PD, ~02:13 de D), que el archivo público de CAMMESA solo expone
> en D+1. El job `ingest` actual refresca CM/demanda hasta D-1; por eso el
> `predict` en vivo de D queda como follow-up (ingerir la PD de D) y el CronJob
> `predict` está deshabilitado. `replay` cubre el histórico predicho-vs-real.

### Fase 5 — Pruebas y análisis
- [x] 5.1 Réplicas 1/3/5 × carga 1/2/5/10 (k6) → latencia, throughput, errores.
      Hecho con `scripts/loadtest-matrix.ps1` (k6 Job en el clúster, 12 celdas,
      0% errores). Tabla y análisis en `docs/fase5-resultados.md`.
- [x] 5.2 Análisis honesto: latencia base ~150 ms independiente de réplicas y del
      fix `n_jobs=1`; 1 réplica satura (~3 rps en concurrencia), 3–5 réplicas
      agregan capacidad (~13–15 rps); el HPA aporta bajo carga, no en régimen
      normal (el trabajo real es batch).
- [x] 5.3 Comparación de ciclos de entrenamiento y versiones: `export_detector`
      ~18 s (2448 días, 3 modelos, bundle 6.95 MB); promoción por PR-AUC
      estricto (`model/lifecycle/promotion.py`); hold-out en §17.

### Fase 6 — Documentación
- [x] 6.1 Diagrama + justificación de decisiones → `docs/documentacion-modulo2.md` §2-3
- [x] 6.2 Especificación de endpoints (input/output/ejemplo) → §5
- [x] 6.3 Resultados + reflexión crítica ("señal operativa, no estudio de acceso") → §7-8
- [x] 6.4 Instrucciones reproducibles + informe PDF → §6 y
      `Informe_Modulo_2_Agustin_Murillo.pdf` (generado con `scripts/generar_informe_m2.py`)

### Pista paralela — pandapower (sondeo mínimo, ~2 h, NO evaluada) — HECHO
- [x] P1 Base PSS/E + unifilares; condiciones de uso → `docs/sondeo-pandapower.md`
- [x] P2 Probado PSS/E → GridCal → MATPOWER → pandapower / ANDES → pandapower
- [x] P3 Veredicto: **se complica → plan B (red IEEE) para el M4** (GridCal/ANDES
      parsean el SADI pero pandapower no converge de forma fiel: 3W aplanados, slack
      mal asignado).

## 6. Riesgos y plan B

1. **Costo GKE olvidado** → node pool con `max_node_count=3` + budget alert + apagar borrando el node pool/`enable_gke=false`.
2. **OIDC mal configurado** → bootstrap crea WIF y SAs; `ci.yml`/`deploy.yml` validan variables antes de autenticar.
3. **Artefacto real del detector** → hasta tenerlo, el build usa el snapshot/sintético (marcado en `model_version`); el hold-out se preregistra en la Fase 4.
4. **Conversión PSS/E se traba** → sondeo P3 y plan B IEEE para el M4.

## 7. Estado y pausa de costos (2026-12-15)

**Hecho y aplicado**: Fases 0–5 completas y validadas; deploy real en GKE (model
`v2` con `n_jobs=1`, postgres con schema, jobs-exporter + CronJobs, matriz de
carga en `docs/fase5-resultados.md`). Proyecto `unlu-ia-murillo`, state en
`gs://unlu-ia-murillo-tfstate` (prefix `m2/dev`); red `m2-dev-vpc`, Artifact
Registry `trabajo-final`, WIF (`github-pool`/`github-provider`, repo
`fam9420/trabajo-final-unlu`), SAs `ci-artifact-writer`/`gh-deployer`, budgets
`alerta-unlu` (100 USD) + `M2 monthly budget` (30 USD). Node pool en
**e2-medium** (se subió de e2-small por memoria).

**Pausado**: GKE destruido (`enable_gke=false`) para no facturar el nodo. Se
conservan red, Artifact Registry, WIF/SAs y budgets.

**Hecho además:** 4.3 (bucket `unlu-ia-murillo-m2-models` + `versionar` →
`v20261216_000944`), Fase 5 (matriz en `docs/fase5-resultados.md`), Fase 6
(`docs/documentacion-modulo2.md` + `Informe_Modulo_2_Agustin_Murillo.pdf`) y el
sondeo pandapower (veredicto: plan B IEEE en `docs/sondeo-pandapower.md`).

**Pendiente:** commit/push + cargar las GitHub Variables para probar CI/CD y hacer
la entrega final (repo + PDF).

**Reanudar el clúster** (~9 min):
```powershell
tofu -chdir=terraform/envs/dev init -reconfigure -backend-config="bucket=unlu-ia-murillo-tfstate"
tofu -chdir=terraform/envs/dev apply `
  -var="project_id=unlu-ia-murillo" -var="region=us-central1" `
  -var="zone=us-central1-a" -var="environment=dev" -var="enable_gke=true"
```
Luego `helm upgrade --install` de `postgres`, `model` (`v2`) y `jobs` (las
imágenes `model:v2` y `jobs:v1` siguen en Artifact Registry) + aplicar
`schema.sql`. La matriz se re-corre con `scripts/loadtest-matrix.ps1`.

## 8. Nota de uso (AGENTS.md)

Pasá cada fase a un agente de codificación tarea por tarea, no el módulo completo de una vez.
