"""Release controls run on main. No network or AWS credentials in these tests."""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / "infra").exists():
    pytest.skip("infra/ is not in this image", allow_module_level=True)

from infra.scripts import release_target as gate


HEAD = "e" * 40
REGISTRY = "test.invalid"
ENV = {"GITHUB_SHA": HEAD, "GITHUB_REPOSITORY": "bzinkan/Lulia", "GITHUB_EVENT_NAME": "workflow_dispatch",
       "GITHUB_REF": "refs/heads/main", "RELEASE_TARGET": "standards-230", "PREPARE_ONLY": "false"}


@pytest.fixture
def records(monkeypatch):
    values = {"git/ref/heads/main": {"object": {"sha": HEAD}}, f"compare/{gate.STANDARDS}...{HEAD}?per_page=1": {"status": "ahead"}}
    for sha in (HEAD, gate.STANDARDS):
        values[f"actions/workflows/ci.yml/runs?event=push&branch=main&head_sha={sha}&per_page=1"] = {
            "workflow_runs": [dict(head_sha=sha, head_branch="main", event="push", status="completed",
                                   conclusion="success", path=".github/workflows/ci.yml")]}
    monkeypatch.setattr(gate, "github", values.__getitem__)
    return values


def test_only_the_two_supported_targets(records):
    assert gate.select(ENV) == "64758d257a5208de3bfe7c964d1cec98205e5405"
    assert gate.select(dict(ENV, RELEASE_TARGET="main")) == HEAD
    assert gate.select(dict(ENV, RELEASE_TARGET="main", PREPARE_ONLY="true")) == HEAD
    for change in (dict(RELEASE_TARGET=HEAD), dict(RELEASE_TARGET=gate.STANDARDS), dict(GITHUB_SHA="invalid"),
                   dict(GITHUB_EVENT_NAME="push"), dict(GITHUB_REF="refs/heads/other"),
                   dict(GITHUB_REPOSITORY="other/Lulia"), dict(PREPARE_ONLY="true")):
        with pytest.raises(ValueError):
            gate.select({**ENV, **change})


@pytest.mark.parametrize("bad", [{"status": "in_progress"}, {"conclusion": "failure"}, {"event": "pull_request"},
                                 {"head_branch": "other"}, {"head_sha": "1" * 40}, {"path": "other.yml"}, None])
@pytest.mark.parametrize("sha", [HEAD, gate.STANDARDS])
def test_both_revisions_require_successful_exact_push_ci(records, bad, sha):
    jobs = next(value["workflow_runs"] for key, value in records.items() if sha in key and key.startswith("actions/"))
    if bad is None:
        jobs.clear()
    else:
        jobs.insert(0, {**jobs[0], **bad})
    with pytest.raises(ValueError, match="push CI"):
        gate.select(ENV)


def test_stale_dispatch_or_unrelated_history_stops_before_aws(records):
    records[f"compare/{gate.STANDARDS}...{HEAD}?per_page=1"]["status"] = "diverged"
    with pytest.raises(ValueError, match="ancestor"):
        gate.select(ENV)
    records["git/ref/heads/main"]["object"]["sha"] = "2" * 40
    with pytest.raises(ValueError, match="moved"):
        gate.select(dict(ENV, RELEASE_TARGET="main"))


def serving(sha):
    lookup = {}
    tasks = {}
    for name in ["api", "dashboard"]:
        lookup[name] = dict(serviceName=name, taskDefinition=name, status="ACTIVE", desiredCount=1, runningCount=1,
                              pendingCount=0, deployments=[dict(status="PRIMARY", taskDefinition=name, rolloutState="COMPLETED")])
        tasks[name] = dict(containerDefinitions=[dict(name=name, image=f"{REGISTRY}/lulia-{name}:{sha}")])
    ecs = SimpleNamespace(describe_services=lambda cluster, services: {"services": [lookup[services[0]]]},
                          describe_task_definition=lambda taskDefinition: {"taskDefinition": tasks[taskDefinition]})
    return ecs, lookup, tasks


