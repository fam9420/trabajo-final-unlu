# Proyecto Integrador — Diplomatura de Posgrado en Desarrollo de Soluciones de IA Generativa en la Nube (UNLu)

Sistema construido módulo a módulo según los 4 cursos oficiales:

| Módulo | Curso oficial | Entregable | Estado |
|---|---|---|---|
| 1 | Introducción a la IA | Clasificador de banda del **costo marginal** horario del MEM (CAMMESA) + reflexión ética | ✅ entregado |
| 2 | Infraestructura Tecnológica para IA | Despliegue del **detector de spikes** del costo marginal: OpenTofu + Docker + GKE + CI/CD | ✅ entregado |
| 3 | Aprendizaje Profundo y RNN | Predictor de generación renovable (LSTM o arquitectura con atención) con Open-Meteo y generación por central de CAMMESA | ⏳ |
| 4 | IA Generativa | Agente conversacional (LLM) + servidor MCP; evaluación con LLM-as-judge | ⏳ |

## Setup

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

> **OneDrive**: excluir `.venv/`, `data/` y `.git/` de la sincronización para evitar corrupción y lentitud.

## Ejecutar M1

1. Con el `.venv` activado: `pip install -e ".[dev]"`.
2. Tener los datos locales en `data/` (`raw/`, `interim/`, `processed/`; no van en git).
3. Abrir `module1/notebooks/04_reporte_m1.ipynb` **desde la raíz del repositorio**.
4. Ejecutar las celdas en orden. La notebook lee `data/` y los artefactos congelados de `module1/artifacts/`. La celda de demo re-entrena los modelos con la configuración congelada.

## Ejecutar M2 (despliegue)

El servicio sirve el detector de spikes (probabilidad diaria de spike: total, pico y resto).

En Windows, si `make` no está disponible, usar los comandos equivalentes de abajo.

1. Tests del servidor:
   ```powershell
   cd model
   python -m pip install -r requirements.txt pytest httpx
   python -m pytest -q
   ```
   Equivalente: `make test`.
2. Build local de la imagen: `docker build -t model:local ./model` (equivalente: `make build-model`).
3. Validación offline de IaC y charts: `make tf-validate` y `make helm-lint` (requieren `tofu`/`terraform` y `helm`).
4. Bootstrap GCP una vez (script bash; Git Bash o WSL), con `--apply` para crear recursos:
   `PROJECT_ID=... GITHUB_REPO=owner/repo ./scripts/bootstrap-gcp.sh --apply`.
   Sin `--apply` el script solo planifica.
5. Cargar en GitHub (Variables): `GCP_PROJECT_ID`, `GCP_WORKLOAD_IDENTITY_PROVIDER`,
   `GCP_SERVICE_ACCOUNT` (ci-artifact-writer), `GCP_DEPLOY_SERVICE_ACCOUNT` (gh-deployer),
   `GCP_REGION`, `GCP_ZONE`, `AR_REPOSITORY`. Luego `ci.yml` publica las imágenes y `deploy.yml`
   (manual) aplica Terraform y Helm.

## Estructura

**Módulo 1** — clasificador de banda del costo marginal
- `module1/` — ingesta, features, entrenamiento, notebooks y artefactos
- `common/` — código compartido (fetch Open-Meteo)

**Módulo 2** — despliegue en Google Cloud
- `model/` — servidor de inferencia del detector (`train.py`, `serve.py`, Dockerfile, tests) y `lifecycle/` (versionado, jobs, alertas, schema)
- `terraform/` — IaC (`modules/{network,gke,artifact-registry,ci-oidc}`, `envs/{dev,prod}`, `bootstrap/`)
- `helm/charts/` — `model`, `postgres` y `jobs`
- `.github/workflows/` — `ci.yml` y `deploy.yml`
- `observability/`, `loadtest/`, `scripts/` — Prometheus, k6, bootstrap/tags/diagrama/informe

**Compartido / datos**
- `data/` — `raw/`, `interim/`, `processed/` (no versionado en git)

## Decisiones clave M1

- **Target**: costo marginal operado horario (`pub-svc/public/especial/costoMarginal`, público sin OAuth, verificado) — refleja la unidad marginal despachada, no los topes regulatorios
- Features al spec de pronóstico de precios (Weron/Lago): CM rezagado, demanda (rezagada/prevista), calendario con feriados, temperaturas GBA/Córdoba/Rosario (Open-Meteo ERA5). Generación por tecnología **diferida** (parser xls/wri, no usada en M1)
- Bandas rolling ex-ante (cuantiles q33/q67/p95 de 30 días): Bajo / Medio / Alto / Spike. Umbrales en `module1/config/thresholds.json`
- Modelos: baseline ingenuo (banda t-24) → regresión logística → Random Forest, validación cronológica
- **Sin API en M1**: el contenedor + despliegue es el trabajo del Módulo 2
- Contrato de datos parquet + pipeline climático `common/` congelados para reuso en M3
