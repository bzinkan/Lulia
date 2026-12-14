"""Prepare a dedicated synthetic pair on a private operator task.

Run python -m scripts.prepare_isolation_smoke for preflight, then add --apply.
Supply the normal DB_* settings and two SecureString sets SMOKE_{EMAIL,PASSWORD,
ASSIGNMENT_ID} and SMOKE2_{EMAIL,PASSWORD,ASSIGNMENT_ID}. Generate each once,
independently, with secrets.token_hex(16) in lulia-smoke-<hex>@example.org,
secrets.token_urlsafe(32) for its password and uuid4() for the assignment.
An existing pair must match exactly. This tool never resets or edits an account.
"""
from __future__ import annotations

import argparse
from contextlib import closing
from dataclasses import dataclass
import os
import re
from uuid import NAMESPACE_URL, UUID, uuid5


class FixtureError(RuntimeError):
    """Static messages only. No database exceptions or field values in logs."""


@dataclass(frozen=True, repr=False)
class Fixture:
    email: str
    password: str
    assignment_id: str
    slot: int

    @property
    def teacher_id(self):
        return str(uuid5(NAMESPACE_URL, "https://example.invalid/lulia-smoke/" + self.assignment_id))

    @property
    def name(self):
        return f"Lulia release check {self.slot}"

    @property
    def html(self):
        return (f"<!doctype html><html><head><title>{self.name}</title></head>"
                f"<body><h1>{self.name}</h1><p>What is {self.slot} + 1?</p></body></html>")


def fixtures(env):
    pair = []
    for slot, prefix in enumerate(("SMOKE_", "SMOKE2_"), 1):
        email, password, assignment = (env.get(prefix + key, "") for key in ("EMAIL", "PASSWORD", "ASSIGNMENT_ID"))
        if (not re.fullmatch(r"lulia-smoke-[a-f0-9]{32}@example\.org", email)
                or not re.fullmatch(r"[a-zA-Z0-9_-]{32,64}", password) or len(set(password)) < 10
                or not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", assignment)):
            raise FixtureError("Missing or invalid synthetic fixture settings.")
        pair.append(Fixture(email, password, str(UUID(assignment)), slot))
    if any(getattr(pair[0], key) == getattr(pair[1], key) for key in ("email", "password", "assignment_id")):
        raise FixtureError("Use two independent synthetic fixtures.")
    return tuple(pair)


def _existing(cur, item):
    from src.lms_agents.tools.auth import verify_password

    cur.execute("""SELECT teacher_id::text, email, name, password_hash,
                          auth_provider='email' AND account_status='active' AND google_sub IS NULL
                          AND tier='free' AND credit_balance=%s AND credits_purchased=0
                          AND stripe_customer_id IS NULL AND stripe_subscription_id IS NULL
                          AND subscription_status IS NULL AND onboarding_complete
                     FROM public.teachers WHERE teacher_id=%s OR lower(email)=%s""",
                (item.slot, item.teacher_id, item.email))
    teachers = cur.fetchall()
    cur.execute("""SELECT assignment_id::text, teacher_id::text, title, file_paths,
                          visibility='private' AND class_id IS NULL AND plan_id IS NULL
                          AND output_template_id='worksheet' AND output_format='html'
                          AND status='complete' AND source_assignment_id IS NULL AND version=1
                     FROM public.assignments WHERE assignment_id=%s OR teacher_id=%s""",
                (item.assignment_id, item.teacher_id))
    sheets = cur.fetchall()
    if not teachers and not sheets:
        return False
    if (len(teachers) != 1 or teachers[0][:3] != (item.teacher_id, item.email, item.name)
            or teachers[0][4] is not True or not verify_password(item.password, teachers[0][3])
            or sheets != [(item.assignment_id, item.teacher_id, item.name, {"student_html": item.html}, True)]):
        raise FixtureError("Conflicting account or worksheet. No changes made.")
    return True


def prepare(conn, env, *, apply=False):
    """One transaction for both fixtures. Only new rows can be written."""
    from psycopg2.extras import Json
    from src.lms_agents.tools.auth import hash_password

    pair = fixtures(env)
    with conn, conn.cursor() as cur:
        cur.execute("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE" + ("" if apply else ", READ ONLY"))
        cur.execute("SET LOCAL lock_timeout = '5s'")
        cur.execute("""SELECT row_security_active('public.teachers'::regclass),
                              row_security_active('public.assignments'::regclass)""")
        if any(cur.fetchone()):
            raise FixtureError("A private operator with complete table visibility is required.")
        existing = [_existing(cur, item) for item in pair]
        if any(existing):
            if not all(existing):
                raise FixtureError("Incomplete pair. No changes made.")
            return "Verified both existing fixtures."
        if not apply:
            return "Preflight passed. No changes made."
        for item in pair:
            # Distinct small balances let the verifier detect crossed accounts
            # without Stripe objects, subscriptions, purchased credits or charges.
            cur.execute("""INSERT INTO public.teachers
                           (teacher_id,email,name,password_hash,auth_provider,onboarding_complete,
                            tier,credit_balance,credits_purchased,clip_previews_used_this_month)
                           VALUES (%s,%s,%s,%s,'email',true,'free',%s,0,0)""",
                        (item.teacher_id, item.email, item.name, hash_password(item.password), item.slot))
            cur.execute("""INSERT INTO public.assignments
                           (assignment_id,teacher_id,title,output_template_id,output_format,
                            status,visibility,version,file_paths)
                           VALUES (%s,%s,%s,'worksheet','html','complete','private',1,%s)""",
                        (item.assignment_id, item.teacher_id, item.name, Json({"student_html": item.html})))
        if not all(_existing(cur, item) for item in pair):
            raise FixtureError("Could not verify synthetic fixtures.")
    return "Created and verified both synthetic fixtures."


def connection_options(env):
    sslmode = env.get("DB_SSLMODE", "require")
    if sslmode not in ("require", "verify-ca", "verify-full") or env.get("DB_NAME", "lulia") != "lulia":
        raise FixtureError("Require the Lulia database over TLS.")
    if not all(env.get(key) for key in ("DB_HOST", "DB_USER", "DB_PASSWORD")):
        raise FixtureError("Missing private database settings.")
    return dict(host=env["DB_HOST"], port=env.get("DB_PORT", "5432"), dbname="lulia",
                user=env["DB_USER"], password=env["DB_PASSWORD"], sslmode=sslmode,
                connect_timeout=10, options="-c statement_timeout=30000")


def main():
    import psycopg2

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        fixtures(os.environ)
        with closing(psycopg2.connect(**connection_options(os.environ))) as conn:
            if not conn.info.ssl_in_use:
                raise FixtureError("A TLS connection is required.")
            print(prepare(conn, os.environ, apply=args.apply))
    except FixtureError as exc:
        raise SystemExit(str(exc)) from None
    except Exception:
        # A driver error can include query parameters or entire rows.
        raise SystemExit("Synthetic provisioning failed. Verify the pair with a read-only preflight.") from None


if __name__ == "__main__":
    main()
