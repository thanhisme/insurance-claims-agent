variable "name" {
  description = "Name used for the function and as a prefix of everything else."
  type        = string
  default     = "claims-agent"
}

variable "region" {
  description = "AWS region; the Supabase project is in Singapore, so the server sits next to its database."
  type        = string
  default     = "ap-southeast-1"
}

variable "image_tag" {
  description = "Tag of the backend image in the repository created here."
  type        = string
  default     = "latest"
}

variable "memory" {
  description = "Memory of the function in MB. Lambda gives CPU in proportion, so more memory also starts faster; 1769 MB is one vCPU."
  type        = number
  default     = 2048
}

variable "timeout_seconds" {
  description = "Longest a request may take; an agent run is capped at 90 seconds by the server itself."
  type        = number
  default     = 300
}

variable "supabase_url" {
  description = "Supabase project address, such as https://abc.supabase.co (not a secret)."
  type        = string

  validation {
    condition     = startswith(var.supabase_url, "https://")
    error_message = "supabase_url must be an https address."
  }
}

variable "web_origin" {
  description = "Address of the web page on Vercel, such as https://claims.vercel.app, without a trailing slash. The API accepts browser calls from it only."
  type        = string

  validation {
    condition     = can(regex("^https://[^/]+$", var.web_origin))
    error_message = "web_origin must be https://host with nothing after the host."
  }
}

variable "llm_provider" {
  description = "Model provider: gemini or anthropic."
  type        = string
  default     = "gemini"
}

variable "llm_model" {
  description = "Model name at the provider."
  type        = string
  default     = "gemini-3.1-flash-lite"
}

variable "secret_names" {
  description = "Environment variables whose values are kept in Parameter Store under /<name>/. Terraform only points at them, so no value enters its state. Every name listed must exist there before the function starts."
  type        = set(string)
  default     = ["SUPABASE_DB_URL", "GEMINI_API_KEY", "OPENROUTER_API_KEY"]
}

variable "extra_environment" {
  description = "Further settings that are not secrets, for example { LANGFUSE_BASE_URL = \"https://cloud.langfuse.com\" }."
  type        = map(string)
  default     = {}
}

variable "budget_alert_email" {
  description = "Who is warned about the monthly cost; empty creates no budget."
  type        = string
  default     = ""
}

variable "monthly_budget_usd" {
  description = "Monthly cost, in USD, the warning is measured against. It covers the whole AWS account."
  type        = number
  default     = 50
}

variable "github_repository" {
  description = "Repository whose main branch may deploy, as owner/name; empty creates no deploy role."
  type        = string
  default     = ""

  validation {
    condition     = var.github_repository == "" || can(regex("^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$", var.github_repository))
    error_message = "github_repository must be owner/name, without wildcards."
  }
}
