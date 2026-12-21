resource "aws_ssm_parameter" "config" {
  for_each = var.config

  name  = "/${var.project}/${var.environment}/${each.key}"
  type  = "String"
  value = each.value
}
