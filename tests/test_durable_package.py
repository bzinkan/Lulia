"""One approved package through the actual handlers and renderers. No model, image or queue calls."""
import asyncio
import json
from copy import deepcopy
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from psycopg2.extras import Json

from src.lms_agents.crews import assignment_crew as crew, planning_crew as planner
from src.lms_agents.inngest.client import inngest_client
from src.lms_agents.inngest.functions.assignment_generation import assignment_generation
from src.lms_agents.inngest.functions.guide_generation import guide_generation
from src.lms_agents.inngest.functions.key_terms_generation import key_terms_generation
from src.lms_agents.inngest.functions.plan_approval import plan_approval
from src.lms_agents.inngest.functions.slides_generation import slides_generation
from src.lms_agents.main import app
from src.lms_agents.tools import (
    accommodation_engine, credit_manager, deck_check, deck_patch, generation_history, key_terms,
    lesson_collection as pack, pedagogy_director, slide_artwork, standards_match, student_slide_lesson,
    package_request, teacher_guide, topic_deck, week_figures,
)
from tests.test_inngest_threads import _FakeStep
from tests.test_print_for_class import _sql
from tests.test_scan_batches import _auth, _new_class, _register
from tests.test_week_collection import _preview

REFERENCE = {
    "terms": ["unit rate", "unit price"], "fact": "One dollar contains 100 cents.",
    "example": "Three pencils cost 120 cents.", "visual": "Show a price table with units.",
    "evidence": "Compare the cost of one pencil.", "source": "Classroom market",
}
TERMS = [
    ("unit rate", "A comparison with one of the second quantity.", "Three pages per minute."),
    ("unit price", "The cost of a single item.", "A pencil costs 40 cents."),
    ("total", "The entire amount.", "Three pencils cost 120 cents."),
    ("cost", "How much money a purchase takes.", "A box sells for two dollars."),
    ("quantity", "How many items there are.", "Four pencils."),
    ("compare", "Tell how two things are alike or different.", "Which price is lower?"),
]


def _data():
    data = _preview()
    day = data["daily_plans"][0]
    data.update(daily_plans=[day], grade_level="6", subject="Math")
    day.update(topic="Unit prices", lesson_connections=deepcopy(REFERENCE),
               procedures=[{"phase": "Direct Instruction", "duration_minutes": 12,
                            "description": "Model how to divide total price by quantity."}])
    shape = data["day_shape"]
    shape["counts"] = {k: 4 for k in pack.CORE}
    data["daily_plans"] = package_request.prepare([day], shape, package_request.PackageRequest(mode="lesson"))
    data["day_shape"]["assessment_plan"] = {"purpose": "quiz", "question_count": 4, "total_points": 4,
                                           "skills": [{"name": "Unit prices", "code": "RP.1"}]}
    return data


def _insert(data, status="suggested"):
    teacher = _register("lesson-job")
    group, plan_id = _new_class(teacher), str(uuid4())
    _sql("UPDATE classes SET grade_level=%s, subject=%s WHERE class_id=%s AND teacher_id=%s",
         data["grade_level"], data["subject"], group, teacher["teacher_id"])
    _sql("""INSERT INTO lesson_plans (plan_id, class_id, teacher_id, duration_type, week_start_date, status, plan_data)
            VALUES (%s, %s, %s, 'week', '2026-12-14', %s, %s)""",
         plan_id, group, teacher["teacher_id"], status, Json(data))
    return teacher, group, plan_id


def _ctx(event):
    return SimpleNamespace(event=event, step=_FakeStep())


def _guide():
    steps = [("Count", "Three pencils cost 120 cents.", "3 pencils"),
             ("Divide", "Split the price into three equal amounts.", "120 / 3 = 40"),
             ("Label", "Say the units when you compare prices.", "40 cents per pencil")]
    return {"hook": "What does one pencil cost?",
            "steps": [{"name": name, "say": say, "write": write, "minutes": 4} for name, say, write in steps]}


