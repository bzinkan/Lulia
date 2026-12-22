locals {
  # Every Lulia role sits inside this limit, so a role can never grant more than Lulia owns.
  permissions_boundary = "arn:aws:iam::${var.aws_account_id}:policy/lulia-permissions-boundary"
}

data "aws_iam_policy_document" "ecs_assume" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["ecs-tasks.amazonaws.com"]
    }
  }
}

# ---------------------------------------------------------------------------
# What ECS needs to start a container
# ---------------------------------------------------------------------------
resource "aws_iam_role" "execution" {
  name                 = "${local.name}-execution"
  permissions_boundary = local.permissions_boundary
  assume_role_policy   = data.aws_iam_policy_document.ecs_assume.json
}

resource "aws_iam_role_policy_attachment" "execution" {
  role       = aws_iam_role.execution.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

data "aws_iam_policy_document" "execution_secrets" {
  statement {
    actions = ["ssm:GetParameters"]
    resources = [for name in distinct(concat(local.api_secret_names, local.drive_picker_parameters,
      ["RUNTIME_DB_PASSWORD", "MIGRATION_DB_PASSWORD", "JOB_POSTGRES_URI"],
      # Old API tasks resolve this parameter at startup, including during rollback.
      var.keep_legacy_api_rollback_access ? ["ANTHROPIC_API_KEY"] : [],
      var.keep_legacy_db_access ? ["DB_PASSWORD", "INNGEST_POSTGRES_URI"] : []
    )) : "${local.secret_arn_prefix}/${name}"]
  }

  statement {
    actions   = ["kms:Decrypt"]
    resources = ["*"]

    condition {
      test     = "StringEquals"
      variable = "kms:ViaService"
      values   = ["ssm.${var.region}.amazonaws.com"]
    }
  }
}

resource "aws_iam_role_policy" "execution_secrets" {
  name   = "read-lulia-secrets"
  role   = aws_iam_role.execution.id
  policy = data.aws_iam_policy_document.execution_secrets.json
}

# ---------------------------------------------------------------------------
# What the running API may do. No AWS keys live in the cloud.
# ---------------------------------------------------------------------------
resource "aws_iam_role" "api" {
  name                 = "${local.name}-api"
  permissions_boundary = local.permissions_boundary
  assume_role_policy   = data.aws_iam_policy_document.ecs_assume.json
}

data "aws_iam_policy_document" "api" {
  statement {
    sid       = "AppFiles"
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = [for b in aws_s3_bucket.app : "${b.arn}/*"]
  }

  statement {
    sid       = "AppBucketLocations"
    actions   = ["s3:GetBucketLocation"]
    resources = [for b in aws_s3_bucket.app : b.arn]
  }

  # Recovery objects contain historical versions of private records. Keep
  # their bytes and their object names out of the runtime role, even if an
  # ordinary file operation supplies an unexpected object key.
  statement {
    sid       = "NoRecoveryObjects"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = ["${aws_s3_bucket.app["generated"].arn}/quarantine/*"]
  }

  statement {
    sid       = "ListOrdinaryBuckets"
    actions   = ["s3:ListBucket"]
    resources = [for key, b in aws_s3_bucket.app : b.arn if key != "generated"]
  }

  statement {
    sid       = "WorksheetShelf"
    actions   = ["s3:GetObject"]
    resources = ["arn:aws:s3:::lulia-worksheets/*"]
  }

  statement {
    sid       = "WorksheetShelfList"
    actions   = ["s3:ListBucket"]
    resources = ["arn:aws:s3:::lulia-worksheets"]
  }

  statement {
    sid       = "Embeddings"
    actions   = ["bedrock:InvokeModel"]
    resources = ["arn:aws:bedrock:${var.region}::foundation-model/amazon.titan-embed-text-v2:0"]
  }

  statement {
    sid       = "Speech"
    actions   = ["polly:SynthesizeSpeech", "transcribe:StartTranscriptionJob", "transcribe:GetTranscriptionJob"]
    resources = ["*"]
  }

  # Reading the name written on a paper with no code (Phase 189). One call that reads a picture and stores
  # nothing; Textract has no resources to narrow it to. The API has it only while the reader is on.
  dynamic "statement" {
    for_each = var.name_reader ? [1] : []
    content {
      sid       = "ReadNamesOnPapers"
      actions   = ["textract:DetectDocumentText"]
      resources = ["*"]
    }
  }
}

resource "aws_iam_role_policy" "api" {
  name   = "lulia-api"
  role   = aws_iam_role.api.id
  policy = data.aws_iam_policy_document.api.json
}

# The website and job runner call no AWS service.
resource "aws_iam_role" "no_aws_access" {
  name                 = "${local.name}-no-aws-access"
  permissions_boundary = local.permissions_boundary
  assume_role_policy   = data.aws_iam_policy_document.ecs_assume.json
}

# Used only by the one-off task that loads shared reference data into a new database.
resource "aws_iam_role" "seed" {
  name                 = "${local.name}-seed"
  permissions_boundary = local.permissions_boundary
  assume_role_policy   = data.aws_iam_policy_document.ecs_assume.json
}

data "aws_iam_policy_document" "seed" {
  statement {
    sid       = "ReadSeedFiles"
    actions   = ["s3:GetObject"]
    resources = ["arn:aws:s3:::lulia-backups/seed/*"]
  }
}

resource "aws_iam_role_policy" "seed" {
  name   = "read-seed-files"
  role   = aws_iam_role.seed.id
  policy = data.aws_iam_policy_document.seed.json
}

# ---------------------------------------------------------------------------
# What GitHub may do to release. Short-lived, with no stored AWS keys.
# ---------------------------------------------------------------------------
data "aws_iam_policy_document" "deploy_assume" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [var.github_oidc_provider_arn]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }

    # Only the production job of Lulia's own repository.
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["repo:${var.github_repository}:environment:production"]
    }
  }
}

