resource "aws_ssm_parameter" "config" {
  for_each = {
    for clave, valor in var.config : clave => valor if trimspace(valor) != ""
  }

  name  = "/${var.project}/${var.environment}/${each.key}"
  type  = "String"
  value = each.value
}
