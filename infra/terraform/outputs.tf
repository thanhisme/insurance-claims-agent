output "image_repository" {
  description = "Push the backend image here."
  value       = aws_ecr_repository.backend.repository_url
}

output "api_address" {
  description = "The https address of the API; put it in NEXT_PUBLIC_API_URL on Vercel."
  value       = trimsuffix(aws_lambda_function_url.backend.function_url, "/")
}

output "deploy_role_arn" {
  description = "Put it in the GitHub repository variable AWS_DEPLOY_ROLE_ARN."
  value       = one(aws_iam_role.deploy[*].arn)
}
