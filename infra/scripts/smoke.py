"""After a release: is Lulia up, and are its doors closed where they should be?

No model is called and nothing a teacher can see is changed. With SMOKE_EMAIL,
SMOKE_PASSWORD and SMOKE_ASSIGNMENT_ID set it also signs in and renders a real PDF,
which proves the database, Chromium and file storage together.

    python infra/scripts/smoke.py --site https://... --api https://... --files https://...
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from typing import Callable

import httpx


class SmokeFailed(RuntimeError):
    pass


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise SmokeFailed(message)


def check_public(client: httpx.Client, site: str, api: str, files: str) -> None:
    home = client.get(f"{site}/")
    expect(home.status_code == 200 and "Lulia" in home.text, f"The website answered {home.status_code}.")
    expect(client.get(f"{api}/health").status_code == 200, "The API is not up.")
    ready = client.get(f"{api}/ready")
    expect(ready.status_code == 200, f"The API cannot reach its database ({ready.status_code}).")
    for path in ("/docs", "/redoc", "/openapi.json"):
        expect(client.get(f"{api}{path}").status_code == 404, f"{path} is public.")


def check_purchases_closed(client: httpx.Client, api: str) -> None:
    """Read both live switches and the catalog, without opening a checkout."""
    def read(path):
        response = client.get(f"{api}/api/v1/{path}", headers={"Cache-Control": "no-cache"},
                              follow_redirects=False)
        expect(response.status_code == 200, f"Purchase check unavailable at {path}.")
        try:
            data = response.json()
        except ValueError:
            raise SmokeFailed(f"Invalid purchase check response at {path}.") from None
        expect(isinstance(data, dict), f"Invalid purchase check response at {path}.")
        return data

    flags = read("config")
    expect(flags.get("billing_enabled") is False and flags.get("credit_packs_enabled") is False,
           "Expected both purchase flags to be explicitly disabled.")
    packs = read("billing/credit-packs").get("packs")
    expect(isinstance(packs, list) and bool(packs)
           and all(isinstance(p, dict) and p.get("checkout_available") is False for p in packs),
           "Cannot confirm that every credit pack is unavailable for purchase.")


def check_closed_doors(client: httpx.Client, api: str, files: str) -> None:
    # Sign-up is open, so this must never try to register: that would create a real account.
    ways_in = client.get(f"{api}/api/v1/auth/providers")
    expect(ways_in.status_code == 200 and any(ways_in.json().values()), "No way to sign in is available.")
    me = client.get(f"{api}/api/v1/auth/me")
    expect(me.status_code == 401, f"An anonymous caller got {me.status_code} from /auth/me.")
    bypass = client.get(f"{api}/api/v1/class-folders", params={"teacher_id": "00000000-0000-0000-0000-000000000001"})
    expect(bypass.status_code == 401, f"The development login bypass is on ({bypass.status_code}).")
    for path in ("lulia-generated/assignments/x/v1/teacher.pdf", "lulia-generated/coded/x/v1/set.pdf",
                 "lulia-scans/batch/page.jpg"):
        private = client.get(f"{files}/{path}")
        expect(private.status_code == 403, f"{path} answered {private.status_code} on the public file address.")


def check_signed_in(client: httpx.Client, site: str, api: str, email: str, password: str, assignment_id: str) -> None:
    headers = {"Origin": site, "X-Lulia-Client": "dashboard"}
    login = client.post(f"{api}/api/v1/auth/login", headers=headers, json={"email": email, "password": password})
    expect(login.status_code == 200, f"The smoke account could not sign in ({login.status_code}).")
    expect("__Host-lulia" in login.cookies and "access_token" not in login.json(), "Browser session unavailable.")
    csrf = login.headers.get("X-Lulia-CSRF")
    expect(bool(csrf), "Login returned no session binding.")
    headers["X-Lulia-CSRF"] = csrf
    try:
        me = client.get(f"{api}/api/v1/auth/me", headers=headers)
        expect(me.status_code == 200 and me.json()["teacher_id"] == login.json()["teacher_id"], "Identity changed.")
        billing = client.get(f"{api}/api/v1/billing/me", headers=headers, follow_redirects=False)
        expect(billing.status_code == 200 and billing.json().get("upgrade_checkout_available") is False,
               "Cannot confirm that subscription checkout is closed.")
        expect(client.get(f"{api}/api/v1/class-folders", headers=headers).status_code == 200, "Class folders failed.")
        pdf = client.get(f"{api}/api/v1/assignments/{assignment_id}/pdf", headers=headers, timeout=120)
        expect(pdf.status_code == 200, f"The PDF could not be made ({pdf.status_code}).")
        url = pdf.json().get("url") or pdf.json().get("pdf_url")
        expect(bool(url), "The PDF answer had no link.")
        stored = client.get(url, headers={"Origin": site}, timeout=60)
        expect(stored.status_code == 200 and stored.content[:4] == b"%PDF", "The PDF link did not return a PDF.")
    finally:
        logout = client.post(f"{api}/api/v1/auth/logout", headers=headers)
        expect(logout.status_code == 204, "Logout failed.")
    expect(client.get(f"{api}/api/v1/auth/me", headers=headers).status_code == 401, "Session remained active.")


def with_retries(step: Callable[[], None], attempts: int = 6, wait: float = 10, sleep=time.sleep) -> None:
    """Load balancers and DNS can take a moment after a rollout."""
    for attempt in range(1, attempts + 1):
        try:
            step()
            return
        except (SmokeFailed, httpx.HTTPError) as exc:
            if attempt == attempts:
                raise SmokeFailed(str(exc)) from exc
            print(f"  not yet ({exc}); trying again")
            sleep(wait)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", required=True)
    parser.add_argument("--api", required=True)
    parser.add_argument("--files", required=True)
    args = parser.parse_args()
    site, api, files = (u.rstrip("/") for u in (args.site, args.api, args.files))
    email, password, assignment = (os.environ.get(k) for k in ("SMOKE_EMAIL", "SMOKE_PASSWORD", "SMOKE_ASSIGNMENT_ID"))

    with httpx.Client(timeout=30, follow_redirects=True, headers={"User-Agent": "lulia-smoke-test"}) as client:
        try:
            with_retries(lambda: check_public(client, site, api, files))
            print("ok: website, API and database are up, and the API map is private")
            check_purchases_closed(client, api)
            print("ok: subscriptions and credit packs are closed for purchase")
            with_retries(lambda: check_closed_doors(client, api, files))
            print("ok: sign-in is available, login is required, private files are blocked")
            if email and password and assignment:
                with_retries(lambda: check_signed_in(client, site, api, email, password, assignment), attempts=3)
                print("ok: signed in and rendered a real PDF")
            else:
                print("skipped: signed-in check (no smoke account set up yet)")
        except SmokeFailed as exc:
            print(f"SMOKE TEST FAILED: {exc}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
