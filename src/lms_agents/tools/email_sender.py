"""Send one email: Amazon SES in production, the log in local runs.

`EMAIL_BACKEND=ses` with `EMAIL_FROM` (for example "Lulia Lesson Lab
<noreply@lulialessonlab.com>") sends through SES v2 with the task's IAM role. A local
run without them writes the message to the log, so a developer can follow a reset link
without an email account. Production never logs a body, because it can hold a reset
link: with no SES it sends nothing and logs an error, and it refuses to start with
PASSWORD_SIGNIN_ENABLED on and no SES (`runtime_config.production_problems`).
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass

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


def send_email(message: Email) -> bool:
    """Send it. Returns False, and logs why, when it could not go; never raises."""
    if not email_sending_configured():
        if is_production():
            log.error("email_not_configured", extra={"subject": message.subject})
            return False
        # Local run: `docker compose logs api` shows the message, link included.
        log.warning("[email] to=%s subject=%s\n%s", message.to, message.subject, message.text)
        return True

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
