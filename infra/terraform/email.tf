# Email for password reset links (Phase 65), sent by the API through Amazon SES.
#
# The domain's mail records say it sends no mail of its own: SPF "v=spf1 -all" and a
# strict DMARC record (p=reject, adkim=s, aspf=s). Those stay. SES signs every message
# with the domain's own DKIM key (the three records below), which is what passes the
# strict DMARC check, and it uses its own bounce address, so the apex SPF never applies.
#
# A new SES account only delivers to addresses verified in SES until AWS grants
# production access. That is account-wide and asked for once, by hand: see
# docs/AWS_DEPLOYMENT_PLAN.md, "Password sign-in and reset emails".

locals {
  email_from_address = "noreply@${var.domain}"
  email_from         = "Lulia Lesson Lab <${local.email_from_address}>"
}

resource "aws_sesv2_email_identity" "main" {
  email_identity = var.domain
}

resource "aws_route53_record" "ses_dkim" {
  count = 3

  zone_id = var.hosted_zone_id
  name    = "${aws_sesv2_email_identity.main.dkim_signing_attributes[0].tokens[count.index]}._domainkey.${var.domain}"
  type    = "CNAME"
  ttl     = 1800
  records = ["${aws_sesv2_email_identity.main.dkim_signing_attributes[0].tokens[count.index]}.dkim.amazonses.com"]
}
