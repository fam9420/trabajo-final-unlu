variable "project_id" {
  type = string
}

variable "github_repo" {
  description = "owner/repo habilitado para federar por OIDC."
  type        = string
}

variable "billing_account" {
  description = "ID de cuenta de facturación; vacío desactiva la alerta de presupuesto."
  type        = string
  default     = ""
}

variable "budget_amount" {
  description = "Presupuesto mensual en USD para la alerta."
  type        = number
  default     = 30
}
