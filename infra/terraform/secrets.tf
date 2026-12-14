resource "random_password" "db" {
  length  = 40
  special = false
}

resource "random_password" "database_roles" {
  for_each = toset(["runtime", "migration", "jobs"])
  length   = 48
  special  = false
}

resource "random_password" "jwt" {
  length  = 64
  special = false
}

resource "random_password" "admin" {
  length  = 32
  special = false
}

resource "random_id" "fernet" {
  byte_length = 32
}

# Encrypts the teachers' Google Drive and Classroom tokens (Phase 66). Kept apart from
# TOKEN_ENCRYPTION_KEY so either can be replaced without touching the other.
resource "random_id" "google_integration" {
  byte_length = 32
}

resource "random_id" "inngest_signing" {
  byte_length = 32
}

resource "random_id" "inngest_event" {
  byte_length = 32
}

locals {
  drive_picker_parameters = ["GOOGLE_DRIVE_PICKER_DEVELOPER_KEY", "GOOGLE_DRIVE_PICKER_APP_ID"]

  generated_secret_names = [
    "DB_PASSWORD",
    "JWT_SECRET",
    "ADMIN_PASSWORD",
    "TOKEN_ENCRYPTION_KEY",
    "INNGEST_SIGNING_KEY",
    "INNGEST_EVENT_KEY",
    "RUNTIME_DB_PASSWORD",
    "MIGRATION_DB_PASSWORD",
    "JOB_DB_PASSWORD",
    "JOB_POSTGRES_URI",
    "GOOGLE_INTEGRATION_ENCRYPTION_KEY",
  ]

  generated_secrets = {
    DB_PASSWORD                       = random_password.db.result
    JWT_SECRET                        = random_password.jwt.result
    ADMIN_PASSWORD                    = random_password.admin.result
    TOKEN_ENCRYPTION_KEY              = "${random_id.fernet.b64_url}="
    GOOGLE_INTEGRATION_ENCRYPTION_KEY = "${random_id.google_integration.b64_url}="
    INNGEST_SIGNING_KEY               = random_id.inngest_signing.hex
    INNGEST_EVENT_KEY                 = random_id.inngest_event.hex
    RUNTIME_DB_PASSWORD               = random_password.database_roles["runtime"].result
    MIGRATION_DB_PASSWORD             = random_password.database_roles["migration"].result
    JOB_DB_PASSWORD                   = random_password.database_roles["jobs"].result
    JOB_POSTGRES_URI                  = "postgres://lulia_jobs:${random_password.database_roles["jobs"].result}@${aws_db_instance.main.address}:5432/inngest?sslmode=require"
  }

  secret_arn_prefix = "arn:aws:ssm:${var.region}:${var.aws_account_id}:parameter${local.ssm_prefix}"
}

resource "aws_ssm_parameter" "generated" {
  for_each = toset(local.generated_secret_names)

  name  = "${local.ssm_prefix}/${each.value}"
  type  = "SecureString"
  value = local.generated_secrets[each.value]
}

# Keep the old URI byte-for-byte during the role split. Only retire it once all
# old jobs are drained and the window for a compatible rollback has closed.
variable "keep_legacy_db_access" {
  description = "Temporarily keep existing service definitions able to start during database role provisioning."
  type        = bool
  default     = false
}

moved {
  from = aws_ssm_parameter.generated["INNGEST_POSTGRES_URI"]
  to   = aws_ssm_parameter.legacy_inngest[0]
}

resource "aws_ssm_parameter" "legacy_inngest" {
  count = var.keep_legacy_db_access ? 1 : 0
  name  = "${local.ssm_prefix}/INNGEST_POSTGRES_URI"
  type  = "SecureString"
  value = "postgres://${aws_db_instance.main.username}:${random_password.db.result}@${aws_db_instance.main.address}:5432/inngest?sslmode=require"

  lifecycle {
    ignore_changes = [value]
  }
}

# These two synthetic accounts have independent logins and worksheets. Keep
# generated identifiers out of resource IDs, command lines and plan output.
locals {
  smoke_accounts = toset(["SMOKE", "SMOKE2"])
}

resource "random_password" "smoke" {
  for_each = local.smoke_accounts
  length   = 48
  special  = false
}

resource "random_password" "smoke_email_seed" {
  for_each = local.smoke_accounts
  length   = 48
  special  = false
}

resource "aws_ssm_parameter" "smoke_email" {
  for_each = local.smoke_accounts
  name     = "${local.ssm_prefix}/${each.value}_EMAIL"
  type     = "SecureString"
  value    = "lulia-smoke-${substr(sha256(random_password.smoke_email_seed[each.key].result), 0, 32)}@example.org"
}

resource "aws_ssm_parameter" "smoke_password" {
  for_each = local.smoke_accounts
  name     = "${local.ssm_prefix}/${each.value}_PASSWORD"
  type     = "SecureString"
  value    = random_password.smoke[each.key].result
}

resource "aws_ssm_parameter" "smoke_assignment" {
  for_each = local.smoke_accounts
  name     = "${local.ssm_prefix}/${each.value}_ASSIGNMENT_ID"
  type     = "SecureString"
  value    = sensitive(uuid())

  # uuid() supplies a fresh UUIDv4 on creation only, never on routine applies.
  lifecycle {
    ignore_changes = [value]
  }
}

# Created empty here and filled by infra/scripts/push_secrets.py, so real provider
# keys never pass through Terraform or its state file.
resource "aws_ssm_parameter" "external" {
  for_each = setunion(toset(var.external_secret_names), toset(local.drive_picker_parameters))

  name  = "${local.ssm_prefix}/${each.value}"
  type  = "SecureString"
  value = "unset"

  lifecycle {
    ignore_changes = [value]
  }
}
