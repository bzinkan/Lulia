locals {
  # Set per environment here. Secrets come from SSM, never from this list.
  api_environment = {
    ENVIRONMENT            = "production"
    ENV                    = "production"
    LOG_FORMAT             = "json"
    LOG_LEVEL              = "INFO"
    AWS_REGION             = var.region
    AWS_DEFAULT_REGION     = var.region
    AUTO_MIGRATE           = "false"
    CORS_ORIGINS           = "${local.app_url},${local.preview_url}"
    DASHBOARD_URL          = local.app_url
    SIGNIN_ORIGINS         = "${local.app_url},${local.preview_url}"
    API_URL                = local.api_url
    DB_HOST                = aws_db_instance.main.address
    DB_PORT                = "5432"
    DB_NAME                = "lulia"
    DB_USER                = "lulia_runtime"
    DB_TENANT_POLICIES     = "1"
    DB_SSLMODE             = "require"
    DB_POOL_MIN            = "2"
    DB_POOL_MAX            = "15"
    REDIS_HOST             = aws_elasticache_replication_group.main.primary_endpoint_address
    REDIS_PORT             = "6379"
    REDIS_TLS              = "true"
    RATE_LIMIT_STORAGE_URI = "rediss://${aws_elasticache_replication_group.main.primary_endpoint_address}:6379/1"
    TRUSTED_PROXY_HOPS     = "1"
    S3_PUBLIC_ENDPOINT     = local.files_url
    S3_BUCKET_UPLOADS      = local.buckets.uploads
    S3_BUCKET_GENERATED    = local.buckets.generated
    S3_BUCKET_SCANS        = local.buckets.scans
    S3_BUCKET_TEMPLATES    = local.buckets.templates
    S3_BUCKET_ACTIVITIES   = local.buckets.activities

    WORKSHEET_LIBRARY_BUCKET     = "lulia-worksheets"
    INNGEST_BASE_URL             = "http://inngest.${aws_service_discovery_private_dns_namespace.main.name}:8288"
    INNGEST_SERVE_ORIGIN         = "http://api.${aws_service_discovery_private_dns_namespace.main.name}:8000" # where the job runner calls the API (Phase 120)
    LULIA_PRODUCT_MODE           = "launch"
    LULIA_MATERIAL_SOURCE        = "library"
    LULIA_BILLING_ENABLED        = "0"
    LULIA_CREDIT_PACKS_ENABLED   = "0"
    STRIPE_MODE                  = "live"
    SIGNUPS_OPEN                 = "true"
    PASSWORD_SIGNIN_ENABLED      = var.password_signin ? "true" : "false"
    EMAIL_BACKEND                = "sendgrid"
    EMAIL_FROM                   = local.email_from
    OPENAI_MAIN_MODEL            = "gpt-6.1-terra"
    OPENAI_FAST_MODEL            = "gpt-6-luna"
    OPENAI_WRITER_MODEL          = "gpt-6.2-astra"
    OPENAI_PLANNING_MODEL        = "gpt-6.3-astra"
    OPENAI_VISUAL_PLANNING_MODEL = "gpt-6.3-astra"
    OPENAI_QA_MODEL              = "gpt-6.2-sol"
    OPENAI_COMPLEX_MODEL         = "gpt-6.2-sol"
    OPENAI_ADVANCED_MODEL        = "gpt-6.3-astra"
    OPENAI_ALLOWANCE_USD         = "500"
    # The name on a paper with no code, read by Amazon Textract (Phase 189, docs/NAME_READER.md). Off until
    # both variables are true; the API refuses to start with the reader on and the opt-out not confirmed.
    NAME_READER            = var.name_reader ? "textract" : "off"
    NAME_READER_AI_OPT_OUT = var.name_reader_ai_opt_out_applied ? "true" : "false"
    # Teachers' optional Google Drive and Classroom connections (Phase 66). Each stays
    # hidden until its client id and secret are real values in Parameter Store.
    GOOGLE_DRIVE_INTEGRATION_ENABLED     = "true"
    GOOGLE_CLASSROOM_INTEGRATION_ENABLED = "true"
  }

  api_secret_names = concat(
    ["JWT_SECRET", "ADMIN_PASSWORD", "TOKEN_ENCRYPTION_KEY", "INNGEST_SIGNING_KEY", "INNGEST_EVENT_KEY",
    "GOOGLE_INTEGRATION_ENCRYPTION_KEY"],
    [for name in var.external_secret_names : name if name != "ANTHROPIC_API_KEY" && !contains(local.drive_picker_parameters, name)],
  )

  api_container_base = {
    image       = "${aws_ecr_repository.api.repository_url}:bootstrap"
    essential   = true
    environment = [for k, v in merge(local.api_environment, jsondecode(file("${path.module}/report_share.json"))) : { name = k, value = v }]
    secrets     = [for n in local.api_secret_names : { name = n, valueFrom = "${local.secret_arn_prefix}/${n}" }]
    linuxParameters = {
      initProcessEnabled = true
    }
  }

  log_groups = toset(["api", "dashboard", "inngest", "migrate"])
}

