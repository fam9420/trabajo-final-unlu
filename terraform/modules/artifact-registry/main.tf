resource "google_artifact_registry_repository" "this" {
  location      = var.region
  repository_id = var.repository_id
  description   = "Imágenes Docker del Trabajo Final (modelo de spikes)."
  format        = "DOCKER"

  labels = {
    managed_by = "opentofu"
  }
}