def test_main_cannot_go_first_and_standards_cannot_replay_over_a_newer_version():
    previous, _, _ = serving(gate.PREVIOUS)
    gate.check_services(previous, REGISTRY, gate.STANDARDS)
    with pytest.raises(ValueError, match="standards-230"):
        gate.check_services(previous, REGISTRY, HEAD)
    for version in [gate.STANDARDS, HEAD]:
        current, _, _ = serving(version)
        gate.check_services(current, REGISTRY, HEAD)
        with pytest.raises(ValueError, match="pre-launch"):
            gate.check_services(current, REGISTRY, gate.STANDARDS)


@pytest.mark.parametrize("name", ["api", "dashboard"])
def test_neither_mixed_versions_nor_incomplete_rollouts_can_use_standards_target(name):
    ecs, services, tasks = serving(gate.PREVIOUS)
    original = deepcopy(services[name])
    for change in [dict(runningCount=0), dict(desiredCount=0), dict(pendingCount=1), dict(status="DRAINING"),
                   dict(deployments=[]), dict(deployments=original["deployments"] * 2),
                   dict(deployments=[dict(status="PRIMARY", taskDefinition=name, rolloutState="FAILED")])]:
        services[name] = {**original, **change}
        with pytest.raises(ValueError):
            gate.check_services(ecs, REGISTRY, gate.STANDARDS)
    services[name] = original
    tasks[name]["containerDefinitions"][0]["image"] = f"{REGISTRY}/lulia-{name}:{HEAD}"
    for target in (HEAD, gate.STANDARDS):
        with pytest.raises(ValueError):
            gate.check_services(ecs, REGISTRY, target)


def test_manual_workflow_builds_and_releases_only_selected_source():
    flow = (ROOT / ".github/workflows/deploy.yml").read_text("utf8")
    assert "workflow_dispatch:" in flow and "environment: production" in flow
    assert "ref: ${{ steps.target.outputs.sha }}" in flow
    assert flow.index("release_target.py select") < flow.index("configure-aws-credentials")
    assert flow.index("release_target.py services") < flow.index("docker build")
    assert flow.count("release_target.py services") == 2 and flow.count("release_target.py select") == 2
    assert flow.count("working-directory: release") == 2
    assert "working-directory: control" in flow.split("Snapshot, migrate", 1)[1]
    assert flow.count('imageTag="$RELEASE_SHA"') == 2
    assert flow.count('image="$REGISTRY/lulia-') == flow.count(':$RELEASE_SHA"') == 2
    assert 'deploy.py --sha "$RELEASE_SHA"' in flow and "$GITHUB_SHA" not in flow


def test_stability_and_registry_checks_also_protect_main():
    ecs, services, tasks = serving(gate.STANDARDS)
    services["dashboard"]["deployments"][0]["rolloutState"] = "IN_PROGRESS"
    with pytest.raises(ValueError):
        gate.check_services(ecs, REGISTRY, HEAD)
    services["dashboard"]["deployments"][0]["rolloutState"] = "COMPLETED"
    for tag in [HEAD, "bootstrap", "latest"]:
        tasks["dashboard"]["containerDefinitions"][0]["image"] = f"{REGISTRY}/lulia-dashboard:{tag}"
        with pytest.raises(ValueError):
            gate.check_services(ecs, REGISTRY, HEAD)
    with pytest.raises(ValueError):
        gate.check_services(ecs, "wrong.invalid", HEAD)


def test_bootstrap_is_only_for_a_new_empty_installation():
    ecs, services, _ = serving("bootstrap")
    for service in services.values():
        service.update(desiredCount=0, runningCount=0)
    gate.check_services(ecs, REGISTRY, HEAD)
    with pytest.raises(ValueError):
        gate.check_services(ecs, REGISTRY, gate.STANDARDS)


def test_subsequent_main_releases_cannot_downgrade_or_skip_standards(records):
    version = "a" * 40
    ecs, _, _ = serving(version)
    after = f"compare/{gate.STANDARDS}...{version}?per_page=1"
    before = f"compare/{version}...{HEAD}?per_page=1"
    records.update({after: {"status": "ahead"}, before: {"status": "ahead"}})
    gate.check_services(ecs, REGISTRY, HEAD)
    for key in (after, before):
        records[key]["status"] = "behind"
        with pytest.raises(ValueError, match="between"):
            gate.check_services(ecs, REGISTRY, HEAD)
        records[key]["status"] = "ahead"
