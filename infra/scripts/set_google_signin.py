"""Store Lulia's Google sign-in client in AWS Parameter Store.

Download the client's JSON from Google Cloud (Clients > your web client > Download), then:

    python infra/scripts/set_google_signin.py --client-json C:\\path\\client_secret.json --super-admin you@example.com

It prints names, never values. After it succeeds, delete the downloaded file.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PREFIX = "/lulia/prod"
CALLBACK = "https://api.lulialessonlab.com/api/v1/auth/google/callback"


def read_client_file(path: Path) -> tuple[str, str]:
    """The client id and secret, after checking this is the right kind of client."""
    web = json.loads(path.read_text(encoding="utf-8")).get("web")
    if not isinstance(web, dict):
        raise ValueError("This is not a Web application client.")
    client_id, secret = str(web.get("client_id") or ""), str(web.get("client_secret") or "")
    if not client_id.endswith(".apps.googleusercontent.com") or not secret:
        raise ValueError("The file has no usable client id and secret.")
    if CALLBACK not in (web.get("redirect_uris") or []):
        raise ValueError(f"Add this Authorized redirect URI in Google Cloud, then download again: {CALLBACK}")
    return client_id, secret


def main() -> int:
    import boto3

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--client-json", required=True, type=Path)
    parser.add_argument("--super-admin", required=True)
    args = parser.parse_args()

    admin = args.super_admin.strip().lower()
    if "@" not in admin:
        print("--super-admin must be an email address.", file=sys.stderr)
        return 2
    try:
        client_id, secret = read_client_file(args.client_json)
    except (OSError, ValueError) as exc:
        print(f"Not storing anything. {exc}", file=sys.stderr)
        return 1

    session = boto3.Session(profile_name="lulia", region_name="us-east-1")
    caller = session.client("sts").get_caller_identity()["Arn"]
    if not caller.endswith(":user/lulia-dev"):
        print(f"Refusing: this is not Lulia's AWS login ({caller}).", file=sys.stderr)
        return 1
    ssm = session.client("ssm")
    values = {"GOOGLE_OAUTH_CLIENT_ID": client_id, "GOOGLE_OAUTH_CLIENT_SECRET": secret, "SUPER_ADMIN_EMAILS": admin}
    for name, value in values.items():
        ssm.put_parameter(Name=f"{PREFIX}/{name}", Value=value, Type="SecureString", Overwrite=True)
        print(f"stored {PREFIX}/{name}")
    print("Done. Delete the downloaded file, then run the Deploy workflow so the API picks these up.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
