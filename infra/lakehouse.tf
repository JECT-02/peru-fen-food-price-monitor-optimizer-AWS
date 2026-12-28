resource "aws_glue_catalog_database" "lakehouse" {
  name = "${var.project}_${var.environment}_lakehouse"
}

resource "aws_athena_workgroup" "principal" {
  name        = "${var.project}-${var.environment}"
  description = "Workgroup con limite de escaneo por query"

  configuration {
    bytes_scanned_cutoff_per_query = 104857600

    result_configuration {
      output_location = "s3://${aws_s3_bucket.lakehouse_results.bucket}/resultados/"
    }
  }
}

resource "aws_s3_bucket" "lakehouse_results" {
  bucket = "${var.project}-${var.environment}-athena-resultados"
}

resource "aws_s3_bucket_public_access_block" "lakehouse_results" {
  bucket                  = aws_s3_bucket.lakehouse_results.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "staging" {
  bucket = aws_s3_bucket.staging.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "lakehouse_results" {
  bucket = aws_s3_bucket.lakehouse_results.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_dynamodb_table" "precios" {
  name         = "${var.project}-${var.environment}-serving"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "pk"
  range_key    = "fecha"

  attribute {
    name = "pk"
    type = "S"
  }

  attribute {
    name = "fecha"
    type = "S"
  }

  ttl {
    attribute_name = "expires_at"
    enabled        = true
  }
}

resource "aws_sfn_state_machine" "pipeline" {
  name     = "${var.project}-${var.environment}-pipeline"
  role_arn = aws_iam_role.stepfunctions.arn
  definition = templatefile("${path.module}/stepfunctions.asl.json", {
    lambda_vtex                = aws_lambda_function.scraper_vtex.arn
    lambda_sisap               = aws_lambda_function.scraper_sisap.arn
    lambda_silver              = aws_lambda_function.silver.arn
    lambda_carga               = aws_lambda_function.dynamodb_loader.arn
    topico                     = aws_sns_topic.alertas.arn
    workgroup                  = aws_athena_workgroup.principal.id
    database                   = aws_glue_catalog_database.lakehouse.name
    tabla_serving              = aws_dynamodb_table.precios.name
    silver_precios_ddl_sql     = jsonencode(templatefile("${path.module}/../sql/silver_precios_ddl.sql", { lakehouse_bucket = aws_s3_bucket.lakehouse_results.bucket }))
    silver_mayorista_ddl_sql   = jsonencode(templatefile("${path.module}/../sql/silver_mayorista_ddl.sql", { lakehouse_bucket = aws_s3_bucket.lakehouse_results.bucket }))
    gold_ddl_sql               = jsonencode(templatefile("${path.module}/../sql/gold_ddl.sql", { lakehouse_bucket = aws_s3_bucket.lakehouse_results.bucket }))
    mapeo_ddl_sql              = jsonencode(templatefile("${path.module}/../sql/mapeo_mayorista_ddl.sql", { lakehouse_bucket = aws_s3_bucket.lakehouse_results.bucket }))
    staging_precios_ddl_sql    = jsonencode(templatefile("${path.module}/../sql/staging_precios_ddl.sql", { staging_bucket = aws_s3_bucket.staging.bucket }))
    staging_mayorista_ddl_sql  = jsonencode(templatefile("${path.module}/../sql/staging_mayorista_ddl.sql", { staging_bucket = aws_s3_bucket.staging.bucket }))
    silver_merge_sql           = jsonencode(file("${path.module}/../sql/silver_merge.sql"))
    silver_merge_mayorista_sql = jsonencode(file("${path.module}/../sql/silver_merge_mayorista.sql"))
    mapeo_sql                  = jsonencode(file("${path.module}/../sql/mapeo_mayorista.sql"))
    gold_sql = jsonencode(templatefile("${path.module}/../sql/gold.sql", {
      factor_presentacion = lookup(var.config, "BRECHA_FACTOR_PRESENTACION", "1.0")
      factor_margen       = lookup(var.config, "BRECHA_FACTOR_MARGEN", "1.0")
    }))
    carga_sql = jsonencode(file("${path.module}/../sql/carga_dynamodb.sql"))
  })
}

resource "aws_iam_role" "stepfunctions" {
  name = "${var.project}-${var.environment}-stepfunctions"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect    = "Allow"
        Principal = { Service = "states.amazonaws.com" }
        Action    = "sts:AssumeRole"
      },
      {
        Effect    = "Allow"
        Principal = { Service = "scheduler.amazonaws.com" }
        Action    = "sts:AssumeRole"
      }
    ]
  })
}

