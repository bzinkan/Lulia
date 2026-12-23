"""The release script stops before touching anything if it can, and rolls back if it cannot."""
from __future__ import annotations

import copy
import importlib.util
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / "infra").exists():
    pytest.skip("infra/ is not in this image", allow_module_level=True)


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "infra" / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


deploy = _load("deploy")
smoke = _load("smoke")
push_secrets = _load("push_secrets")
SHA = "a" * 40
PARAMETERS = "arn:aws:ssm:us-east-1:123456789012:parameter/lulia/prod/"
OPENAI = {"name": "OPENAI_API_KEY", "valueFrom": PARAMETERS + "OPENAI_API_KEY"}
LEGACY = {"name": "ANTHROPIC_API_KEY", "valueFrom": PARAMETERS + "ANTHROPIC_API_KEY"}


class FakeEcs:
    def __init__(self, *, migrate_exit=0, fail_service=None, first_release=False, runner="http://inngest.lulia.internal:8288",
                 old_has_address=True):
        self.migrate_exit, self.fail_service = migrate_exit, fail_service
        self.runner, self.old_has_address = runner, old_has_address
        self.updates, self.registered, self.ran = [], [], []
        self.api_secrets = [OPENAI.copy()]
        self.previous_api_secrets = [OPENAI.copy(), LEGACY.copy()]
        desired = 0 if first_release else 1
        self.services = {
            name: {"serviceName": name, "taskDefinition": f"arn:td/lulia-prod-{name}:7", "desiredCount": desired,
                   "networkConfiguration": {"awsvpcConfiguration": {"subnets": ["s"], "securityGroups": ["g"]}},
                   "deployments": [{"status": "PRIMARY", "taskDefinition": f"arn:td/lulia-prod-{name}:7",
                                    "rolloutState": "COMPLETED", "runningCount": desired,
                                    "desiredCount": desired}]}
            for name in ("api", "dashboard", "inngest")
        }

    def describe_services(self, cluster, services):
        return {"services": [self.services[services[0]]]}

    def describe_task_definition(self, taskDefinition):
        new = next((d for d in self.registered if taskDefinition == f"arn:td/{d['family']}:8"), None)
        if new:
            return {"taskDefinition": new}
        container = taskDefinition.rsplit("-", 1)[-1].split(":")[0]
        environment = [{"name": "INNGEST_BASE_URL", "value": self.runner}] if container == "api" and self.runner else []
        secrets = []
        if container == "api":
            secrets = self.api_secrets if taskDefinition == "lulia-prod-api" else self.previous_api_secrets
            environment.extend([{"name": "LULIA_BILLING_ENABLED", "value": "0"},
                                {"name": "LULIA_CREDIT_PACKS_ENABLED", "value": "0"}])
        if container == "api" and self.old_has_address:
            environment.append({"name": deploy.JOB_ADDRESS, "value": "http://api.lulia.internal:8000"})
        return {"taskDefinition": {
            "family": taskDefinition, "taskDefinitionArn": "arn:old", "revision": 7, "status": "ACTIVE",
            "requiresAttributes": [], "compatibilities": ["FARGATE"], "registeredAt": "x", "registeredBy": "y",
            "executionRoleArn": "arn:aws:iam::123456789012:role/lulia-prod-execution",
            "cpu": "1024", "containerDefinitions": [{
                "name": container, "image": "old", "environment": environment, "secrets": secrets,
            }],
        }}

    def register_task_definition(self, **definition):
        self.registered.append(definition)
        return {"taskDefinition": {"taskDefinitionArn": f"arn:td/{definition['family']}:8"}}

    def run_task(self, **kwargs):
        self.ran.append(kwargs)
        return {"tasks": [{"taskArn": "arn:task/lulia-prod/t1"}]}

    def describe_tasks(self, cluster, tasks):
        return {"tasks": [{"lastStatus": "STOPPED", "stoppedReason": "done",
                           "containers": [{"name": "migrate", "exitCode": self.migrate_exit}]}]}

    def update_service(self, cluster, service, desiredCount=None, taskDefinition=None):
        self.updates.append((service, taskDefinition, desiredCount))
        state = "FAILED" if service == self.fail_service and taskDefinition and taskDefinition.endswith(":8") else "COMPLETED"
        target = self.services[service]
        if taskDefinition:
            target["taskDefinition"] = taskDefinition
        target["desiredCount"] = desiredCount if desiredCount is not None else target["desiredCount"]
        target["deployments"] = [{"status": "PRIMARY", "rolloutState": state, "runningCount": target["desiredCount"],
                                  "taskDefinition": target["taskDefinition"],
                                  "desiredCount": target["desiredCount"]}]


