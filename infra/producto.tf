resource "aws_lambda_function" "planes" {
  function_name    = "${var.project}-${var.environment}-planes"
  role             = aws_iam_role.planes.arn
  filename         = "${path.module}/../dist/planes.zip"
  source_code_hash = fileexists("${path.module}/../dist/planes.zip") ? filebase64sha256("${path.module}/../dist/planes.zip") : null

  handler       = "api_planes.handler"
  runtime       = "python3.12"
  architectures = [var.lambda_architecture]
  memory_size   = 512
  timeout       = 120

  environment {
    variables = {
      PARAM_ROOT          = "/${var.project}/${var.environment}"
      DYNAMODB_TABLE      = aws_dynamodb_table.precios.name
      BEDROCK_MODEL_ID    = "openai.gpt-oss-120b-1:0"
      RECETARIO_BUCKET    = aws_s3_bucket.recetario.bucket
      GUARDRAIL_ID        = aws_bedrock_guardrail.dieta.guardrail_id
      GUARDRAIL_VERSION   = aws_bedrock_guardrail_version.dieta.version
      MARGEN_ABARROTE     = lookup(var.config, "MARGEN_ABARROTE", "10")
      QUOTA_DIARIA        = lookup(var.config, "QUOTA_DIARIA", "200")
      MGA_K               = lookup(var.config, "MGA_K", "3")
      MGA_DELTA           = lookup(var.config, "MGA_DELTA", "0.10")
      ALPHA_MAX_MENSAJES  = lookup(var.config, "ALPHA_MAX_MENSAJES", "5")
      ALPHA_MAX_TOKENS    = lookup(var.config, "ALPHA_MAX_TOKENS", "20000")
      QUOTA_TOKENS_DIARIA = lookup(var.config, "QUOTA_TOKENS_DIARIA", "200000")
      ALPHA_CODIGOS_HASH  = lookup(var.config, "ALPHA_CODIGOS_HASH", "")
      ALPHA_AUTO          = lookup(var.config, "ALPHA_AUTO", "0")
    }
  }

  depends_on = [aws_iam_role_policy.planes, aws_s3_object.recetario]
}

resource "aws_lambda_function" "chat" {
  function_name    = "${var.project}-${var.environment}-chat"
  role             = aws_iam_role.chat.arn
  filename         = "${path.module}/../dist/chat.zip"
  source_code_hash = fileexists("${path.module}/../dist/chat.zip") ? filebase64sha256("${path.module}/../dist/chat.zip") : null

  handler       = "chat_intake.handler"
  runtime       = "python3.12"
  architectures = [var.lambda_architecture]
  memory_size   = 512
  timeout       = 60

  environment {
    variables = {
      PARAM_ROOT          = "/${var.project}/${var.environment}"
      DYNAMODB_TABLE      = aws_dynamodb_table.precios.name
      GUARDRAIL_ID        = aws_bedrock_guardrail.dieta.guardrail_id
      GUARDRAIL_VERSION   = aws_bedrock_guardrail_version.dieta.version
      QUOTA_DIARIA        = lookup(var.config, "QUOTA_DIARIA", "200")
      ALPHA_MAX_MENSAJES  = lookup(var.config, "ALPHA_MAX_MENSAJES", "5")
      ALPHA_MAX_TOKENS    = lookup(var.config, "ALPHA_MAX_TOKENS", "20000")
      QUOTA_TOKENS_DIARIA = lookup(var.config, "QUOTA_TOKENS_DIARIA", "200000")
      ALPHA_CODIGOS_HASH  = lookup(var.config, "ALPHA_CODIGOS_HASH", "")
      ALPHA_AUTO          = lookup(var.config, "ALPHA_AUTO", "0")
      BEDROCK_MODEL_ID    = "openai.gpt-oss-120b-1:0"
    }
  }

  depends_on = [aws_iam_role_policy.chat]
}

