output "deploy_role_arn" {
  description = "Set as the AWS_DEPLOY_ROLE_ARN variable on GitHub's production environment."
  value       = aws_iam_role.deploy.arn
}

output "files_cdn_id" {
  description = "Pass to infra/bootstrap/grant_access.ps1 -CdnId after the first apply."
  value       = aws_cloudfront_distribution.files.id
}

output "cluster" {
  value = aws_ecs_cluster.main.name
}

output "api_repository" {
  value = aws_ecr_repository.api.repository_url
}

output "dashboard_repository" {
  value = aws_ecr_repository.dashboard.repository_url
}

output "database_identifier" {
  value = aws_db_instance.main.identifier
}

output "task_subnets" {
  value = join(",", [for s in aws_subnet.public : s.id])
}

output "api_security_group" {
  value = aws_security_group.api.id
}

output "load_balancer" {
  value = aws_lb.main.dns_name
}

output "site_url" {
  value = local.app_url
}

output "preview_url" {
  value = local.preview_url
}

output "api_url" {
  value = local.api_url
}

output "files_url" {
  value = local.files_url
}
