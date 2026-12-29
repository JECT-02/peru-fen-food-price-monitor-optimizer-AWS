locals {
  amplify_branch = "main"
}

variable "github_access_token" {
  type        = string
  default     = ""
  sensitive   = true
  description = "Token de GitHub para conectar el repositorio al frontend en Amplify; vacio crea la app sin conexion automatica"
}

resource "aws_amplify_app" "frontend" {
  name        = "${var.project}-${var.environment}-frontend"
  description = "Dashboard y planificador con export estatico de Next.js"
  platform    = "WEB"

  repository = var.github_access_token == "" ? null : (
    "https://github.com/JECT-02/peru-fen-food-price-monitor-optimizer-AWS"
  )
  oauth_token = var.github_access_token == "" ? null : var.github_access_token

  enable_auto_branch_creation = false
  enable_basic_auth           = false

  build_spec = yamlencode({
    version = 1
    frontend = {
      phases = {
        build = {
          commands = ["(cd frontend && npm ci && npm run build)"]
        }
      }
      artifacts = {
        baseDirectory = "frontend/out"
        files         = ["**/*"]
      }
      cache = {
        paths = ["frontend/node_modules/**/*"]
      }
    }
  })
}

resource "aws_amplify_branch" "principal" {
  app_id      = aws_amplify_app.frontend.id
  branch_name = local.amplify_branch
  stage       = "PRODUCTION"

  environment_variables = {
    NEXT_PUBLIC_API_URL           = aws_apigatewayv2_stage.principal.invoke_url
    NEXT_PUBLIC_COGNITO_REGION    = var.region
    NEXT_PUBLIC_COGNITO_CLIENT_ID = aws_cognito_user_pool_client.web.id
  }
}

output "frontend_domain" {
  value = "https://${local.amplify_branch}.${replace(aws_amplify_app.frontend.default_domain, "/^https?:///", "")}"
}

output "frontend_app" {
  value = aws_amplify_app.frontend.name
}
