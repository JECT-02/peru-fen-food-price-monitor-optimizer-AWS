resource "aws_lambda_function" "catalogo_loader" {
  function_name    = "${var.project}-${var.environment}-catalogo-loader"
  role             = aws_iam_role.catalogo_loader.arn
  filename         = "${path.module}/../dist/catalogo_loader.zip"
  source_code_hash = fileexists("${path.module}/../dist/catalogo_loader.zip") ? filebase64sha256("${path.module}/../dist/catalogo_loader.zip") : null

  handler       = "catalogo_loader.handler"
  runtime       = "python3.12"
  architectures = [var.lambda_architecture]
  memory_size   = 256
  timeout       = 120

  environment {
    variables = {
      DYNAMODB_TABLE = aws_dynamodb_table.precios.name
    }
  }

  depends_on = [aws_iam_role_policy.catalogo_loader]
}
