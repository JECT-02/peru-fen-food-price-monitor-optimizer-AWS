output "bronze_bucket" {
  value = aws_s3_bucket.bronze.bucket
}

output "sns_topic_arn" {
  value = aws_sns_topic.alertas.arn
}

output "lambda_vtex" {
  value = aws_lambda_function.scraper_vtex.function_name
}

output "lambda_sisap" {
  value = aws_lambda_function.scraper_sisap.function_name
}

output "param_root" {
  value = "/${var.project}/${var.environment}"
}

output "pipeline_state_machine_arn" {
  value = aws_sfn_state_machine.pipeline.arn
}

output "pipeline_input" {
  value = jsonencode(local.pipeline_input)
}

output "cognito_user_pool_id" {
  value = aws_cognito_user_pool.usuarios.id
}

output "cognito_client_id" {
  value = aws_cognito_user_pool_client.web.id
}
