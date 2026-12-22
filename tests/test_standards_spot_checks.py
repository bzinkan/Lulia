"""Entirely fictional sources, row IDs and decisions. Never create a live receipt."""
import asyncio
from contextlib import closing, nullcontext
import json
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from scripts import activate_reviewed_standards as activation
from scripts import audit_standards as audit
from scripts import spot_check_standards as spot
from scripts.stage_standards_editions import Batch
from src.lms_agents.tools import standards_coverage as coverage
from src.lms_agents.tools import standards_sources as sources


@pytest.fixture
def staged(monkeypatch):
    for key in list(sources.REFERENCE):
        if key[0] == "AK":
            monkeypatch.delitem(sources.REFERENCE, key)
    batch = Batch("AK", [], [])
    candidate = str(UUID(int=1))
    for subject, grades in [("ELA", ["K", "4"]), ("Science", ["7", "12"]), ("Math", ["7"])]:
        name = f"example-{subject}"
        codes, wording = {}, {}
        for grade in grades:
            data = {f"{grade}.{subject.upper()}.{n}": f"Explain the {subject} idea for exercise {n} with evidence."
                    for n in range(1, 9)}
            codes[grade] = frozenset(data)
            wording[grade] = {k: sources.wording_digest(v) for k, v in data.items()}
            batch.rows.extend(dict(subject=subject, grade_level=grade, code=k, description=v)
                              for k, v in data.items())
            monkeypatch.setitem(sources.REFERENCE, ("AK", grade, subject), name)
        pub = sources.Publication("AK", subject, "Test 2026", f"https://example.org/{name}",
                                  "f" * 64, None, codes, wording=wording)
        monkeypatch.setitem(sources.PUBLICATIONS, name, pub)
        batch.publications.append({"id": name, "subject": subject, "edition": pub.edition, "sha256": pub.sha256,
                                   "grades": {g: len(c) for g, c in codes.items()}})
    rows = [dict(r, standard_id=str(UUID(int=i)), framework_id=candidate, tier="state", state_code="AK",
                 framework_name=batch.title, embedded=True) for i, r in enumerate(batch.rows, 2)]
    return batch, candidate, rows


def _receipts(staged):
    record = spot.pending_record(*staged)
    record.update(reviewer="Fictional reviewer", reviewed_at="2026-01-01")
    for sample in record["samples"].values():
        sample["codes"] = dict.fromkeys(sample["codes"], True)
    return {"state_batches": {"AK": record}}


def _audit(rows, receipts):
    return audit.inventory(sorted(rows, key=lambda x: x["subject"]), receipts=receipts)


def test_draw_is_reproducible_stratified_and_not_a_decision(staged):
    batch, candidate, rows = staged
    record = spot.pending_record(*staged)
    assert record == spot.pending_record(batch, candidate, reversed(rows))
    assert not record["reviewer"] and not record["reviewed_at"]
    samples = record["samples"]
    assert len(samples) == 3 and {"AK/7/Math", "AK/12/Science"} <= samples.keys()
    assert next(k for k in samples if k.endswith("/ELA")) in {"AK/K/ELA", "AK/4/ELA"}
    for key, draw in samples.items():
        assert len(draw["codes"]) == 5 and not any(draw["codes"].values())
        assert draw["digest"] == record["lists"][key]
    assert len(record["lists"]) == 5
    assert _audit(rows, {"state_batches": {"AK": record}})["summary"]["unverified"] == 5
    assert "Explain the" not in json.dumps(record)


def test_approved_batch_passes_all_lists_and_preserves_embedding_gate(staged):
    _, candidate, rows = staged
    receipts = _receipts(staged)
    report = _audit(rows, receipts)
    assert report["summary"]["spot_checked"] == 5
    assert activation.check_candidate(report, "AK", candidate) == 5
    assert audit.publication_report(report)["spot_checked_catalogs"] == 5
    assert "spot_checked" in audit.review_html(report, "candidate")
    rows[-1]["embedded"] = False
    with pytest.raises(ValueError, match="embeddings"):
        activation.check_candidate(_audit(rows, receipts), "AK", candidate)


@pytest.mark.parametrize("bad", [False, None, "true", 1, "failed", "code", "sample", "omitted",
                                 "reviewer", "future", "title", "digest", "list", "sample_digest", "key", "other_state", "forged"])
