variable "project_id" {
  type = string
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
  default = "prod"
}

variable "ar_repository" {
  type    = string
  default = "trabajo-final"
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
  description = "false en prod: dev ya creó el repo (mismo proyecto/región)."
  type        = bool
  default     = false
}

variable "enable_gke" {
  type    = bool
  default = true
}

variable "gke_max_nodes" {
  type    = number
  default = 3
}
