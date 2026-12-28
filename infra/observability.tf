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

resource "aws_cloudwatch_log_metric_filter" "rechazos_guardrail" {
  name           = "${var.project}-${var.environment}-rechazos-guardrail"
  log_group_name = aws_cloudwatch_log_group.chat.name
  pattern        = "{ ($.evento = \"guardrail_rechazo\") || ($.evento = \"guardrail_salida_rechazo\") }"

  metric_transformation {
    name          = "rechazos_guardrail"
    namespace     = "${var.project}/chat"
    value         = "1"
    default_value = "0"
  }
}

resource "aws_cloudwatch_log_metric_filter" "rechazos_guardrail_narrativa" {
  name           = "${var.project}-${var.environment}-rechazos-guardrail-narrativa"
  log_group_name = aws_cloudwatch_log_group.planes.name
  pattern        = "{ $.evento = \"guardrail_rechazo\" }"

  metric_transformation {
    name          = "rechazos_guardrail"
    namespace     = "${var.project}/chat"
    value         = "1"
    default_value = "0"
  }
}

resource "aws_cloudwatch_metric_alarm" "pico_rechazos_guardrail" {
  alarm_name          = "${var.project}-${var.environment}-pico-rechazos-guardrail"
  alarm_description   = "Pico de rechazos de entrada o salida del chat"
  comparison_operator = "GreaterThanOrEqualToThreshold"
  evaluation_periods  = 1
  metric_name         = aws_cloudwatch_log_metric_filter.rechazos_guardrail.metric_transformation[0].name
  namespace           = aws_cloudwatch_log_metric_filter.rechazos_guardrail.metric_transformation[0].namespace
  period              = 300
  statistic           = "Sum"
  threshold           = 10
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alertas.arn]
}

resource "aws_budgets_budget" "mensual" {
  name         = "${var.project}-${var.environment}-presupuesto"
  budget_type  = "COST"
  limit_amount = "10"
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 50
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.alert_email]
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 80
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.alert_email]
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.alert_email]
  }
}