class FakeRds:
    def __init__(self):
        self.created, self.deleted = [], []

    def create_db_snapshot(self, DBSnapshotIdentifier, DBInstanceIdentifier):
        self.created.append(DBSnapshotIdentifier)

    def describe_db_snapshots(self, **kwargs):
        return {"DBSnapshots": [{"DBSnapshotIdentifier": self.created[-1], "Status": "available",
                                 "SnapshotCreateTime": datetime.now(timezone.utc)}]}

    def delete_db_snapshot(self, DBSnapshotIdentifier):
        self.deleted.append(DBSnapshotIdentifier)


class FakeLogs:
    def get_log_events(self, **kwargs):
        return {"events": [{"message": "migration step finished"}]}


def release(ecs, smoke=lambda: None, tell_jobs=lambda: None, say=lambda _: None):
    return deploy.Release(ecs, FakeRds(), FakeLogs(), SHA, f"r/lulia-api:{SHA}", f"r/lulia-dashboard:{SHA}", smoke,
                          tell_jobs=tell_jobs, say=say, sleep=lambda _: None)


def test_a_good_release_runs_in_order():
    ecs, events = FakeEcs(), []
    run = release(ecs, smoke=lambda: events.append(list(ecs.updates)))
    run.run()
    assert run.rds.created and run.rds.created[0].startswith(f"lulia-prod-predeploy-{SHA[:12]}-")
    assert len(ecs.ran) == 1 and ecs.ran[0]["taskDefinition"] == "arn:td/lulia-prod-migrate:8"
    assert [u[0] for u in ecs.updates] == ["api", "dashboard"]
    assert events == [ecs.updates]                                     # smoke ran after both were live


def test_new_definitions_carry_only_what_ecs_accepts():
    ecs = FakeEcs()
    release(ecs).run()
    for definition in ecs.registered:
        assert not set(definition) & set(deploy.READ_ONLY_FIELDS)
    images = {d["containerDefinitions"][0]["name"]: d["containerDefinitions"][0]["image"] for d in ecs.registered}
    assert images == {"api": f"r/lulia-api:{SHA}", "dashboard": f"r/lulia-dashboard:{SHA}", "migrate": f"r/lulia-api:{SHA}"}


@pytest.mark.parametrize("legacy", [False, True])
@pytest.mark.parametrize("first_release", [False, True])
def test_new_api_drops_retired_credentials_without_touching_the_template(legacy, first_release):
    ecs = FakeEcs(first_release=first_release)
    if legacy:
        ecs.api_secrets.append(LEGACY.copy())
    unrelated = {"name": "OTHER_KEY", "valueFrom": PARAMETERS + "OTHER_KEY"}
    ecs.api_secrets.append(unrelated)
    template = ecs.describe_task_definition("lulia-prod-api")["taskDefinition"]
    api = template["containerDefinitions"][0]
    if legacy:
        api["environment"].append({"name": "ANTHROPIC_API_KEY", "value": "legacy-fixture"})
    api["environment"].append({"name": "OTHER_SETTING", "value": "keep"})
    original = copy.deepcopy(template)
    new = deploy.with_image(template, "api", "new")
    assert template == original
    assert new["containerDefinitions"][0]["secrets"] == [OPENAI, unrelated]
    assert "ANTHROPIC_API_KEY" not in deploy.environment_of(new, "api")
    assert deploy.environment_of(new, "api")["OTHER_SETTING"] == "keep"
    release(ecs).run()
    assert ecs.registered[0]["containerDefinitions"][0]["secrets"] == [OPENAI, unrelated]


