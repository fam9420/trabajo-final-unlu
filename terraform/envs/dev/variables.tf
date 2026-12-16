variable "project_id" {
  description = "GCP project id (sin default a propósito)."
  type        = string
}

variable "region" {
  type    = string
  default = "us-central1"
}

variable "zone" {
  type    = string
  default = "us-central1-a"
}

variable "environment" {
  type    = string
  default = "dev"
}

variable "ar_repository" {
  description = "Id del repositorio de Artifact Registry."
  type        = string
  default     = "trabajo-final"
}

variable "app_port" {
  type    = number
  default = 8081
}

variable "app_source_ranges" {
  type    = list(string)
  default = ["0.0.0.0/0"]
}

variable "enable_artifact_registry" {
  description = "Crear el repo de Artifact Registry. Un solo env por proyecto lo crea."
  type        = bool
  default     = true
}

variable "enable_gke" {
  description = "Crear el clúster GKE (cuesta dinero mientras existe)."
  type        = bool
  default     = true
}

variable "gke_max_nodes" {
  type    = number
  default = 3
}
