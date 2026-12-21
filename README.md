# Proyecto Integrador — Diplomatura de Posgrado en Desarrollo de Soluciones de IA Generativa en la Nube (UNLu)

Sistema construido módulo a módulo según los 4 cursos oficiales:

| Módulo | Curso oficial | Entregable | Estado |
|---|---|---|---|
| 1 | Introducción a la IA | Clasificador de banda del **costo marginal** horario del MEM (CAMMESA) + reflexión ética | ✅ entregado |
| 2 | Infraestructura Tecnológica para IA | Despliegue del clasificador: OpenTofu + Docker + K8s + CI/CD; en paralelo conversión PSS/E → pandapower del subsistema **Centro + Cuyo** (500/220 kV completos; 132 kV solo en zonas de parques) | ⏳ |
| 3 | Aprendizaje Profundo y RNN | Predictor de generación de 5-10 **parques solares de Cuyo** conectados al subsistema (LSTM/atención), Open-Meteo + generación por central CAMMESA; AlphaEarth opcional | ⏳ |
| 4 | IA Generativa | Agente conversacional (LLM) + servidor MCP sobre el subsistema Centro + Cuyo y el predictor de parques solares; validación contra nodos saturados + curtailment (M3); LLM-as-judge | ⏳ |

## Setup

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

> **OneDrive**: excluir `.venv/`, `data/` y `.git/` de la sincronización para evitar corrupción y lentitud.

## Ejecutar M1

1. `pip install -r requirements.txt` (con el `.venv` activado).
2. Abrir `module1/notebooks/04_reporte_m1.ipynb` **desde la raíz del repositorio**.
3. Ejecutar las celdas en orden: la notebook lee los datos (`data/`) y los artefactos congelados (`module1/artifacts/`) ya incluidos, sin re-entrenar.

## Ejecutar M2 (despliegue)

Layout alineado al repo template de la cátedra. Guía completa: `docs/plan-modulo2.md`.

1. Tests y build local: `make test` y `make build-model` (o `docker build -t model:local ./model`).
2. Validación offline: `make tf-validate` y `make helm-lint`.
3. Bootstrap GCP una vez (proyecto + repo propios):
   `PROJECT_ID=... GITHUB_REPO=owner/repo ./scripts/bootstrap-gcp.sh`.
4. Cargar en GitHub (Variables): `GCP_PROJECT_ID`, `GCP_WORKLOAD_IDENTITY_PROVIDER`,
   `GCP_SERVICE_ACCOUNT` (ci-artifact-writer), `GCP_DEPLOY_SERVICE_ACCOUNT` (gh-deployer),
   `GCP_REGION`, `GCP_ZONE`, `AR_REPOSITORY`. Luego `ci.yml` publica la imagen y `deploy.yml`
   (manual) aplica Terraform y Helm.

## Estructura

**Módulo 1** — clasificador/detector del costo marginal
- `module1/` — ingesta, features, entrenamiento, notebooks y artefactos. Plan: `docs/plan-modulo1.md`
- `common/` — código compartido (schema de features, fetch Open-Meteo)

**Módulo 2** — despliegue en Google Cloud
- `model/` — servidor de inferencia (`train.py`, `serve.py`, Dockerfile, tests) y `lifecycle/` (versionado, jobs, alertas, schema)
- `terraform/` — IaC (`modules/{network,gke,artifact-registry,ci-oidc}`, `envs/{dev,prod}`, `bootstrap/`)
- `helm/charts/` — `model`, `postgres` y `jobs`
- `.github/workflows/` — `ci.yml` y `deploy.yml`
- `observability/`, `loadtest/`, `scripts/` — Prometheus, k6, bootstrap/tags/diagrama/informe

**Compartido / datos**
- `data/` — `raw/`, `interim/`, `processed/` (no versionado en git)
- `docs/` — planes, decisiones, documentación y evidencias

## Decisiones clave M1 (detalle en docs/)

- **Target**: costo marginal operado horario (`pub-svc/public/especial/costoMarginal`, público sin OAuth, verificado) — refleja la unidad marginal despachada, no los topes regulatorios
- Features al spec de pronóstico de precios (Weron/Lago): CM rezagado, demanda (rezagada/prevista), calendario con feriados, temperaturas GBA/Córdoba/Rosario (Open-Meteo ERA5). Generación por tecnología **diferida** (parser xls/wri, no usada en M1)
- Bandas por terciles (Bajo/Medio/Alto) + Spike solo si hay casos suficientes; umbrales en `artifact thresholds.json`
- Modelos: baseline ingenuo (banda t-24) → regresión logística → Random Forest, validación cronológica
- **Sin API en M1**: el contenedor + despliegue es el trabajo del Módulo 2
- Contrato de datos parquet + pipeline climático `common/` congelados para reuso en M3