@pytest.mark.parametrize("defect", [
    "missing", "duplicate", "duplicate_alias", "plaintext", "retired_alias", "short_alias", "retired_as_openai",
    "wrong_account", "wrong_region", "wrong_path", "missing_role",
])
def test_ambiguous_model_credentials_stop_before_registration_and_snapshot(monkeypatch, defect):
    ecs = FakeEcs(first_release=True)
    describe = ecs.describe_task_definition

    def change(taskDefinition):
        response = describe(taskDefinition)
        if taskDefinition == "lulia-prod-api":
            task = response["taskDefinition"]
            api = task["containerDefinitions"][0]
            if defect == "missing":
                api["secrets"] = []
            elif defect == "duplicate":
                api["secrets"].append(OPENAI.copy())
            elif defect == "duplicate_alias":
                api["secrets"].append(dict(OPENAI, name="ALSO_OPENAI"))
            elif defect == "plaintext":
                api["environment"].append({"name": "OPENAI_API_KEY", "value": "never-print-this"})
            elif defect in ("retired_alias", "short_alias"):
                ref = LEGACY["valueFrom"] if defect == "retired_alias" else "/lulia/prod/ANTHROPIC_API_KEY"
                api["secrets"].append({"name": "OTHER_KEY", "valueFrom": ref})
            elif defect == "missing_role":
                task.pop("executionRoleArn")
            else:
                api["secrets"][0]["valueFrom"] = {
                    "retired_as_openai": LEGACY["valueFrom"],
                    "wrong_account": OPENAI["valueFrom"].replace("123456789012", "111111111111"),
                    "wrong_region": OPENAI["valueFrom"].replace("us-east-1", "us-west-2"),
                    "wrong_path": OPENAI["valueFrom"].replace("/prod/", "/development/"),
                }[defect]
        return response

    monkeypatch.setattr(ecs, "describe_task_definition", change)
    run = release(ecs)
    with pytest.raises(deploy.ReleaseFailed, match="API") as error:
        run.run()
    assert "never-print-this" not in str(error.value)
    assert not (ecs.registered or ecs.ran or ecs.updates or run.rds.created)


def test_model_key_is_rechecked_on_the_registered_revision_before_snapshot(monkeypatch):
    ecs = FakeEcs()
    describe = ecs.describe_task_definition

    def change(taskDefinition):
        response = describe(taskDefinition)
        if taskDefinition.endswith("api:8"):
            response["taskDefinition"]["containerDefinitions"][0]["secrets"].append(LEGACY)
        return response

    monkeypatch.setattr(ecs, "describe_task_definition", change)
    run = release(ecs)
    with pytest.raises(deploy.ReleaseFailed, match="API"):
        run.run()
    assert ecs.registered and not (ecs.ran or ecs.updates or run.rds.created)


def test_a_failed_migration_changes_no_service():
    ecs = FakeEcs(migrate_exit=1)
    with pytest.raises(deploy.ReleaseFailed, match="Migrations failed"):
        release(ecs).run()
    assert ecs.updates == []


def test_release_applies_report_switches_and_preserves_other_live_configuration():
    config = json.loads(deploy.REPORT_SHARE_CONFIG.read_text(encoding="utf-8"))
    assert set(config) == {"LULIA_REPORT_SHARE_PROVIDERS", "LULIA_REPORT_SHARE_MODES",
                           "LULIA_REPORT_SHARE_EXTENSION_IDS", "LULIA_BROWSER_ASSISTANT_ENABLED",
                           "LULIA_OPTIONC_PILOT_ACCOUNT_SHA256", "LULIA_READER_SCORE_TABLE_MODE", "LULIA_CREATE_VIDEO",
                           "LULIA_READER_SOURCES", "LULIA_READER_GRADE_SUPPORT", "LULIA_READER_GRADE_FILL", "LULIA_WRITING_FEEDBACK"}
    assert config["LULIA_CREATE_VIDEO"] == "public"
    assert config["LULIA_BROWSER_ASSISTANT_ENABLED"] == "pilot"
    assert config["LULIA_READER_SCORE_TABLE_MODE"] == "public"
    assert config["LULIA_READER_SOURCES"] == "public"
    assert config["LULIA_WRITING_FEEDBACK"] == "pilot"
    assert config["LULIA_READER_GRADE_SUPPORT"] == "on"
    assert config["LULIA_READER_GRADE_FILL"] == "on"
    assert config["LULIA_OPTIONC_PILOT_ACCOUNT_SHA256"] == "b1c9f41698db1086916d87cf6a33306f773bd3b990277786851cc93716dc756d"
    google = {"name": "GOOGLE_DRIVE_ENABLED", "value": "1"}
    stale = [{"name": "LULIA_CREATE_VIDEO", "value": "off"},
             {"name": "LULIA_REPORT_SHARE_PROVIDERS", "value": ""},
             {"name": "LULIA_READER_SCORE_TABLE_MODE", "value": "pilot"},
             {"name": "LULIA_READER_SOURCES", "value": "off"},
             {"name": "LULIA_READER_GRADE_SUPPORT", "value": "off"},
             {"name": "LULIA_READER_GRADE_FILL", "value": "off"}]
    secret = {"name": "DB_PASSWORD", "valueFrom": "example-parameter-reference"}
    for name in ("api", "migrate", "dashboard"):
        original = {"containerDefinitions": [{"name": name, "environment": [google, *stale], "secrets": [secret]}]}
        result = deploy.with_image(original, name, "new")["containerDefinitions"][0]
        expected = [google, *stale] if name == "dashboard" else [
            google, *({"name": key, "value": value} for key, value in config.items())
        ]
        assert result["environment"] == expected
        assert result["secrets"] == [secret]
        assert original["containerDefinitions"][0]["environment"] == [google, *stale]


