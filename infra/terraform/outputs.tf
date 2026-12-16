output "image_repository" {
  description = "Push the backend image here."
  value       = aws_ecr_repository.backend.repository_url
}

output "api_addresses" {
  description = "The https address of the API; put it in NEXT_PUBLIC_API_URL on Vercel."
  value       = aws_ecs_express_gateway_service.backend.ingress_paths[*].endpoint
}
