"""Send one email: SendGrid (or Amazon SES) in production, the log in local runs.

`EMAIL_BACKEND=sendgrid` with `SENDGRID_API_KEY` and `EMAIL_FROM` (for example
"Lulia Lesson Lab <noreply@lulialessonlab.com>") sends through SendGrid's v3 API, with
click and open tracking off so a reset link reaches the teacher as Lulia wrote it.
`EMAIL_BACKEND=ses` sends through SES v2 with the task's IAM role instead. A local run
without either writes the message to the log, so a developer can follow a reset link
without an email account. Production never logs a body, because it can hold a reset
link: with no sender it sends nothing and logs an error, and it refuses to start with
PASSWORD_SIGNIN_ENABLED on and no sender (`runtime_config.production_problems`).
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from email.utils import parseaddr

from src.lms_agents.tools.runtime_config import email_sending_configured, is_production

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Email:
    to: str
    subject: str
    text: str
    html: str | None = None


def _ses_client():
    import boto3

    region = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "us-east-1"
    return boto3.client("sesv2", region_name=region)


SENDGRID_URL = "https://api.sendgrid.com/v3/mail/send"


def sendgrid_payload(message: Email, sender: str) -> dict:
    """The v3 mail/send body. Tracking is off: SendGrid would otherwise rewrite the reset
    link through its own address and add a tracking pixel."""
    name, address = parseaddr(sender)
    content = [{"type": "text/plain", "value": message.text}]
    if message.html:
        content.append({"type": "text/html", "value": message.html})
    return {
        "personalizations": [{"to": [{"email": message.to}]}],
        "from": {"email": address, **({"name": name} if name else {})},
        "subject": message.subject,
        "content": content,
        "tracking_settings": {
            "click_tracking": {"enable": False, "enable_text": False},
            "open_tracking": {"enable": False},
            "subscription_tracking": {"enable": False},
        },
    }


def _send_sendgrid(message: Email) -> bool:
    import httpx

    response = httpx.post(
        SENDGRID_URL,
        json=sendgrid_payload(message, os.environ["EMAIL_FROM"].strip()),
        headers={"Authorization": f"Bearer {os.environ['SENDGRID_API_KEY'].strip()}"},
        timeout=10,
    )
    if response.status_code == 202:
        return True
    log.error("email_send_failed", extra={"backend": "sendgrid", "status": response.status_code,
                                          "detail": response.text[:300]})
    return False


def send_email(message: Email) -> bool:
    """Send it. Returns False, and logs why, when it could not go; never raises."""
    if not email_sending_configured():
        if is_production():
            log.error("email_not_configured", extra={"subject": message.subject})
            return False
        # Local run: `docker compose logs api` shows the message, link included.
        log.warning("[email] to=%s subject=%s\n%s", message.to, message.subject, message.text)
        return True

    if os.environ.get("EMAIL_BACKEND", "").strip().lower() == "sendgrid":
        try:
            return _send_sendgrid(message)
        except Exception as exc:  # noqa: BLE001 - a failed send must not break the request
            log.error("email_send_failed", extra={"backend": "sendgrid", "error": type(exc).__name__})
            return False

    body = {"Text": {"Data": message.text, "Charset": "UTF-8"}}
    if message.html:
        body["Html"] = {"Data": message.html, "Charset": "UTF-8"}
    try:
        _ses_client().send_email(
            FromEmailAddress=os.environ["EMAIL_FROM"].strip(),
            Destination={"ToAddresses": [message.to]},
            Content={"Simple": {"Subject": {"Data": message.subject, "Charset": "UTF-8"}, "Body": body}},
        )
        return True
    except Exception as exc:  # noqa: BLE001 - a failed send must not break the request
        log.error("email_send_failed", extra={"error": type(exc).__name__, "detail": str(exc)[:300]})
        return False