def test_picker_references_only_join_the_api_after_provisioning():
    prefix = "arn:aws:ssm:us-east-1:123456789012:parameter/lulia/prod/"
    drive = {"name": "GOOGLE_DRIVE_INTEGRATION_CLIENT_ID", "valueFrom": prefix + "GOOGLE_DRIVE_INTEGRATION_CLIENT_ID"}
    key = "GOOGLE_DRIVE_PICKER_DEVELOPER_KEY"
    app = "GOOGLE_DRIVE_PICKER_APP_ID"
    for name in ("api", "migrate", "dashboard"):
        original = {"containerDefinitions": [{"name": name, "secrets": [drive], "environment": []}]}
        unchanged = deploy.with_image(original, name, "new")["containerDefinitions"][0]
        assert unchanged["secrets"] == [drive]
        updated = deploy.with_image(original, name, "new", picker_configured=True)
        definition = updated["containerDefinitions"][0]
        if name == "api":
            assert definition["secrets"] == [drive, {"name": key, "valueFrom": prefix + key},
                                             {"name": app, "valueFrom": prefix + app}]
        else:
            assert definition["secrets"] == [drive]
        assert deploy.with_image(updated, name, "newer", picker_configured=True)["containerDefinitions"][0]["secrets"] == definition["secrets"]
        assert original["containerDefinitions"][0]["secrets"] == [drive]


def test_a_failed_rollout_returns_what_was_changed():
    ecs = FakeEcs(fail_service="dashboard")
    ecs.api_secrets.append(LEGACY.copy())
    with pytest.raises(deploy.ReleaseFailed, match="rolled back"):
        release(ecs).run()
    assert ecs.updates[-2:] == [("dashboard", "arn:td/lulia-prod-dashboard:7", 1), ("api", "arn:td/lulia-prod-api:7", 1)]
    assert ecs.previous_api_secrets == [OPENAI, LEGACY]
    assert ecs.registered[0]["containerDefinitions"][0]["secrets"] == [OPENAI]


def test_a_failed_smoke_test_rolls_both_back():
    ecs = FakeEcs()

    def bad():
        raise RuntimeError("smoke failed")
    with pytest.raises(deploy.ReleaseFailed, match="Database snapshot"):
        release(ecs, smoke=bad).run()
    assert ecs.services["api"]["taskDefinition"].endswith(":7") and ecs.services["dashboard"]["taskDefinition"].endswith(":7")


def test_the_first_release_starts_everything_and_a_failed_one_goes_back_to_zero():
    ecs = FakeEcs(first_release=True)
    release(ecs).run()
    assert ("inngest", None, 1) in ecs.updates and ecs.services["api"]["desiredCount"] == 1
    ecs = FakeEcs(first_release=True)

    def bad():
        raise RuntimeError("smoke failed")
    with pytest.raises(deploy.ReleaseFailed):
        release(ecs, smoke=bad).run()
    assert ecs.services["api"]["desiredCount"] == 0 and ecs.services["dashboard"]["desiredCount"] == 0


def test_a_release_tells_the_job_runner_its_jobs_once_everything_is_live():
    """The runner learns its jobs only when it starts. A release that did not tell it left a shipped job unrun for a week."""
    ecs, order = FakeEcs(), []
    release(ecs, smoke=lambda: order.append("smoke"), tell_jobs=lambda: order.append([u[0] for u in ecs.updates])).run()
    assert order == [["api", "dashboard"], "smoke"]                    # after the rollout, before the smoke test, and no restart
    first = FakeEcs(first_release=True)
    release(first, tell_jobs=lambda: order.append([u[0] for u in first.updates])).run()
    assert order[-1] == ["api", "dashboard", "inngest"]               # a runner that is off is started, then told


