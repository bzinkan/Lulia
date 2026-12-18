import json

import pytest

from scripts import build_example_review as desk


def test_all_drafts_with_their_exact_digest(monkeypatch):
    data = desk.inventory()
    assert len([p for p in data if p.get("kind") != "visual"]) == 384
    assert len({(p["band"], p["family"]) for p in data}) == 48
    assert all(p["id"] and p["content_sha256"] for p in data)
    data[0]["task"] = "</script><script>broken()</script>"
    monkeypatch.setattr(desk, "inventory", lambda: data)
    page = desk.render()
    assert "__REVIEW_DATA__" not in page
    assert data[0]["task"] not in page
    assert "default-src 'none'" in page
    raw = page.split('id="packets">', 1)[1].split("</script>", 1)[0]
    assert json.loads(raw)[0]["task"] == data[0]["task"]


def test_review_notes_cannot_change_generation_or_hide_stale_or_duplicate_decisions():
    draft = desk.inventory()[0]
    row = dict(id=draft["id"], sha256=draft["content_sha256"], rating="Recommend", reason="Fictional test only")
    doc = {"schema": desk.SCHEMA, "notes": [row]}
    before = desk.teaching_examples.coverage()
    assert desk.validate(doc)["checked"] == 1
    assert desk.teaching_examples.coverage() == before
    for notes in ([], [None], [row, row], [dict(row, sha256="outdated")], [dict(row, rating="approved")],
                  [dict(row, reason="  ")], [dict(row, id="teacher.private")]):
        with pytest.raises(ValueError):
            desk.validate(dict(doc, notes=notes))
