"""Store Lulia's Google Drive and Classroom clients in AWS Parameter Store.

These are the two web clients teachers use to connect Drive and Classroom after
they sign in (Phase 66), separate from the sign-in client. Download each client's
JSON from Google Cloud (Google Auth Platform > Clients, "Download JSON" right after
creating it), then:

    python infra/scripts/set_google_connections.py --drive C:\\path\\drive.json --classroom C:\\path\\classroom.json

It prints names, never values. After it succeeds, delete the downloaded files and run
the Deploy workflow so the API picks these up. Terraform makes the token
encryption key itself (GOOGLE_INTEGRATION_ENCRYPTION_KEY).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PREFIX = "/lulia/prod"
CALLBACK = "https://api.lulialessonlab.com/api/v1/integrations/google/{provider}/callback"


def read_client_file(path: Path, provider: str) -> tuple[str, str, str]:
    """(client id, secret, project) after checking it is the right kind of client for ``provider``."""
    web = json.loads(path.read_text(encoding="utf-8")).get("web")
    if not isinstance(web, dict):
        raise ValueError(f"{path.name} is not a Web application client.")
    client_id, secret = str(web.get("client_id") or ""), str(web.get("client_secret") or "")
    if not client_id.endswith(".apps.googleusercontent.com") or not secret:
        raise ValueError(f"{path.name} has no usable client id and secret.")
    callback = CALLBACK.format(provider=provider)
    if callback not in (web.get("redirect_uris") or []):
        raise ValueError(f"{path.name} is not the {provider} client: its redirect address is not {callback}")
    return client_id, secret, str(web.get("project_id") or "")


def main() -> int:
    import boto3

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--drive", required=True, type=Path)
    parser.add_argument("--classroom", required=True, type=Path)
    args = parser.parse_args()

    try:
        drive = read_client_file(args.drive, "drive")
        classroom = read_client_file(args.classroom, "classroom")
    except (OSError, ValueError) as exc:
        print(f"Not storing anything. {exc}", file=sys.stderr)
        return 1
    if drive[0] == classroom[0]:
        print("Not storing anything. Drive and Classroom need two different clients.", file=sys.stderr)
        return 1

    session = boto3.Session(profile_name="lulia", region_name="us-east-1")
    caller = session.client("sts").get_caller_identity()["Arn"]
    if not caller.endswith(":user/lulia-dev"):
        print(f"Refusing: this is not Lulia's AWS login ({caller}).", file=sys.stderr)
        return 1
    ssm = session.client("ssm")
    values = {
        "GOOGLE_DRIVE_INTEGRATION_CLIENT_ID": drive[0], "GOOGLE_DRIVE_INTEGRATION_CLIENT_SECRET": drive[1],
        "GOOGLE_CLASSROOM_INTEGRATION_CLIENT_ID": classroom[0],
        "GOOGLE_CLASSROOM_INTEGRATION_CLIENT_SECRET": classroom[1],
    }
    for name, value in values.items():
        ssm.put_parameter(Name=f"{PREFIX}/{name}", Value=value, Type="SecureString", Overwrite=True)
        print(f"stored {PREFIX}/{name}")
    print(f"Both clients are from Google Cloud project {drive[2] or '?'}"
          + ("" if drive[2] == classroom[2] else f" and {classroom[2] or '?'}") + ".")
    print("Done. Delete the downloaded files, then run the Deploy workflow so the API picks these up.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
