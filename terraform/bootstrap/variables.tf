variable "project_id" {
  type = string
}

variable "region" {
  type    = string
  default = "us-central1"
}

variable "github_repo" {
  description = "owner/repo habilitado para OIDC."
  type        = string
}

variable "billing_account" {
  type    = string
  default = ""
}

variable "budget_amount" {
  type    = number
  default = 30
}
