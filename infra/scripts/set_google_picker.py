"""Copy the restricted production Picker key from Google to SSM without displaying it."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys


PROJECT = "lulia-connections-515800"
KEY_ID = "lulia-drive-picker-web"
PREFIX = "/lulia/prod/"
REFERRERS = {"https://lulialessonlab.com/*", "https://preview.lulialessonlab.com/*", "https://docs.google.com/*"}


def google(*args: str, output: str) -> str:
    cmd = shutil.which("gcloud.cmd") or shutil.which("gcloud")
    if not cmd:
        raise ValueError("Install the Google Cloud CLI and sign in to the integration project.")
    result = subprocess.run([cmd, *args, f"--format={output}", "--quiet"], capture_output=True, text=True)
    if result.returncode:
        raise ValueError("Google Cloud could not read the Picker project or key. Check the project and CLI login.")
    return result.stdout.strip()


def check_restrictions(key: dict) -> None:
    restrictions = key.get("restrictions", {})
    sites = restrictions.get("browserKeyRestrictions", {}).get("allowedReferrers", [])
    targets = restrictions.get("apiTargets", [])
    if set(sites) != REFERRERS or targets != [{"service": "picker.googleapis.com"}]:
        raise ValueError("Restrict the browser key to the Lulia origins, the Google Picker iframe and the Picker API.")


def main() -> int:
    import boto3

    session = boto3.Session(profile_name="lulia", region_name="us-east-1")
    caller = session.client("sts").get_caller_identity()
    if caller["Account"] != "135775632425" or not caller["Arn"].endswith(":user/lulia-dev"):
        raise ValueError("Use Lulia's AWS identity.")
    project = google("projects", "describe", PROJECT, output="value(projectNumber)")
    ssm = session.client("ssm")
    drive_client = ssm.get_parameter(Name=PREFIX + "GOOGLE_DRIVE_INTEGRATION_CLIENT_ID",
                                     WithDecryption=True)["Parameter"]["Value"]
    if not project.isascii() or not project.isdecimal() or drive_client.partition("-")[0] != project:
        raise ValueError("The Google project must match the production Drive OAuth client.")
    key_args = (KEY_ID, f"--project={PROJECT}")
    check_restrictions(json.loads(google("services", "api-keys", "describe", *key_args, output="json(restrictions)")))
    key = google("services", "api-keys", "get-key-string", *key_args, output="value(keyString)")
    if not key or key == "unset":
        raise ValueError("Google did not return the restricted browser key.")
    values = {"GOOGLE_DRIVE_PICKER_DEVELOPER_KEY": key, "GOOGLE_DRIVE_PICKER_APP_ID": project}
    for name, value in values.items():
        path = PREFIX + name
        current = ssm.get_parameter(Name=path, WithDecryption=True)["Parameter"]
        if current["Type"] != "SecureString":
            raise ValueError(f"Apply Terraform to provision the SecureString at {path}.")
        if current["Value"] != value:
            ssm.put_parameter(Name=path, Value=value, Type="SecureString", Overwrite=True)
        if ssm.get_parameter(Name=path, WithDecryption=True)["Parameter"]["Value"] != value:
            raise ValueError(f"The read-back check failed for {path}.")
    subprocess.run(["gh", "variable", "set", "DRIVE_PICKER_CONFIGURED", "--body", "true",
                    "--repo", "bzinkan/Lulia"], check=True)
    print("Verified the Picker key restrictions, both SSM values and release configuration.")
    return 0


if __name__ == "__main__":
    from botocore.exceptions import BotoCoreError, ClientError

    try:
        sys.exit(main())
    except (BotoCoreError, ClientError, FileNotFoundError, subprocess.CalledProcessError, ValueError) as exc:
        print(str(exc) if isinstance(exc, ValueError) else f"Picker setup failed ({type(exc).__name__}).", file=sys.stderr)
        sys.exit(1)
