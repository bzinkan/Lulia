# Email for password reset links (Phase 65), sent by the API through SendGrid (Phase 67).
#
# The domain's mail records say it sends no mail of its own: SPF "v=spf1 -all" and a
# strict DMARC record (p=reject, adkim=s, aspf=s). Those stay. SendGrid's domain
# authentication (account "My SendGrid Account", domain id 34190552, automated security)
# signs every message with lulialessonlab.com's own DKIM key through the two
# _domainkey records, which is what passes the strict DMARC check, and bounces go to
# its own em6138 subdomain, so the apex SPF never applies. After these records exist,
# press Verify on SendGrid's Sender Authentication page.

locals {
  email_from_address = "noreply@${var.domain}"
  email_from         = "Lulia Lesson Lab <${local.email_from_address}>"

  sendgrid_records = {
    "em6138"        = "u59434546.wl047.sendgrid.net"
    "s1._domainkey" = "s1.domainkey.u59434546.wl047.sendgrid.net"
    "s2._domainkey" = "s2.domainkey.u59434546.wl047.sendgrid.net"
  }
}

resource "aws_route53_record" "sendgrid" {
  for_each = local.sendgrid_records

  zone_id = var.hosted_zone_id
  name    = "${each.key}.${var.domain}"
  type    = "CNAME"
  ttl     = 1800
  records = [each.value]
}
