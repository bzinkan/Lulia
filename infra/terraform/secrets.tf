resource "random_password" "db" {
  length  = 40
  special = false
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
    "INNGEST_POSTGRES_URI",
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
    INNGEST_POSTGRES_URI              = "postgres://${aws_db_instance.main.username}:${random_password.db.result}@${aws_db_instance.main.address}:5432/inngest?sslmode=require"
  }

  secret_arn_prefix = "arn:aws:ssm:${var.region}:${var.aws_account_id}:parameter${local.ssm_prefix}"
}

resource "aws_ssm_parameter" "generated" {
  for_each = toset(local.generated_secret_names)

  name  = "${local.ssm_prefix}/${each.value}"
  type  = "SecureString"
  value = local.generated_secrets[each.value]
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
