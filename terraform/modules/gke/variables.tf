variable "name" {
  type = string
}

variable "zone" {
  description = "Zona para clúster zonal (más barato que regional)."
  type        = string
}

variable "environment" {
  type = string
}

variable "network_id" {
  type = string
}

variable "subnetwork_id" {
  type = string
}

variable "machine_type" {
  type    = string
  default = "e2-standard-2"
}

variable "node_count" {
  type    = number
  default = 1
}

variable "min_node_count" {
  type    = number
  default = 1
}

variable "max_node_count" {
  description = "Tope para que el HPA no queme el presupuesto."
  type        = number
  default     = 3
}
