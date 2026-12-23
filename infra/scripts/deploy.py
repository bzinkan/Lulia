"""Release one commit of Lulia to production.

Order: snapshot the database, run migrations as a one-off task, roll out the API, then
the website, start the job runner, tell it this version's jobs, run the smoke test. A
failure before the rollout changes nothing that is serving. A failure after it puts both
services back on the versions they were running, with that version's jobs. The database is not rolled back, so migrations must stay
compatible with the previous release; the snapshot is there for a manual restore.

    python infra/scripts/deploy.py --sha <40-character commit>
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

if __name__ == "__main__" and not __package__:
    from release_target import STANDARDS
else:
    from infra.scripts.release_target import STANDARDS

NAME = "lulia-prod"
REGION = "us-east-1"
REPORT_SHARE_CONFIG = Path(__file__).resolve().parents[1] / "terraform" / "report_share.json"
PICKER_PARAMETERS = ("GOOGLE_DRIVE_PICKER_DEVELOPER_KEY", "GOOGLE_DRIVE_PICKER_APP_ID")
ROLLOUT = ("api", "dashboard")
RETIRED_KEY = "ANTHROPIC_API_KEY"
OPENAI_KEY = "OPENAI_API_KEY"
SNAPSHOTS_KEPT = 5
SERVICE_TIMEOUT = 25 * 60
MIGRATION_TIMEOUT = 60 * 60
SNAPSHOT_TIMEOUT = 45 * 60
POLL_SECONDS = 15
JOBS_ATTEMPTS, JOBS_WAIT = 10, 12           # about two minutes, for a runner that has just started
# Where the job runner calls the API: the network's own name for it, never the public address (Phase 120).
JOB_ADDRESS = "INNGEST_SERVE_ORIGIN"

# Fields ECS returns on a task definition but refuses when registering one.
READ_ONLY_FIELDS = (
    "taskDefinitionArn", "revision", "status", "requiresAttributes", "compatibilities",
    "registeredAt", "registeredBy", "deregisteredAt",
)


class ReleaseFailed(RuntimeError):
    """The release stopped. The message says what is running now."""


def job_address(environment: list[dict]) -> Optional[str]:
    """The API's address inside the network, from the job runner's beside it."""
    runner = next((e["value"] for e in environment if e["name"] == "INNGEST_BASE_URL"), "")
    found = re.fullmatch(r"http://inngest\.([a-z0-9.-]+):8288/?", runner)
    return f"http://api.{found.group(1)}:8000" if found else None


def environment_of(task_definition: dict, container: str) -> dict[str, str]:
    for definition in task_definition.get("containerDefinitions", []):
        if definition["name"] == container:
            return {e["name"]: e["value"] for e in definition.get("environment", [])}
    return {}


def check_purchase_flags(task: dict, *, outgoing: bool = False) -> None:
    """Only the previous launch image can predate the credit-pack switch."""
    containers = [item for item in task.get("containerDefinitions", []) if item.get("name") == "api"]
    if len(containers) != 1:
        raise ReleaseFailed("Cannot verify purchases without exactly one API container.")
    api = containers[0]
    secrets = {s["name"] for s in api.get("secrets", [])}
    environment = api.get("environment", [])

    def values(name):
        return [entry.get("value") for entry in environment if entry.get("name") == name]

    subscriptions, packs = "LULIA_BILLING_ENABLED", "LULIA_CREDIT_PACKS_ENABLED"
    legacy = (outgoing and not values(packs) and values("LULIA_PRODUCT_MODE") == ["launch"]
              and "LULIA_PRODUCT_MODE" not in secrets and "STRIPE_API_KEY" not in secrets
              and not values("STRIPE_API_KEY"))
    if (api.get("environmentFiles") or secrets.intersection({subscriptions, packs})
            or values(subscriptions) != ["0"] or (values(packs) != ["0"] and not legacy)):
        raise ReleaseFailed("Cannot confirm that subscription and credit-pack purchases are disabled.")


def check_model_overrides(api: dict) -> None:
    """Require model credentials to use only the intended secret name."""
    if any(e["name"] in (OPENAI_KEY, RETIRED_KEY) for e in api.get("environment", [])):
        raise ReleaseFailed("Remove plaintext model credentials from the API template.")
    for secret in api.get("secrets", []):
        # ECS accepts parameter names as well as ARNs in the task's region.
        parameter = (secret.get("valueFrom") or "").rsplit("/", 1)[-1].split(":", 1)[0]
        if (secret["name"] == RETIRED_KEY or parameter == RETIRED_KEY
                or (parameter == OPENAI_KEY and secret["name"] != OPENAI_KEY)):
            raise ReleaseFailed("Remove retired or aliased model credentials from the API template.")


# The pinned standards image predates model_roles.py. These historic variable
# names select OpenAI IDs under LLM_PROVIDER=openai. Remove them on the next release.
STANDARDS_ROUTES = {"ANTHROPIC_ASSIGNMENT_MODEL": "gpt-6.2-astra", "ANTHROPIC_QA_MODEL": "gpt-6.2-sol"}


def is_provider_setting(name):
    return name in ("LLM_PROVIDER", "OPENAI_PLANNING_MODEL", "OPENAI_CURRICULUM_MODEL") or (
        name.startswith("ANTHROPIC_") and name.endswith("_MODEL")
    )


def release_routes(sha):
    # Strip inherited planning overrides so curriculum sequencing follows the planner.
    routes = STANDARDS_ROUTES if sha == STANDARDS else {"OPENAI_PLANNING_MODEL": "gpt-6.3-astra"}
    return {"LLM_PROVIDER": "openai", **routes}


def set_release_routes(task, sha):
    api = next(c for c in task["containerDefinitions"] if c["name"] == "api")
    api["environment"] = [
        e for e in api.get("environment", []) if not is_provider_setting(e["name"])
    ] + [{"name": name, "value": value} for name, value in release_routes(sha).items()]


def check_incoming_api(task: dict, sha: str) -> None:
    """Check both the final registration request and the definition ECS returns."""
    check_purchase_flags(task)  # also requires one API container and no environment files
    api = next(c for c in task["containerDefinitions"] if c["name"] == "api")
    check_model_overrides(api)
    routes = [(item["name"], item["value"]) for item in api["environment"] if is_provider_setting(item["name"])]
    if (sorted(routes) != sorted(release_routes(sha).items())
            or any(is_provider_setting(item["name"]) for item in api.get("secrets", []))):
        raise ReleaseFailed("The API model routing does not match the selected release.")
    role = re.fullmatch(r"arn:aws:iam::([0-9]{12}):role/.+", task.get("executionRoleArn") or "")
    if not role:
        raise ReleaseFailed("Cannot verify the API execution account.")
    expected = f"arn:aws:ssm:{REGION}:{role[1]}:parameter/lulia/prod/{OPENAI_KEY}"
    bindings = [s.get("valueFrom") for s in api.get("secrets", []) if s["name"] == OPENAI_KEY]
    if bindings != [expected]:
        raise ReleaseFailed("The API requires exactly one production OpenAI Parameter Store binding.")


def check_database_bindings(ecs) -> None:
    """Before snapshot or migration, reject pre-isolation task templates."""
    for name, role, password in (
        ("api", "lulia_runtime", "RUNTIME_DB_PASSWORD"),
        ("migrate", "lulia_migrate", "MIGRATION_DB_PASSWORD"),
        ("inngest", None, "JOB_POSTGRES_URI"),
    ):
        family = f"{NAME}-{name}"
        if name == "inngest":
            # The job runner is managed by Terraform and is not replaced by
            # this release. Check the definition actually used by its service.
            family = ecs.describe_services(cluster=NAME, services=[name])["services"][0]["taskDefinition"]
        task = ecs.describe_task_definition(taskDefinition=family)["taskDefinition"]
        container = next(c for c in task["containerDefinitions"] if c["name"] == name)
        env = environment_of(task, name)
        refs = {s["name"]: s["valueFrom"].rsplit("/", 1)[-1] for s in container.get("secrets", [])}
        field = "INNGEST_POSTGRES_URI" if name == "inngest" else "DB_PASSWORD"
        if (refs.get(field) != password or (role and env.get("DB_USER") != role)
                or (name == "api" and env.get("DB_TENANT_POLICIES") != "1")
                or (name == "migrate" and set(refs) != {"DB_PASSWORD"})
                or {"DB_PASSWORD", "INNGEST_POSTGRES_URI", "JOB_DB_PASSWORD"}.intersection(refs.values())):
            raise ReleaseFailed(f"Review database credential separation for {name} before release")


def valid_sha(sha: str) -> bool:
    return bool(re.fullmatch(r"[0-9a-f]{40}", sha or ""))


def with_image(task_definition: dict, container: str, image: str, *, picker_configured: bool = False) -> dict:
    """A copy of a task definition, ready to register, running ``image``."""
    out = {k: v for k, v in task_definition.items() if k not in READ_ONLY_FIELDS}
    out["containerDefinitions"] = [dict(c) for c in task_definition["containerDefinitions"]]
    found = False
    for definition in out["containerDefinitions"]:
        if definition["name"] == container:
            definition["image"] = image
            if container in ("api", "migrate"):
                # Terraform uses the same switches when registering a fresh task definition.
                switches = json.loads(REPORT_SHARE_CONFIG.read_text(encoding="utf-8"))
                definition["environment"] = [
                    item for item in definition.get("environment", []) if item["name"] not in switches
                ] + [{"name": name, "value": value} for name, value in switches.items()]
            if container == "api":
                # A pre-transition family may still be the latest template. Only
                # change the copy. ECS may have to restart the outgoing revision.
                for field in ("environment", "secrets"):
                    definition[field] = [e for e in definition.get(field, []) if e["name"] != RETIRED_KEY]
                check_model_overrides(definition)
            if container == "api" and (address := job_address(definition.get("environment", []))):
                definition["environment"] = [e for e in definition["environment"] if e["name"] != JOB_ADDRESS] + [
                    {"name": JOB_ADDRESS, "value": address}]
            if container == "api" and picker_configured:
                secrets = definition.get("secrets", [])
                drive_client = next((s["valueFrom"] for s in secrets if s["name"] == "GOOGLE_DRIVE_INTEGRATION_CLIENT_ID"), "")
                if not drive_client.endswith("/GOOGLE_DRIVE_INTEGRATION_CLIENT_ID"):
                    raise ReleaseFailed("The API has no Drive client Parameter Store reference for Picker.")
                prefix = drive_client.rsplit("/", 1)[0]
                definition["secrets"] = [s for s in secrets if s["name"] not in PICKER_PARAMETERS] + [
                    {"name": name, "valueFrom": f"{prefix}/{name}"} for name in PICKER_PARAMETERS
                ]
                definition["environment"] = [e for e in definition["environment"] if e["name"] not in PICKER_PARAMETERS]
            found = True
    if not found:
        raise ReleaseFailed(f"No container named {container} in {task_definition.get('family')}.")
    return out


def snapshot_name(sha: str, now: datetime) -> str:
    return f"{NAME}-predeploy-{sha[:12]}-{now.strftime('%Y%m%d%H%M%S')}"


def snapshots_to_delete(snapshots: list[dict], keep: int = SNAPSHOTS_KEPT) -> list[str]:
    """Older pre-deploy snapshots. Daily automated backups are never touched."""
    ours = [s for s in snapshots
            if s["DBSnapshotIdentifier"].startswith(f"{NAME}-predeploy-") and s.get("Status") == "available"]
    ours.sort(key=lambda s: s["SnapshotCreateTime"], reverse=True)
    return [s["DBSnapshotIdentifier"] for s in ours[keep:]]


def rollout_state(service: dict) -> str:
    """COMPLETED, FAILED or IN_PROGRESS for the service's newest deployment."""
    primary = next((d for d in service.get("deployments", []) if d.get("status") == "PRIMARY"), None)
    if primary is None:
        return "IN_PROGRESS"
    state = primary.get("rolloutState")
    if state == "FAILED":
        return "FAILED"
    if state == "COMPLETED" and primary.get("runningCount") == primary.get("desiredCount"):
        return "COMPLETED"
    return "IN_PROGRESS"