def test_the_api_gives_the_runner_its_address_inside_the_network():
    ecs = FakeEcs(old_has_address=False)
    release(ecs).run()
    environments = {d["containerDefinitions"][0]["name"]: deploy.environment_of(d, d["containerDefinitions"][0]["name"]) for d in ecs.registered}
    assert environments["api"][deploy.JOB_ADDRESS] == "http://api.lulia.internal:8000"
    assert deploy.JOB_ADDRESS not in environments["dashboard"] and deploy.JOB_ADDRESS not in environments["migrate"]
    for wrong in ("", "http://localhost:8288", "https://evil.example/inngest.lulia.internal:8288"):
        assert deploy.job_address([{"name": "INNGEST_BASE_URL", "value": wrong}]) is None
    terraform = (ROOT / "infra" / "terraform" / "ecs.tf").read_text(encoding="utf-8")
    origin = re.search(deploy.JOB_ADDRESS + r'\s*=\s*"([^"]+)"', terraform).group(1)
    assert f'"--sdk-url", "{origin}/api/inngest"' in terraform         # the address the runner is started with


def test_job_runner_does_not_log_work_orders_at_info_level():
    terraform = (ROOT / "infra" / "terraform" / "ecs.tf").read_text(encoding="utf-8")
    runner = terraform.split('resource "aws_ecs_task_definition" "inngest" {', 1)[1].split("\n}", 1)[0]
    assert re.search(r'environment\s*=\s*\[\s*\{\s*name\s*=\s*"LOG_LEVEL",\s*value\s*=\s*"WARN"', runner)


def test_a_release_with_no_address_for_its_jobs_changes_nothing():
    ecs = FakeEcs(runner="", old_has_address=False)
    run = release(ecs)
    with pytest.raises(deploy.ReleaseFailed, match="Nothing was changed"):
        run.run()
    assert ecs.updates == [] and run.rds.created == []


def test_a_runner_that_will_not_take_the_jobs_fails_the_release():
    ecs, tried = FakeEcs(), []

    def refuse():
        tried.append(ecs.services["api"]["taskDefinition"][-2:])
        if len(tried) == 1:
            raise deploy.ReleaseFailed("The job runner did not take this version's jobs (500).")
    with pytest.raises(deploy.ReleaseFailed, match="did not take"):
        release(ecs, smoke=lambda: pytest.fail("the smoke test ran"), tell_jobs=refuse).run()
    assert ecs.services["api"]["taskDefinition"].endswith(":7") and tried == [":8", ":7"]          # told again by the version put back


@pytest.mark.parametrize("ecs, told", [(FakeEcs(), [":8", ":7"]), (FakeEcs(old_has_address=False), [":8"]), (FakeEcs(first_release=True), [":8"])])
def test_a_rolled_back_release_puts_the_old_jobs_back_when_that_version_can_send_them(ecs, told):
    seen = []

    def bad():
        raise RuntimeError("smoke failed")
    with pytest.raises(deploy.ReleaseFailed, match="smoke failed"):
        release(ecs, smoke=bad, tell_jobs=lambda: seen.append(ecs.services["api"]["taskDefinition"][-2:])).run()
    assert seen == told


def test_a_failure_before_the_jobs_were_told_leaves_the_runner_alone():
    ecs, seen = FakeEcs(fail_service="dashboard"), []
    with pytest.raises(deploy.ReleaseFailed):
        release(ecs, tell_jobs=lambda: seen.append(1)).run()
    assert seen == []


class Answer:
    def __init__(self, status, body):
        self.status_code, self.body = status, body

    def json(self):
        if isinstance(self.body, Exception):
            raise self.body
        return self.body


def test_the_runner_is_asked_until_it_has_the_jobs_and_never_for_ever():
    import httpx
    answers = [Answer(500, {"code": "unknown", "message": "Name or service not known"}), httpx.ConnectError("no"), Answer(200, ValueError("not json")),
               Answer(200, {"ok": True, "modified": True})]
    asked, waits, said = [], [], []

    def put(url, timeout):
        asked.append(url)
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer
    deploy.tell_job_runner("https://api.example", put=put, sleep=waits.append, say=said.append)
    assert asked == ["https://api.example/api/inngest"] * 4 and len(waits) == 3 and said[-1] == "the job runner has them"
    for reply in (Answer(500, {"message": "down"}), Answer(200, {"ok": False}), Answer(200, [])):
        with pytest.raises(deploy.ReleaseFailed, match="did not take"):
            deploy.tell_job_runner("https://api.example", put=lambda url, timeout, r=reply: r, attempts=3, sleep=lambda _: None, say=lambda _: None)


def test_only_old_predeploy_snapshots_are_removed():
    now = datetime(2026, 11, 22, tzinfo=timezone.utc)
    snapshots = [{"DBSnapshotIdentifier": f"lulia-prod-predeploy-{i}", "Status": "available",
                  "SnapshotCreateTime": now - timedelta(days=i)} for i in range(7)]
    snapshots += [{"DBSnapshotIdentifier": "lulia-prod-keep-me", "Status": "available",
                   "SnapshotCreateTime": now - timedelta(days=99)},
                  {"DBSnapshotIdentifier": "lulia-prod-predeploy-busy", "Status": "creating",
                   "SnapshotCreateTime": now - timedelta(days=99)}]
    assert deploy.snapshots_to_delete(snapshots, keep=5) == ["lulia-prod-predeploy-5", "lulia-prod-predeploy-6"]