resource "aws_iam_role" "chat" {
  name = "${var.project}-${var.environment}-chat"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy" "chat" {
  name = "${var.project}-${var.environment}-chat"
  role = aws_iam_role.chat.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["dynamodb:GetItem", "dynamodb:UpdateItem"]
        Resource = [aws_dynamodb_table.precios.arn]
      },
      {
        Effect   = "Allow"
        Action   = ["bedrock:InvokeModel"]
        Resource = ["arn:aws:bedrock:${var.region}::foundation-model/openai.gpt-oss-120b-1:0"]
      },
      {
        Effect   = "Allow"
        Action   = ["bedrock:ApplyGuardrail", "bedrock:GetGuardrail"]
        Resource = [aws_bedrock_guardrail.dieta.guardrail_arn]
      },
      {
        Effect = "Allow"
        Action = [
          "ssm:GetParameter",
          "ssm:GetParameters",
          "ssm:GetParametersByPath"
        ]
        Resource = [
          "arn:aws:ssm:${var.region}:${data.aws_caller_identity.current.account_id}:parameter/${var.project}/${var.environment}",
          "arn:aws:ssm:${var.region}:${data.aws_caller_identity.current.account_id}:parameter/${var.project}/${var.environment}/*"
        ]
      },
      {
        Effect = "Allow"
        Action = [
          "logs:CreateLogStream",
          "logs:PutLogEvents"
        ]
        Resource = [
          "arn:aws:logs:${var.region}:${data.aws_caller_identity.current.account_id}:log-group:/aws/lambda/${var.project}-${var.environment}-chat",
          "arn:aws:logs:${var.region}:${data.aws_caller_identity.current.account_id}:log-group:/aws/lambda/${var.project}-${var.environment}-chat:*"
        ]
      }
    ]
  })
}

resource "aws_iam_role" "planes" {
  name = "${var.project}-${var.environment}-planes"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy" "planes" {
  name = "${var.project}-${var.environment}-planes"
  role = aws_iam_role.planes.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["dynamodb:BatchGetItem", "dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem", "dynamodb:Query"]
        Resource = [aws_dynamodb_table.precios.arn]
      },
      {
        Effect   = "Allow"
        Action   = ["s3:GetObject"]
        Resource = ["${aws_s3_bucket.recetario.arn}/*"]
      },
      {
        Effect   = "Allow"
        Action   = ["bedrock:InvokeModel"]
        Resource = ["arn:aws:bedrock:${var.region}::foundation-model/openai.gpt-oss-120b-1:0"]
      },
      {
        Effect   = "Allow"
        Action   = ["bedrock:ApplyGuardrail", "bedrock:GetGuardrail"]
        Resource = [aws_bedrock_guardrail.dieta.guardrail_arn]
      },
      {
        Effect = "Allow"
        Action = [
          "ssm:GetParameter",
          "ssm:GetParameters",
          "ssm:GetParametersByPath"
        ]
        Resource = [
          "arn:aws:ssm:${var.region}:${data.aws_caller_identity.current.account_id}:parameter/${var.project}/${var.environment}",
          "arn:aws:ssm:${var.region}:${data.aws_caller_identity.current.account_id}:parameter/${var.project}/${var.environment}/*"
        ]
      },
      {
        Effect = "Allow"
        Action = [
          "logs:CreateLogStream",
          "logs:PutLogEvents"
        ]
        Resource = [
          "arn:aws:logs:${var.region}:${data.aws_caller_identity.current.account_id}:log-group:/aws/lambda/${var.project}-${var.environment}-planes",
          "arn:aws:logs:${var.region}:${data.aws_caller_identity.current.account_id}:log-group:/aws/lambda/${var.project}-${var.environment}-planes:*"
        ]
      }
    ]
  })
}

resource "aws_apigatewayv2_api" "planes" {
  name          = "${var.project}-${var.environment}-api"
  protocol_type = "HTTP"
  cors_configuration {
    allow_origins = [
      "https://${local.amplify_branch}.${replace(aws_amplify_app.frontend.default_domain, "/^https?:///", "")}"
    ]
    allow_methods = ["POST", "GET", "PUT", "OPTIONS"]
    allow_headers = ["content-type", "authorization"]
    max_age       = 300
  }
}