@dataclass
class Previous:
    task_definition: str
    desired: int


class Release:
    def __init__(self, ecs, rds, logs, sha: str, api_image: str, dashboard_image: str,
                 smoke: Callable[[], None], *, tell_jobs: Callable[[], None] = lambda: None, picker_configured: bool = False,
                 say: Callable[[str], None] = print,
                 sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic):
        self.ecs, self.rds, self.logs = ecs, rds, logs
        self.sha = sha
        self.images = {"api": api_image, "dashboard": dashboard_image, "migrate": api_image}
        self.smoke, self.tell_jobs = smoke, tell_jobs
        self.picker_configured = picker_configured
        self.say, self.sleep, self.clock = say, sleep, clock

    # -- reads ---------------------------------------------------------------
    def _service(self, name: str) -> dict:
        found = self.ecs.describe_services(cluster=NAME, services=[name])["services"]
        if not found:
            raise ReleaseFailed(f"Service {name} does not exist. Has Terraform been applied?")
        return found[0]

    def _register(self, family_suffix: str, container: str) -> str:
        family = f"{NAME}-{family_suffix}"
        current = self.ecs.describe_task_definition(taskDefinition=family)["taskDefinition"]
        definition = with_image(current, container, self.images[container], picker_configured=self.picker_configured)
        if container == "api":
            # Check the exact merged template before registering anything.
            set_release_routes(definition, self.sha)
            check_incoming_api(definition, self.sha)
        new = self.ecs.register_task_definition(**definition)
        arn = new["taskDefinition"]["taskDefinitionArn"]
        self.say(f"registered {arn.rsplit('/', 1)[-1]}")
        return arn

    def _check_api_service(self, expected: str, *, outgoing: bool = False) -> None:
        """Require the intended revision to be the only deployment serving traffic."""
        service = self._service("api")
        deployments = service.get("deployments", [])
        primary = [d for d in deployments if d.get("status") == "PRIMARY"]
        if (service.get("taskDefinition") != expected or len(primary) != 1
                or primary[0].get("taskDefinition") != expected or rollout_state(service) != "COMPLETED"
                or primary[0].get("runningCount") != service.get("desiredCount")
                or (not outgoing and not service.get("desiredCount"))
                or any(d.get("pendingCount") or (d.get("status") != "PRIMARY" and d.get("runningCount"))
                       for d in deployments)):
            raise ReleaseFailed("Cannot verify one stable API revision for purchase checks.")
        task = self.ecs.describe_task_definition(taskDefinition=expected)["taskDefinition"]
        if outgoing:
            check_purchase_flags(task, outgoing=True)
        else:
            check_incoming_api(task, self.sha)
        self.say(f"purchases closed on API revision {expected.rsplit('/', 1)[-1]}")

    def _has_job_address(self, task_definition: str, *, incoming: bool = False) -> bool:
        """Whether a version of the API knows its address inside the network. One that does not would hand the job
        runner the public address, where a long job is cut off."""
        found = self.ecs.describe_task_definition(taskDefinition=task_definition)["taskDefinition"]
        if incoming:
            check_incoming_api(found, self.sha)
        return bool(environment_of(found, "api").get(JOB_ADDRESS))

    # -- steps ---------------------------------------------------------------
    def snapshot(self) -> str:
        name = snapshot_name(self.sha, datetime.now(timezone.utc))
        self.say(f"snapshotting the database as {name}")
        self.rds.create_db_snapshot(DBSnapshotIdentifier=name, DBInstanceIdentifier=NAME)
        deadline = self.clock() + SNAPSHOT_TIMEOUT
        while True:
            found = self.rds.describe_db_snapshots(DBSnapshotIdentifier=name)["DBSnapshots"][0]
            if found["Status"] == "available":
                break
            if found["Status"] in ("failed", "deleted") or self.clock() > deadline:
                raise ReleaseFailed(f"The database snapshot did not finish ({found['Status']}). Nothing was changed.")
            self.sleep(POLL_SECONDS)
        snapshots = self.rds.describe_db_snapshots(DBInstanceIdentifier=NAME, SnapshotType="manual")["DBSnapshots"]
        for old in snapshots_to_delete(snapshots):
            self.rds.delete_db_snapshot(DBSnapshotIdentifier=old)
            self.say(f"removed old snapshot {old}")
        return name

    def migrate(self, task_definition: str, network: dict) -> None:
        self.say("running database migrations")
        started = self.ecs.run_task(
            cluster=NAME, taskDefinition=task_definition, launchType="FARGATE", count=1,
            networkConfiguration=network, startedBy=f"release-{self.sha[:12]}",
        )
        if not started.get("tasks"):
            raise ReleaseFailed(f"The migration task did not start: {started.get('failures')}. Nothing was changed.")
        task_arn = started["tasks"][0]["taskArn"]
        deadline = self.clock() + MIGRATION_TIMEOUT
        while True:
            task = self.ecs.describe_tasks(cluster=NAME, tasks=[task_arn])["tasks"][0]
            if task["lastStatus"] == "STOPPED":
                break
            if self.clock() > deadline:
                raise ReleaseFailed("Migrations ran past the time limit. No service was updated.")
            self.sleep(POLL_SECONDS)
        self._print_migration_log(task_arn)
        code = next((c.get("exitCode") for c in task["containers"] if c["name"] == "migrate"), None)
        if code != 0:
            raise ReleaseFailed(f"Migrations failed (exit {code}: {task.get('stoppedReason')}). No service was updated.")
        self.say("migrations finished")

    def _print_migration_log(self, task_arn: str) -> None:
        try:
            stream = f"migrate/migrate/{task_arn.rsplit('/', 1)[-1]}"
            events = self.logs.get_log_events(logGroupName=f"/ecs/{NAME}/migrate", logStreamName=stream, limit=40)
            # This workflow is public. Never echo database errors, SQL or row
            # contents from CloudWatch to the release log.
            self.say(f"migration diagnostic events in private logs: {len(events['events'])}")
        except Exception:  # noqa: BLE001 - a missing log never decides a release
            self.say("migration diagnostics unavailable")

    def _wait_stable(self, name: str) -> None:
        deadline = self.clock() + SERVICE_TIMEOUT
        while True:
            state = rollout_state(self._service(name))
            if state == "COMPLETED":
                self.say(f"{name} is healthy")
                return
            if state == "FAILED":
                raise ReleaseFailed(f"{name} failed its rollout, and ECS returned it to the previous version.")
            if self.clock() > deadline:
                raise ReleaseFailed(f"{name} did not become healthy in time.")
            self.sleep(POLL_SECONDS)

    def _roll_back(self, name: str, previous: Previous) -> None:
        self.say(f"rolling {name} back to {previous.task_definition.rsplit('/', 1)[-1]}")
        self.ecs.update_service(cluster=NAME, service=name, taskDefinition=previous.task_definition,
                                desiredCount=previous.desired)
        if previous.desired:
            self._wait_stable(name)
            if name == "api":
                self._check_api_service(previous.task_definition, outgoing=True)

    def _tell_jobs_again(self, previous: Previous) -> None:
        """After a rollback, the previous version's jobs. Never decides anything: the services are already back."""
        try:
            if not previous.desired or not self._has_job_address(previous.task_definition):
                self.say("the job runner keeps the new list of jobs; the previous version cannot send its own")
                return
            self.tell_jobs()
            self.say("the job runner has the previous version's jobs")
        except Exception as exc:  # noqa: BLE001
            self.say(f"could not tell the job runner the previous version's jobs: {exc}")

    def prepare(self) -> None:
        """First release only: put the new image in the migration task and stop, so the seed can run."""
        self._service("api")
        self._register("migrate", "migrate")
        self.say("image ready. Load the seed, then run Deploy again without 'prepare only'.")

    def run(self) -> None:
        before = {}
        for name in ROLLOUT:
            service = self._service(name)
            before[name] = Previous(service["taskDefinition"], int(service.get("desiredCount") or 0))
        network = self._service("api")["networkConfiguration"]

        self._check_api_service(before["api"].task_definition, outgoing=True)
        targets = {name: self._register(name, name) for name in ROLLOUT}
        if not self._has_job_address(targets["api"], incoming=True):
            raise ReleaseFailed("The API does not know the job runner's address (INNGEST_BASE_URL). Nothing was changed.")
        migration = self._register("migrate", "migrate")
        snapshot = self.snapshot()
        self.migrate(migration, network)

        changed: list[str] = []
        told = False
        try:
            for name in ROLLOUT:
                self.say(f"rolling out {name}")
                changed.append(name)
                self.ecs.update_service(cluster=NAME, service=name, taskDefinition=targets[name],
                                        desiredCount=max(before[name].desired, 1))
                self._wait_stable(name)
                if name == "api":
                    self._check_api_service(targets["api"])
            job_runner = self._service("inngest")
            if not job_runner.get("desiredCount"):
                self.ecs.update_service(cluster=NAME, service="inngest", desiredCount=1)
                self._wait_stable("inngest")
            # The runner learns its jobs only when it starts, so a release tells it (Phase 120). A job it was never
            # told about waits forever: the first three weeks of releases left one shipped job unrun.
            self.say("telling the job runner this version's jobs")
            told = True
            self.tell_jobs()
            self.say("running the smoke test")
            self.smoke()
            self._check_api_service(targets["api"])
        except Exception as exc:
            self.say(f"release failed: {exc}")
            rollback_failed = False
            for name in reversed(changed):
                try:
                    self._roll_back(name, before[name])
                except Exception as back:  # noqa: BLE001 - keep trying the other service
                    rollback_failed = True
                    self.say(f"could not roll {name} back: {back}")
            if told and not rollback_failed:
                self._tell_jobs_again(before["api"])
            if rollback_failed:
                raise ReleaseFailed(f"Rollback unverified. Keep traffic closed. Database snapshot: {snapshot}.") from exc
            raise ReleaseFailed(f"{exc} Services were rolled back. Database snapshot: {snapshot}.") from exc
        self.say(f"released {self.sha[:12]}")


