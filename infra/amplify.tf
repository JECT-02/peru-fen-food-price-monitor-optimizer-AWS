variable "github_access_token" {
  type        = string
  default     = ""
  sensitive   = true
  description = "Token de GitHub para conectar el repositorio al frontend en Amplify; vacio crea la app sin conexion automatica"
}

resource "aws_amplify_app" "frontend" {
  name        = "${var.project}-${var.environment}-frontend"
  description = "Dashboard y planificador con export estatico de Next.js"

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
        preBuild = {
          commands = [
            "cd $AMPLIFY_MONOREPO_APP_ROOT",
            "npm ci"
          ]
        }
        build = {
          commands = ["npm run build"]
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
  branch_name = "main"
  stage       = "PRODUCTION"

  environment_variables = {
    AMPLIFY_MONOREPO_APP_ROOT = "frontend"
    NEXT_PUBLIC_API_URL       = aws_apigatewayv2_stage.principal.invoke_url
  }
}

output "frontend_domain" {
  value = "https://${aws_amplify_branch.principal.branch_name}.${split("//", aws_amplify_app.frontend.default_domain)[1]}"
}

output "frontend_app" {
  value = aws_amplify_app.frontend.name
}
