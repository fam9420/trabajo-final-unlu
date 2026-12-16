variable "name_prefix" {
  description = "Prefijo de nombres (ej. m2-dev)."
  type        = string
}

variable "region" {
  description = "Región de la subnet."
  type        = string
}

variable "subnet_cidr" {
  type    = string
  default = "10.10.0.0/24"
}

variable "app_port" {
  description = "Puerto TCP del servicio (model: 8081)."
  type        = number
  default     = 8081
}

variable "extra_ports" {
  description = "Puertos TCP extra abiertos en VMs app-server."
  type        = list(number)
  default     = []
}

variable "ssh_source_ranges" {
  type    = list(string)
  default = ["0.0.0.0/0"]
}

variable "app_source_ranges" {
  type    = list(string)
  default = ["0.0.0.0/0"]
}
