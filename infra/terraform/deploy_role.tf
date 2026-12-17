# Lets the GitHub workflow deploy the backend without a stored AWS key. Made only when github_repository is set.

locals {
  deploy_role_count = var.github_repository == "" ? 0 : 1

  # Newer repositories put number ids after the owner and the repository names; older ones send the names only
  github_subjects = [
    "repo:${var.github_repository}:ref:refs/heads/main",
    "repo:${replace(var.github_repository, "/", "@*/")}@*:ref:refs/heads/main",
  ]
}

# An account holds one of these per address, shared by every repository that is trusted.
resource "aws_iam_openid_connect_provider" "github" {
  count          = local.deploy_role_count
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}

# Only a workflow running on the main branch of this repository may take the role.
resource "aws_iam_role" "deploy" {
  count = local.deploy_role_count
  name  = "${var.name}-deploy"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRoleWithWebIdentity"
      Principal = { Federated = aws_iam_openid_connect_provider.github[0].arn }
      Condition = {
        StringEquals = { "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com" }
        StringLike   = { "token.actions.githubusercontent.com:sub" = local.github_subjects }
      }
    }]
  })
}

# Enough to push an image and point the function at it; it creates and deletes no resource.
resource "aws_iam_role_policy" "deploy" {
  count = local.deploy_role_count
  name  = "push-image-and-update-function"
  role  = aws_iam_role.deploy[0].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = "ecr:GetAuthorizationToken", Resource = "*" }, # sign-in has no repository to name
      {
        Effect = "Allow"
        Action = [
          "ecr:BatchCheckLayerAvailability",
          "ecr:BatchGetImage",
          "ecr:CompleteLayerUpload",
          "ecr:GetDownloadUrlForLayer",
          "ecr:InitiateLayerUpload",
          "ecr:PutImage",
          "ecr:UploadLayerPart",
        ]
        Resource = aws_ecr_repository.backend.arn
      },
      {
        Effect   = "Allow"
        Action   = ["lambda:GetFunctionConfiguration", "lambda:GetFunctionUrlConfig", "lambda:UpdateFunctionCode"]
        Resource = aws_lambda_function.backend.arn
      },
    ]
  })
}