def _slides():
    return {"title": "Unit prices", "objective": "I can compare unit prices.",
            "words": [{"term": "unit price", "definition": TERMS[1][1]}],
            "teach": [{"title": name, "bullets": [first, second], "notes": "Ask a pair to explain."} for name, first, second in (
                ("Choose a unit", "Consider identical pencils.", "Compare one pencil at a time."),
                ("Collect data", "Count each pack.", "Read the price of each pack."),
                ("Find a unit price", "Divide the price by the count.", "Label the answer in cents per pencil."),
                ("Compare prices", "Use the same unit.", "Choose the lower cost for one pencil."))],
            "worked_example": {"title": "Three pencils", "problem": "What is 120 cents for three pencils per pencil?",
                               "steps": ["Divide by three.", "120 / 3 = 40"], "answer": "40 cents per pencil"},
            "questions": [{"question_text": f"What is the unit price for {n} pencils costing {30*n} cents?",
                           "answer": "30 cents per pencil."} for n in (4, 5, 6)],
            "closing": {"title": "Compare", "prompt": "Why compare prices for one item?"}}


def _items(kind, count):
    if kind == "vocab_cards":
        return [dict(question_number=i, question_text=t, answer=d, explanation=e)
                for i, (t, d, e) in enumerate(TERMS, 1)]
    offset = list((*pack.CORE, *pack.FORMATS)).index(kind)
    return [dict(question_number=i, question_type="short_answer", standard_code="RP.1", points=1,
                 question_text=(f"Share {2*i} counters between two trays equally. How many per tray?"
                                if kind == "warm_up" else
                                f"{i+2} pencils cost {(i+2)*(20+offset+i)} cents. What is the unit price?"),
                 answer=str(i) if kind == "warm_up" else f"{20+offset+i} cents per pencil")
            for i in range(1, count+1)]


def _offline(monkeypatch, current, prompts):
    def remember(role, text):
        prompts.append((current["kind"], role, text))

    def prepare(order):
        curriculum = {"standards_source": "matched", "standards": [{"code": "RP.1", "description": "Unit prices."}]}
        remember("brief", pedagogy_director._build_user_prompt(order, curriculum, None, None))
        # A bad suggestion must not silently swap the approved template or drop items.
        return dict(curriculum_output=curriculum, max_qa_retries=1, pedagogy_brief={
            "template_recommendation": {"primary": "worksheet"},
            "layout_directives": {"max_problems_per_page": 1}})

    def ask(client, model, system, user, **kwargs):
        kind = current["kind"]
        count = current["order"]["question_count"]
        if kind == "slide_deck":
            remember("writer", user)
            return json.dumps(_slides())
        if kind == "key_terms":
            if "TERMS TO CHECK" in user:
                remember("qa", user)
                return json.dumps({"verdicts": [{"n": n, "ok": True} for n in range(1, 7)]})
            remember("writer", user)
            return json.dumps({"groups": [{"terms": [dict(term=t, definition=d) for t, d, _ in TERMS]}]})
        if kind == "student_slides" and isinstance(system, str) and "visual lesson" in system:
            remember("tutorial", user)
            return json.dumps({"tutorial": ["Divide total cost by quantity.", "Label the price per pencil."],
                               "examples": {str(i): ["Three pencils cost 120 cents.", "120 / 3 = 40 cents per pencil."]
                                            for i in range(1, count+1)}})
        if "THE SHEET AS IT PRINTS" in user:
            remember("qa", user)
            return '{"defects":[]}'
        items = _items(kind, count)
        if "Create an answer key" in user:
            remember("rubric", user)
            return json.dumps({"answer_key": [dict(question_number=q["question_number"],
                                                    correct_answer=q["answer"], points=1) for q in items]})
        remember("writer", user)
        return json.dumps({"title": "Unit prices", "instructions": "Show your work.", "questions": items})

    def guide(model, system, user, *args, **kwargs):
        role = "qa" if kwargs.get("agent") == "teacher_guide_check" else "writer"
        remember(role, user)
        return {"problems": []} if role == "qa" else _guide()

    def adapt(**kwargs):
        text = kwargs["messages"][0]["content"]
        if "ORIGINAL CONTENT:" in text:
            remember("adapt", text)
            result = {"instructions": "Check the price. Divide. Label your answer.",
                      "questions": _items(current["kind"], current["order"]["question_count"])[:3]}
        else:
            remember("adapt_check", text)
            result = {"supports_ok": True, "verified_numbers": [1, 2, 3]}
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(result))])

    def deck_judge(system, user, *args, **kwargs):
        remember("qa", user)
        return {"problems": []}

    monkeypatch.setattr(crew, "prepare_generation", prepare)
    monkeypatch.setattr(crew, "_get_client", object)
    monkeypatch.setattr(crew, "_call_claude", ask)
    monkeypatch.setattr(crew, "record_made", lambda *_: None)
    monkeypatch.setattr(crew, "search_kb", lambda **_: [])
    monkeypatch.setattr(crew, "search_teacher_plans", lambda *_: [])
    monkeypatch.setattr(generation_history, "query_history", lambda *a, **k: [])
    monkeypatch.setattr(credit_manager, "credits_enforced", lambda: False)
    monkeypatch.setattr(planner, "_run_quality_safely", lambda *_: None)
    monkeypatch.setattr(standards_match, "lookup_standard_descriptions", lambda *a, **k: {"RP.1": "Unit prices."})
    monkeypatch.setattr(week_figures, "ensure_for_plan", lambda *_: {})
    monkeypatch.setattr(teacher_guide, "_ask", guide)
    monkeypatch.setattr(teacher_guide, "draw", lambda *_: {})
    monkeypatch.setattr(deck_check, "_ask", deck_judge)
    monkeypatch.setattr(slide_artwork, "make_teaching_art", lambda *_: {})
    monkeypatch.setattr(accommodation_engine, "llm_api_key", lambda: "offline")
    monkeypatch.setattr(accommodation_engine, "get_client", lambda **k: SimpleNamespace(messages=SimpleNamespace(create=adapt)))
    monkeypatch.setattr("src.lms_agents.tools.claude_client.llm_api_key", lambda: "offline")