def test_single_failure_or_tampering_blocks_state(staged, bad):
    _, candidate, rows = staged
    receipts = _receipts(staged)
    record = receipts["state_batches"]["AK"]
    sample = next(iter(record["samples"].values()))
    code = next(iter(sample["codes"]))
    if bad == "code":
        sample["codes"]["ZZ"] = sample["codes"].pop(code)
    elif bad == "sample":
        record["samples"].popitem()
    elif bad == "omitted":
        sample["codes"].pop(code)
    elif bad == "reviewer":
        record["reviewer"] = " "
    elif bad == "future":
        record["reviewed_at"] = "2999-01-01"
    elif bad == "key":
        record["samples"]["AK/K/Other"] = record["samples"].pop(next(iter(record["samples"])))
    elif bad == "other_state":
        record["lists"]["AZ/7/Math"] = record["lists"].pop("AK/7/Math")
    elif bad == "forged":
        record["samples"][next(iter(record["samples"]))]["passed"] = True
    elif bad == "sample_digest":
        sample["digest"] = "a" * 64
    elif bad == "list":
        record["lists"].popitem()
    elif bad in ("title", "digest"):
        record[bad] += "changed"
    else:
        sample["codes"][code] = bad
    report = _audit(rows, receipts)
    assert report["summary"]["unverified"] == 5
    with pytest.raises(ValueError, match="spot check"):
        activation.check_candidate(report, "AK", candidate)


@pytest.mark.parametrize("field", ["standard_id", "parent_id", "domain", "description", "removed", "extra"])
def test_candidate_changes_after_review_invalidate_other_grades(staged, field):
    _, candidate, rows = staged
    receipts = _receipts(staged)
    if field == "removed":
        rows[:] = [r for r in rows if r["subject"] != "Math"]
    elif field == "extra":
        rows.append(dict(rows[-1], standard_id=str(uuid4())))
    else:
        rows[-1][field] = str(uuid4())
    report = _audit(rows, receipts)
    assert report["summary"].get("spot_checked", 0) == 0
    with pytest.raises(ValueError, match="spot check"):
        activation.check_candidate(report, "AK", candidate)


@pytest.mark.parametrize("field", ["framework_id", "framework_name", "parent_id", "description",
                                   "uploaded_by", "is_active", "tier"])
def test_wrong_origin_cannot_create_template(staged, field):
    staged[-1][0][field] = "other"
    with pytest.raises(ValueError, match="staged"):
        spot.pending_record(*staged)


def test_too_few_subjects_with_five_available_codes_fails_closed(staged, monkeypatch):
    pub = sources.PUBLICATIONS["example-Math"]
    monkeypatch.setitem(sources.SOURCE_HOLDS, "example-Math", pub.codes["7"])
    with pytest.raises(ValueError, match="Three subjects"):
        spot.pending_record(*staged)


def test_held_or_disputed_code_cannot_inherit_spot_check(staged, monkeypatch):
    _, candidate, rows = staged
    receipts = _receipts(staged)
    for mapping in (sources.SOURCE_REVIEW, sources.SOURCE_DISAGREEMENTS, sources.SOURCE_HOLDS):
        with monkeypatch.context() as m:
            m.setitem(mapping, "example-Math", {"7.MATH.1"})
            report = _audit(rows, receipts)
            cell = next(c for c in report["cells"] if c["key"] == "AK/7/Math")
            assert cell["status"] == "unverified"
            with pytest.raises(ValueError):
                activation.check_candidate(report, "AK", candidate)


def test_spot_label_on_exact_curriculum_rows_only(staged, monkeypatch):
    from src.lms_agents.routers import standards
    from src.lms_agents.tools import curriculum_units

    receipts = _receipts(staged)
    rows = [r for r in staged[-1] if r["subject"] == "Math"]
    readback = [dict(r) for r in staged[-1]]
    cur = SimpleNamespace(execute=lambda *_: None, fetchall=lambda: readback)
    conn = SimpleNamespace(cursor=lambda **kw: nullcontext(cur))
    monkeypatch.setattr(curriculum_units, "_fetch_rows", lambda *_: rows)
    monkeypatch.setattr(coverage, "reviews", lambda: receipts)

    def query():
        return asyncio.run(standards.query_standards(state_code="AK", grade="7", subject="Math", tier="state",
                           framework_id=None, code=None, curriculum_view=True, search=None,
                           teacher_id="fictional", limit=2, offset=0, conn=conn))

    result = query()
    assert result["coverage"]["status"] == "spot_checked" and result["coverage"]["edition"] == "Test 2026"
    assert result["total"] == 8 and len(result["standards"]) == 2
    assert "Fictional reviewer" not in str(result)
    for changed in (dict(standard_id=str(uuid4())), dict(description="Changed wording"),
                    dict(framework_name="Imported"), dict(framework_id=str(uuid4()))):
        with monkeypatch.context() as m:
            m.setattr(curriculum_units, "_fetch_rows", lambda *_: [dict(rows[0], **changed), *rows[1:]])
            assert query()["coverage"]["status"] == "unverified"
    readback[0]["standard_id"] = str(uuid4())  # unrelated ELA row, same state batch
    assert query()["coverage"]["status"] == "unverified" and query()["total"] == 8
    receipts.clear()
    assert query()["coverage"]["status"] == "unverified" and query()["total"] == 8


