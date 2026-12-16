output "artifact_registry_url" {
  description = "Prefijo de imágenes: <this>/model."
  value       = local.artifact_registry_url
}

output "gke_cluster_name" {
  value = var.enable_gke ? module.gke[0].cluster_name : null
}

output "gke_get_credentials" {
  value = var.enable_gke ? "gcloud container clusters get-credentials ${module.gke[0].cluster_name} --zone ${var.zone} --project ${var.project_id}" : null
}

output "models_bucket" {
  value = google_storage_bucket.models.name
}
