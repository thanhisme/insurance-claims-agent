# Where the backend image is pushed.
resource "aws_ecr_repository" "backend" {
  name         = "${var.name}-backend"
  force_delete = true # so `terraform destroy` also removes the pushed images

  image_scanning_configuration {
    scan_on_push = true
  }
}

# Old images cost storage, so only the newest few are kept.
resource "aws_ecr_lifecycle_policy" "backend" {
  repository = aws_ecr_repository.backend.name
  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "keep the newest five images"
      selection    = { tagStatus = "any", countType = "imageCountMoreThan", countNumber = 5 }
      action       = { type = "expire" }
    }]
  })
}
