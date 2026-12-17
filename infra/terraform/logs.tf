resource "aws_cloudwatch_log_group" "backend" {
  name              = "/aws/lambda/${var.name}-api"
  retention_in_days = 14
}
