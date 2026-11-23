locals {
  squarespace_ips = ["198.185.159.144", "198.185.159.145", "198.49.23.144", "198.49.23.145"]
}

resource "aws_acm_certificate" "main" {
  domain_name               = var.domain
  subject_alternative_names = ["*.${var.domain}"]
  validation_method         = "DNS"

  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_route53_record" "certificate" {
  # The main address and its wildcard share one validation record, so one is enough.
  for_each = {
    for o in aws_acm_certificate.main.domain_validation_options : o.domain_name => o if o.domain_name == var.domain
  }

  zone_id         = var.hosted_zone_id
  name            = each.value.resource_record_name
  type            = each.value.resource_record_type
  records         = [each.value.resource_record_value]
  ttl             = 300
  allow_overwrite = true
}

resource "aws_acm_certificate_validation" "main" {
  certificate_arn         = aws_acm_certificate.main.arn
  validation_record_fqdns = [for r in aws_route53_record.certificate : r.fqdn]
}

# New addresses: safe to create before launch, because nothing uses them yet.
resource "aws_route53_record" "api" {
  zone_id = var.hosted_zone_id
  name    = local.api_host
  type    = "A"

  alias {
    name                   = aws_lb.main.dns_name
    zone_id                = aws_lb.main.zone_id
    evaluate_target_health = true
  }
}

# The real app on a private-ish address, to test before the main address moves.
resource "aws_route53_record" "preview" {
  zone_id = var.hosted_zone_id
  name    = local.preview_host
  type    = "A"

  alias {
    name                   = aws_lb.main.dns_name
    zone_id                = aws_lb.main.zone_id
    evaluate_target_health = true
  }
}

resource "aws_route53_record" "files" {
  zone_id = var.hosted_zone_id
  name    = local.files_host
  type    = "A"

  alias {
    name                   = aws_cloudfront_distribution.files.domain_name
    zone_id                = aws_cloudfront_distribution.files.hosted_zone_id
    evaluate_target_health = false
  }
}

# The main address. With cutover_dns = false it keeps Squarespace's Coming Soon page.
resource "aws_route53_record" "apex" {
  zone_id         = var.hosted_zone_id
  name            = var.domain
  type            = "A"
  allow_overwrite = true
  ttl             = var.cutover_dns ? null : 300
  records         = var.cutover_dns ? null : local.squarespace_ips

  dynamic "alias" {
    for_each = var.cutover_dns ? [1] : []

    content {
      name                   = aws_lb.main.dns_name
      zone_id                = aws_lb.main.zone_id
      evaluate_target_health = true
    }
  }
}

resource "aws_route53_record" "www" {
  zone_id         = var.hosted_zone_id
  name            = "www.${var.domain}"
  type            = "CNAME"
  ttl             = 300
  allow_overwrite = true
  records         = [var.cutover_dns ? var.domain : "ext-sq.squarespace.com"]
}

# Browsers use this as a hint for the main address, so it must leave at cutover.
resource "aws_route53_record" "apex_https_parked" {
  count = var.cutover_dns ? 0 : 1

  zone_id         = var.hosted_zone_id
  name            = var.domain
  type            = "HTTPS"
  ttl             = 300
  allow_overwrite = true
  records         = ["1 . alpn=\"h2,http/1.1\" ipv4hint=\"${join(",", local.squarespace_ips)}\""]
}
