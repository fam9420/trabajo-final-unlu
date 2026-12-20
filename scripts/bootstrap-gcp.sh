#!/usr/bin/env bash
# Bootstrap de GCP para el M2 (Trabajo Final).
#
#   ./scripts/bootstrap-gcp.sh            -> PLAN ONLY: no crea ni cambia nada.
#   ./scripts/bootstrap-gcp.sh --apply    -> habilita APIs, crea bucket de state,
#                                            aplica OIDC/SAs/budget y el entorno dev.
#
# Requiere: gcloud autenticado con permisos de owner sobre el proyecto, y tofu|terraform.
# Variables: PROJECT_ID, GITHUB_REPO (owner/repo), REGION, ZONE, BILLING_ACCOUNT,
#            BUDGET_AMOUNT, TF.
set -euo pipefail

APPLY=0
for a in "$@"; do [ "$a" = "--apply" ] && APPLY=1; done

PROJECT_ID="${PROJECT_ID:?setear PROJECT_ID}"
GITHUB_REPO="${GITHUB_REPO:?setear GITHUB_REPO=owner/repo}"
REGION="${REGION:-us-central1}"
ZONE="${ZONE:-us-central1-a}"
BILLING_ACCOUNT="${BILLING_ACCOUNT:-}"
BUDGET_AMOUNT="${BUDGET_AMOUNT:-30}"
TF="${TF:-$(command -v tofu >/dev/null 2>&1 && echo tofu || echo terraform)}"

[[ "$GITHUB_REPO" == */* ]] || { echo "GITHUB_REPO debe ser owner/repo" >&2; exit 2; }
command -v gcloud >/dev/null || { echo "falta gcloud" >&2; exit 2; }
command -v "$TF" >/dev/null || { echo "falta $TF" >&2; exit 2; }

echo "== preflight"
gcloud config set project "$PROJECT_ID" >/dev/null
echo "cuenta:  $(gcloud config get-value account 2>/dev/null)"
echo "proyecto: $PROJECT_ID | region: $REGION | repo: $GITHUB_REPO"

if [ "$APPLY" -eq 1 ]; then
  echo "== habilitando APIs"
  gcloud services enable \
    compute.googleapis.com container.googleapis.com artifactregistry.googleapis.com \
    storage.googleapis.com iam.googleapis.com iamcredentials.googleapis.com \
    sts.googleapis.com cloudresourcemanager.googleapis.com serviceusage.googleapis.com \
    cloudbilling.googleapis.com billingbudgets.googleapis.com

  echo "== bucket de state"
  gsutil mb -l "$REGION" "gs://${PROJECT_ID}-tfstate" || echo "bucket ya existe"

  echo "== bootstrap (OIDC + SAs + budget)"
  "$TF" -chdir=terraform/bootstrap init -input=false
  "$TF" -chdir=terraform/bootstrap apply -input=false \
    -var="project_id=${PROJECT_ID}" -var="github_repo=${GITHUB_REPO}" \
    -var="billing_account=${BILLING_ACCOUNT}" -var="budget_amount=${BUDGET_AMOUNT}"

  echo "== entorno dev (red + GKE + Artifact Registry)"
  "$TF" -chdir=terraform/envs/dev init -input=false -backend-config="bucket=${PROJECT_ID}-tfstate"
  "$TF" -chdir=terraform/envs/dev apply -input=false \
    -var="project_id=${PROJECT_ID}" -var="region=${REGION}" -var="zone=${ZONE}" \
    -var="environment=dev" -var="enable_gke=true"

  echo "== outputs (cargar en GitHub > Settings > Variables)"
  "$TF" -chdir=terraform/bootstrap output
else
  echo "== PLAN ONLY (no se crea ni cambia nada). Para aplicar: re-ejecutar con --apply"
  "$TF" -chdir=terraform/bootstrap init -backend=false -reconfigure -input=false >/dev/null
  "$TF" -chdir=terraform/bootstrap plan -input=false \
    -var="project_id=${PROJECT_ID}" -var="github_repo=${GITHUB_REPO}" \
    -var="billing_account=${BILLING_ACCOUNT}" -var="budget_amount=${BUDGET_AMOUNT}"

  "$TF" -chdir=terraform/envs/dev init -backend=false -reconfigure -input=false >/dev/null
  "$TF" -chdir=terraform/envs/dev plan -input=false \
    -var="project_id=${PROJECT_ID}" -var="region=${REGION}" -var="zone=${ZONE}" \
    -var="environment=dev" -var="enable_gke=true"
fi
