# The backend as a Lambda function with its own https address on *.lambda-url.<region>.on.aws.
# It costs only while it answers. Lambda may run several copies at once, and each keeps its own per-claim locks.

# The digest, not the tag, so pushing a new image makes the next apply use it.
data "aws_ecr_image" "backend" {
  repository_name = aws_ecr_repository.backend.name
  image_tag       = var.image_tag
}

resource "aws_lambda_function" "backend" {
  function_name = "${var.name}-api"
  role          = aws_iam_role.function.arn
  package_type  = "Image"
  image_uri     = "${aws_ecr_repository.backend.repository_url}@${data.aws_ecr_image.backend.image_digest}"
  architectures = ["arm64"] # the image must be built for arm64
  memory_size   = var.memory
  timeout       = var.timeout_seconds

  environment {
    variables = local.environment
  }

  logging_config {
    log_format = "Text"
    log_group  = aws_cloudwatch_log_group.backend.name
  }

  depends_on = [aws_iam_role_policy_attachment.logs, aws_iam_role_policy.read_secrets]
}

# Open to the internet; the application itself checks the sign-in and the allowed browser origin.
resource "aws_lambda_function_url" "backend" {
  function_name      = aws_lambda_function.backend.function_name
  authorization_type = "NONE"
  invoke_mode        = "RESPONSE_STREAM"
}

# A public function address needs both permissions.
resource "aws_lambda_permission" "public_url" {
  statement_id           = "public-function-url"
  action                 = "lambda:InvokeFunctionUrl"
  function_name          = aws_lambda_function.backend.function_name
  principal              = "*"
  function_url_auth_type = "NONE"
}

resource "aws_lambda_permission" "public_invoke_by_url" {
  statement_id             = "public-invoke-through-url"
  action                   = "lambda:InvokeFunction"
  function_name            = aws_lambda_function.backend.function_name
  principal                = "*"
  invoked_via_function_url = true
}
