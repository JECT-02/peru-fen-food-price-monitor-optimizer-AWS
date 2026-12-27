resource "aws_cloudwatch_log_group" "scraper_vtex" {
  name              = "/aws/lambda/${var.project}-${var.environment}-scraper-vtex"
  retention_in_days = 14
}

resource "aws_cloudwatch_log_group" "scraper_sisap" {
  name              = "/aws/lambda/${var.project}-${var.environment}-scraper-sisap"
  retention_in_days = 14
}

resource "aws_cloudwatch_log_group" "silver" {
  name              = "/aws/lambda/${var.project}-${var.environment}-silver"
  retention_in_days = 14
}

resource "aws_cloudwatch_log_group" "dynamodb_loader" {
  name              = "/aws/lambda/${var.project}-${var.environment}-dynamodb-loader"
  retention_in_days = 14
}

resource "aws_cloudwatch_log_group" "planes" {
  name              = "/aws/lambda/${var.project}-${var.environment}-planes"
  retention_in_days = 14
}

resource "aws_cloudwatch_log_group" "chat" {
  name              = "/aws/lambda/${var.project}-${var.environment}-chat"
  retention_in_days = 14
}

resource "aws_cloudwatch_log_group" "catalogo_loader" {
  name              = "/aws/lambda/${var.project}-${var.environment}-catalogo-loader"
  retention_in_days = 14
}

resource "aws_sns_topic" "alertas" {
  name = "${var.project}-${var.environment}-alertas"
}

resource "aws_sns_topic_subscription" "email" {
  topic_arn = aws_sns_topic.alertas.arn
  protocol  = "email"
  endpoint  = var.alert_email
}

resource "aws_budgets_budget" "mensual" {
  name         = "${var.project}-${var.environment}-presupuesto"
  budget_type  = "COST"
  limit_amount = "10"
  time_unit    = "MONTHLY"

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.alert_email]
  }
}
