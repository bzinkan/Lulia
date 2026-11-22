"""Copy Lulia's provider keys from the local .env into AWS Parameter Store.

Run this on your own computer. It prints names, never values, and refuses placeholders.

    python infra/scripts/push_secrets.py --admin-email you@example.com
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

PREFIX = "/lulia/prod"
COPIED = ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GOOGLE_GEMINI_API_KEY")
PLACEHOLDER_STARTS = ("your-", "change-me", "unset", "sk_test_your")


def read_env_files(*paths: Path) -> dict[str, str]:
    """Later files win, the way Docker Compose reads them."""
    values: dict[str, str] = {}
    for path in paths:
        if not path.exists():
            continue
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            values[key.strip().removeprefix("export ").strip()] = value.strip().strip("\"'")
    return values


def is_real(value: str | None) -> bool:
    return bool(value) and not value.lower().startswith(PLACEHOLDER_STARTS)


def plan(env: dict[str, str], admin_email: str) -> tuple[dict[str, str], list[str]]:
    wanted: dict[str, str] = {}
    missing: list[str] = []
    for name in COPIED:
        if is_real(env.get(name)):
            wanted[name] = env[name]
        else:
            missing.append(name)
    email = admin_email.strip().lower()
    if "@" not in email:
        missing.append("--admin-email")
    else:
        wanted["SUPER_ADMIN_EMAILS"] = email
        wanted["SIGNUP_ALLOWED_EMAILS"] = email
    return wanted, missing


def main() -> int:
    import boto3

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--admin-email", required=True)
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[2]
    env = read_env_files(root / ".env", root / ".env.development")
    if not env:
        env = read_env_files(Path("C:/GitHub/lulia/.env"), Path("C:/GitHub/lulia/.env.development"))
    wanted, missing = plan(env, args.admin_email)
    if missing:
        print("Not sending anything. Missing or placeholder: " + ", ".join(missing), file=sys.stderr)
        return 1

    session = boto3.Session(profile_name="lulia", region_name="us-east-1")
    caller = session.client("sts").get_caller_identity()["Arn"]
    if not caller.endswith(":user/lulia-dev"):
        print(f"Refusing: this is not Lulia's AWS login ({caller}).", file=sys.stderr)
        return 1
    ssm = session.client("ssm")
    for name, value in wanted.items():
        ssm.put_parameter(Name=f"{PREFIX}/{name}", Value=value, Type="SecureString", Overwrite=True)
        print(f"stored {PREFIX}/{name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