def tell_job_runner(api_url: str, *, put: Optional[Callable] = None, attempts: int = JOBS_ATTEMPTS, wait: float = JOBS_WAIT,
                    sleep: Callable[[float], None] = time.sleep, say: Callable[[str], None] = print) -> None:
    """Have the API send the job runner its list of jobs. The runner answers through the API, so a 200 means it has them."""
    import httpx

    put = put or httpx.put
    said = ""
    for attempt in range(1, attempts + 1):
        try:
            answer = put(f"{api_url}/api/inngest", timeout=60)
            body = answer.json()
            if answer.status_code == 200 and isinstance(body, dict) and body.get("ok") is True:
                say("the job runner has them" + ("" if body.get("modified") else ", unchanged"))
                return
            said = f"{answer.status_code}: {str(body)[:200]}"
        except (httpx.HTTPError, ValueError) as exc:
            said = f"{type(exc).__name__}: {str(exc)[:200]}"
        if attempt < attempts:
            say(f"  not yet ({said}); trying again")
            sleep(wait)
    raise ReleaseFailed(f"The job runner did not take this version's jobs ({said}).")


def smoke_settings(ssm) -> dict[str, str]:
    """Read and validate the synthetic account before any release changes."""
    settings = {}
    for name in ("SMOKE_EMAIL", "SMOKE_ASSIGNMENT_ID", "SMOKE_PASSWORD",
                 "SMOKE2_EMAIL", "SMOKE2_ASSIGNMENT_ID", "SMOKE2_PASSWORD"):
        try:
            value = ssm.get_parameter(Name=f"/lulia/prod/{name}", WithDecryption=True)["Parameter"]["Value"]
        except Exception as exc:
            raise ReleaseFailed(f"Missing synthetic smoke account setting {name}") from exc
        if not isinstance(value, str) or value.strip().lower() in {"", "unset"}:
            raise ReleaseFailed(f"Empty synthetic smoke account setting {name}")
        settings[name] = value
    return settings


