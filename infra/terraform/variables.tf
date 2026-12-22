variable "aws_account_id" {
  description = "The AWS account Lulia lives in."
  type        = string
  default     = "135775632425"
}

variable "aws_profile" {
  description = "AWS CLI profile. Always Lulia's own, never the machine default."
  type        = string
  default     = "lulia"
}

variable "region" {
  type    = string
  default = "us-east-1"
}

variable "environment" {
  type    = string
  default = "prod"

  validation {
    condition     = contains(["prod", "staging"], var.environment)
    error_message = "environment must be prod or staging."
  }
}

variable "domain" {
  type    = string
  default = "lulialessonlab.com"
}

variable "hosted_zone_id" {
  description = "The Route 53 zone for the domain."
  type        = string
  default     = "Z04637891FKT2EVCVJCQN"
}

variable "cutover_dns" {
  description = "false keeps the Coming Soon page on the main address. true points it at the app."
  type        = bool
  default     = false
}

variable "github_repository" {
  type    = string
  default = "bzinkan/Lulia"
}

variable "github_oidc_provider_arn" {
  description = "The account's existing GitHub Actions identity provider."
  type        = string
  default     = "arn:aws:iam::135775632425:oidc-provider/token.actions.githubusercontent.com"
}

variable "vpc_cidr" {
  description = "Lulia's own network, separate from every other product in the account."
  type        = string
  default     = "10.30.0.0/16"
}

variable "db_instance_class" {
  description = "A fixed size, so the monthly bill is predictable."
  type        = string
  default     = "db.t4g.medium"
}

variable "db_storage_gb" {
  type    = number
  default = 40
}

variable "db_max_storage_gb" {
  type    = number
  default = 200
}

variable "redis_node_type" {
  type    = string
  default = "cache.t4g.micro"
}

variable "inngest_image" {
  description = "Pinned: the job runner changes only when this does."
  type        = string
  default     = "inngest/inngest:v1.51.0"
}

variable "keep_legacy_api_rollback_access" {
  description = "Allow ECS to start older API revisions during the OpenAI transition. Set false only after all active and rollback revisions no longer reference the legacy provider parameter."
  type        = bool
  default     = true
}

variable "external_secret_names" {
  description = "Values copied from the local .env by infra/scripts/push_secrets.py. Terraform never sees them."
  type        = list(string)
  default = [
    "OPENAI_API_KEY",
    "GOOGLE_GEMINI_API_KEY",
    "GOOGLE_OAUTH_CLIENT_ID",
    "GOOGLE_OAUTH_CLIENT_SECRET",
    "GOOGLE_DRIVE_INTEGRATION_CLIENT_ID",
    "GOOGLE_DRIVE_INTEGRATION_CLIENT_SECRET",
    "GOOGLE_CLASSROOM_INTEGRATION_CLIENT_ID",
    "GOOGLE_CLASSROOM_INTEGRATION_CLIENT_SECRET",
    "SENDGRID_API_KEY",
    "SUPER_ADMIN_EMAILS",
    "SIGNUP_ALLOWED_EMAILS",
  ]
}

variable "password_signin" {
  description = "Let teachers sign in with an email and password beside Google, with reset links by email (Phase 65)."
  type        = bool
  default     = true
}

variable "name_reader" {
  description = "Read the name written on a paper with no Lulia code, with Amazon Textract (Phase 189). Only the picture of the name line is sent. Steps and order: docs/NAME_READER.md."
  type        = bool
  default     = false
}

variable "name_reader_ai_opt_out_applied" {
  description = "Brian's word that the AWS organization's AI services opt-out policy is applied, so Amazon keeps no picture of a student's name and learns from none. The API will not start with name_reader on and this false."
  type        = bool
  default     = false

  validation {
    condition     = var.name_reader_ai_opt_out_applied || !var.name_reader
    error_message = "Set name_reader_ai_opt_out_applied = true before name_reader: apply the AI services opt-out policy first (docs/NAME_READER.md)."
  }
}

variable "alert_email" {
  description = "Where alarms and the budget warning go. Set it in terraform.tfvars, which is not committed."
  type        = string
  default     = ""
}

variable "monthly_budget_usd" {
  type    = number
  default = 250
}