@pytest.mark.parametrize("deployments, state", [
    ([{"status": "PRIMARY", "rolloutState": "COMPLETED", "runningCount": 1, "desiredCount": 1}], "COMPLETED"),
    ([{"status": "PRIMARY", "rolloutState": "COMPLETED", "runningCount": 0, "desiredCount": 1}], "IN_PROGRESS"),
    ([{"status": "PRIMARY", "rolloutState": "IN_PROGRESS", "runningCount": 1, "desiredCount": 1}], "IN_PROGRESS"),
    ([{"status": "PRIMARY", "rolloutState": "FAILED", "runningCount": 0, "desiredCount": 1}], "FAILED"),
    ([], "IN_PROGRESS"),
])
def test_rollout_state(deployments, state):
    assert deploy.rollout_state({"deployments": deployments}) == state


def test_only_a_full_commit_id_can_be_released():
    assert deploy.valid_sha(SHA)
    for bad in ("", "abc123", "A" * 40, SHA + "0", "latest"):
        assert not deploy.valid_sha(bad)


def test_placeholders_are_never_sent_as_secrets(tmp_path):
    env = tmp_path / ".env"
    env.write_text('OPENAI_API_KEY="sk-real"\nANTHROPIC_API_KEY=your-anthropic-api-key\n# GOOGLE_GEMINI_API_KEY=x\n', encoding="utf-8")
    wanted, missing = push_secrets.plan(push_secrets.read_env_files(env), "Teacher@Example.com")
    assert wanted["OPENAI_API_KEY"] == "sk-real" and wanted["SIGNUP_ALLOWED_EMAILS"] == "teacher@example.com"
    assert set(missing) == {"GOOGLE_GEMINI_API_KEY"}


def test_release_requires_database_role_separation_before_migration():
    def task(name, role, password):
        return {"containerDefinitions": [{
            "name": name,
            "environment": [{"name": "DB_USER", "value": role}, {"name": "DB_TENANT_POLICIES", "value": "1"}],
            "secrets": [{"name": "INNGEST_POSTGRES_URI" if name == "inngest" else "DB_PASSWORD",
                         "valueFrom": "/lulia/prod/" + password}],
        }]}

    class Definitions:
        def describe_services(self, **kwargs):
            return {"services": [{"taskDefinition": "running-jobs"}]}

        def describe_task_definition(self, taskDefinition):
            return {"taskDefinition": templates[taskDefinition]}

    templates = {
        "lulia-prod-api": task("api", "lulia_runtime", "RUNTIME_DB_PASSWORD"),
        "lulia-prod-migrate": task("migrate", "lulia_migrate", "MIGRATION_DB_PASSWORD"),
        "running-jobs": task("inngest", "", "JOB_POSTGRES_URI"),
    }
    deploy.check_database_bindings(Definitions())
    for template in templates.values():
        secret = template["containerDefinitions"][0]["secrets"][0]
        current = secret["valueFrom"]
        secret["valueFrom"] = "/lulia/prod/DB_PASSWORD"
        with pytest.raises(deploy.ReleaseFailed):
            deploy.check_database_bindings(Definitions())
        secret["valueFrom"] = current


@pytest.mark.parametrize("name", ["LULIA_BILLING_ENABLED", "LULIA_CREDIT_PACKS_ENABLED"])
@pytest.mark.parametrize("defect", ["missing", "enabled", "duplicate", "secret", "file"])
def test_incoming_purchase_switches_must_be_explicit_and_unambiguous(monkeypatch, name, defect):
    ecs = FakeEcs()
    describe = ecs.describe_task_definition

    def change(taskDefinition):
        response = describe(taskDefinition)
        if taskDefinition == "lulia-prod-api":
            api = response["taskDefinition"]["containerDefinitions"][0]
            switch = next(item for item in api["environment"] if item["name"] == name)
            if defect == "missing":
                api["environment"].remove(switch)
            elif defect == "enabled":
                switch["value"] = "1"
            elif defect == "duplicate":
                api["environment"].append(switch)
            elif defect == "secret":
                api["secrets"] = [{"name": name, "valueFrom": "unexpected"}]
            else:
                api["environmentFiles"] = [{"type": "s3", "value": "unexpected"}]
        return response

    monkeypatch.setattr(ecs, "describe_task_definition", change)
    run = release(ecs)
    with pytest.raises(deploy.ReleaseFailed, match="purchases"):
        run.run()
    assert not (ecs.registered or ecs.ran or ecs.updates or run.rds.created)


