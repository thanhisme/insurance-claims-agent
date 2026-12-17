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

    # The server reads the keys itself when it starts, so no value is part of the function's configuration
    CLAIMS_SECRET_PARAMETERS = join(",", [for name in var.secret_names : "/${var.name}/${name}"])

    # The adapter that lets Lambda call the web server, and pass its answers on as they are written
    AWS_LWA_PORT                 = "8000"
    AWS_LWA_READINESS_CHECK_PATH = "/health"
    AWS_LWA_INVOKE_MODE          = "response_stream"
    AWS_LWA_ASYNC_INIT           = "true"

    HOME = "/tmp" # the only folder Lambda lets a program write to
  })
}
