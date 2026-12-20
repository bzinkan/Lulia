"""The offline review should never include underlying catalog content or identities."""

from dataclasses import replace
import json
import re

import pytest

from scripts import audit_standards as audit


def _payload(path):
    html = path.read_text(encoding="utf-8")
    assert "__REPORT__" not in html
    raw = re.search(r'<script type="application/json" id="report">(.*?)</script>', html, re.S)[1]
    assert "<" not in raw
    return json.loads(raw)


def _cell(payload, state, grade, subject):
    return next(c for c in payload["cells"] if (c["state"], c["grade"], c["subject"]) == (state, grade, subject))


def _row(**changes):
    return {"tier": "state", "state_code": "OH", "subject": "Math", "grade_level": "4",
            "framework_id": "private-framework", "framework_name": "untrusted-title",
            "standard_id": "private-standard", "code": "4.OA.1",
            "description": "</script><script>confidential</script>", "embedded": True, **changes}


def test_offline_index_without_database_or_assumed_availability(tmp_path, monkeypatch):
    monkeypatch.setattr(audit, "catalog", lambda *_: pytest.fail("Opened database"))
    monkeypatch.setattr(audit, "reviews", lambda: pytest.fail("Read receipts"))
    path = tmp_path / "index.html"
    assert audit.main(["--html", str(path)]) == 0
    payload = _payload(path)
    assert payload["catalog"] == "none"
    assert len(payload["states"]) == 51
    assert len(payload["cells"]) == 2652
    assert len(payload["sources"]) == len(set(audit.REFERENCE.values()))
    assert "oh-ela-2026" not in payload["sources"]
    assert all(c["status"] == "not_checked" and "count" not in c for c in payload["cells"])
    assert not any("codes" in c for c in payload["cells"])
    assert _cell(payload, "DC", "K", "Social Studies")["expected"] > 0
    assert _cell(payload, "OH", "K", "ELA")["transition"]
    assert "transition" not in _cell(payload, "OH", "12", "ELA")
    assert all(source["url"].startswith("https://") for source in payload["sources"].values())


def test_catalog_exports_only_agency_codes_and_keeps_failed_gate(tmp_path, monkeypatch):
    path = tmp_path / "snapshot.html"
    sample = tmp_path / "sample.json"
    sample.write_text(json.dumps([_row(), _row(standard_id="two", code="unknown-code"),
                                  _row(tier="national", state_code=None)]), encoding="utf-8")
    name = audit.REFERENCE["OH", "4", "Math"]
    monkeypatch.setitem(audit.PUBLICATIONS, name, replace(audit.PUBLICATIONS[name], edition="</script>"))
    assert audit.main(["--fixture", str(sample), "--html", str(path), "--require-verified"]) == 1
    payload = _payload(path)
    assert payload["catalog"] == "fixture" and payload["sources"][name]["edition"] == "</script>"
    cell = _cell(payload, "OH", "4", "Math")
    assert cell["status"] == "unverified" and cell["count"] == 2
    assert cell["matched"] == cell["changed"] == cell["unexpected"] == 1
    assert cell["wording"] == 0 and cell["missing"] == cell["expected"] - 1
    assert cell["codes"]["wording"] == ["4.OA.1"]
    fallback = _cell(payload, "FL", "4", "Math")
    assert fallback["status"] == "national_fallback" and fallback["matched"] == 0
    assert fallback["expected"] == fallback["missing"] > 0
    assert len(fallback["codes"]["missing"]) == fallback["expected"]
    assert _cell(payload, "OH", "4", "Science")["status"] == "unavailable"
    for term in ("unknown-code", "private-framework", "private-standard", "confidential", "untrusted-title"):
        assert term not in path.read_text(encoding="utf-8")


def test_published_identifier_groups_partition_the_entire_index(tmp_path, monkeypatch):
    # Duplicate exact matches do not establish a unique record when another
    # description also competes for the same search key.
    from src.lms_agents.tools.standards_sources import wording_digest

    name = audit.REFERENCE["OH", "4", "Math"]
    source = audit.PUBLICATIONS[name]
    index = {**source.wording["4"], "4.OA.1": wording_digest("First."), "4.OA.2": wording_digest("Second.")}
    monkeypatch.setitem(audit.PUBLICATIONS, name, replace(source, wording={**source.wording, "4": index}))
    rows = [_row(description="First."), _row(description="First.", standard_id="two"),
            _row(description="Disagree.", standard_id="three"),
            _row(code="4.OA.2", description="Second.", standard_id="four")]
    monkeypatch.setattr(audit, "catalog", lambda *_: rows)
    path = tmp_path / "groups.html"
    assert audit.main(["--database", "--html", str(path)]) == 0
    payload = _payload(path)
    cell = _cell(payload, "OH", "4", "Math")
    assert cell["codes"]["disputed"] == ["4.OA.1"]
    assert cell["codes"]["exact"] == ["4.OA.2"]
    for row in payload["cells"]:
        if not row["source"]:
            assert "codes" not in row
            continue
        codes = [c for group in row["codes"].values() for c in group]
        assert len(codes) == len(set(codes)) == row["expected"]
        assert set(codes) == audit.PUBLICATIONS[row["source"]].codes[row["grade"]]
        assert len(row["codes"]["missing"]) == row["missing"]


@pytest.mark.parametrize("candidate", [None, "private-candidate"])
def test_candidate_and_active_catalogs_are_labeled_separately(tmp_path, monkeypatch, candidate):
    path = tmp_path / "review.html"
    seen = []
    monkeypatch.setattr(audit, "catalog", lambda arg: seen.append(arg) or [_row()])
    args = ["--database", "--html", str(path)]
    assert audit.main(args + (["--candidate", candidate] if candidate else [])) == 0
    assert seen == [candidate]
    assert _payload(path)["catalog"] == ("candidate" if candidate else "database")
    with pytest.raises(SystemExit):
        audit.main(args)
    assert seen == [candidate]


@pytest.mark.parametrize("flags", [
    ["--summary"], ["--reviews", "receipts.json"], ["--publications"], ["--source-gaps"], ["--require-verified"],
])
def test_rejects_misleading_or_incompatible_views(tmp_path, flags):
    path = tmp_path / "view.html"
    with pytest.raises(SystemExit):
        audit.main(["--html", str(path), *flags])
    assert not path.exists()