resource "aws_iam_role_policy" "stepfunctions" {
  name = "${var.project}-${var.environment}-stepfunctions"
  role = aws_iam_role.stepfunctions.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["lambda:InvokeFunction"]
        Resource = ["arn:aws:lambda:${var.region}:${data.aws_caller_identity.current.account_id}:function:${var.project}-${var.environment}-*"]
      },
      {
        Effect   = "Allow"
        Action   = ["sns:Publish"]
        Resource = [aws_sns_topic.alertas.arn]
      },
      {
        Effect = "Allow"
        Action = [
          "athena:StartQueryExecution",
          "athena:GetQueryExecution",
          "athena:GetQueryResults",
          "athena:StopQueryExecution",
          "athena:GetWorkGroup"
        ]
        Resource = [aws_athena_workgroup.principal.arn]
      },
      {
        Effect = "Allow"
        Action = [
          "s3:GetBucketLocation",
          "s3:GetObject",
          "s3:ListBucket",
          "s3:PutObject"
        ]
        Resource = [
          aws_s3_bucket.lakehouse_results.arn,
          "${aws_s3_bucket.lakehouse_results.arn}/*",
          aws_s3_bucket.staging.arn,
          "${aws_s3_bucket.staging.arn}/*"
        ]
      },
      {
        Effect = "Allow"
        Action = [
          "glue:CreateDatabase",
          "glue:GetDatabase",
          "glue:GetTable",
          "glue:GetTables",
          "glue:GetPartition",
          "glue:GetPartitions",
          "glue:CreateTable",
          "glue:UpdateTable",
          "glue:DeleteTable",
          "glue:BatchCreatePartition",
          "glue:BatchDeletePartition"
        ]
        Resource = [
          "arn:aws:glue:${var.region}:${data.aws_caller_identity.current.account_id}:catalog",
          "arn:aws:glue:${var.region}:${data.aws_caller_identity.current.account_id}:database/${aws_glue_catalog_database.lakehouse.name}",
          "arn:aws:glue:${var.region}:${data.aws_caller_identity.current.account_id}:table/${aws_glue_catalog_database.lakehouse.name}/*"
        ]
      },
      {
        Effect   = "Allow"
        Action   = ["states:StartExecution"]
        Resource = [aws_sfn_state_machine.pipeline.arn]
      },
    ]
  })
}

resource "aws_cloudwatch_event_rule" "fallos_pipeline" {
  name        = "${var.project}-${var.environment}-fallos-pipeline"
  description = "Fallo de ejecucion del pipeline hacia SNS"

  event_pattern = jsonencode({
    "source"      = ["aws.states"]
    "detail-type" = ["Step Functions Execution Status Change"]
    "detail" = {
      "status"          = ["FAILED", "TIMED_OUT"]
      "stateMachineArn" = [aws_sfn_state_machine.pipeline.arn]
    }
  })
}

resource "aws_cloudwatch_event_target" "fallos_pipeline" {
  rule      = aws_cloudwatch_event_rule.fallos_pipeline.name
  target_id = "alertas-fallos"
  arn       = aws_sns_topic.alertas.arn
}

resource "aws_lambda_function" "silver" {
  function_name    = "${var.project}-${var.environment}-silver"
  role             = aws_iam_role.silver.arn
  filename         = "${path.module}/../dist/silver.zip"
  source_code_hash = fileexists("${path.module}/../dist/silver.zip") ? filebase64sha256("${path.module}/../dist/silver.zip") : null

  handler       = "silver_lambda.handler"
  runtime       = "python3.12"
  architectures = [var.lambda_architecture]
  memory_size   = 1024
  timeout       = 300

  environment {
    variables = {
      PARAM_ROOT       = "/${var.project}/${var.environment}"
      BRONZE_BUCKET    = aws_s3_bucket.bronze.bucket
      STAGING_BUCKET   = aws_s3_bucket.staging.bucket
      DYNAMODB_TABLE   = aws_dynamodb_table.precios.name
      ALERTS_TOPIC_ARN = aws_sns_topic.alertas.arn
    }
  }

  depends_on = [aws_iam_role_policy.silver]
}

