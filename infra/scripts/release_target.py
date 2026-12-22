"""Read-only gates for the manual main release and the one standards prerequisite."""
import json
import os
import re
import subprocess
import sys

REPOSITORY = "bzinkan/Lulia"
STANDARDS = "64758d257a5208de3bfe7c964d1cec98205e5405"  # PR 230 merge on main
PREVIOUS = "c90bbfeb38cac81a5e39e020bff950edefa9d52c"  # Current production before PR 230
CLUSTER = "lulia-prod"


def github(path):
    return json.loads(subprocess.check_output(["gh", "api", f"repos/{REPOSITORY}/{path}"]))


def require_push_ci(sha):
    runs = github(f"actions/workflows/ci.yml/runs?event=push&branch=main&head_sha={sha}&per_page=1")
    expected = {"head_sha": sha, "head_branch": "main", "event": "push", "status": "completed",
                "conclusion": "success", "path": ".github/workflows/ci.yml"}
    latest = next(iter(runs["workflow_runs"]), {})
    if any(latest.get(k) != v for k, v in expected.items()):
        raise ValueError(f"Missing successful main push CI for {sha}")


def select(env):
    head = env["GITHUB_SHA"]
    target = env["RELEASE_TARGET"]
    if (env["GITHUB_REPOSITORY"].lower() != REPOSITORY.lower()
            or env["GITHUB_EVENT_NAME"] != "workflow_dispatch" or env["GITHUB_REF"] != "refs/heads/main"
            or not re.fullmatch("[0-9a-f]{40}", head) or target not in ("main", "standards-230")):
        raise ValueError("Select main or standards-230 from the manual main workflow.")
    if github("git/ref/heads/main")["object"]["sha"] != head:
        raise ValueError("Main moved. Start a new manual release after its CI passes.")
    require_push_ci(head)
    if target == "main":
        return head
    if env["PREPARE_ONLY"] != "false":
        raise ValueError("The standards release cannot use first-install preparation.")
    if github(f"compare/{STANDARDS}...{head}?per_page=1")["status"] != "ahead":
        raise ValueError("The standards merge must be an ancestor of main.")
    require_push_ci(STANDARDS)
    return STANDARDS


def check_services(ecs, registry, sha):
    """Require a single stable release before either service is replaced."""
    running = set()
    for name in ("api", "dashboard"):
        result = ecs.describe_services(cluster=CLUSTER, services=[name])
        if result.get("failures") or len(result["services"]) != 1:
            raise ValueError(f"Cannot confirm the current {name} service.")
        service = result["services"][0]
        task = ecs.describe_task_definition(taskDefinition=service["taskDefinition"])["taskDefinition"]
        images = [c["image"] for c in task["containerDefinitions"] if c["name"] == name]
        prefix = f"{registry}/lulia-{name}:"
        if len(images) != 1 or not images[0].startswith(prefix):
            raise ValueError(f"Cannot identify the current {name} image.")
        tag = images[0][len(prefix):]
        if tag != "bootstrap" and not re.fullmatch("[0-9a-f]{40}", tag):
            raise ValueError("Expected an immutable release tag.")
        deployments = service["deployments"]
        if (service["serviceName"] != name or service["status"] != "ACTIVE"
                or len(deployments) != 1 or deployments[0]["status"] != "PRIMARY"
                or deployments[0]["taskDefinition"] != service["taskDefinition"]
                or deployments[0]["rolloutState"] != "COMPLETED"
                or (service["desiredCount"] == 0) != (tag == "bootstrap")
                or service["runningCount"] != service["desiredCount"] or service["pendingCount"]):
            raise ValueError(f"Wait for a stable {name} service.")
        running.add(tag)
    if len(running) != 1:
        raise ValueError("The API and dashboard must be running the same revision.")
    current = running.pop()
    if sha == STANDARDS:
        if current != PREVIOUS:
            raise ValueError("The one-time standards release requires the pre-launch images.")
    elif current == PREVIOUS:
        raise ValueError("Release standards-230 and verify the live catalog before Lesson Lab.")
    elif current not in (STANDARDS, sha, "bootstrap"):
        # Later releases must move forward from the standards merge on main.
        for base, head in ((STANDARDS, current), (current, sha)):
            if github(f"compare/{base}...{head}?per_page=1")["status"] != "ahead":
                raise ValueError("The running version must be between the standards merge and main.")


if __name__ == "__main__":
    if sys.argv[1:] == ["select"]:
        print(select(os.environ))
    elif sys.argv[1:] == ["services"]:
        import boto3

        check_services(boto3.client("ecs", region_name="us-east-1"), os.environ["REGISTRY"], os.environ["RELEASE_SHA"])
    else:
        sys.exit("Expected select or services.")