def test_launch_codes_opt_in_keeps_holds_and_conflicts_visible(staged, monkeypatch):
    _, _, rows = staged
    rows = [r for r in rows if r["subject"] == "Math"]
    monkeypatch.setitem(sources.SOURCE_HOLDS, "example-Math", {"7.MATH.1"})
    rows.append(dict(rows[1], standard_id=str(uuid4()), description="Different meaning."))
    # A different framework keeps the dispute unresolved even if one copy matches.
    rows[-1]["framework_id"] = str(uuid4())
    def cell(**kwargs):
        return next(x for x in audit.inventory(rows, {}, **kwargs)["cells"] if x["key"] == "AK/7/Math")

    hidden = cell()
    assert not ({"reader_codes", "disputed_keys"} & hidden.keys())
    loaded = cell(include_codes=True)
    assert loaded["reader_codes"] == sorted({r["code"] for r in rows})
    assert loaded["disputed_keys"] == ["7.MATH.1", "7.MATH.2"]


def test_cli_only_draws_pending_sample_from_inactive_readback(staged, monkeypatch, capsys):
    batch, candidate, rows = staged
    statements = []
    conn = SimpleNamespace(cursor=lambda: nullcontext(SimpleNamespace(execute=statements.append)), close=lambda: None)
    monkeypatch.setattr(spot, "get_connection", lambda: conn)
    monkeypatch.setattr(spot, "prepare", lambda *_: batch)
    monkeypatch.setattr(spot, "catalog_rows", lambda *args: iter(rows))
    spot.main([".", "--state", "AK", "--candidate", candidate])
    assert statements == ["SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"]
    assert json.loads(capsys.readouterr().out) == {"state_batches": {"AK": spot.pending_record(*staged)}}


def test_whole_batch_without_high_school_still_needs_three_subjects(staged, monkeypatch):
    batch, candidate, rows = staged
    # The state references only K–8. Preserve three subjects across the two bands.
    monkeypatch.delitem(sources.REFERENCE, ("AK", "12", "Science"))
    monkeypatch.delitem(sources.PUBLICATIONS["example-Science"].codes, "12")
    del batch.publications[1]["grades"]["12"]
    batch.rows[:] = [r for r in batch.rows if r["grade_level"] != "12"]
    rows = [dict(r, framework_name=batch.title) for r in rows if r["grade_level"] != "12"]
    record = spot.pending_record(batch, candidate, rows)
    assert {"AK/7/Math", "AK/7/Science"} < record["samples"].keys()


def test_staged_database_uses_same_ids_for_draw_and_active_picker(staged, monkeypatch):
    from scripts import stage_standards_editions as stage
    from src.lms_agents.routers import standards
    from src.lms_agents.tools.db import get_connection

    batch, _, _ = staged
    with closing(get_connection()) as conn, conn.cursor() as cur:
        cur.execute("CREATE TEMP TABLE standards_frameworks (LIKE public.standards_frameworks INCLUDING DEFAULTS) ON COMMIT DROP")
        cur.execute("CREATE TEMP TABLE standards (LIKE public.standards INCLUDING DEFAULTS) ON COMMIT DROP")
        candidate = stage.insert_candidate(conn, batch)
        original = list(audit.catalog_rows(conn, candidate))
        receipts = _receipts((batch, candidate, original))
        monkeypatch.setattr(coverage, "reviews", lambda: receipts)
        report = audit.inventory(original, receipts)
        assert report["summary"]["spot_checked"] == 5
        with pytest.raises(ValueError, match="embeddings"):
            activation.check_candidate(report, "AK", candidate)

        def query():
            return asyncio.run(standards.query_standards(state_code="AK", grade="7", subject="Math", tier="state",
                               framework_id=None, code=None, curriculum_view=True, search=None,
                               teacher_id="fictional", limit=20, offset=0, conn=conn))

        assert query()["coverage"]["status"] == "unavailable"
        # Test only the temp tables. No vectors, live activation or teacher data.
        cur.execute("UPDATE pg_temp.standards_frameworks SET is_active=TRUE")
        picker = query()
        assert picker["coverage"]["status"] == "spot_checked"
        assert {r["standard_id"] for r in original if r["subject"] == "Math"} == {
            r["standard_id"] for r in picker["standards"]}
        cur.execute("UPDATE pg_temp.standards SET standard_id=%s WHERE standard_id=%s",
                    (str(uuid4()), next(r["standard_id"] for r in original if r["subject"] == "ELA")))
        assert query()["coverage"]["status"] == "unverified"
        assert query()["standards"] == picker["standards"]
        conn.rollback()