def test_legacy_launch_exception_is_outgoing_only_and_cannot_use_stripe():
    mode = {"name": "LULIA_PRODUCT_MODE", "value": "launch"}
    billing = {"name": "LULIA_BILLING_ENABLED", "value": "0"}
    api = {"name": "api", "environment": [mode, billing]}
    previous = {"containerDefinitions": [api]}
    deploy.check_purchase_flags(previous, outgoing=True)
    with pytest.raises(deploy.ReleaseFailed):
        deploy.check_purchase_flags(previous)
    for change in (
        {"environment": [billing]},
        {"environment": [billing, dict(mode, value="full")]},
        {"environment": [mode, dict(billing, value="1")]},
        {"environment": [mode, billing, {"name": "STRIPE_API_KEY", "value": "fixture"}]},
        {"secrets": [{"name": "STRIPE_API_KEY", "valueFrom": "fixture"}]},
        {"secrets": [{"name": "LULIA_CREDIT_PACKS_ENABLED", "valueFrom": "fixture"}]},
    ):
        with pytest.raises(deploy.ReleaseFailed):
            deploy.check_purchase_flags({"containerDefinitions": [{**api, **change}]}, outgoing=True)


def test_mixed_api_revisions_cannot_pass_before_or_after_rollout():
    def split(ecs):
        ecs.services["api"]["deployments"].append(
            {"status": "ACTIVE", "taskDefinition": "other", "runningCount": 1})

    ecs = FakeEcs()
    split(ecs)
    with pytest.raises(deploy.ReleaseFailed, match="one stable API revision"):
        release(ecs).run()
    assert not ecs.registered
    ecs = FakeEcs()
    with pytest.raises(deploy.ReleaseFailed, match="one stable API revision"):
        release(ecs, smoke=lambda: split(ecs)).run()
    assert ecs.services["api"]["taskDefinition"].endswith(":7")


@pytest.mark.parametrize("bad", ["SMOKE_EMAIL", "SMOKE_ASSIGNMENT_ID", "SMOKE_PASSWORD",
                                 "SMOKE2_EMAIL", "SMOKE2_ASSIGNMENT_ID", "SMOKE2_PASSWORD"])
@pytest.mark.parametrize("reason", ["missing", "  ", " unset "])
def test_smoke_account_is_checked_before_any_mutation(monkeypatch, capsys, bad, reason):
    ecs = FakeEcs()
    rds = FakeRds()

    def parameter(Name, WithDecryption):
        assert WithDecryption and Name.startswith("/lulia/prod/")
        if Name.endswith(bad) and reason == "missing":
            raise KeyError("confidential detail")
        return {"Parameter": {"Value": reason if Name.endswith(bad) else "confidential detail"}}

    clients = {"ssm": SimpleNamespace(get_parameter=parameter), "rds": rds, "ecs": ecs, "logs": FakeLogs()}
    monkeypatch.setitem(sys.modules, "boto3", SimpleNamespace(
        Session=lambda **_kw: SimpleNamespace(client=clients.__getitem__)))
    monkeypatch.setattr(sys, "argv", ["deploy.py", "--sha", SHA, "--registry", "example"])
    assert deploy.main() == 1
    captured = capsys.readouterr()
    assert bad in captured.err and "confidential detail" not in captured.err + captured.out
    assert not (ecs.registered or ecs.ran or ecs.updates or rds.created)
    # A seed image can be prepared before the synthetic account exists.
    monkeypatch.setattr(sys, "argv", [*sys.argv, "--prepare-only"])
    assert deploy.main() == 0
    assert [entry["family"] for entry in ecs.registered] == ["lulia-prod-migrate"]


def test_smoke_purchase_check_is_read_only_and_fails_closed():
    flags = {"billing_enabled": False, "credit_packs_enabled": False}
    packs = {"packs": [{"checkout_available": False}]}

    def check(config, catalog):
        calls = []

        def get(url, **kwargs):
            assert kwargs["follow_redirects"] is False
            calls.append(url)
            return Answer(200, config if url.endswith("/config") else catalog)

        smoke.check_purchases_closed(SimpleNamespace(get=get), "https://example.test")
        assert calls == ["https://example.test/api/v1/config", "https://example.test/api/v1/billing/credit-packs"]

    check(flags, packs)
    for key in flags:
        for value in (True, 0, "false", None):
            with pytest.raises(smoke.SmokeFailed):
                check(dict(flags, **{key: value}), packs)
    for invalid in ({}, {"packs": []}, {"packs": [{}]}, {"packs": [{"checkout_available": True}]}):
        with pytest.raises(smoke.SmokeFailed):
            check(flags, invalid)