resource "aws_lambda_function" "dynamodb_loader" {
  function_name    = "${var.project}-${var.environment}-dynamodb-loader"
  role             = aws_iam_role.dataloader.arn
  filename         = "${path.module}/../dist/dynamodb_loader.zip"
  source_code_hash = fileexists("${path.module}/../dist/dynamodb_loader.zip") ? filebase64sha256("${path.module}/../dist/dynamodb_loader.zip") : null

  handler       = "dynamodb_loader.handler"
  runtime       = "python3.12"
  architectures = [var.lambda_architecture]
  memory_size   = 256
  timeout       = 120

  depends_on = [aws_iam_role_policy.dataloader]
}

resource "aws_s3_bucket" "staging" {
  bucket = "${var.project}-${var.environment}-staging"
}

resource "aws_s3_bucket_public_access_block" "staging" {
  bucket                  = aws_s3_bucket.staging.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_scheduler_schedule" "pipeline_0500" {
  name                = "${var.project}-${var.environment}-pipeline-0500"
  schedule_expression = "cron(0 10 * * ? *)"

  flexible_time_window {
    mode = "OFF"
  }

  target {
    arn      = aws_sfn_state_machine.pipeline.arn
    role_arn = aws_iam_role.stepfunctions.arn
    input = jsonencode({
      fuentes = concat(
        [for tienda in split(",", replace(lookup(var.config, "INGESTA_TIENDAS", "plazavea,wong,metro"), " ", "")) : {
          fuente  = "vtex-${tienda}"
          tienda  = tienda
          funcion = aws_lambda_function.scraper_vtex.function_name
          topicos = { alertas = aws_sns_topic.alertas.arn }
        }],
        [{
          fuente  = "sisap"
          funcion = aws_lambda_function.scraper_sisap.function_name
          topicos = { alertas = aws_sns_topic.alertas.arn }
        }]
      )
      topicos = { alertas = aws_sns_topic.alertas.arn }
      athena  = { workgroup = aws_athena_workgroup.principal.id }
      funciones = {
        silver   = aws_lambda_function.silver.function_name
        cargador = aws_lambda_function.dynamodb_loader.function_name
        catalogo = aws_lambda_function.catalogo_loader.function_name
      }
      dynamodb = { tabla = aws_dynamodb_table.precios.name }
    })
  }
}

resource "aws_scheduler_schedule" "pipeline_2100" {
  name                = "${var.project}-${var.environment}-pipeline-2100"
  schedule_expression = "cron(0 2 * * ? *)"

  flexible_time_window {
    mode = "OFF"
  }

  target {
    arn      = aws_sfn_state_machine.pipeline.arn
    role_arn = aws_iam_role.stepfunctions.arn
    input = jsonencode({
      fuentes = concat(
        [for tienda in split(",", replace(lookup(var.config, "INGESTA_TIENDAS", "plazavea,wong,metro"), " ", "")) : {
          fuente  = "vtex-${tienda}"
          tienda  = tienda
          funcion = aws_lambda_function.scraper_vtex.function_name
          topicos = { alertas = aws_sns_topic.alertas.arn }
        }],
        [{
          fuente  = "sisap"
          funcion = aws_lambda_function.scraper_sisap.function_name
          topicos = { alertas = aws_sns_topic.alertas.arn }
        }]
      )
      topicos = { alertas = aws_sns_topic.alertas.arn }
      athena  = { workgroup = aws_athena_workgroup.principal.id }
      funciones = {
        silver   = aws_lambda_function.silver.function_name
        cargador = aws_lambda_function.dynamodb_loader.function_name
        catalogo = aws_lambda_function.catalogo_loader.function_name
      }
      dynamodb = { tabla = aws_dynamodb_table.precios.name }
    })
  }
}