resource "aws_ecr_repository" "api" {
  name                 = "lulia-api"
  image_tag_mutability = "IMMUTABLE"

  image_scanning_configuration {
    scan_on_push = true
  }

  encryption_configuration {
    encryption_type = "AES256"
  }
}

resource "aws_ecr_repository" "dashboard" {
  name                 = "lulia-dashboard"
  image_tag_mutability = "IMMUTABLE"

  image_scanning_configuration {
    scan_on_push = true
  }

  encryption_configuration {
    encryption_type = "AES256"
  }
}

resource "aws_ecr_lifecycle_policy" "keep_recent" {
  for_each = {
    api       = aws_ecr_repository.api.name
    dashboard = aws_ecr_repository.dashboard.name
  }

  repository = each.value
  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Keep the last 20 releases so a rollback always has its image"
      selection = {
        tagStatus   = "any"
        countType   = "imageCountMoreThan"
        countNumber = 20
      }
      action = { type = "expire" }
    }]
  })
}

resource "aws_cloudwatch_log_group" "service" {
  for_each = local.log_groups

  name              = "/ecs/${local.name}/${each.value}"
  retention_in_days = 30
}

resource "aws_ecs_cluster" "main" {
  name = local.name

  setting {
    name  = "containerInsights"
    value = "disabled"
  }
}

resource "aws_service_discovery_private_dns_namespace" "main" {
  name        = "lulia.internal"
  description = "How Lulia's services find each other"
  vpc         = aws_vpc.main.id
}

resource "aws_service_discovery_service" "internal" {
  for_each = toset(["api", "inngest"])

  name = each.value

  dns_config {
    namespace_id   = aws_service_discovery_private_dns_namespace.main.id
    routing_policy = "MULTIVALUE"

    dns_records {
      ttl  = 10
      type = "A"
    }
  }

  health_check_custom_config {}

  # AWS stores a default inside this block, and a difference here would replace the
  # service and take the app's internal address away while it runs.
  lifecycle {
    ignore_changes = [health_check_custom_config]
  }
}

resource "aws_ecs_task_definition" "api" {
  family                   = "${local.name}-api"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 1024
  memory                   = 3072 # Chromium renders every PDF here
  execution_role_arn       = aws_iam_role.execution.arn
  task_role_arn            = aws_iam_role.api.arn
  skip_destroy             = true

  container_definitions = jsonencode([merge(local.api_container_base, {
    name = "api"
    secrets = concat(local.api_container_base.secrets, [
      { name = "DB_PASSWORD", valueFrom = aws_ssm_parameter.generated["RUNTIME_DB_PASSWORD"].arn }
      ], [
      for name in local.drive_picker_parameters : { name = name, valueFrom = aws_ssm_parameter.external[name].arn }
    ])
    portMappings = [{ containerPort = 8000, protocol = "tcp" }]
    healthCheck = {
      command     = ["CMD-SHELL", "curl -fsS http://127.0.0.1:8000/health || exit 1"]
      interval    = 30
      timeout     = 5
      retries     = 3
      startPeriod = 60
    }
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.service["api"].name
        awslogs-region        = var.region
        awslogs-stream-prefix = "api"
      }
    }
  })])
}

# Schema migration has no API keys, S3 permissions or access to the job database.
resource "aws_ecs_task_definition" "migrate" {
  family                   = "${local.name}-migrate"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 1024
  memory                   = 3072
  execution_role_arn       = aws_iam_role.execution.arn
  task_role_arn            = aws_iam_role.no_aws_access.arn
  skip_destroy             = true

  container_definitions = jsonencode([merge(local.api_container_base, {
    name = "migrate"
    environment = [for k, v in {
      ENVIRONMENT = "production"
      DB_HOST     = aws_db_instance.main.address
      DB_PORT     = "5432"
      DB_NAME     = "lulia"
      DB_USER     = "lulia_migrate"
      DB_SSLMODE  = "require"
    } : { name = k, value = v }]
    secrets = [{ name = "DB_PASSWORD", valueFrom = aws_ssm_parameter.generated["MIGRATION_DB_PASSWORD"].arn }]
    command = ["python", "scripts/run_release_migrations.py"]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.service["migrate"].name
        awslogs-region        = var.region
        awslogs-stream-prefix = "migrate"
      }
    }
  })])
}

