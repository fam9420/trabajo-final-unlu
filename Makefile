# Targets del Trabajo Final (Módulo 2: despliegue del detector de spikes). Correr desde la raíz del repo.
# Nada acá toca una cuenta cloud. `make` solo lista los targets.

PYTHON     ?= 3.12
TAG        ?= local
VCS_REF    ?= $(shell git rev-parse HEAD 2>/dev/null || echo local)
TF         ?= $(shell command -v tofu >/dev/null 2>&1 && echo tofu || echo terraform)
K3D_CLUSTER ?= trabajo-final
K6_IMAGE   ?= grafana/k6:2.3.0
CHARTS     := $(notdir $(wildcard helm/charts/*))
TF_ROOTS   := envs/dev envs/prod modules/network modules/gke modules/artifact-registry modules/ci-oidc
PYTEST     := uv run --python $(PYTHON) --with-requirements requirements.txt --with pytest --with httpx pytest -q

.DEFAULT_GOAL := help
.PHONY: help test test-model build-model tf-fmt tf-validate helm-lint helm-template k3d-up k3d-images k3d-down loadtest clean

help: ## lista los targets
	@grep -E '^[a-z0-9-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-16s %s\n", $$1, $$2}'

test: test-model ## todos los tests del M2

test-model: ## pytest del servidor de inferencia (model/)
	cd model && $(PYTEST)

build-model: ## model:TAG
	docker build --build-arg VCS_REF=$(VCS_REF) -t model:$(TAG) ./model

tf-fmt: ## tofu|terraform fmt -check
	cd terraform && $(TF) fmt -recursive -check

tf-validate: ## init -backend=false + validate en cada root (offline)
	@set -e; for r in $(TF_ROOTS); do \
	  echo "== $$r"; \
	  (cd terraform/$$r && $(TF) init -backend=false -input=false >/dev/null && $(TF) validate); \
	done

helm-lint: ## helm lint de cada chart (values.yaml y values-k3s.yaml)
	@set -e; for c in $(CHARTS); do \
	  helm lint helm/charts/$$c; \
	  [ -f helm/charts/$$c/values-k3s.yaml ] && helm lint helm/charts/$$c -f helm/charts/$$c/values-k3s.yaml || true; \
	done

helm-template: ## render de cada chart (sin cluster)
	@set -e; for c in $(CHARTS); do \
	  helm template $$c helm/charts/$$c > /dev/null; \
	  echo "ok: $$c"; \
	done

k3d-up: ## cluster local (k3s in docker)
	k3d cluster create $(K3D_CLUSTER) --agents 1 --wait

k3d-images: build-model ## build y copia la imagen al cluster local
	k3d image import model:$(TAG) -c $(K3D_CLUSTER)

k3d-down: ## borra el cluster local
	k3d cluster delete $(K3D_CLUSTER)

loadtest: ## k6 contra localhost (docker grafana/k6 si no hay k6)
	@envs="-e SLEEP=$(or $(SLEEP),0.05)"; \
	[ -n "$(MODEL_URL)" ] && envs="$$envs -e MODEL_URL=$(MODEL_URL)"; \
	if command -v k6 >/dev/null 2>&1; then k6 run $$envs loadtest/k6-script.js; \
	else docker run --rm --network host -v "$$PWD/loadtest:/scripts:ro" $(K6_IMAGE) run $$envs /scripts/k6-script.js; fi

clean: ## borra caches y .terraform locales (nunca tus datos)
	find . -name "__pycache__" -o -name ".pytest_cache" | xargs rm -rf 2>/dev/null || true
	for r in $(TF_ROOTS); do rm -rf terraform/$$r/.terraform; done
