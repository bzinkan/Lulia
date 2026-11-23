"""Start the one-off task that loads shared reference data into production.

Runs from the dev machine with Lulia's own AWS profile, after the first "prepare only"
release has pushed an image:

    python infra/scripts/run_seed.py --prefix seed/2026-11-22
"""
from __future__ import annotations

import argparse
import re
import sys
import time

NAME = "lulia-prod"
REGION = "us-east-1"
BUCKET = "lulia-backups"
POLL_SECONDS = 15
TIMEOUT_SECONDS = 4 * 3600


def seed_command(prefix: str) -> list[str]:
    if not re.fullmatch(r"seed/[A-Za-z0-9_-]+", prefix):
        raise ValueError("--prefix must look like seed/2026-11-22")
    return ["python", "scripts/prod_seed.py", "load", "--bucket", BUCKET, "--prefix", prefix]


def main() -> int:
    import boto3

    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # task logs can hold characters Windows cannot print
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", required=True)
    args = parser.parse_args()
    try:
        command = seed_command(args.prefix)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2

    session = boto3.Session(profile_name="lulia", region_name=REGION)
    identity = session.client("sts").get_caller_identity()
    if not identity["Arn"].endswith(":user/lulia-dev"):
        print(f"Refusing: this is not Lulia's AWS login ({identity['Arn']}).", file=sys.stderr)
        return 2

    ecs, logs = session.client("ecs"), session.client("logs")
    network = ecs.describe_services(cluster=NAME, services=["api"])["services"][0]["networkConfiguration"]
    definition = ecs.describe_task_definition(taskDefinition=f"{NAME}-migrate")["taskDefinition"]
    if definition["containerDefinitions"][0]["image"].endswith(":bootstrap"):
        print("No real image yet. Run the Deploy workflow with 'prepare only' first.", file=sys.stderr)
        return 2

    # Never two loads at once: if one is already running, follow it.
    running = ecs.list_tasks(cluster=NAME, startedBy="seed", desiredStatus="RUNNING")["taskArns"]
    if running:
        task_arn = running[0]
        print(f"following the seed already running: {task_arn.rsplit('/', 1)[-1]}")
    else:
        role = f"arn:aws:iam::{identity['Account']}:role/{NAME}-seed"
        started = ecs.run_task(
            cluster=NAME, taskDefinition=definition["taskDefinitionArn"], launchType="FARGATE", count=1,
            networkConfiguration=network, startedBy="seed",
            overrides={"taskRoleArn": role, "containerOverrides": [{"name": "migrate", "command": command}]},
        )
        if not started.get("tasks"):
            print(f"The task did not start: {started.get('failures')}", file=sys.stderr)
            return 1
        task_arn = started["tasks"][0]["taskArn"]
        print(f"started {task_arn.rsplit('/', 1)[-1]}")
    task_id = task_arn.rsplit("/", 1)[-1]

    deadline = time.monotonic() + TIMEOUT_SECONDS
    token = None
    while True:
        task = ecs.describe_tasks(cluster=NAME, tasks=[task_arn])["tasks"][0]
        try:
            options = {"nextToken": token} if token else {"startFromHead": True}
            page = logs.get_log_events(logGroupName=f"/ecs/{NAME}/migrate",
                                       logStreamName=f"migrate/migrate/{task_id}", **options)
            for event in page["events"]:
                print(event["message"])
            token = page["nextForwardToken"]
        except logs.exceptions.ResourceNotFoundException:
            pass                                  # the log appears once the container starts
        if task["lastStatus"] == "STOPPED":
            break
        if time.monotonic() > deadline:
            print("The seed ran past the time limit. It is still running in AWS.", file=sys.stderr)
            return 1
        time.sleep(POLL_SECONDS)

    code = next((c.get("exitCode") for c in task["containers"] if c["name"] == "migrate"), None)
    if code != 0:
        print(f"The seed failed (exit {code}: {task.get('stoppedReason')}).", file=sys.stderr)
        return 1
    print("seed finished")
    return 0


if __name__ == "__main__":
    sys.exit(main())