def test_approved_package_runs_every_worker_with_the_reviewed_data(monkeypatch):
    teacher, group, plan_id = _insert(_data())
    original_items = _items

    def with_price_table(kind, count):
        items = original_items(kind, count)
        if kind == "worksheet":
            items[0]["visual"] = {"type": "data_table", "headers": ["Pencils", "Cost in cents"],
                                  "rows": [[i, i * int(q["answer"].split()[0])]
                                           for i, q in enumerate(items[:2], 3)]}
        return items

    monkeypatch.setitem(globals(), "_items", with_price_table)
    prompts, current, sent = [], {}, {}
    _offline(monkeypatch, current, prompts)
    jobs = {teacher_guide.EVENT: guide_generation, key_terms.EVENT: key_terms_generation,
            topic_deck.EVENT: slides_generation, "assignment/generation.requested": assignment_generation}

    async def send(event):
        if event.name == "plan/approval.requested":
            sent["approval"] = event
            return
        order = event.data["work_order"]
        kind = order.get("delivery") or order["output_template_id"]
        assert kind not in sent
        assert order["package_mode"] == "lesson"
        assert order["teacher_id"] == teacher["teacher_id"] and order["class_id"] == group
        assert order["plan_id"] == plan_id and event.id == f"plan-{plan_id}-gen-{event.data['assignment_id']}"
        current.update(kind=kind, order=deepcopy(order))
        result = await jobs[event.name]._handler(_ctx(event))
        assert result["status"] == "complete", (kind, result)
        sent[kind] = event.data

    monkeypatch.setattr(inngest_client, "send", send)
    selections = [dict(day="mon", template=k, profiles=["504_extended_time"]) for k in ("worksheet", "student_slides")]
    response = TestClient(app, headers=_auth(teacher)).put(f"/api/v1/next-week/{plan_id}/approve",
                                                         json={"revision": 1, "collection_versions": selections,
                                                               "illustrated_worksheet_days": ["mon"]})
    assert response.status_code == 200, response.text
    result = asyncio.run(plan_approval._handler(_ctx(sent.pop("approval"))))
    assert result["status"] == "complete" and result["final"]["complete"] == 12
    assert set(sent) == set(pack.CORE) | set(pack.FORMATS)
    assert len({d["work_order"]["lesson_collection"]["version"] for d in sent.values()}) == 1
    for name, role, text in prompts:
        for expected in ("unit rate", REFERENCE["fact"], REFERENCE["example"], REFERENCE["visual"], REFERENCE["evidence"]):
            assert expected in text, (name, role, expected)
    for kind, payload in sent.items():
        roles = {role for k, role, _ in prompts if k == kind}
        assert {"writer", "qa"} <= roles
        if kind in {"worksheet", "student_slides"}:
            assert {"adapt", "adapt_check"} <= roles
        if kind == "student_slides":
            assert "tutorial" in roles
        if kind not in {"teacher_guide", "key_terms", "slide_deck", "vocab_cards"}:
            assert "rubric" in roles
        assert all(teacher["teacher_id"] not in t and group not in t for k, _, t in prompts if k == kind)
        assert "unit rate" in deck_patch.lesson_head({}, payload["work_order"])
    rows = _sql("""SELECT assignment_id::text, work_order, content_json, answer_key, file_paths, status
                   FROM assignments WHERE plan_id=%s AND teacher_id=%s AND class_id=%s""",
                plan_id, teacher["teacher_id"], group)
    assert len(rows) == 14
    for aid, order, content, key, views, status in rows:
        kind = order.get("delivery") or order["output_template_id"]
        assert status == "complete" and views["answer_key_html"]
        if kind == "worksheet":
            assert content["questions"][0]["visual"]["picture_counts"] is True
            assert 'class="table-count"' in views["student_html"]
            assert 'class="table-count"' in views["answer_key_html"]
        if kind == "teacher_guide":
            assert not views.get("student_html") and content["guide"]["checked"]
            continue
        assert views["student_html"]
        if kind == "key_terms":
            assert key_terms.blank(content) and len(key_terms.terms_of(content)) == 6
            assert TERMS[0][1] not in views["student_html"] and TERMS[0][1] in views["answer_key_html"]
        elif kind == "slide_deck":
            assert content["deck"]["slide_count"] == 11
        else:
            assert len(content["questions"]) == order["question_count"] == key["total_points"]
            if order.get("week_version_profile"):
                assert order["source_assignment_id"] == sent[kind]["assignment_id"]
                assert order["question_count"] == 3 and order["accommodation_versions"] == []
            if kind == "student_slides":
                assert content[student_slide_lesson.FIELD]["tutorial"]
            if kind == "task_cards":
                assert "Recording Sheet" in views["student_html"]
            if kind == "vocab_cards":
                assert TERMS[0][1] in views["student_html"] and TERMS[0][1] in views["answer_key_html"]
            elif kind != "warm_up":
                answer = key["answer_key"][0]["correct_answer"]
                assert answer not in views["student_html"] and answer in views["answer_key_html"]

    from src.lms_agents.tools import pack_changes
    from tests.test_pack_changes import Says
    stored = _sql("SELECT plan_data FROM lesson_plans WHERE plan_id=%s", plan_id)[0][0]
    index = next(i for i, e in enumerate(stored["generation_progress"]["materials"], 1)
                 if e["template"] == "worksheet")
    change = {"do": "edit", "sheet": f"S{index}", "ask": "Add a line for work on question two."}
    result = pack_changes.change_pack(plan_id, teacher["teacher_id"], "Change Monday's worksheet.",
                                      client=Says({"changes": [change]}))
    assert len(result["events"]) == 1, result["reply"]
    revision = result["events"][0]["work_order"]
    assert revision["accommodation_versions"] == ["504_extended_time"]
    assert revision["package_mode"] == "lesson" and revision["revision_action"] == "edit"
    prompt = crew._teacher_revision_section(revision)
    assert change["ask"] in prompt and "fresh wording" not in prompt


