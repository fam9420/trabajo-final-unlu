# Evidencias del Módulo 2 — pasos para cada captura

Guardar cada captura en `docs/evidencias/` con el nombre indicado (PNG).
En Windows: Win+Shift+S (recorte) o Snipping Tool; pegar y guardar en esta carpeta.
Para la terminal usar el mismo recorte de pantalla.

---

## Sin clúster (UI / consola)

### 01-ci-cicd.png — pipeline CI
1. GitHub → repo `fam9420/trabajo-final-unlu` → pestaña **Actions**.
2. Abrir el run más reciente del workflow **ci**.
3. Capturar el listado de jobs en verde: `test`, `build`, `build-jobs`, `publish`, `publish-jobs`.
4. Guardar como `docs/evidencias/01-ci-cicd.png`.

### 02-deploy-cd.png — pipeline CD
1. Actions → run del workflow **deploy** (el de ~14 min).
2. Capturar `terraform` y `helm` (y el nuevo paso "Aplicar schema y registrar version") en verde.
3. Guardar como `docs/evidencias/02-deploy-cd.png`.

### 03-variables-oidc.png — variables de repositorio
1. GitHub → **Settings → Secrets and variables → Actions → Variables**.
2. Capturar la lista de las 7 variables `GCP_*`.
3. Guardar como `docs/evidencias/03-variables-oidc.png`.

### 04-artifact-registry.png — imágenes publicadas
1. GCP Console → **Artifact Registry**.
2. Abrir el repositorio `trabajo-final`.
3. Capturar las imágenes `model` y `jobs` con sus tags.
4. Guardar como `docs/evidencias/04-artifact-registry.png`.

### 05-gke-cluster.png — clúster
1. GCP Console → **Kubernetes Engine → Clusters**.
2. Abrir `m2-dev-gke` y la pestaña **Nodes** (node pool `m2-dev-gke-pool`, `e2-medium`).
3. Capturar.
4. Guardar como `docs/evidencias/05-gke-cluster.png`.

### 06-budgets.png — presupuesto
1. GCP Console → **Billing → Budgets & alerts**.
2. Capturar `alerta-unlu` (100 USD) y `M2 monthly budget` (30 USD).
3. Guardar como `docs/evidencias/06-budgets.png`.

---

## Con clúster (terminal, PowerShell)

```powershell
gcloud container clusters get-credentials m2-dev-gke --zone us-central1-a --project unlu-ia-murillo
```

### 07-pods-hpa.png — workloads y HPA
```powershell
kubectl get pods,svc,hpa
kubectl get deploy model -o jsonpath='{.spec.template.spec.containers[0].image}'
```
Capturar la salida → `docs/evidencias/07-pods-hpa.png`.

### 08-endpoint-predict.png — servicio respondiendo
Terminal 1:
```powershell
kubectl port-forward svc/model 8081:8081
```
Terminal 2:
```powershell
Invoke-RestMethod http://localhost:8081/healthz
Invoke-RestMethod -Method Post http://localhost:8081/predict -Body '{"spikes_ayer":3,"pico_ayer":1}' -ContentType 'application/json'
```
Capturar las dos respuestas juntas → `docs/evidencias/08-endpoint-predict.png`.

### 09-versionado-gcs.png — versiones en GCS
```powershell
gcloud storage ls -r gs://unlu-ia-murillo-m2-models/models
```
Capturar (se ven `model.joblib` + `metadata.json` por versión) → `docs/evidencias/09-versionado-gcs.png`.

### 10-postgres-versiones.png — registro en la base
```powershell
kubectl exec postgres-0 -- psql -U m2 -d m2 -c "\dt"
kubectl exec postgres-0 -- psql -U m2 -d m2 -c "SELECT version, active FROM models ORDER BY created_at DESC LIMIT 3;"
```
Capturar → `docs/evidencias/10-postgres-versiones.png`.

### 11-loadtest-hpa.png — pruebas de carga
1. Abrir `docs/fase5-resultados.md` (tabla réplicas × VUs).
2. Junto con:
```powershell
kubectl get hpa -o wide
```
Capturar ambos → `docs/evidencias/11-loadtest-hpa.png`.

### 12-cleanup-pausa.png — apagado (opcional, al final)
```powershell
gcloud container clusters list --project unlu-ia-murillo
```
Tras pausar el clúster, capturar la salida vacía (o "0 clusters") → `docs/evidencias/12-cleanup-pausa.png`.

---

## Al final
- Verificar que los 12 archivos estén en `docs/evidencias/`.
- Opcional: commitear `docs/evidencias/` (o dejarlos solo para el informe).
- Avisar para **pausar el clúster** (`enable_gke=false`) y no dejar el nodo facturando.
