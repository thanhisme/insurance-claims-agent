# ECS Express Mode: a Fargate service behind a load balancer, with an https address on *.ecs.<region>.on.aws.
resource "aws_ecs_express_gateway_service" "backend" {
  service_name            = "${var.name}-api"
  execution_role_arn      = aws_iam_role.execution.arn
  infrastructure_role_arn = aws_iam_role.infrastructure.arn
  cpu                     = var.cpu
  memory                  = var.memory
  cpu_architecture        = var.cpu_architecture
  health_check_path       = "/health"

  primary_container {
    image          = "${aws_ecr_repository.backend.repository_url}:${var.image_tag}"
    container_port = 8000

    aws_logs_configuration {
      log_group = aws_cloudwatch_log_group.backend.name
    }

    dynamic "environment" {
      for_each = local.environment
      content {
        name  = environment.key
        value = environment.value
      }
    }

    dynamic "secret" {
      for_each = local.parameter_arns
      content {
        name       = secret.key
        value_from = secret.value
      }
    }
  }

  # Exactly one task: the locks that keep two runs off one claim live in the server's memory.
  scaling_target {
    min_task_count = 1
    max_task_count = 1
  }

  # Without the policies in place, removing the service can get stuck.
  depends_on = [
    aws_iam_role_policy_attachment.execution,
    aws_iam_role_policy.read_secrets,
    aws_iam_role_policy_attachment.infrastructure,
  ]
}
