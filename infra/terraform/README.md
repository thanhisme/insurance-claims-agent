# Backend on AWS (Terraform)

Runs the backend image as one [Lambda function](https://docs.aws.amazon.com/lambda/latest/dg/urls-configuration.html) with a public https address on `*.lambda-url.<region>.on.aws`, so no domain name is needed. It costs only while it answers requests. The [Lambda Web Adapter](https://github.com/aws/aws-lambda-web-adapter) in the image passes requests to the ordinary web server. The web page is on Vercel (see `../../frontend/README.md`).

## Preview (creates nothing, costs nothing)

1. Sign in to AWS: `aws login`.
2. `cp terraform.tfvars.example terraform.tfvars` and fill in the Supabase address and the Vercel address.
3. `terraform init`, then `terraform plan`. The plan needs the image to exist, so do the first two steps below first.

The state file stays on this machine and holds no secret: the function reads the keys itself when it starts.

## Deploying

1. Store each secret once, without typing it into a command: `read -s "VALUE?SUPABASE_DB_URL: " && aws ssm put-parameter --region ap-southeast-1 --type SecureString --name /claims-agent/SUPABASE_DB_URL --value "$VALUE"; unset VALUE`, then the same for `GEMINI_API_KEY` and `OPENROUTER_API_KEY`.
2. Create the image repository first: `terraform apply -target=aws_ecr_repository.backend`.
3. From the repository root, build and push (an arm64 image; `--provenance=false` because Lambda refuses the extra manifest):
   ```
   REPO=$(terraform -chdir=infra/terraform output -raw image_repository)
   aws ecr get-login-password --region ap-southeast-1 | docker login --username AWS --password-stdin "${REPO%/*}"
   docker build --platform linux/arm64 --provenance=false -f backend/Dockerfile -t "${REPO}:latest" . && docker push "${REPO}:latest"
   ```
4. `terraform apply`, then put the `api_address` output in Vercel's `NEXT_PUBLIC_API_URL` and redeploy the page.
5. A new version of the backend: repeat step 3 and `terraform apply`, and do it before deploying a page that needs it.
6. Remove everything with `terraform destroy` when the demo is over (the parameters of step 1 are deleted by hand).

## Files

- `versions.tf`, `variables.tf`, `locals.tf`: provider, settings, and the function's environment and secret addresses.
- `registry.tf` image repository, `logs.tf` logs, `iam.tf` the role, `function.tf` the function and its address, `budget.tf` the cost warning (made only when `budget_alert_email` is set), `outputs.tf` what to read back.

## Limits to know

- The first request after a quiet period waits for a new copy to start.
- Lambda may run several copies, and the per-claim locks live in one copy's memory: two people running the agent on the same claim at the same moment are not kept apart. A claim is still paid at most once, because the database refuses a second payment.
- Each copy opens its own database connections, and the Supabase session pooler allows only a few.
- Build the image on a machine that has run the backend once, so the clause vectors in `data/cache` go into it; without them each new copy makes one embedding request.
