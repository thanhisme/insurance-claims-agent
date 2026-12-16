# Backend on AWS (Terraform)

Describes the backend as an [ECS Express Mode](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/express-service-overview.html) service: one Fargate task behind a load balancer with an https address on `*.ecs.<region>.on.aws`, so no domain name is needed. The web page is on Vercel (see `../../frontend/README.md`).

## Preview (creates nothing, costs nothing)

1. Sign in to AWS: `aws login`.
2. `cp terraform.tfvars.example terraform.tfvars` and fill in the Supabase address and the Vercel address.
3. `terraform init`, then `terraform plan`.

The state file stays on this machine and holds no secret: Terraform only points at the parameters that keep them.

## Deploying (not done yet; this costs money)

1. Store each secret once, without typing it into a command: `read -s "VALUE?SUPABASE_DB_URL: " && aws ssm put-parameter --region ap-southeast-1 --type SecureString --name /claims-agent/SUPABASE_DB_URL --value "$VALUE"; unset VALUE`, then the same for `GEMINI_API_KEY` and `OPENROUTER_API_KEY`.
2. Create the image repository first: `terraform apply -target=aws_ecr_repository.backend`.
3. From the repository root, build and push (the machine's processor must match `cpu_architecture`):
   ```
   REPO=$(terraform -chdir=infra/terraform output -raw image_repository)
   aws ecr get-login-password --region ap-southeast-1 | docker login --username AWS --password-stdin "${REPO%/*}"
   docker build -f backend/Dockerfile -t "$REPO:latest" . && docker push "$REPO:latest"
   ```
4. `terraform apply`, then put the address from the `api_addresses` output in Vercel's `NEXT_PUBLIC_API_URL`.
5. Remove everything with `terraform destroy` when the demo is over, so it stops costing.

## Files

- `versions.tf`, `variables.tf`, `locals.tf`: provider, settings, and the container's environment and secret addresses.
- `registry.tf` image repository, `logs.tf` logs, `iam.tf` the two roles, `service.tf` the service, `budget.tf` the cost warning, `outputs.tf` what to read back.

## Limits to know

- The server keeps its per-claim locks in memory, so there is exactly one task.
- The clause vectors are cached inside the container, so each start makes one embedding request.
- The task runs in the account's default VPC; an account without one needs `network_configuration` in `service.tf`.
