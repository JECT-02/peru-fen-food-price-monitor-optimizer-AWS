resource "aws_lambda_function" "scraper_vtex" {
  function_name    = "${var.project}-${var.environment}-scraper-vtex"
  role             = aws_iam_role.scrapers.arn
  filename         = "${path.module}/../dist/scraper_vtex.zip"
  source_code_hash = fileexists("${path.module}/../dist/scraper_vtex.zip") ? filebase64sha256("${path.module}/../dist/scraper_vtex.zip") : null

  handler       = "scraper_vtex.handler"
  runtime       = "python3.12"
  architectures = [var.lambda_architecture]
  memory_size   = 512
  timeout       = 900

  environment {
    variables = {
      PARAM_ROOT       = "/${var.project}/${var.environment}"
      BRONZE_BUCKET    = aws_s3_bucket.bronze.bucket
      ALERTS_TOPIC_ARN = aws_sns_topic.alertas.arn
    }
  }

  depends_on = [aws_iam_role_policy.scrapers]
}

resource "aws_lambda_function" "scraper_sisap" {
  function_name    = "${var.project}-${var.environment}-scraper-sisap"
  role             = aws_iam_role.scrapers.arn
  filename         = "${path.module}/../dist/scraper_sisap.zip"
  source_code_hash = fileexists("${path.module}/../dist/scraper_sisap.zip") ? filebase64sha256("${path.module}/../dist/scraper_sisap.zip") : null

  handler       = "scraper_sisap.handler"
  runtime       = "python3.12"
  architectures = [var.lambda_architecture]
  memory_size   = 256
  timeout       = 300

  environment {
    variables = {
      PARAM_ROOT       = "/${var.project}/${var.environment}"
      BRONZE_BUCKET    = aws_s3_bucket.bronze.bucket
      ALERTS_TOPIC_ARN = aws_sns_topic.alertas.arn
    }
  }

  depends_on = [aws_iam_role_policy.scrapers]
}
