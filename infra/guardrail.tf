resource "aws_bedrock_guardrail" "dieta" {
  name        = "${var.project}-${var.environment}-dieta"
  description = "Ambito exclusivo de alimentacion y plan de canasta"

  blocked_input_messaging   = "Puedo ayudarte solo con tu plan de alimentacion."
  blocked_outputs_messaging = "No puedo responder eso. Puedo ayudarte con tu plan de alimentacion."

  content_policy_config {
    filters_config {
      type            = "HATE"
      input_strength  = "MEDIUM"
      output_strength = "MEDIUM"
    }
    filters_config {
      type            = "INSULTS"
      input_strength  = "MEDIUM"
      output_strength = "MEDIUM"
    }
    filters_config {
      type            = "MISCONDUCT"
      input_strength  = "MEDIUM"
      output_strength = "MEDIUM"
    }
    filters_config {
      type            = "PROMPT_ATTACK"
      input_strength  = "HIGH"
      output_strength = "NONE"
    }
  }
}

resource "aws_bedrock_guardrail_version" "dieta" {
  guardrail_arn = aws_bedrock_guardrail.dieta.guardrail_arn
  description   = "Version publicada para las lambdas"
}

output "guardrail_id" {
  value = aws_bedrock_guardrail.dieta.guardrail_id
}

output "guardrail_version" {
  value = aws_bedrock_guardrail_version.dieta.version
}

