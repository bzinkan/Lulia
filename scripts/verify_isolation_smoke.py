"""Verify the two synthetic teachers over HTTPS after the release.

Run python -m scripts.verify_isolation_smoke with the six SecureStrings consumed
by scripts.prepare_isolation_smoke. No database credentials are needed. This
never registers a teacher, changes billing, or initiates a checkout.
"""
from __future__ import annotations

import argparse
from contextlib import ExitStack, contextmanager
import os
import re

import httpx

from scripts.prepare_isolation_smoke import FixtureError, fixtures


API = "https://api.lulialessonlab.com"
SITE = "https://lulialessonlab.com"
PREVIEW = "https://preview.lulialessonlab.com"
COOKIE = "__Host-lulia"
CSRF = "X-Lulia-CSRF"
V1 = "/api/v1"


class CheckFailed(RuntimeError):
    """Only fixed, value-free diagnostics may appear in deployment logs."""


def _require(ok, check):
    if not ok:
        raise CheckFailed(check)


def _get(client, path):
    response = client.get(V1 + path)
    _require(response.status_code == 200, "Expected a successful authenticated read.")
    return response.json()


@contextmanager
def _session(client, item):
    login = client.post(V1 + "/auth/login", json={"email": item.email, "password": item.password})
    _require(login.status_code == 200, "Synthetic sign-in failed.")
    token = login.cookies.get(COOKIE)
    binding = login.headers.get(CSRF)
    _require(token and binding, "Missing dashboard session or binding.")
    client.headers[CSRF] = binding
    try:
        flags = login.headers.get("set-cookie", "").lower()
        _require("domain=" not in flags and all(x in flags for x in ("secure", "httponly", "samesite=strict", "path=/")),
                 "Unexpected session cookie attributes.")
        _require("access_token" not in login.json() and login.json().get("teacher_id") == item.teacher_id,
                 "Unexpected sign-in identity or bearer token.")
        me = _get(client, "/auth/me")
        _require(me.get("teacher_id") == item.teacher_id and me.get("email") == item.email
                 and me.get("is_super_admin") is False, "Synthetic account identity changed.")
        yield client
    finally:
        logged_out = client.post(V1 + "/auth/logout")
        _require(logged_out.status_code == 204 and COOKIE not in client.cookies, "Sign-out failed.")
        _require(client.get(V1 + "/auth/me", headers={"Cookie": f"{COOKIE}={token}"}).status_code == 401,
                 "The old session remained valid after sign-out.")


def _billing(client, item):
    flags = _get(client, "/config")
    _require(flags.get("billing_enabled") is False and flags.get("credit_packs_enabled") is False,
             "The billing and credit pack switches must both be off.")
    billing = _get(client, "/billing/me")
    _require(billing.get("tier") == "free" and billing.get("credits_remaining") == item.slot
             and billing.get("credits_purchased") == 0 and billing.get("has_subscription") is False
             and billing.get("has_billing_account") is False and billing.get("upgrade_checkout_available") is False
             and billing.get("upgrade_tier") is None
             and not {"stripe_customer_id", "stripe_subscription_id"}.intersection(billing),
             "Unexpected billing identity or subscription availability.")
    packs = _get(client, "/billing/credit-packs").get("packs")
    _require(packs and all(p.get("checkout_available") is False for p in packs),
             "Unexpected credit pack availability.")


def _worksheet(owner, other, item, api):
    path = f"/assignments/{item.assignment_id}"
    sheet = _get(owner, path)
    _require(sheet.get("assignment_id") == item.assignment_id and sheet.get("teacher_id") == item.teacher_id
             and sheet.get("student_html") == item.html, "Incorrect owner worksheet.")
    for suffix in ("", "/pdf"):
        _require(other.get(V1 + path + suffix).status_code in (403, 404), "Foreign worksheet was not denied.")
    pdf = _get(owner, path + "/pdf")
    url = pdf.get("pdf_url", "")
    # Never send the dashboard headers or cookies to a returned origin.
    _require(re.fullmatch(re.escape(api + V1 + "/assignments/files/") + r"[A-Za-z0-9_-]+={0,2}", url),
             "Unexpected private file address.")
    stored = owner.get(url)
    _require(stored.status_code == 200 and stored.content.startswith(b"%PDF")
             and "no-store" in stored.headers.get("cache-control", ""), "Private owner download failed.")
    _require(other.get(url).status_code == 404, "Private download accepted another session.")
    return url


def verify(env, *, api=API, site=SITE, client_factory=httpx.Client):
    _require(api == API and site in (SITE, PREVIEW), "Use the approved HTTPS dashboard and API origins.")
    pair = fixtures(env)
    with ExitStack() as clients:
        with ExitStack() as sessions:
            active = []
            for item in pair:
                client = clients.enter_context(client_factory(
                    base_url=api, headers={"Origin": site, "X-Lulia-Client": "dashboard"},
                    timeout=120, follow_redirects=False, trust_env=False,
                ))
                active.append(sessions.enter_context(_session(client, item)))
            _require(active[0].headers[CSRF] != active[1].headers[CSRF], "Sessions share a binding.")
            links = []
            for index, item in enumerate(pair):
                _billing(active[index], item)
                links.append(_worksheet(active[index], active[1 - index], item, api))
        for client, url in zip(active, links):
            _require(client.get(url).status_code == 401, "Private link remained readable after logout.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", default=SITE)
    parser.add_argument("--api", default=API)
    args = parser.parse_args()
    try:
        verify(os.environ, site=args.site.rstrip("/"), api=args.api.rstrip("/"))
    except (FixtureError, CheckFailed) as exc:
        raise SystemExit(str(exc)) from None
    except Exception:
        # HTTP and JSON errors may contain a signed link or a response body.
        raise SystemExit("Synthetic verification failed. Check the service and account configuration.") from None
    print("Two synthetic identities, billing separation, closed checkout, private worksheets and logout verified.")


if __name__ == "__main__":
    main()