def test_prepare_rollback_retry_and_unavailable_items_stay_in_progress(monkeypatch):
    owner, group, plan = _insert(_data(), status="generating")
    original = crew.create_pending_assignment

    def interrupt(order, **kwargs):
        if order["output_template_id"] == "worksheet":
            raise RuntimeError("interrupted batch")
        return original(order, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(crew, "create_pending_assignment", interrupt)
        with pytest.raises(RuntimeError, match="interrupted batch"):
            planner.prepare_plan_materials(plan)
    assert not _sql("SELECT assignment_id FROM assignments WHERE plan_id=%s", plan)
    assert not _sql("SELECT 1 FROM lesson_plans WHERE plan_id=%s AND plan_data ? 'generation_progress'", plan)
    first = planner.prepare_plan_materials(plan)
    retry = planner.prepare_plan_materials(plan)
    assert [m["assignment_id"] for m in first["materials"]] == [m["assignment_id"] for m in retry["materials"]]
    ids = [m["assignment_id"] for m in first["materials"]]
    assert len(ids) == 12
    monkeypatch.setattr(planner, "_run_quality_safely", lambda *_: None)
    other = _new_class(owner)
    _sql("UPDATE assignments SET status='complete' WHERE plan_id=%s", plan)
    _sql("UPDATE assignments SET status='failed' WHERE assignment_id=%s", ids[0])
    _sql("UPDATE assignments SET class_id=%s, title='Private other class' WHERE assignment_id=%s", other, ids[1])
    _sql("DELETE FROM assignments WHERE assignment_id=%s", ids[2])
    assert planner.finalize_plan(plan) == dict(plan_id=plan, status="partial", done=12, total=12, complete=9, failed=3)
    (progress,) = _sql("SELECT plan_data->'generation_progress' FROM lesson_plans WHERE plan_id=%s", plan)[0]
    assert len(progress["materials"]) == 12
    assert [m["status"] for m in progress["assignments"][:3]] == ["failed"] * 3
    assert "Private other class" not in str(progress)
    _sql("UPDATE assignments SET status='failed' WHERE plan_id=%s AND class_id=%s", plan, group)
    assert planner.finalize_plan(plan)["status"] == "failed"


def test_package_checks_preserve_every_explicit_selection():
    for missing in ("key_terms", "slide_deck", "task_cards", "warm_up"):
        data = _data()
        day = data["daily_plans"][0]
        day["work_orders"] = [o for o in day["work_orders"] if o["output_template_id"] != missing]
        if missing == "warm_up":
            data["collection_versions"] = {"mon": {"warm_up": ["ell_beginner"]}}
        with pytest.raises(ValueError, match="Review"):
            planner._build_plan_work_orders("p", data, "g", "t", "Math", "6")


def test_unit_review_uses_previous_lesson_and_captions_but_keeps_storage_keys_private(monkeypatch):
    from tests.test_week_figures import FIG_A, FIG_B, KEY_A, _science_week

    data = _science_week()
    data["day_shape"] = {"period": 40, "by_lesson": True}
    for day, topic in zip(data["daily_plans"], ("Cells", "Tissues")):
        day.update(topic=topic, learning_objectives=[f"Describe {topic}."],
                   lesson_connections={"terms": [topic], "evidence": f"Draw and label {topic}."})
    data["daily_plans"] = package_request.prepare(data["daily_plans"], data["day_shape"],
                                                  package_request.PackageRequest(mode="unit"))
    orders = {(m["day"], m["template"]): m["work_order"] for m in
              planner._build_plan_work_orders("p", data, "g", "t", "Science", "6")}
    first, second, review = orders["mon", "worksheet"], orders["tue", "worksheet"], orders["tue", "warm_up"]
    assert review["topic"] == "Cells" and review["figures"] == first["figures"]
    assert first["lesson_collection"] == review["lesson_collection"] != second["lesson_collection"]
    assert [f["letter"] for f in review["figures"]] == [FIG_A["letter"]]
    assert [f["letter"] for f in second["figures"]] == [FIG_A["letter"], FIG_B["letter"]]
    for (day, kind), order in orders.items():
        if kind != "warm_up":
            assert order["lesson_collection"] == orders[day, "worksheet"]["lesson_collection"]
    captured = []

    def rubric(client, model, system, user, **kwargs):
        captured.append(user)
        return '{"answer_key":[]}'

    monkeypatch.setattr(crew, "_call_claude", rubric)
    crew.run_rubric_agent(None, review, {"questions": [], "figures": review["figures"]})
    assert FIG_A["caption"] in captured[0] and KEY_A not in captured[0]
    assert FIG_B["caption"] not in captured[0]


def test_incomplete_scoring_or_public_vocabulary_cannot_pass_a_package_check():
    order = {"package_mode": "lesson", "collection_item": "vocab_cards", "question_count": 6,
             "lesson_collection": REFERENCE}
    cards = {"questions": _items("vocab_cards", 6)}
    terms = crew.run_rubric_agent(None, order, cards)
    assert not crew._package_key_issues(order, cards, terms)
    cards["questions"][0]["question_text"] = "Other vocabulary"
    assert "unit rate" in " ".join(crew._package_key_issues(order, cards, terms))
    cards["questions"][0].pop("explanation")
    assert "example" in " ".join(crew._package_key_issues(order, cards, terms))
    terms["answer_key"][0]["points"] = 2
    assert any("total" in issue for issue in crew._package_key_issues(order, cards, terms))
    terms["answer_key"].pop()
    assert any("no key" in issue for issue in crew._package_key_issues(order, cards, terms))


def test_short_guided_notes_and_missing_examples_are_rejected_before_publication():
    notes = next(m["work_order"] for m in planner._build_plan_work_orders("p", _data(), "g", "t", "Math", "6")
                 if m["template"] == "key_terms")
    raw = {"groups": [{"terms": [dict(term=t, definition=d) for t, d, _ in TERMS]}]}
    raw["groups"][0]["terms"][0]["term"] = "amount"
    content, errors = key_terms.settle(raw, notes["key_terms"], notes, {})
    assert "unit rate" in " ".join(errors)
    with pytest.raises(key_terms.KeyTermsProblem, match="missing requested terms"):
        key_terms.store(notes, content, {}, "unused")


def test_removed_optional_item_keeps_siblings_and_undo_restores_its_support(monkeypatch):
    from src.lms_agents.tools import pack_changes
    from tests.test_pack_changes import Says

    data = _data()
    data["collection_versions"] = {"mon": {"homework_packet": ["504_extended_time"], "worksheet": ["ell_beginner"]}}
    owner, _, plan = _insert(data, status="generating")
    tid = owner["teacher_id"]
    monkeypatch.setattr(planner, "_run_quality_safely", lambda *_: None)
    batch = planner.prepare_plan_materials(plan)["materials"]
    _sql("UPDATE assignments SET status='complete' WHERE plan_id=%s", plan)
    planner.finalize_plan(plan)
    ref = {m["template"]: f"S{i}" for i, m in enumerate(batch, 1)}

    def stored():
        return _sql("SELECT plan_data FROM lesson_plans WHERE plan_id=%s", plan)[0][0]

    original = stored()
    for label, wanted, wrong in [("teacher slides", "slide_deck", "student_slides"),
                                 ("homework packet", "homework_packet", "worksheet"),
                                 ("guided notes", "key_terms", "teacher_guide")]:
        changes = [{"do": "remove", "sheet": ref[k]} for k in (wrong, wanted)]
        checked = pack_changes.checked(changes, original, "Remove Monday's " + label)
        assert [x["entry"]["template"] for x in checked] == [wanted]
    change = {"do": "remove", "sheet": ref["homework_packet"]}
    result = pack_changes.change_pack(plan, tid, "Remove Monday's homework packet.",
                                      client=Says({"changes": [change]}))
    assert result["applied"] and not result["events"]
    after = stored()
    assert after["collection_versions"] == {"mon": {"worksheet": ["ell_beginner"]}}
    assert "homework_packet" not in after["daily_plans"][0]["collection_additions"]
    assert after["generation_progress"]["total"] == 11
    pack_changes.undo_pack(plan, tid)
    restored = stored()
    assert restored["collection_versions"] == original["collection_versions"]
    assert restored["daily_plans"] == original["daily_plans"]
    assert restored["generation_progress"]["build_sig"] == original["generation_progress"]["build_sig"]

    revised = deepcopy(restored["daily_plans"][0])
    fact = "A dime is worth ten cents."
    revised["lesson_connections"]["fact"] = fact
    monkeypatch.setattr(pack_changes.plan_reviser, "revise_lessons", lambda *a, **kw:
                        {"changed": ["mon"], "reply": "Updated.", "days": [revised]})
    result = pack_changes.change_pack(plan, tid, "Change Monday's lesson to include dimes.",
                                      client=Says({"changes": [], "about_the_lesson": True}))
    jobs = [event["work_order"] for event in result["events"]]
    assert len(jobs) == 12, result["reply"]
    assert all(job["lesson_collection"]["fact"] == fact for job in jobs)
    supported = {job["output_template_id"]: job["accommodation_versions"] for job in jobs if job.get("week_versions")}
    assert supported == original["collection_versions"]["mon"]
