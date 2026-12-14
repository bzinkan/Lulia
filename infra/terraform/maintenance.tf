# Private operator tasks only. No ECS service, load balancer, port mappings or
# scheduled starts. Register each approved image SHA from its bootstrap template
# and launch in the API network. Provisioning and repair default to inventory.
variable "enable_isolation_maintenance" {
  description = "Provision temporary roles and task definitions for an authorized isolation cutover."
  type        = bool
  default     = false
}

locals {
  maintenance_definitions = {
    audit = {
      module = "scripts.production_security_audit"
      user   = aws_db_instance.main.username
      parameters = {
        DB_PASSWORD = aws_ssm_parameter.generated["DB_PASSWORD"].arn
      }
    }
    audit-post = {
      module = "scripts.production_security_audit"
      user   = "lulia_migrate"
      parameters = {
        DB_PASSWORD         = aws_ssm_parameter.generated["MIGRATION_DB_PASSWORD"].arn
        RUNTIME_DB_PASSWORD = aws_ssm_parameter.generated["RUNTIME_DB_PASSWORD"].arn
      }
    }
    bootstrap = {
      module = "scripts.provision_database_roles"
      user   = aws_db_instance.main.username
      parameters = {
        DB_PASSWORD           = aws_ssm_parameter.generated["DB_PASSWORD"].arn
        RUNTIME_DB_PASSWORD   = aws_ssm_parameter.generated["RUNTIME_DB_PASSWORD"].arn
        MIGRATION_DB_PASSWORD = aws_ssm_parameter.generated["MIGRATION_DB_PASSWORD"].arn
        JOB_DB_PASSWORD       = aws_ssm_parameter.generated["JOB_DB_PASSWORD"].arn
      }
    }
    repair = {
      module = "scripts.repair_private_materials"
      user   = "lulia_migrate"
      parameters = {
        DB_PASSWORD = aws_ssm_parameter.generated["MIGRATION_DB_PASSWORD"].arn
        # Supplied and retained by the operator outside Terraform. Never read
        # the value into state, the API, the release job or a task override.
        LULIA_RECOVERY_KEY = "${local.secret_arn_prefix}/LULIA_RECOVERY_KEY"
      }
    }
    smoke = {
      module = "scripts.prepare_isolation_smoke"
      user   = "lulia_migrate"
      parameters = merge(
        { DB_PASSWORD = aws_ssm_parameter.generated["MIGRATION_DB_PASSWORD"].arn },
        { for prefix in local.smoke_accounts : "${prefix}_EMAIL" => aws_ssm_parameter.smoke_email[prefix].arn },
        { for prefix in local.smoke_accounts : "${prefix}_PASSWORD" => aws_ssm_parameter.smoke_password[prefix].arn },
        { for prefix in local.smoke_accounts : "${prefix}_ASSIGNMENT_ID" => aws_ssm_parameter.smoke_assignment[prefix].arn }
      )
    }
  }
  maintenance = { for name, definition in local.maintenance_definitions : name => definition if var.enable_isolation_maintenance }
}

# Retain the operator logs after the temporary principals are removed.
resource "aws_cloudwatch_log_group" "maintenance" {
  for_each          = toset(keys(local.maintenance_definitions))
  name              = "/ecs/${local.name}/maint-${each.key}"
  retention_in_days = 30
}

# ECS can inject only the exact secrets for the requested maintenance operation.
# The task itself never receives parameter-store or IAM permissions.
resource "aws_iam_role" "maintenance_execution" {
  for_each             = local.maintenance
  name                 = "${local.name}-maint-${each.key}-execution"
  permissions_boundary = local.permissions_boundary
  assume_role_policy   = data.aws_iam_policy_document.ecs_assume.json
}

data "aws_iam_policy_document" "maintenance_execution" {
  for_each = local.maintenance

  statement {
    actions   = ["ecr:GetAuthorizationToken"]
    resources = ["*"]
  }

  statement {
    actions   = ["ecr:BatchCheckLayerAvailability", "ecr:GetDownloadUrlForLayer", "ecr:BatchGetImage"]
    resources = [aws_ecr_repository.api.arn]
  }

  statement {
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.maintenance[each.key].arn}:log-stream:*"]
  }

  statement {
    actions   = ["ssm:GetParameters"]
    resources = sensitive(values(each.value.parameters))
  }

  statement {
    actions   = ["kms:Decrypt"]
    resources = ["*"]

    condition {
      test     = "StringEquals"
      variable = "kms:ViaService"
      values   = ["ssm.${var.region}.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "kms:EncryptionContext:PARAMETER_ARN"
      values   = sensitive(values(each.value.parameters))
    }
  }
}

resource "aws_iam_role_policy" "maintenance_execution" {
  for_each = local.maintenance
  name     = "start-${each.key}"
  role     = aws_iam_role.maintenance_execution[each.key].id
  policy   = sensitive(data.aws_iam_policy_document.maintenance_execution[each.key].json)
}

resource "aws_iam_role" "maintenance_task" {
  for_each             = local.maintenance
  name                 = "${local.name}-maint-${each.key}-task"
  permissions_boundary = local.permissions_boundary
  assume_role_policy   = data.aws_iam_policy_document.ecs_assume.json
}

# Only the repair task can write and verify encrypted recovery copies. It has
# no delete, list, original-file or object-version access.
resource "aws_iam_role_policy" "recovery_objects" {
  count = var.enable_isolation_maintenance ? 1 : 0
  name  = "encrypted-recovery-objects"
  role  = aws_iam_role.maintenance_task["repair"].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["s3:GetObject", "s3:PutObject"]
      Resource = "${aws_s3_bucket.app["generated"].arn}/quarantine/v1/*"
    }]
  })
}

resource "aws_ecs_task_definition" "maintenance" {
  for_each                 = local.maintenance
  family                   = "${local.name}-maint-${each.key}"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 1024
  memory                   = each.key == "repair" ? 8192 : 3072
  execution_role_arn       = aws_iam_role.maintenance_execution[each.key].arn
  task_role_arn            = aws_iam_role.maintenance_task[each.key].arn

  container_definitions = sensitive(jsonencode([{
    name      = each.key
    image     = "${aws_ecr_repository.api.repository_url}:bootstrap"
    essential = true
    command   = ["python", "-B", "-m", each.value.module]
    environment = [for k, v in merge({
      ENVIRONMENT = "production"
      DB_HOST     = aws_db_instance.main.address
      DB_PORT     = "5432"
      DB_NAME     = "lulia"
      DB_USER     = each.value.user
      DB_SSLMODE  = "require"
      }, startswith(each.key, "audit") ? {
      ISOLATION_PHASE = each.key == "audit" ? "pre" : "post"
      } : {}, each.key == "repair" ? {
      S3_BUCKET_GENERATED = local.buckets.generated
    } : {}) : { name = k, value = v }]
    secrets = [for key, arn in each.value.parameters : { name = key, valueFrom = arn }]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.maintenance[each.key].name
        awslogs-region        = var.region
        awslogs-stream-prefix = each.key
      }
    }
  }]))

  depends_on = [
    aws_iam_role_policy.maintenance_execution,
    aws_iam_role_policy.recovery_objects,
    aws_iam_role_policy.api,
  ]
}