def run_smoke(settings: dict[str, str], site_url: str, api_url: str, files_url: str) -> None:
    """Pass the preflight values to the child process without logging them."""
    env = {**os.environ, **settings}
    script = Path(__file__).with_name("smoke.py")
    subprocess.run([sys.executable, str(script), "--site", site_url, "--api", api_url, "--files", files_url],
                   check=True, env=env)
    subprocess.run([sys.executable, "-m", "scripts.verify_isolation_smoke",
                    "--site", site_url, "--api", api_url], cwd=script.parents[2], check=True, env=env)


def main() -> int:
    import boto3

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sha", required=True)
    parser.add_argument("--registry", required=True, help="the account's ECR registry host")
    parser.add_argument("--site", default="https://preview.lulialessonlab.com")
    parser.add_argument("--api", default="https://api.lulialessonlab.com")
    parser.add_argument("--files", default="https://files.lulialessonlab.com")
    parser.add_argument("--prepare-only", action="store_true", help="first release: stop before the database")
    args = parser.parse_args()
    if not valid_sha(args.sha):
        print("--sha must be a full commit id", file=sys.stderr)
        return 2

    session = boto3.Session(region_name=REGION)
    ssm = session.client("ssm")
    settings = {}
    release = Release(
        session.client("ecs"), session.client("rds"), session.client("logs"), args.sha,
        f"{args.registry}/lulia-api:{args.sha}", f"{args.registry}/lulia-dashboard:{args.sha}",
        lambda: run_smoke(settings, args.site, args.api, args.files),
        tell_jobs=lambda: tell_job_runner(args.api),
        picker_configured=os.environ.get("DRIVE_PICKER_CONFIGURED") == "true",
    )
    try:
        if not args.prepare_only:
            settings = smoke_settings(ssm)
            check_database_bindings(release.ecs)
        release.prepare() if args.prepare_only else release.run()
    except ReleaseFailed as exc:
        print(f"RELEASE FAILED: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
