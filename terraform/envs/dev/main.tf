terraform {
  required_version = ">= 1.6"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.0"
    }
  }
}

provider "google" {
  project = var.project_id
  region  = var.region
}

locals {
  name_prefix           = "m2-${var.environment}"
  artifact_registry_url = "${var.region}-docker.pkg.dev/${var.project_id}/${var.ar_repository}"
}

module "network" {
  source = "../../modules/network"

  name_prefix       = local.name_prefix
  region            = var.region
  app_port          = var.app_port
  app_source_ranges = var.app_source_ranges
}

module "artifact_registry" {
  source = "../../modules/artifact-registry"
  count  = var.enable_artifact_registry ? 1 : 0

  project_id    = var.project_id
  region        = var.region
  repository_id = var.ar_repository
}

module "gke" {
  source = "../../modules/gke"
  count  = var.enable_gke ? 1 : 0

  name           = "${local.name_prefix}-gke"
  zone           = var.zone
  environment    = var.environment
  network_id     = module.network.network_id
  subnetwork_id  = module.network.subnetwork_id
  max_node_count = var.gke_max_nodes
}

resource "google_storage_bucket" "models" {
  name                        = "${var.project_id}-m2-models"
  location                    = var.region
  uniform_bucket_level_access = true
  force_destroy               = true

  versioning {
    enabled = true
  }
}
