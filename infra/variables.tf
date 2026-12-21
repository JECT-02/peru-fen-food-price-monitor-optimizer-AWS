variable "region" {
  type = string
}

variable "project" {
  type = string
}

variable "environment" {
  type = string
}

variable "alert_email" {
  type = string
}

variable "lambda_architecture" {
  type    = string
  default = "arm64"
}

variable "config" {
  type        = map(string)
  description = "Configuracion de la ingesta publicada en Parameter Store"
}
