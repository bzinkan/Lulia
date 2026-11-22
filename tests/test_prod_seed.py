"""The production seed holds shared reference data and nothing that belongs to a teacher."""
from __future__ import annotations

import copy
import importlib.util
from pathlib import Path

import pytest

from scripts import prod_seed as seed

ROOT = Path(__file__).resolve().parents[1]


def _manifest() -> dict:
    return {
        "version": seed.BUNDLE_VERSION,
        "states": ["OH"],
        "tables": [
            {"table": name, "file": f"{name}.csv.gz", "columns": ["a_id", "b"], "rows": 1, "sha256": "a" * 64}
            for name in seed.TABLES
        ],
    }


def test_only_shared_tables_can_be_seeded():
    private = {"teachers", "classes", "students", "assignments", "submissions", "grades", "student_mastery",
               "scan_batches", "scan_pages", "scan_files", "sheet_codes", "lulia_items", "create_threads", "llm_usage"}
    assert not private & set(seed.TABLES)


def test_teacher_files_are_not_a_shared_lane():
    assert not {"teacher_archive", "teacher_reference", "materials", "curriculum"} & set(seed.SHARED_LANES)
    assert "teacher_id = %(system)s" in seed.TABLES["knowledge_sources"]
    assert "class_id IS NULL" in seed.TABLES["knowledge_sources"]


def test_a_good_manifest_passes():
    seed.validate_manifest(_manifest())


@pytest.mark.parametrize("change", [
    lambda m: m.update(version=99),
    lambda m: m["tables"].append({"table": "teachers", "file": "teachers.csv.gz", "columns": ["email"],
                                  "rows": 1, "sha256": "a" * 64}),
    lambda m: m["tables"].reverse(),
    lambda m: m["tables"][0].update(columns=['a"; DROP TABLE teachers; --']),
    lambda m: m["tables"][0].update(file="../../etc/passwd"),
    lambda m: m["tables"][0].update(sha256="short"),
])
def test_a_bad_manifest_is_refused(change):
    manifest = copy.deepcopy(_manifest())
    change(manifest)
    with pytest.raises(seed.SeedError):
        seed.validate_manifest(manifest)


@pytest.mark.parametrize("raw,expected", [("oh", ["OH"]), ("KY, OH,OH", ["KY", "OH"])])
def test_state_codes(raw, expected):
    assert seed.parse_states(raw) == expected


@pytest.mark.parametrize("raw", ["", "Ohio", "O1", "OH;DROP"])
def test_bad_state_codes(raw):
    with pytest.raises(seed.SeedError):
        seed.parse_states(raw)


def _run_seed_module():
    path = ROOT / "infra" / "scripts" / "run_seed.py"
    if not path.exists():
        pytest.skip("infra is not in this image")
    spec = importlib.util.spec_from_file_location("run_seed", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_seed_task_command():
    module = _run_seed_module()
    assert module.seed_command("seed/2026-11-22")[-1] == "seed/2026-11-22"


@pytest.mark.parametrize("prefix", ["seed/../postgres", "postgres/x", "seed/a b", "seed/a;rm"])
def test_seed_task_refuses_other_paths(prefix):
    module = _run_seed_module()
    with pytest.raises(ValueError):
        module.seed_command(prefix)
