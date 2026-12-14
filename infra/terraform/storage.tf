locals {
  buckets = {
    uploads    = "lulia-uploads"
    generated  = "lulia-generated"
    scans      = "lulia-scans"
    templates  = "lulia-templates"
    activities = "lulia-activities"
  }

  # What the files address may serve, by bucket. Mirrors files_gate.js.
  public_prefixes = {
    generated  = ["decks", "hotspots", "library/pd", "worksheets"]
    activities = ["activities"]
  }

  # Browsers upload straight to these with short-lived signed links.
  browser_upload_buckets = ["uploads", "generated", "scans"]
}

resource "aws_s3_bucket" "app" {
  for_each = local.buckets

  bucket = each.value

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_public_access_block" "app" {
  for_each = aws_s3_bucket.app

  bucket                  = each.value.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "app" {
  for_each = aws_s3_bucket.app

  bucket = each.value.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
    bucket_key_enabled = true
  }
}

resource "aws_s3_bucket_versioning" "app" {
  for_each = aws_s3_bucket.app

  bucket = each.value.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "app" {
  for_each = aws_s3_bucket.app

  bucket     = each.value.id
  depends_on = [aws_s3_bucket_versioning.app]

  rule {
    id     = "expire-old-versions"
    status = "Enabled"

    filter {}

    noncurrent_version_expiration {
      noncurrent_days = 30
    }

    abort_incomplete_multipart_upload {
      days_after_initiation = 7
    }
  }
}

resource "aws_s3_bucket_cors_configuration" "browser_uploads" {
  for_each = toset(local.browser_upload_buckets)

  bucket = aws_s3_bucket.app[each.key].id

  cors_rule {
    allowed_methods = ["GET", "HEAD", "PUT"]
    allowed_origins = [local.app_url, local.preview_url]
    allowed_headers = ["*"]
    expose_headers  = ["ETag"]
    max_age_seconds = 3000
  }
}

resource "aws_cloudfront_origin_access_control" "files" {
  name                              = "${local.name}-files"
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}

resource "aws_cloudfront_function" "files_gate" {
  name    = "${local.name}-files-gate"
  runtime = "cloudfront-js-2.0"
  comment = "Serve only public folders and strip the bucket from the path"
  publish = true
  code    = file("${path.module}/files_gate.js")
}

resource "aws_cloudfront_cache_policy" "files" {
  name        = "${local.name}-files"
  min_ttl     = 0
  default_ttl = 300
  max_ttl     = 3600

  parameters_in_cache_key_and_forwarded_to_origin {
    enable_accept_encoding_brotli = true
    enable_accept_encoding_gzip   = true

    cookies_config {
      cookie_behavior = "none"
    }
    headers_config {
      header_behavior = "none"
    }
    query_strings_config {
      query_string_behavior = "none"
    }
  }
}

resource "aws_cloudfront_distribution" "files" {
  enabled         = true
  is_ipv6_enabled = true
  comment         = "Lulia shared files: student activities, images and shelf sheets"
  aliases         = [local.files_host]
  price_class     = "PriceClass_100"

  dynamic "origin" {
    # Leave the original routing in place while revoking the bucket grant.
    # Every viewer request, including a cache hit, passes through files_gate.
    for_each = toset(["uploads", "generated", "activities"])

    content {
      origin_id                = origin.key
      domain_name              = aws_s3_bucket.app[origin.key].bucket_regional_domain_name
      origin_access_control_id = aws_cloudfront_origin_access_control.files.id
    }
  }

  default_cache_behavior {
    target_origin_id       = "generated"
    viewer_protocol_policy = "redirect-to-https"
    allowed_methods        = ["GET", "HEAD"]
    cached_methods         = ["GET", "HEAD"]
    compress               = true
    cache_policy_id        = aws_cloudfront_cache_policy.files.id

    function_association {
      event_type   = "viewer-request"
      function_arn = aws_cloudfront_function.files_gate.arn
    }
  }

  dynamic "ordered_cache_behavior" {
    for_each = { uploads = "/lulia-uploads/*", activities = "/lulia-activities/*" }

    content {
      path_pattern           = ordered_cache_behavior.value
      target_origin_id       = ordered_cache_behavior.key
      viewer_protocol_policy = "redirect-to-https"
      allowed_methods        = ["GET", "HEAD"]
      cached_methods         = ["GET", "HEAD"]
      compress               = true
      cache_policy_id        = aws_cloudfront_cache_policy.files.id

      function_association {
        event_type   = "viewer-request"
        function_arn = aws_cloudfront_function.files_gate.arn
      }
    }
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  viewer_certificate {
    acm_certificate_arn      = aws_acm_certificate_validation.main.certificate_arn
    ssl_support_method       = "sni-only"
    minimum_protocol_version = "TLSv1.2_2021"
  }
}

# Even with the function bypassed, the distribution can read only the public folders.
data "aws_iam_policy_document" "files_read" {
  for_each = local.public_prefixes

  statement {
    actions   = ["s3:GetObject"]
    resources = [for prefix in each.value : "${aws_s3_bucket.app[each.key].arn}/${prefix}/*"]

    principals {
      type        = "Service"
      identifiers = ["cloudfront.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "AWS:SourceArn"
      values   = [aws_cloudfront_distribution.files.arn]
    }
  }
}

resource "aws_s3_bucket_policy" "files_read" {
  for_each = local.public_prefixes

  bucket     = aws_s3_bucket.app[each.key].id
  policy     = data.aws_iam_policy_document.files_read[each.key].json
  depends_on = [aws_s3_bucket_public_access_block.app]
}
