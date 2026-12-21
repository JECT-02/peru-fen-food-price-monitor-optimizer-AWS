resource "aws_scheduler_schedule" "vtex_0500" {
  name                = "${var.project}-${var.environment}-vtex-0500"
  schedule_expression = "cron(0 10 * * ? *)"

  flexible_time_window {
    mode = "OFF"
  }

  target {
    arn      = aws_lambda_function.scraper_vtex.arn
    role_arn = aws_iam_role.scrapers.arn
  }
}

resource "aws_scheduler_schedule" "vtex_2100" {
  name                = "${var.project}-${var.environment}-vtex-2100"
  schedule_expression = "cron(0 2 * * ? *)"

  flexible_time_window {
    mode = "OFF"
  }

  target {
    arn      = aws_lambda_function.scraper_vtex.arn
    role_arn = aws_iam_role.scrapers.arn
  }
}

resource "aws_scheduler_schedule" "sisap_0500" {
  name                = "${var.project}-${var.environment}-sisap-0500"
  schedule_expression = "cron(0 10 * * ? *)"

  flexible_time_window {
    mode = "OFF"
  }

  target {
    arn      = aws_lambda_function.scraper_sisap.arn
    role_arn = aws_iam_role.scrapers.arn
  }
}

resource "aws_scheduler_schedule" "sisap_2100" {
  name                = "${var.project}-${var.environment}-sisap-2100"
  schedule_expression = "cron(0 2 * * ? *)"

  flexible_time_window {
    mode = "OFF"
  }

  target {
    arn      = aws_lambda_function.scraper_sisap.arn
    role_arn = aws_iam_role.scrapers.arn
  }
}

resource "aws_lambda_permission" "vtex_0500" {
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.scraper_vtex.function_name
  principal     = "scheduler.amazonaws.com"
  source_arn    = aws_scheduler_schedule.vtex_0500.arn
}

resource "aws_lambda_permission" "vtex_2100" {
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.scraper_vtex.function_name
  principal     = "scheduler.amazonaws.com"
  source_arn    = aws_scheduler_schedule.vtex_2100.arn
}

resource "aws_lambda_permission" "sisap_0500" {
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.scraper_sisap.function_name
  principal     = "scheduler.amazonaws.com"
  source_arn    = aws_scheduler_schedule.sisap_0500.arn
}

resource "aws_lambda_permission" "sisap_2100" {
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.scraper_sisap.function_name
  principal     = "scheduler.amazonaws.com"
  source_arn    = aws_scheduler_schedule.sisap_2100.arn
}