def test_duplicate_code_results_do_not_hide_failed_sample(tmp_path):
    path = tmp_path / "draft.json"
    path.write_text('{"state_batches":{"AK":{"samples":{"AK/7/Math":{"codes":{"Q":false,"Q":true}}}}}}',
                    encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate key"):
        coverage.read_reviews(path)


@pytest.mark.parametrize("change", ["pass", "fail", "incomplete", "stale", "other", "integer"])
def test_offline_review_import_preserves_other_receipts(staged, tmp_path, change):
    from scripts.standards_spot_checks import import_record
    from src.lms_agents.tools.standards_batches import valid_sample

    assert valid_sample("AK", spot.pending_record(*staged), pending=True)
    data = _receipts(staged)
    record = data["state_batches"]["AK"]
    record["reviewer"] = "Brian"
    assert not valid_sample("AK", record, pending=True)
    choices = next(iter(record["samples"].values()))["codes"]
    if change in {"integer", "fail", "incomplete"}:
        choices[next(iter(choices))] = {"integer": 1, "fail": False, "incomplete": None}[change]
    elif change == "stale":
        record["digest"] = "0" * 64
    elif change == "other":
        record["reviewer"] = "Someone else"
    current = tmp_path / "config.json"
    prior = {"state_batches": {"UT": {"unrelated": True}}, "XX/1/Math": {"untouched": 1}}
    current.write_text(json.dumps(prior))
    saved = tmp_path / "record.json"
    saved.write_text(json.dumps(data))
    if change in {"pass", "fail"}:
        assert import_record(saved, current) == ("AK", "passed" if change == "pass" else "blocked")
        assert json.loads(current.read_text()) == prior
        import_record(saved, current, apply=True)
        prior["state_batches"]["AK"] = record
        report = _audit(staged[2], json.loads(current.read_text()))
        assert bool(report.get("blocked_batches")) == (change == "fail")
    else:
        with pytest.raises(ValueError):
            import_record(saved, current, apply=True)
    assert json.loads(current.read_text()) == prior


def test_spot_check_locators_pinned_to_each_published_code():
    from scripts import standards_spot_checks as desk

    index = json.loads((desk.HERE / "standards_sample_pages.json").read_text("utf8"))
    for name, group in index.items():
        pub = sources.PUBLICATIONS[name]
        assert group["sha256"] == pub.sha256
        if "companion" in group:
            assert group["companion"] == pub.companion_sha256
        for key, (part, start, *tail) in group["codes"].items():
            grade, code = key.split("/", 1)
            assert code in pub.codes[grade]
            assert isinstance(part, str) and isinstance(start, int)
            assert start > 0 or part == "Connecticut core"
            assert not tail or tail[0] >= start
            assert ".." not in part and not part.startswith("/")
    assert sum(len(g["codes"]) for g in index.values()) == 615
    assert index["or-ela-2019"]["codes"]["3/3.L.2"] == ["", 43]
    assert index["or-hs-math-2021"]["codes"]["11/HS.AFN.D.8"] == ["", 5]
    assert index["or-science"]["codes"]["8/MS.LS1.3"] == ["Middle School", 28]
    # Match the start of each sampled statement, even when its full
    # identifier does not appear on the page.
    assert index["ri-ela-2021"]["codes"]["1/W.1.2"] == ["", 15]
    assert index["ri-math-2021"]["codes"]["6/6.EE.B.7"] == ["", 39]
    assert index["ri-ngss-2013"]["codes"]["9/HS-LS1-6"] == ["", 81]
    # Page 40 mentions MS-PS1-5 in a note. The actual expectation starts on 42.
    assert index["ks-science"]["codes"]["6/MS-PS1-5"] == ["", 42]
    assert index["ks-ela-vertical-2025"]["codes"]["12/SL.11-12.1"] == ["", 45]
    assert index["ks-social-2026"]["codes"]["3/2.4"] == ["", 7]
    # The language strand prints the same lead sentence in two grade tables.
    # Grade 3 starts on PDF page 28 of the companion, after K–2.
    assert index["nm-ela-2010"]["codes"]["3/L.3.1"] == ["", 28]
    # This combined objective includes listening, following the reading paragraph.
    assert index["hi-ela-2025"]["codes"]["10/9/10.RI.6"] == ["Paragraph", 2393, 2398]


def test_source_excerpts_escape_original_content_and_reject_missing_row(tmp_path):
    from scripts import standards_spot_checks as desk

    spec = [("Line", [2], "anchor", {"printed_code": "x"})]
    desk._passages(tmp_path, "source.txt", b"first\n<script>tag</script>", spec)
    page = next(tmp_path.glob("*.html")).read_text()
    assert "&lt;script&gt;" in page and "<script>" not in page and 'id="anchor"' in page
    with pytest.raises(ValueError, match="Missing"):
        desk._passages(tmp_path, "source.txt", b"first", spec)