resource "aws_ecs_task_definition" "dashboard" {
  family                   = "${local.name}-dashboard"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 256
  memory                   = 512
  execution_role_arn       = aws_iam_role.execution.arn
  task_role_arn            = aws_iam_role.no_aws_access.arn
  skip_destroy             = true

  container_definitions = jsonencode([{
    name         = "dashboard"
    image        = "${aws_ecr_repository.dashboard.repository_url}:bootstrap"
    essential    = true
    portMappings = [{ containerPort = 3000, protocol = "tcp" }]
    environment = [
      { name = "NODE_ENV", value = "production" },
      { name = "PORT", value = "3000" },
      { name = "HOSTNAME", value = "0.0.0.0" },
    ]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.service["dashboard"].name
        awslogs-region        = var.region
        awslogs-stream-prefix = "dashboard"
      }
    }
  }])
}

resource "aws_ecs_task_definition" "inngest" {
  family                   = "${local.name}-inngest"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 512
  memory                   = 1024
  execution_role_arn       = aws_iam_role.execution.arn
  task_role_arn            = aws_iam_role.no_aws_access.arn
  skip_destroy             = true

  container_definitions = jsonencode([{
    name      = "inngest"
    image     = var.inngest_image
    essential = true
    # INFO includes entire event payloads, which can carry private work orders.
    environment = [{ name = "LOG_LEVEL", value = "WARN" }]
    command = [
      "inngest", "start",
      "--host", "0.0.0.0",
      "--port", "8288",
      "--sdk-url", "http://api.${aws_service_discovery_private_dns_namespace.main.name}:8000/api/inngest",
      "--poll-interval", "60",
      "--redis-uri", "rediss://${aws_elasticache_replication_group.main.primary_endpoint_address}:6379/2",
    ]
    portMappings = [{ containerPort = 8288, protocol = "tcp" }]
    secrets = [
      { name = "INNGEST_SIGNING_KEY", valueFrom = "${local.secret_arn_prefix}/INNGEST_SIGNING_KEY" },
      { name = "INNGEST_EVENT_KEY", valueFrom = "${local.secret_arn_prefix}/INNGEST_EVENT_KEY" },
      { name = "INNGEST_POSTGRES_URI", valueFrom = aws_ssm_parameter.generated["JOB_POSTGRES_URI"].arn },
    ]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.service["inngest"].name
        awslogs-region        = var.region
        awslogs-stream-prefix = "inngest"
      }
    }
  }])
}

# Services start at zero. The first release sets them to one, once images exist.
# After that the pipeline owns the running version, so Terraform leaves it alone.
resource "aws_ecs_service" "api" {
  name                              = "api"
  cluster                           = aws_ecs_cluster.main.id
  task_definition                   = aws_ecs_task_definition.api.arn
  desired_count                     = 0
  launch_type                       = "FARGATE"
  health_check_grace_period_seconds = 120
  enable_execute_command            = false
  propagate_tags                    = "SERVICE"

  deployment_minimum_healthy_percent = 100
  deployment_maximum_percent         = 200

  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }

  network_configuration {
    subnets          = [for s in aws_subnet.public : s.id]
    security_groups  = [aws_security_group.api.id]
    assign_public_ip = true
  }

  load_balancer {
    target_group_arn = aws_lb_target_group.api.arn
    container_name   = "api"
    container_port   = 8000
  }

  service_registries {
    registry_arn = aws_service_discovery_service.internal["api"].arn
  }

  depends_on = [aws_lb_listener.https]

  lifecycle {
    ignore_changes = [task_definition, desired_count]
  }
}

resource "aws_ecs_service" "dashboard" {
  name                              = "dashboard"
  cluster                           = aws_ecs_cluster.main.id
  task_definition                   = aws_ecs_task_definition.dashboard.arn
  desired_count                     = 0
  launch_type                       = "FARGATE"
  health_check_grace_period_seconds = 60
  propagate_tags                    = "SERVICE"

  deployment_minimum_healthy_percent = 100
  deployment_maximum_percent         = 200

  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }

  network_configuration {
    subnets          = [for s in aws_subnet.public : s.id]
    security_groups  = [aws_security_group.dashboard.id]
    assign_public_ip = true
  }

  load_balancer {
    target_group_arn = aws_lb_target_group.dashboard.arn
    container_name   = "dashboard"
    container_port   = 3000
  }

  depends_on = [aws_lb_listener.https]

  lifecycle {
    ignore_changes = [task_definition, desired_count]
  }
}

# One copy only: the job runner is a singleton, so it stops before it restarts.
resource "aws_ecs_service" "inngest" {
  name            = "inngest"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.inngest.arn
  desired_count   = 0
  launch_type     = "FARGATE"
  propagate_tags  = "SERVICE"

  deployment_minimum_healthy_percent = 0
  deployment_maximum_percent         = 100

  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }

  network_configuration {
    subnets          = [for s in aws_subnet.public : s.id]
    security_groups  = [aws_security_group.inngest.id]
    assign_public_ip = true
  }

  service_registries {
    registry_arn = aws_service_discovery_service.internal["inngest"].arn
  }

  lifecycle {
    ignore_changes = [desired_count]
  }
}