def test_ci_never_reads_a_real_secret():
    text = (ROOT / "docker-compose.ci.yml").read_text(encoding="utf-8")
    assert "env_file" not in text and "${" not in text and "ports:" not in text


def test_workflows_cannot_deploy_on_their_own():
    deploy_flow = (ROOT / ".github" / "workflows" / "deploy.yml").read_text(encoding="utf-8")
    trigger = deploy_flow.split("permissions:")[0]
    assert "workflow_dispatch" in trigger and "push:" not in trigger and "pull_request" not in trigger
    assert "AWS_ACCESS_KEY" not in deploy_flow and "environment: production" in deploy_flow
    assert json is not None


@pytest.mark.parametrize("version", [SHA, deploy.STANDARDS])
def test_retiring_template_uses_only_openai_on_both_releases(monkeypatch, version):
    ecs = FakeEcs()
    ecs.api_secrets.append(LEGACY.copy())
    before = ecs.describe_task_definition
    old = [
        {"name": "LLM_PROVIDER", "value": "anthropic"},
        {"name": "ANTHROPIC_QA_MODEL", "value": "anthropic:claude-sonnet-5-5"},
        {"name": "ANTHROPIC_SONNET_MODEL", "value": "claude-sonnet-5-5"},
        {"name": "ANTHROPIC_PLANNING_MODEL", "value": "gpt-6.1-terra"},
        {"name": "OPENAI_PLANNING_MODEL", "value": "gpt-6.2-astra"},
        {"name": "OPENAI_CURRICULUM_MODEL", "value": "gpt-6.1-terra"},
    ]

    def describe(taskDefinition):
        task = before(taskDefinition)
        if taskDefinition == "lulia-prod-api":
            task["taskDefinition"]["containerDefinitions"][0]["environment"].extend(old)
        return task

    monkeypatch.setattr(ecs, "describe_task_definition", describe)
    run = deploy.Release(ecs, FakeRds(), FakeLogs(), version, f"r/lulia-api:{version}",
                         f"r/lulia-dashboard:{version}", lambda: None, say=lambda _: None, sleep=lambda _: None)
    run.run()
    api = ecs.registered[0]
    values = deploy.environment_of(api, "api")
    expected = {"LLM_PROVIDER": "openai"}
    if version == deploy.STANDARDS:
        expected.update(ANTHROPIC_ASSIGNMENT_MODEL="gpt-6.2-astra", ANTHROPIC_QA_MODEL="gpt-6.2-sol")
    else:
        expected["OPENAI_PLANNING_MODEL"] = "gpt-6.3-astra"
    controlled = {"LLM_PROVIDER", "OPENAI_PLANNING_MODEL", "OPENAI_CURRICULUM_MODEL"}
    assert {k: v for k, v in values.items() if k in controlled or k.startswith("ANTHROPIC_")} == expected
    assert api["containerDefinitions"][0]["secrets"] == [OPENAI]
    assert old[1]["value"].startswith("anthropic:")
    assert ecs.previous_api_secrets == [OPENAI, LEGACY]
    assert all(c["containerDefinitions"][0]["image"].endswith(":" + version) for c in ecs.registered)


def test_planning_release_matches_fresh_infrastructure():
    planner = deploy.release_routes(SHA)["OPENAI_PLANNING_MODEL"]
    assert planner == "gpt-6.3-astra"
    ecs = (ROOT / "infra/terraform/ecs.tf").read_text(encoding="utf-8")
    assert re.findall(r'^ *OPENAI_PLANNING_MODEL += "([^"]+)"', ecs, re.M) == [planner]


@pytest.mark.parametrize("setting", ["ANTHROPIC_QA_MODEL", "OPENAI_PLANNING_MODEL", "OPENAI_CURRICULUM_MODEL"])
def test_secret_cannot_override_checked_model_route(setting):
    ecs = FakeEcs()
    ecs.api_secrets.append({"name": setting, "valueFrom": PARAMETERS + "SOME_OTHER_KEY"})
    run = release(ecs)
    with pytest.raises(deploy.ReleaseFailed, match="routing"):
        run.run()
    assert not (ecs.registered or ecs.ran or ecs.updates or run.rds.created)
