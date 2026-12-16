data "aws_caller_identity" "current" {}

locals {
  parameter_arns = {
    for name in var.secret_names :
    name => "arn:aws:ssm:${var.region}:${data.aws_caller_identity.current.account_id}:parameter/${var.name}/${name}"
  }

  environment = merge(var.extra_environment, {
    CLAIMS_SIGN_IN      = "supabase"
    SUPABASE_URL        = var.supabase_url
    CLAIMS_STORAGE      = "postgres"
    CLAIMS_CORS_ORIGINS = var.web_origin
    CLAIMS_LLM_PROVIDER = var.llm_provider
    CLAIMS_LLM_MODEL    = var.llm_model
  })
}
