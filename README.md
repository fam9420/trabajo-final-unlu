# Proyecto Integrador — Diplomatura de Posgrado en Desarrollo de Soluciones de IA Generativa en la Nube (UNLu)

Sistema construido módulo a módulo según los 4 cursos oficiales:

| Módulo | Curso oficial | Entregable | Estado |
|---|---|---|---|
| 1 | Introducción a la IA | Clasificador de banda del **costo marginal** horario del MEM (CAMMESA) + reflexión ética | ✅ entregado |
| 2 | Infraestructura Tecnológica para IA | Despliegue del **detector de spikes** del costo marginal: OpenTofu + Docker + GKE + CI/CD | ✅ entregado |
| 3 | Aprendizaje Profundo y RNN | Pronóstico intradiario (day-of) del costo marginal horario del MEM (LSTM/GRU) con features de demanda, calendario y temperatura rezagada de Open-Meteo | ⏳ |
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

El servicio sirve el detector de spikes: para cada día estima la probabilidad de spike de costo marginal (total, bloque pico 18–23 h y bloque resto 5–18 h). El bundle `detector-G2b-2026-06-30` va horneado en la imagen; el contenedor solo infiere.

### Probar el servicio en local

```powershell
docker build --build-arg VCS_REF=$(git rev-parse HEAD) -t model:local ./model
docker run --rm -p 8081:8081 model:local
```

En otra terminal:

```powershell
Invoke-RestMethod http://localhost:8081/healthz
Invoke-RestMethod -Method Post http://localhost:8081/predict -ContentType 'application/json' -Body '{"spikes_ayer":3,"pico_ayer":1}'
```

`/healthz` responde `{"status":"ok"}` cuando el modelo ya cargó. `/predict` acepta las 15 features; las omitidas toman default.

Ejemplo de respuesta:

```json
{
  "p_spike_total": 0.276,
  "p_spike_pico": 0.276,
  "p_spike_resto": 0.122,
  "spike_total": true,
  "spike_pico": false,
  "spike_resto": false,
  "model_version": "detector-G2b-2026-06-30"
}
```

Los flags `spike_*` usan los umbrales congelados del bundle (total 0.227, pico 0.3173, resto 0.4271). Un campo fuera de rango devuelve 422; si el modelo no cargó, 503.

### Endpoints

| Método | Ruta | Qué hace |
|---|---|---|
| GET | `/` | Nombre del servicio y lista de endpoints |
| GET | `/healthz` | 200 si el modelo está cargado; 503 si todavía no |
| POST | `/predict` | Probabilidades y flags de spike (total / pico / resto) |
| GET | `/metrics` | Métricas Prometheus (`model_predictions_total`, latencia) |
| GET | `/versions` | Versiones registradas (Postgres, o el bundle en memoria) |
| POST | `/promote` | Marca una versión como activa (`{"version":"..."}`; requiere DB) |
| GET | `/docs` | Documentación interactiva de FastAPI |

Features de `/predict` (todas opcionales): `spikes_ayer`, `spikes_tarde_ayer`, `spikes_7d`, `cm_max_ayer_rel`, `cm_tarde_ayer_rel`, `dem_prev_max`, `temp_gba_max_ayer`, `temp_cba_max_ayer`, `temp_ros_max_ayer`, `dow` (0–6), `mes` (1–12), `feriado` (0/1), `es_fin_de_semana` (0/1), `pico_ayer` (0/1), `resto_ayer` (0/1).

### Infraestructura y CI/CD

En Windows, si `make` no está disponible, usar los comandos equivalentes de abajo.

1. Tests del servidor:
   ```powershell
   cd model
   python -m pip install -r requirements.txt pytest httpx
   python -m pytest -q
   ```
   Equivalente: `make test`.
2. Build local de la imagen: `docker build --build-arg VCS_REF=$(git rev-parse HEAD) -t model:local ./model` (equivalente: `make build-model`).
3. Validación offline de IaC y charts: `make tf-validate` y `make helm-lint` (requieren `tofu`/`terraform` y `helm`).
4. Bootstrap GCP una vez (script bash; Git Bash o WSL), con `--apply` para crear recursos:
   `PROJECT_ID=... GITHUB_REPO=owner/repo ./scripts/bootstrap-gcp.sh --apply`.
   Sin `--apply` el script solo planifica.
5. Cargar en GitHub (Variables): `GCP_PROJECT_ID`, `GCP_WORKLOAD_IDENTITY_PROVIDER`,
   `GCP_SERVICE_ACCOUNT` (ci-artifact-writer), `GCP_DEPLOY_SERVICE_ACCOUNT` (gh-deployer),
   `GCP_REGION`, `GCP_ZONE`, `AR_REPOSITORY`. Luego `ci.yml` publica las imágenes y `deploy.yml`
   (manual) aplica Terraform y Helm.

El cluster de GKE puede estar pausado para no facturar el nodo. En ese caso la prueba reproducible es el contenedor local de arriba.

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