resource "aws_iam_role" "deploy" {
  name                 = "${local.name}-github-deploy"
  permissions_boundary = local.permissions_boundary
  assume_role_policy   = data.aws_iam_policy_document.deploy_assume.json
  max_session_duration = 7200
}

data "aws_iam_policy_document" "deploy" {
  statement {
    sid       = "EcrLogin"
    actions   = ["ecr:GetAuthorizationToken"]
    resources = ["*"]
  }

  statement {
    sid = "EcrPush"
    actions = [
      "ecr:BatchCheckLayerAvailability",
      "ecr:BatchGetImage",
      "ecr:CompleteLayerUpload",
      "ecr:DescribeImages",
      "ecr:GetDownloadUrlForLayer",
      "ecr:InitiateLayerUpload",
      "ecr:PutImage",
      "ecr:UploadLayerPart",
    ]
    resources = [aws_ecr_repository.api.arn, aws_ecr_repository.dashboard.arn]
  }

  statement {
    sid       = "EcsRead"
    actions   = ["ecs:DescribeTaskDefinition", "ecs:RegisterTaskDefinition"]
    resources = ["*"]
  }

  statement {
    sid       = "EcsServices"
    actions   = ["ecs:DescribeServices", "ecs:UpdateService"]
    resources = ["arn:aws:ecs:${var.region}:${var.aws_account_id}:service/${local.name}/*"]
  }

  statement {
    sid       = "MigrationTask"
    actions   = ["ecs:RunTask"]
    resources = ["arn:aws:ecs:${var.region}:${var.aws_account_id}:task-definition/${local.name}-migrate:*"]

    condition {
      test     = "ArnEquals"
      variable = "ecs:cluster"
      values   = [aws_ecs_cluster.main.arn]
    }
  }

  statement {
    sid       = "MigrationTaskStatus"
    actions   = ["ecs:DescribeTasks"]
    resources = ["arn:aws:ecs:${var.region}:${var.aws_account_id}:task/${local.name}/*"]
  }

  statement {
    sid       = "PassOnlyLuliaTaskRoles"
    actions   = ["iam:PassRole"]
    resources = [aws_iam_role.execution.arn, aws_iam_role.api.arn, aws_iam_role.no_aws_access.arn]

    condition {
      test     = "StringEquals"
      variable = "iam:PassedToService"
      values   = ["ecs-tasks.amazonaws.com"]
    }
  }

  statement {
    sid     = "PreDeploySnapshots"
    actions = ["rds:AddTagsToResource", "rds:CreateDBSnapshot", "rds:DeleteDBSnapshot", "rds:DescribeDBSnapshots"]
    resources = [
      aws_db_instance.main.arn,
      "arn:aws:rds:${var.region}:${var.aws_account_id}:snapshot:${local.name}-predeploy-*",
    ]
  }

  statement {
    sid       = "ReadMigrationLog"
    actions   = ["logs:GetLogEvents"]
    resources = ["${aws_cloudwatch_log_group.service["migrate"].arn}:log-stream:*"]
  }

  statement {
    sid     = "SmokeTestAccount"
    actions = ["ssm:GetParameter"]
    resources = [for name in ["SMOKE_EMAIL", "SMOKE_ASSIGNMENT_ID", "SMOKE_PASSWORD",
    "SMOKE2_EMAIL", "SMOKE2_ASSIGNMENT_ID", "SMOKE2_PASSWORD"] : "${local.secret_arn_prefix}/${name}"]
  }

  statement {
    sid       = "SmokeTestDecrypt"
    actions   = ["kms:Decrypt"]
    resources = ["*"]

    condition {
      test     = "StringEquals"
      variable = "kms:ViaService"
      values   = ["ssm.${var.region}.amazonaws.com"]
    }
  }
}

resource "aws_iam_role_policy" "deploy" {
  name   = "lulia-release"
  role   = aws_iam_role.deploy.id
  policy = data.aws_iam_policy_document.deploy.json
}
