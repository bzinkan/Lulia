"""Manage the browser pilot for one existing teacher, by exact sign-in email.

To run against the deployed API image from a workstation with the Lulia AWS profile:
    py scripts/browser_pilot_account.py status --email teacher@example.org --ecs --release <main-commit>
Use enable or disable to change the override. ECS receives only a digest of the address.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path


EXTENSION_ID = "amkphjjhladbnifgbibnckafibhohaln"
REPORT_SHARE_CONFIG = Path(__file__).resolve().parents[1] / "infra" / "terraform" / "report_share.json"


class PilotError(Exception):
    pass


def exact_account(cur, digest):
    cur.execute("""SELECT teacher_id::text,account_status FROM teachers
                   WHERE encode(sha256(convert_to(lower(trim(email)), 'UTF8')), 'hex')=%s FOR SHARE""", (digest,))
    accounts = cur.fetchall()
    if len(accounts) != 1:
        raise PilotError("Expected one existing teacher with that exact sign-in email.")
    return accounts[0]


def manage_account(action, digest, peer_digest=None):
    from src.lms_agents.config.feature_flags import browser_assistant_enabled, report_share_extension_ids
    from src.lms_agents.tools.google_integration_sync import transaction

    if peer_digest is not None and (action != "enable" or peer_digest == digest):
        raise PilotError("A paired enrollment requires enable and two different accounts.")
    pilot_mode = os.getenv("LULIA_BROWSER_ASSISTANT_ENABLED", "").strip().lower() == "pilot"
    with transaction() as cur:
        cur.execute("SELECT default_enabled FROM feature_flags WHERE key='browser_assistant' FOR UPDATE")
        flag = cur.fetchone()
        if not flag:
            raise PilotError("The browser pilot migration is missing.")
        teacher = exact_account(cur, digest)
        scope = (teacher["teacher_id"],)
        cur.execute("""SELECT teacher_id::text FROM teacher_feature_overrides
                       WHERE flag_key='browser_assistant' AND enabled""")
        enrolled = {row["teacher_id"] for row in cur.fetchall()}
        other_count = len(enrolled.difference(scope))
        enabled = teacher["teacher_id"] in enrolled
        if action == "enable":
            if not pilot_mode or flag["default_enabled"] or teacher["account_status"] != "active":
                raise PilotError("Enrollment requires pilot mode, a default-off flag and an active teacher account.")
            if peer_digest is not None:
                peer = exact_account(cur, peer_digest)
                if peer["account_status"] != "active":
                    raise PilotError("The designated peer account must be active.")
                if enrolled.difference(scope) != {peer["teacher_id"]}:
                    raise PilotError("The designated peer must be the only other enrolled account.")
            elif other_count:
                raise PilotError("Another account already has the pilot enabled.")
        desired = action == "enable"
        if action != "status" and enabled != desired:
            if desired:
                cur.execute("""INSERT INTO teacher_feature_overrides (teacher_id,flag_key,enabled)
                               VALUES (%s,'browser_assistant',TRUE) ON CONFLICT (teacher_id,flag_key)
                               DO UPDATE SET enabled=TRUE""", scope)
            else:
                cur.execute("""DELETE FROM teacher_feature_overrides
                               WHERE teacher_id=%s AND flag_key='browser_assistant'""", scope)
            cur.execute("""INSERT INTO admin_audit_log(log_id,admin_email,action,target_type,target_id)
                           VALUES (gen_random_uuid(),'browser-pilot-operator',%s,'teacher',%s)""",
                        ("browser_pilot_" + action, teacher["teacher_id"]))
            enabled = desired
        effective = browser_assistant_enabled(teacher["teacher_id"], cur=cur)
        # Compare the running API with the reviewed IDs shipped in this release.
        rollout = json.loads(REPORT_SHARE_CONFIG.read_text(encoding="utf-8"))
        expected_ids = {value.strip() for value in rollout["LULIA_REPORT_SHARE_EXTENSION_IDS"].split(",")}
        actual_ids = set(report_share_extension_ids(pilot_teacher=True))
        pinned = EXTENSION_ID in expected_ids and actual_ids == expected_ids
        public_off = not browser_assistant_enabled() and not report_share_extension_ids()
        if action == "enable" and not (effective and pinned and public_off):
            raise PilotError("Enrollment requires a working account gate, pinned pilot ID and closed public discovery.")
        return {"pilot_mode": pilot_mode, "matched_accounts": 1, "account_status": teacher["account_status"],
                "enrolled": enabled, "effective": effective, "pinned_id_matches": pinned,
                "public_discovery_off": public_off, "other_enrolled_accounts": other_count}


def result_receipt(logs, group, stream, *, sleep=time.sleep):
    for attempt in range(12):
        try:
            events = logs.get_log_events(logGroupName=group, logStreamName=stream, startFromHead=True)["events"]
        except logs.exceptions.ResourceNotFoundException:
            events = []
        for event in events:
            message = event["message"]
            if not message.startswith("Browser pilot: "):
                continue
            print(message)
            payload = message.removeprefix("Browser pilot: ")
            if not payload.startswith("{"):
                raise PilotError("The pilot operation reported an error.")
            receipt = json.loads(payload)
            if set(receipt) >= {"matched_accounts", "other_enrolled_accounts", "effective", "public_discovery_off",
                                 "pinned_id_matches", "enrolled"} and receipt["matched_accounts"] == 1:
                return
        if attempt == 0:
            print("Waiting for the completed task's CloudWatch receipt.", flush=True)
        if attempt < 11:
            sleep(5)
    raise PilotError("No receipt was available for this task. Check its CloudWatch stream or run status.")


def run_deployed(action, digest, release, peer_digest=None):
    import boto3

    session = boto3.Session(profile_name="lulia", region_name="us-east-1")
    if session.client("sts").get_caller_identity()["Arn"] != "arn:aws:iam::135775632425:user/lulia-dev":
        raise PilotError("The configured profile does not identify Lulia's deployment user.")
    cluster = "lulia-prod"
    ecs = session.client("ecs")
    service = ecs.describe_services(cluster=cluster, services=["api"])["services"][0]
    definition = ecs.describe_task_definition(taskDefinition=service["taskDefinition"])["taskDefinition"]
    container = next(c for c in definition["containerDefinitions"] if c["name"] == "api")
    if len(service["deployments"]) != 1 or service["deployments"][0].get("rolloutState") != "COMPLETED":
        raise PilotError("Wait for the API rollout to finish.")
    if not container["image"].endswith("/lulia-api:" + release):
        raise PilotError("The running API does not match the specified release.")
    command = ["python", "-m", "scripts.browser_pilot_account", action, "--email-sha256", digest]
    if peer_digest is not None:
        command.extend(["--with-enrolled-account-sha256", peer_digest])
    result = ecs.run_task(cluster=cluster, taskDefinition=definition["taskDefinitionArn"], launchType="FARGATE",
                          count=1, networkConfiguration=service["networkConfiguration"], startedBy="browser-pilot",
                          overrides={"containerOverrides": [{"name": "api", "command": command}]})
    if not result.get("tasks"):
        raise PilotError("ECS could not start the pilot operation.")
    arn = result["tasks"][0]["taskArn"]
    print("Started pilot operation " + arn.rsplit("/", 1)[-1], flush=True)
    ecs.get_waiter("tasks_stopped").wait(cluster=cluster, tasks=[arn], WaiterConfig={"Delay": 5, "MaxAttempts": 120})
    task = ecs.describe_tasks(cluster=cluster, tasks=[arn])["tasks"][0]
    logs = container["logConfiguration"]["options"]
    stream = logs["awslogs-stream-prefix"] + "/api/" + arn.rsplit("/", 1)[-1]
    result_receipt(session.client("logs"), logs["awslogs-group"], stream)
    if next((c.get("exitCode") for c in task["containers"] if c["name"] == "api"), None) != 0:
        raise PilotError("The deployed operation failed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["status", "enable", "disable"])
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--email")
    target.add_argument("--email-sha256")
    parser.add_argument("--with-enrolled-account-sha256", metavar="DIGEST",
                        help="Enable alongside this one already-enrolled account, by its normalized email digest.")
    parser.add_argument("--ecs", action="store_true")
    parser.add_argument("--release", help="Full deployed commit SHA for --ecs")
    args = parser.parse_args()
    if args.ecs and not re.fullmatch("[0-9a-f]{40}", args.release or ""):
        parser.error("--ecs requires the 40-character deployed --release commit")
    if args.email and not re.fullmatch(r"[^\s@]+@[^\s@]+", args.email.strip()):
        parser.error("Enter the teacher's exact sign-in email.")
    digest = args.email_sha256 or hashlib.sha256(args.email.strip().lower().encode()).hexdigest()
    if not re.fullmatch("[0-9a-f]{64}", digest):
        parser.error("Invalid account digest.")
    peer_digest = args.with_enrolled_account_sha256
    if peer_digest is not None and (args.action != "enable" or peer_digest == digest
                                    or not re.fullmatch("[0-9a-f]{64}", peer_digest)):
        parser.error("Paired enrollment requires enable and a different, valid peer account digest.")
    try:
        if args.ecs:
            run_deployed(args.action, digest, args.release, peer_digest)
        else:
            print("Browser pilot: " + json.dumps(manage_account(args.action, digest, peer_digest)))
    except PilotError as exc:
        print("Browser pilot: " + str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
