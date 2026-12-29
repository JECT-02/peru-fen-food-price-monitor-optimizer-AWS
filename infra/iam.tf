data "aws_iam_policy_document" "lambda_assume" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "scrapers" {
  name               = "${var.project}-${var.environment}-scrapers"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

data "aws_iam_policy_document" "scrapers" {
  statement {
    actions   = ["s3:PutObject"]
    resources = ["${aws_s3_bucket.bronze.arn}/*"]
  }

  statement {
    actions   = ["sns:Publish"]
    resources = [aws_sns_topic.alertas.arn]
  }

  statement {
    actions = [
      "ssm:GetParameter",
      "ssm:GetParameters",
      "ssm:GetParametersByPath",
    ]
    resources = [
      "arn:aws:ssm:${var.region}:${data.aws_caller_identity.current.account_id}:parameter/${var.project}/${var.environment}",
      "arn:aws:ssm:${var.region}:${data.aws_caller_identity.current.account_id}:parameter/${var.project}/${var.environment}/*",
    ]
  }

  statement {
    actions = [
      "logs:CreateLogStream",
      "logs:PutLogEvents",
    ]
    resources = [
      "arn:aws:logs:${var.region}:${data.aws_caller_identity.current.account_id}:log-group:/aws/lambda/${var.project}-${var.environment}-scraper-vtex",
      "arn:aws:logs:${var.region}:${data.aws_caller_identity.current.account_id}:log-group:/aws/lambda/${var.project}-${var.environment}-scraper-vtex:*",
      "arn:aws:logs:${var.region}:${data.aws_caller_identity.current.account_id}:log-group:/aws/lambda/${var.project}-${var.environment}-scraper-sisap",
      "arn:aws:logs:${var.region}:${data.aws_caller_identity.current.account_id}:log-group:/aws/lambda/${var.project}-${var.environment}-scraper-sisap:*",
    ]
  }
}

resource "aws_iam_role_policy" "scrapers" {
  name   = "${var.project}-${var.environment}-scrapers"
  role   = aws_iam_role.scrapers.id
  policy = data.aws_iam_policy_document.scrapers.json
}

resource "aws_iam_role" "silver" {
  name               = "${var.project}-${var.environment}-silver"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

data "aws_iam_policy_document" "silver" {
  statement {
    actions = ["s3:GetObject", "s3:ListBucket"]
    resources = [
      aws_s3_bucket.bronze.arn,
      "${aws_s3_bucket.bronze.arn}/*",
    ]
  }

  statement {
    actions = ["s3:GetObject", "s3:ListBucket", "s3:PutObject"]
    resources = [
      aws_s3_bucket.staging.arn,
      "${aws_s3_bucket.staging.arn}/*",
    ]
  }

  statement {
    actions   = ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:Query"]
    resources = [aws_dynamodb_table.precios.arn]
  }

  statement {
    actions   = ["sns:Publish"]
    resources = [aws_sns_topic.alertas.arn]
  }

  statement {
    actions = [
      "ssm:GetParameter",
      "ssm:GetParameters",
      "ssm:GetParametersByPath",
    ]
    resources = [
      "arn:aws:ssm:${var.region}:${data.aws_caller_identity.current.account_id}:parameter/${var.project}/${var.environment}",
      "arn:aws:ssm:${var.region}:${data.aws_caller_identity.current.account_id}:parameter/${var.project}/${var.environment}/*",
    ]
  }

  statement {
    actions = [
      "logs:CreateLogStream",
      "logs:PutLogEvents",
    ]
    resources = [
      "arn:aws:logs:${var.region}:${data.aws_caller_identity.current.account_id}:log-group:/aws/lambda/${var.project}-${var.environment}-silver",
      "arn:aws:logs:${var.region}:${data.aws_caller_identity.current.account_id}:log-group:/aws/lambda/${var.project}-${var.environment}-silver:*",
    ]
  }
}

resource "aws_iam_role_policy" "silver" {
  name   = "${var.project}-${var.environment}-silver"
  role   = aws_iam_role.silver.id
  policy = data.aws_iam_policy_document.silver.json
}

resource "aws_iam_role" "dataloader" {
  name               = "${var.project}-${var.environment}-dataloader"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

data "aws_iam_policy_document" "dataloader" {
  statement {
    actions   = ["athena:GetQueryResults"]
    resources = [aws_athena_workgroup.principal.arn]
  }

  statement {
    actions   = ["dynamodb:PutItem", "dynamodb:Query", "dynamodb:DeleteItem"]
    resources = [aws_dynamodb_table.precios.arn]
  }

  statement {
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.lakehouse_results.arn}/*"]
  }

  statement {
    actions = [
      "logs:CreateLogStream",
      "logs:PutLogEvents",
    ]
    resources = [
      "arn:aws:logs:${var.region}:${data.aws_caller_identity.current.account_id}:log-group:/aws/lambda/${var.project}-${var.environment}-dynamodb-loader",
      "arn:aws:logs:${var.region}:${data.aws_caller_identity.current.account_id}:log-group:/aws/lambda/${var.project}-${var.environment}-dynamodb-loader:*",
    ]
  }
}

resource "aws_iam_role_policy" "dataloader" {
  name   = "${var.project}-${var.environment}-dataloader"
  role   = aws_iam_role.dataloader.id
  policy = data.aws_iam_policy_document.dataloader.json
}

resource "aws_iam_role" "catalogo_loader" {
  name               = "${var.project}-${var.environment}-catalogo-loader"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

data "aws_iam_policy_document" "catalogo_loader" {
  statement {
    actions   = ["dynamodb:PutItem"]
    resources = [aws_dynamodb_table.precios.arn]
  }

  statement {
    actions = [
      "logs:CreateLogStream",
      "logs:PutLogEvents",
    ]
    resources = [
      "arn:aws:logs:${var.region}:${data.aws_caller_identity.current.account_id}:log-group:/aws/lambda/${var.project}-${var.environment}-catalogo-loader",
      "arn:aws:logs:${var.region}:${data.aws_caller_identity.current.account_id}:log-group:/aws/lambda/${var.project}-${var.environment}-catalogo-loader:*",
    ]
  }
}

resource "aws_iam_role_policy" "catalogo_loader" {
  name   = "${var.project}-${var.environment}-catalogo-loader"
  role   = aws_iam_role.catalogo_loader.id
  policy = data.aws_iam_policy_document.catalogo_loader.json
}

data "aws_iam_openid_connect_provider" "github" {
  arn = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:oidc-provider/token.actions.githubusercontent.com"
}

data "aws_iam_policy_document" "sisap_github_assume" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [data.aws_iam_openid_connect_provider.github.arn]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }

    condition {
      test     = "StringLike"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["repo:JECT-02@206560869/peru-fen-food-price-monitor-optimizer-AWS@1503977274:ref:refs/heads/main"]
    }
  }
}

resource "aws_iam_role" "sisap_github" {
  name               = "${var.project}-${var.environment}-sisap-github"
  assume_role_policy = data.aws_iam_policy_document.sisap_github_assume.json
}

data "aws_iam_policy_document" "sisap_github" {
  statement {
    actions   = ["s3:PutObject"]
    resources = ["${aws_s3_bucket.bronze.arn}/bronze/sisap-*"]
  }

  statement {
    actions   = ["sns:Publish"]
    resources = [aws_sns_topic.alertas.arn]
  }

  statement {
    actions = [
      "ssm:GetParameter",
      "ssm:GetParameters",
      "ssm:GetParametersByPath",
    ]
    resources = [
      "arn:aws:ssm:${var.region}:${data.aws_caller_identity.current.account_id}:parameter/${var.project}/${var.environment}",
      "arn:aws:ssm:${var.region}:${data.aws_caller_identity.current.account_id}:parameter/${var.project}/${var.environment}/*",
    ]
  }
}

resource "aws_iam_role_policy" "sisap_github" {
  name   = "${var.project}-${var.environment}-sisap-github"
  role   = aws_iam_role.sisap_github.id
  policy = data.aws_iam_policy_document.sisap_github.json
}