resource "aws_apigatewayv2_authorizer" "cognito" {
  api_id           = aws_apigatewayv2_api.planes.id
  name             = "cognito"
  authorizer_type  = "JWT"
  identity_sources = ["$request.header.Authorization"]

  jwt_configuration {
    issuer   = "https://cognito-idp.${var.region}.amazonaws.com/${aws_cognito_user_pool.usuarios.id}"
    audience = [aws_cognito_user_pool_client.web.id]
  }
}

resource "aws_apigatewayv2_integration" "planes" {
  api_id                 = aws_apigatewayv2_api.planes.id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.planes.invoke_arn
  payload_format_version = "2.0"
}

resource "aws_apigatewayv2_route" "planes" {
  api_id    = aws_apigatewayv2_api.planes.id
  route_key = "POST /planes"
  target    = "integrations/${aws_apigatewayv2_integration.planes.id}"
}

resource "aws_apigatewayv2_route" "precios" {
  api_id    = aws_apigatewayv2_api.planes.id
  route_key = "GET /precios"
  target    = "integrations/${aws_apigatewayv2_integration.planes.id}"
}

resource "aws_apigatewayv2_route" "historia" {
  api_id    = aws_apigatewayv2_api.planes.id
  route_key = "GET /historia"
  target    = "integrations/${aws_apigatewayv2_integration.planes.id}"
}

resource "aws_apigatewayv2_route" "cuenta_planes" {
  api_id             = aws_apigatewayv2_api.planes.id
  route_key          = "POST /cuenta/planes"
  target             = "integrations/${aws_apigatewayv2_integration.planes.id}"
  authorization_type = "JWT"
  authorizer_id      = aws_apigatewayv2_authorizer.cognito.id
}

resource "aws_apigatewayv2_route" "cuenta_perfil_get" {
  api_id             = aws_apigatewayv2_api.planes.id
  route_key          = "GET /cuenta/perfil"
  target             = "integrations/${aws_apigatewayv2_integration.planes.id}"
  authorization_type = "JWT"
  authorizer_id      = aws_apigatewayv2_authorizer.cognito.id
}

resource "aws_apigatewayv2_route" "cuenta_perfil_put" {
  api_id             = aws_apigatewayv2_api.planes.id
  route_key          = "PUT /cuenta/perfil"
  target             = "integrations/${aws_apigatewayv2_integration.planes.id}"
  authorization_type = "JWT"
  authorizer_id      = aws_apigatewayv2_authorizer.cognito.id
}

resource "aws_apigatewayv2_route" "cuenta_historial" {
  api_id             = aws_apigatewayv2_api.planes.id
  route_key          = "GET /cuenta/planes"
  target             = "integrations/${aws_apigatewayv2_integration.planes.id}"
  authorization_type = "JWT"
  authorizer_id      = aws_apigatewayv2_authorizer.cognito.id
}

resource "aws_apigatewayv2_integration" "chat" {
  api_id                 = aws_apigatewayv2_api.planes.id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.chat.invoke_arn
  payload_format_version = "2.0"
}

resource "aws_apigatewayv2_route" "chat" {
  api_id    = aws_apigatewayv2_api.planes.id
  route_key = "POST /conversacion"
  target    = "integrations/${aws_apigatewayv2_integration.chat.id}"
}

resource "aws_apigatewayv2_route" "cuenta_chat" {
  api_id             = aws_apigatewayv2_api.planes.id
  route_key          = "POST /cuenta/conversacion"
  target             = "integrations/${aws_apigatewayv2_integration.chat.id}"
  authorization_type = "JWT"
  authorizer_id      = aws_apigatewayv2_authorizer.cognito.id
}

resource "aws_apigatewayv2_stage" "principal" {
  api_id      = aws_apigatewayv2_api.planes.id
  name        = "$default"
  auto_deploy = true

  default_route_settings {
    throttling_burst_limit = 20
    throttling_rate_limit  = 50
  }
}

resource "aws_lambda_permission" "apigw_planes" {
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.planes.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.planes.execution_arn}/*/*"
}

resource "aws_lambda_permission" "apigw_chat" {
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.chat.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.planes.execution_arn}/*/*"
}

output "api_endpoint" {
  value = aws_apigatewayv2_stage.principal.invoke_url
}

