variable "name" {
  description = "Name used for the service and as a prefix of everything else."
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

variable "cpu_architecture" {
  description = "ARM64 or X86_64; must match the machine that builds the image (ARM64 for Apple silicon)."
  type        = string
  default     = "ARM64"

  validation {
    condition     = contains(["ARM64", "X86_64"], var.cpu_architecture)
    error_message = "cpu_architecture must be ARM64 or X86_64."
  }
}

variable "cpu" {
  description = "CPU units of the task (1024 is one vCPU)."
  type        = number
  default     = 512
}

variable "memory" {
  description = "Memory of the task in MiB; the server used about 125 MiB when idle."
  type        = number
  default     = 1024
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
  description = "Environment variables whose values are kept in Parameter Store under /<name>/. Terraform only points at them, so no value enters its state. Every name listed must exist there before the service starts."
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
