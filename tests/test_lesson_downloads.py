"""Private lesson downloads through real cookie sessions, RLS, Chromium and editable Office files."""
import io
from copy import deepcopy
from types import SimpleNamespace
from uuid import uuid4
from zipfile import ZipFile

import fitz
import pytest
from psycopg2.extras import Json

from src.lms_agents.crews.planning_crew import _build_plan_work_orders
from src.lms_agents.tools import lesson_archive, lesson_collection, lesson_downloads, teacher_guide, week_materials
from tests.test_billing_isolation import accounts
from tests.test_database_isolation import isolated


@pytest.mark.parametrize("deck", ["slide_deck", "student_slides"])
def test_private_kit_warns_about_worked_examples_during_independent_assessment(deck):
    materials = [lesson_downloads.Material("mon", deck, {"work_order": {}})]
    kit = lesson_downloads.Kit({}, materials, "1")
    assert b"close the slides" not in lesson_archive._private_index(kit)
    materials.append(lesson_downloads.Material("fri", "quiz_test", {"work_order": {}}))
    assert b"close the slides" in lesson_archive._private_index(kit)


def test_approved_rectangle_tables_share_one_class_sheet_without_private_data():
    rows = [["Plot", "Length in meters", "Width in meters"], ["A", 4, 2], ["B", 6, 3]]
    order = dict(package_mode="unit", subject="Math", illustrate_worksheet=True,
                 lesson_collection={"record": rows, "caption": "PRIVATE", "example": "PRIVATE"})
    days = ("mon", "tue", "wed", "thu", "fri")
    materials = [lesson_downloads.Material(day, "worksheet", {"work_order": deepcopy(order)}) for day in days]
    kit = lesson_downloads.Kit({"week_start_date": "2027-01-11"}, materials, "1")
    status = lesson_archive.summary(kit)
    assert status["class_files"] == status["handouts"] == 6
    assert status["keys"] == 5
    assert status["practice_files"] == 6 and status["assessment_files"] == 0
    for private in (True, False):
        plates = [f for f in lesson_archive.files(kit, private) if f.rectangle_record]
        assert len(plates) == 1 and plates[0].rectangle_record == {"record": rows}
        assert plates[0].path == "Class files/Shared diagrams/01 Rectangle grids.pdf"
    materials[-1].row["work_order"]["lesson_collection"]["record"][1][1] = 5
    assert len(list(lesson_archive._rectangle_sheets(kit))) == 2
    materials[-1].profile = "504_extended_time"
    assert len(list(lesson_archive._rectangle_sheets(kit))) == 1
    for m in materials:
        m.row["work_order"]["illustrate_worksheet"] = False
    assert not list(lesson_archive._rectangle_sheets(kit))


def test_private_dimensions_are_never_extracted_as_class_diagrams():
    shared = {"teacher_only": True, "record": [["Plot", "Length in meters", "Width in meters"],
                                                ["PRIVATE", 4, 2], ["B", 6, 3]]}
    order = dict(package_mode="unit", subject="Math", illustrate_worksheet=True, lesson_collection=shared)
    item = lesson_downloads.Material("mon", "worksheet", {"work_order": order})
    kit = lesson_downloads.Kit({"week_start_date": "2027-01-11"}, [item], "1")
    assert not list(lesson_archive._rectangle_sheets(kit))
    assert lesson_archive.summary(kit)["practice_files"] == 1
    assert not lesson_collection.table_fields(shared)


@pytest.mark.parametrize("built", ["unit"], indirect=True)
def test_private_dimensions_in_approved_day_hold_all_archives(built, monkeypatch):
    old = built.get().json()["revision"]
    day = built.data["daily_plans"][-1]
    day["lesson_connections"].update(teacher_only=True, record=[["Plot", "Length"], ["PRIVATE", 4]])
    built.update("UPDATE lesson_plans SET plan_data=%s WHERE plan_id=%s", Json(built.data), built.plan)
    monkeypatch.setattr(lesson_archive, "archive", lambda *a, **kw: pytest.fail("rendered a private source"))
    status = built.get().json()
    assert not status["ready"] and "teacher-only" in status["message"] and "PRIVATE" not in str(status)
    for audience in ("practice", "class", "teacher"):
        response = built.get(f"/{audience}.zip", revision=old)
        assert response.status_code == 409 and "teacher-only" in response.json()["message"]


@pytest.mark.parametrize("built", ["unit"], indirect=True)
def test_private_source_flag_alone_blocks_an_otherwise_matching_work_order(built):
    assert built.get().json()["ready"]
    built.update("""UPDATE assignments SET work_order=jsonb_set(work_order,
                    '{lesson_collection,teacher_only}', 'true') WHERE assignment_id=%s""", built.ids["worksheet"])
    assert not built.get().json()["ready"]
    assert built.get("/class.zip").status_code == 409


def test_practice_includes_only_reviewed_student_formats_and_no_private_kit():
    practice = lesson_downloads.Material("mon", "worksheet", {})
    quiz = lesson_downloads.Material("tue", "quiz_test", {})
    guide = lesson_downloads.Material("tue", "teacher_guide", {})
    separate = lesson_downloads.Material("wed", "worksheet", {}, "ell_beginner")
    for material in (quiz, guide, separate, lesson_downloads.Material("mon", "new_format", {})):
        assert not lesson_archive._practice_file(lesson_archive.File("Class files/worksheet.pdf", material, False))
    assert not lesson_archive._practice_file(lesson_archive.File("Class files/worksheet.pdf", practice, True))
    kit = lesson_downloads.Kit({"week_start_date": "2027-01-11"}, [quiz, guide, separate], "1")
    status = lesson_archive.summary(kit)
    assert status["assessment_files"] == 1 and status["practice_files"] == 0
    with pytest.raises(lesson_downloads.Unavailable, match="no practice files"):
        lesson_archive.archive(kit, teacher=False, practice_only=True)
    with pytest.raises(lesson_downloads.Unavailable, match="private teacher kit"):
        lesson_archive.archive(kit, teacher=True, practice_only=True)


def _data():
    orders = [week_materials.order(k, [], 1) for k in lesson_collection.CORE]
    days = [{"day": "mon", "title": "Meadow", "date": "2026-12-14", "topic": "Meadow",
             "learning_objectives": ["Describe a food chain."], "work_orders": orders,
             "procedures": [{"phase": "Teach", "description": "PRIVATEPROCEDURE", "duration_minutes": 15}]}]
    lesson_collection.add_to_lessons(days, list(lesson_collection.FORMATS))
    return {"grade_level": "5", "subject": "Science", "daily_plans": days, "day_shape": {"by_lesson": True},
            "collection_versions": {"mon": {"worksheet": ["ell_beginner"]}}}


def test_package_labels_and_footers_are_readable_without_a_standard():
    from src.lms_agents.tools import template_renderer, week_exports
    assert " · " not in template_renderer._print_footer("")
    assert "borders · " not in template_renderer._print_footer("", cut=True)
    assert " · <span" in template_renderer._print_footer(template_renderer._code_badges(["6.RP.A.2"]))
    view = week_exports.week_view({"plan_data": {"daily_plans": [{"day": "mon"}]}}, {},
                                   [{"day": "mon", "template": "teacher_guide", "title": "Teacher guide: Unit prices"}])
    assert view["days"][0]["materials"] == ["Teacher guide: Unit prices"]


def test_guide_projection_includes_only_visible_text_and_fits_a_long_table():
    from playwright.sync_api import sync_playwright
    from src.lms_agents.tools.teacher_guide_pages import board_print_document

    assert board_print_document({"guide": {"steps": [{"name": "Wait", "say": "Privately wait."}]}}) == ("", 0)
    picture = {"type": "data_table", "headers": ["Pond", "Location of the nutrient", "What happens?"],
               "rows": [["Dead leaf", "Inside the leaf", "Decomposers break the leaf down."],
                        ["Water", "Dissolved in pond water", "Algae take in the nutrient."],
                        ["Algae", "In the growing algae", "A water flea eats the algae."],
                        ["Water flea", "Inside the animal", "The water flea dies."]]}
    step = dict(name="Follow the matter", write="Decomposers release nutrients that producers can use.",
                picture=picture, say="KEEP PRIVATE", listen="PRIVATE EVIDENCE")
    html, count = board_print_document({"guide": {"steps": [step]}})
    item = lesson_archive.File("Board.pdf", SimpleNamespace(label="Test guide"), True, board_pages=count)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--no-sandbox"])
        try:
            page = browser.new_page(java_script_enabled=False, offline=True)
            page.emulate_media(media="print")
            data = lesson_archive._pdf(page, html, item)
            with fitz.open(stream=data, filetype="pdf") as doc:
                assert len(doc) == count == 1
                text = doc[0].get_text()
                assert "Follow the matter" in text and "nutrient" in text and "PRIVATE" not in text
            overlap = html.replace("</head>", "<style>table{transform:translateY(-180px)}</style></head>")
            with pytest.raises(lesson_archive.Unavailable, match="board pictures"):
                lesson_archive._pdf(page, overlap, item)
            # In a misconception slide the claim is above the table. Its private
            # explanation and the correct answer must remain in the guide.
            example = {"wrong": "The first row proves the leaf is alive.",
                       "why": "PRIVATE explanation", "pictures": [picture]}
            lead, count = board_print_document({"guide": {"mistake": example}})
            assert count == 1
            data = lesson_archive._pdf(page, lead, item)
            with fitz.open(stream=data, filetype="pdf") as doc:
                text = doc[0].get_text()
                assert "Is this right?" in text and "Dead leaf" in text and "PRIVATE" not in text
            overlap = lead.replace("</head>", "<style>table{transform:translateY(-58px)}</style></head>")
            with pytest.raises(lesson_archive.Unavailable, match="board pictures"):
                lesson_archive._pdf(page, overlap, item)
        finally:
            browser.close()


def _insert(cur, order, kind, parent=None):
    aid = str(uuid4())
    key = "Grass" if kind == "vocab_cards" else "PRIVATEKEY"
    q = {"question_number": 1, "question_text": "Which plant feeds the rabbit?", "answer": key,
         "points": 1, "explanation": "Study term" if kind == "vocab_cards" else "PRIVATEEXPLANATION"}
    content = {"title": "Meadow", "questions": [q]}
    if kind == "teacher_guide":
        guide = teacher_guide.clean({"hook": "What do you notice?",
                                     "steps": [{"name": "Trace", "say": "PRIVATEGUIDE",
                                                "write": "Trace the path.", "minutes": 4}]})
        content = teacher_guide.content_of(guide, {})
    elif kind == "slide_deck":
        content["deck"] = {"title": "Meadow", "teach": [{"title": "Meadow", "bullets": ["Draw a path."]}],
                           "practice_notes": {"1": "PRIVATENOTE"}}
    elif kind == "key_terms":
        content = {"title": "Plants", "groups": [{"title": "", "terms": [
            {"n": 1, "term": "Producer", "definition": "PRIVATEDEFINITION"}]}], "layout": {"definitions": "blank"}}
    elif kind == "worksheet":
        q["visual"] = {"type": "data_table", "headers": ["Grass", "Days"], "rows": [["Green", "5"]]}
    if parent:
        content["instructions"] = "SEPARATEVERSION"
        order = {**order, "source_assignment_id": parent, "week_version_profile": "ell_beginner",
                 "work_order_id": "ACCOM-ell_beginner", "accommodation_versions": []}
        order.pop("week_versions", None)
    if order.get("package_mode") and kind not in ("teacher_guide", "key_terms"):
        if kind == "student_slides":
            content["student_slide_lesson"] = {"tutorial": ["Follow a meadow food chain."]}
        content["questions"] = [
            {**q, "question_number": n, "question_text": f"{q['question_text']} ({n})"}
            for n in range(1, order["question_count"] + 1)]
    rubric = {"answer_key": [{"question_number": item["question_number"], "correct_answer": key, "points": 1}
                             for item in content.get("questions", [])]}
    cur.execute("""INSERT INTO assignments(assignment_id,teacher_id,class_id,plan_id,work_order_id,work_order,
                title,output_template_id,output_format,status,content_json,answer_key,source_assignment_id,file_paths,qa_report)
                VALUES (%s,%s,%s,%s,%s,%s,'../../Unsafe',%s,'html','complete',%s,%s,%s,%s,%s)""",
                (aid, order["teacher_id"], order["class_id"], order["plan_id"], order["work_order_id"],
                 Json(order), order["output_template_id"], Json(content), Json(rubric), parent,
                 Json({"student_html": "STALEPRIVATEHTML", "answer_key_html": "STALEKEYHTML"}), Json({"approved": True})))
    return aid


@pytest.fixture
def built(isolated, accounts, request):
    (owner, _, client), (_, _, outsider) = isolated
    admin, plan, second_class = accounts[2], str(uuid4()), str(uuid4())
    data = _data()
    if getattr(request, "param", None) == "unit":
        from tests.test_package_request import outline
        data = outline(5)
        data["collection_versions"] = {day["day"]: {"worksheet": ["ell_beginner"]} for day in data["daily_plans"]}
    jobs = _build_plan_work_orders(plan, data, owner, owner, "Science", "5")
    entries, ids = [], {}
    with admin, admin.cursor() as cur:
        cur.execute("""INSERT INTO classes(class_id,teacher_id,name,subject,grade_level,school_year)
                       VALUES (%s,%s,'Different group','Science',5,'2026-27')""", (second_class, owner))
        cur.execute("""INSERT INTO lesson_plans(plan_id,teacher_id,class_id,week_start_date,duration_type,
                       status,approved_at,plan_data) VALUES (%s,%s,%s,'2026-12-14','week','complete',now(),%s)""",
                    (plan, owner, owner, Json(data)))
        for job in jobs:
            kind = job["template"]
            aid = ids[kind] = _insert(cur, job["work_order"], kind)
            entries.append(dict(day=job["day"], assignment_id=aid, status="complete", template=kind))
            if kind == "worksheet":
                ids["support"] = _insert(cur, job["work_order"], kind, aid)
        data["generation_progress"] = dict(total=len(entries), completed=len(entries),
                                           assignments=entries, materials=deepcopy(entries))
        cur.execute("UPDATE lesson_plans SET plan_data=%s WHERE plan_id=%s", (Json(data), plan))
    path = f"/api/v1/next-week/{plan}/downloads"

    def get(suffix="", *, who=client, group=owner, **params):
        return who.get(path + suffix, params={"class_id": group, **params})

    def update(query, *args):
        with admin, admin.cursor() as cur:
            cur.execute(query, args)

    try:
        yield SimpleNamespace(get=get, update=update, ids=ids, data=data, plan=plan, other=outsider,
                              owner=owner, group=second_class)
    finally:
        update("DELETE FROM assignments WHERE plan_id=%s", plan)
        update("DELETE FROM lesson_plans WHERE plan_id=%s", plan)


def _unzip(response):
    assert response.status_code == 200, response.content[:280]
    assert "no-store" in response.headers["cache-control"]
    assert response.headers["content-type"] == "application/zip"
    text = []
    with ZipFile(io.BytesIO(response.content)) as archive:
        paths = archive.namelist()
        for name in paths:
            assert ".." not in name and "Unsafe" not in name
            data = archive.read(name)
            if name.endswith(".pdf"):
                with fitz.open(stream=data, filetype="pdf") as doc:
                    assert len(doc)
                    if name.endswith("Board pictures.pdf"):
                        assert name.startswith("Private/Guides/")
                        assert len(doc) == 2
                        assert "What do you notice?" in doc[0].get_text()
                        assert "Trace the path." in doc[1].get_text()
                        for page in doc:
                            assert "PRIVATEGUIDE" not in page.get_text()
                            assert abs(page.rect.width / page.rect.height - 16 / 9) < .01
                    text.extend(page.get_text() for page in doc)
            elif name.endswith((".pptx", ".docx")):
                with ZipFile(io.BytesIO(data)) as office:
                    text.extend(office.read(x).decode() for x in office.namelist() if x.endswith(".xml"))
            else:
                text.append(data.decode())
    return paths, " ".join(text)


def test_practice_zip_removes_midweek_assessments_before_rendering_and_keeps_public_study_cards(built, monkeypatch):
    # This quiz is among the Monday jobs rather than the last job of a unit.
    built.update("UPDATE assignments SET content_json=jsonb_set(content_json, '{questions,0,question_text}', %s), "
                 "key_corrections=%s WHERE assignment_id=%s",
                 Json("QUIZONLY Which animal consumes grass?"), Json({"1": "CORRECTEDKEY"}), built.ids["quiz_test"])
    status = built.get().json()
    assert status["ready"] and status["practice_files"] == 10 and status["assessment_files"] == 1
    rendered = []
    render = lesson_archive._letter_pages

    def observe(item):
        rendered.append(item.material.template)
        return render(item)

    monkeypatch.setattr(lesson_archive, "_letter_pages", observe)
    response = built.get("/practice.zip", revision=status["revision"])
    paths, text = _unzip(response)
    assert '"lulia-2026-12-14-practice-only.zip"' in response.headers["content-disposition"]
    assert len(paths) == len(set(paths)) == status["practice_files"]
    assert all(path.startswith("Class files/") and "quiz" not in path.lower() for path in paths)
    assert "quiz_test" not in rendered and "teacher_guide" not in rendered
    assert sum(path.endswith(".pptx") for path in paths) == 2
    assert "Study term" in text and "Which plant" in text
    for marker in ("PRIVATE", "QUIZONLY", "CORRECTEDKEY", "SEPARATEVERSION", "ell_beginner", "Answer Key",
                   "answer_key", "STALEKEYHTML"):
        assert marker not in text


def test_practice_requires_current_revision_even_if_only_the_omitted_quiz_changes(built, monkeypatch):
    old = built.get().json()["revision"]
    assert built.get("/practice.zip").status_code == 409
    built.update("UPDATE assignments SET key_corrections=%s WHERE assignment_id=%s",
                 Json({"1": "new key"}), built.ids["quiz_test"])
    assert built.get("/practice.zip", revision=old).status_code == 409
    current = built.get().json()["revision"]

    def during_build(*_, **kwargs):
        built.update("UPDATE assignments SET key_corrections=%s WHERE assignment_id=%s",
                     Json({"1": "changed again"}), built.ids["quiz_test"])
        return b"never released"

    monkeypatch.setattr(lesson_archive, "archive", during_build)
    response = built.get("/practice.zip", revision=current)
    assert response.status_code == 409 and b"never released" not in response.content


def test_every_approved_format_in_real_class_and_private_downloads(built):
    built.update("UPDATE assignments SET key_corrections=%s WHERE assignment_id=%s",
                 Json({"1": "CORRECTEDKEY"}), built.ids["quiz_test"])
    status = built.get().json()
    assert status["ready"], status
    assert status["class_files"] == 11 and status["handouts"] == 9 and status["keys"] == 11
    assert status["guides"] == status["support_copies"] == status["teaching_slides"] == status["response_slides"] == 1
    paths, student = _unzip(built.get("/class.zip", revision=status["revision"]))
    assert len(paths) == 11 and all(path.startswith("Class files/") for path in paths)
    assert sum(path.endswith(".pptx") for path in paths) == 2
    assert "turn it in on Google Classroom" not in student
    assert "your teacher’s directions" in student
    assert all(mark not in student for mark in (
        "PRIVATE", "CORRECTEDKEY", "SEPARATEVERSION", "ell_beginner", "Answer Key", "answer_key", "ELL —"))
    assert "Which plant" in student and "Grass" in student and "Green" in student
    paths, teacher = _unzip(built.get("/teacher.zip"))
    assert len(paths) == 11 + 11 + 1 + 1 + 1 + 2
    assert sum(path.endswith("Board pictures.pdf") for path in paths) == 1
    assert all(mark in teacher for mark in ("PRIVATEKEY", "PRIVATEGUIDE", "PRIVATENOTE", "PRIVATEPROCEDURE",
                                          "CORRECTEDKEY", "SEPARATEVERSION", "PRIVATEDEFINITION", "ELL —"))
    assert "STALEPRIVATEHTML" not in teacher and "STALEKEYHTML" not in teacher
    assert any(path.startswith("Private/Separate copies/") for path in paths)


@pytest.mark.parametrize("built", ["unit"], indirect=True)
def test_short_unit_keeps_all_days_and_separate_keys_and_supports(built):
    status = built.get().json()
    assert status["ready"], status
    assert status["class_files"] == 31
    assert status["assessment_files"] == 1 and status["practice_files"] == 30
    assert status["guides"] == status["support_copies"] == status["teaching_slides"] == status["response_slides"] == 5
    paths, teacher = _unzip(built.get("/teacher.zip"))
    assert len(paths) == len(set(paths)) == 31 + 5 + 35 + 5 + 5 + 2
    assert sum(path.endswith("Board pictures.pdf") for path in paths) == 5
    assert sum(path.startswith("Private/Separate copies/") for path in paths) == 5
    for day in week_materials.DAY_NAMES.values():
        assert any(path.startswith(f"Class files/{day}/") for path in paths)
        assert any(path.startswith(f"Private/Guides/{day}/") for path in paths)
    assert "SEPARATEVERSION" in teacher


@pytest.mark.parametrize("built", ["unit"], indirect=True)
def test_unit_warm_up_only_uses_the_scheduled_earlier_lesson(built):
    assert built.get().json()["ready"]
    # Friday reviews Thursday. Neither the new lesson nor an unrelated earlier one is approved.
    for day in ("fri", "mon"):
        built.update("UPDATE assignments SET work_order=jsonb_set(work_order,'{lesson_collection,day}',%s) "
                     "WHERE assignment_id=%s", Json(day), built.ids["warm_up"])
        assert not built.get().json()["ready"]
        assert built.get("/class.zip").status_code == 409


def test_wrong_teacher_class_and_injected_assignment_do_not_disclose_rows(built):
    for suffix in ("", "/class.zip", "/practice.zip", "/teacher.zip"):
        assert built.get(suffix, who=built.other).status_code == 404
        assert built.get(suffix, group=built.group).status_code == 404
    built.update("UPDATE assignments SET class_id=%s WHERE assignment_id=%s", built.group, built.ids["worksheet"])
    assert not built.get().json()["ready"]
    assert built.get("/class.zip").status_code == 409
    assert built.get("/teacher.zip").status_code == 409
    assert built.get("/practice.zip", revision="a" * 64).status_code == 409


@pytest.mark.parametrize("change", ["unapproved", "missing job", "duplicate", "missing key", "bad quiz",
                                    "missing key view", "revealed label", "missing figure", "wrong points",
                                    "missing support", "duplicate support", "cross class support", "unknown format", "quarantined"])
def test_no_partial_downloads_or_unscoped_supports(built, change):
    data = built.data
    jobs = data["generation_progress"]["materials"]
    if change == "unapproved":
        built.update("UPDATE lesson_plans SET approved_at=NULL WHERE plan_id=%s", built.plan)
    if change == "missing job":
        jobs.pop()
    if change == "duplicate":
        jobs[0]["assignment_id"] = jobs[1]["assignment_id"]
    if change == "missing key":
        built.update("UPDATE assignments SET answer_key=%s WHERE assignment_id=%s", Json({}), built.ids["task_cards"])
    if change == "missing key view":
        built.update("UPDATE assignments SET file_paths=file_paths - 'answer_key_html' WHERE assignment_id=%s",
                     built.ids["task_cards"])
    if change == "revealed label":
        built.update("""UPDATE assignments SET content_json=jsonb_set(content_json,
                     '{questions,0,visual,reveal}','true') WHERE assignment_id=%s""", built.ids["worksheet"])
    if change == "missing figure":
        built.update("""UPDATE assignments SET content_json=jsonb_set(content_json,
                     '{questions,0,question_text}','"Look at Figure B."') WHERE assignment_id=%s""", built.ids["worksheet"])
    if change == "wrong points":
        built.update("UPDATE assignments SET answer_key=jsonb_set(answer_key,'{answer_key,0,points}','5') "
                     "WHERE assignment_id=%s", built.ids["worksheet"])
    if change == "bad quiz":
        built.update("UPDATE assignments SET qa_report=%s WHERE assignment_id=%s",
                     Json({"approved": False}), built.ids["quiz_test"])
    if change == "quarantined":
        built.update("UPDATE assignments SET work_order=jsonb_set(work_order,'{quarantined}','true') "
                     "WHERE assignment_id=%s", built.ids["support"])
    if change == "missing support":
        built.update("DELETE FROM assignments WHERE assignment_id=%s", built.ids["support"])
    if change == "duplicate support":
        data["collection_versions"]["mon"]["worksheet"].append("ell_beginner")
    if change == "cross class support":
        built.update("UPDATE assignments SET class_id=%s WHERE assignment_id=%s", built.group, built.ids["support"])
    if change == "unknown format":
        data["daily_plans"][0]["work_orders"][0]["output_template_id"] = "interactive"
    built.update("UPDATE lesson_plans SET plan_data=%s WHERE plan_id=%s", Json(data), built.plan)
    status = built.get().json()
    assert not status["ready"] and status["message"]
    assert "PRIVATE" not in str(status)
    for audience in ("class", "teacher"):
        assert built.get(f"/{audience}.zip").status_code == 409


@pytest.mark.parametrize("report", [
    {"approved": True, "defects": [{"severity": "blocking", "what": "PRIVATE"}]},
    {"approved": False, "checks": {"factual_accuracy": {"pass": False, "notes": "PRIVATE"}}},
    {"approved": False, "checks": {"assessment_revision": {"pass": False}}},
    {"key_check": {"problems": ["PRIVATE"]}},
])
def test_package_stops_for_an_unresolved_non_quiz_review(built, report):
    built.update("UPDATE assignments SET qa_report=%s WHERE assignment_id=%s", Json(report), built.ids["worksheet"])
    status = built.get().json()
    assert not status["ready"] and "PRIVATE" not in str(status)
    assert built.get("/class.zip").status_code == 409


def test_review_copy_and_minor_notes_are_signposted_without_checker_text(built):
    report = {"approved": False, "checks": {"assessment_revision": {"pass": False}}}
    built.update("UPDATE assignments SET qa_report=%s WHERE assignment_id=%s", Json(report), built.ids["support"])
    note = {"approved": True, "defects": [{"severity": "minor", "what": "PRIVATE"}]}
    built.update("UPDATE assignments SET qa_report=%s WHERE assignment_id=%s", Json(note), built.ids["worksheet"])
    status = built.get().json()
    assert status["ready"] and status["support_copies"] == 1
    assert len(status["review_materials"]) == 1 and "PRIVATE" not in str(status)


def test_hint_warnings_locate_questions_without_leaking_content(built):
    report = {"defects": [
        {"severity": "minor", "kind": "answer_given_away", "question": n, "what": "PRIVATE answer"}
        for n in [2, 1, 2, "PRIVATE", None, False, 9000]
    ]}
    built.update("UPDATE assignments SET qa_report=%s WHERE assignment_id=%s", Json(report), built.ids["worksheet"])
    status = built.get().json()
    assert "PRIVATE" not in str(status)
    assert list(status["review_cues"].values()) == ["Check whether a hint or example reveals the answer to questions 1, 2."]


def test_mixed_review_notes_reach_the_teacher_without_printing_checker_data(built):
    report = {"approved": True, "defects": [
        {"severity": "minor", "kind": "polish", "question": 8, "fix": "PRIVATE"},
        {"severity": "minor", "kind": "off_topic", "question": "PRIVATE"},
        {"severity": "minor", "kind": "cannot_answer", "question": 1},
        {"severity": "minor", "kind": "PRIVATE", "question": True},
    ]}
    built.update("UPDATE assignments SET qa_report=%s WHERE assignment_id=%s", Json(report), built.ids["worksheet"])
    status = built.get().json()
    assert status["ready"] and "PRIVATE" not in str(status)
    cue, = status["review_cues"].values()
    assert "evidence for question 1" in cue and "Compare question 8 with the key" in cue
    assert "lesson goal" in cue
    with ZipFile(io.BytesIO(built.get("/teacher.zip").content)) as package:
        note = package.read("Read first - private.txt").decode()
        assert cue in note and "PRIVATE" not in note


def test_homework_schedule_follows_actual_pages():
    from src.lms_agents.tools.template_renderer import packet_schedule_issues
    questions = [dict(question_number=i, question_text="Monday had 3 sightings. How many more did Tuesday have?")
                 for i in range(1, 11)]
    packet = dict(questions=questions, instructions="Complete two questions each night.")
    assert not packet_schedule_issues(packet)
    packet["questions"] = questions[:8]
    assert len(packet_schedule_issues(packet)) == 1
    packet["instructions"] = "Check your work each night."
    questions[7]["question_text"] = "Thursday. Read the last two rows."
    assert "Friday" in packet_schedule_issues(packet)[0]
    questions[7]["question_text"] = "Friday Review: Read the last two rows."
    assert not packet_schedule_issues(packet)


@pytest.mark.parametrize("directions", ["15 minutes. Show your work.", "Tiempo límite: 15 minutos. Responde."])
def test_conflicting_quiz_duration_blocks_distribution_until_corrected(built, directions):
    quiz = built.ids["quiz_test"]
    built.update("UPDATE assignments SET work_order = work_order || %s, "
                 "content_json=jsonb_set(content_json,'{instructions}',%s) WHERE assignment_id=%s",
                 Json({"assessment_plan": {"minutes": 13}}), Json(directions), quiz)
    status = built.get().json()
    assert not status["ready"] and "13" in str(status) and "15" in str(status)
    assert built.get("/class.zip").status_code == 409
    assert built.get("/teacher.zip").status_code == 409
    built.update("UPDATE assignments SET content_json=jsonb_set(content_json,'{instructions}',%s) "
                 "WHERE assignment_id=%s", Json(directions.replace("15", "13")), quiz)
    assert built.get().json()["ready"]


def test_weekday_mismatch_holds_both_downloads(built):
    built.update("UPDATE assignments SET content_json=jsonb_set(content_json,'{instructions}',%s) "
                 "WHERE assignment_id=%s", Json("Solve 99 problems per night."), built.ids["homework_packet"])
    status = built.get().json()
    assert not status["ready"] and "nightly directions" in str(status)
    assert built.get("/class.zip").status_code == 409
    assert built.get("/teacher.zip").status_code == 409


def test_refresh_race_and_size_guard_cannot_return_stale_data(built, monkeypatch):
    revision = built.get().json()["revision"]
    built.update("UPDATE assignments SET key_corrections=%s WHERE assignment_id=%s",
                 Json({"1": "CORRECTEDKEY"}), built.ids["worksheet"])
    assert built.get("/class.zip", revision=revision).status_code == 409
    with monkeypatch.context() as m:
        m.setattr(lesson_downloads, "MAX_INPUT", 100)
        assert built.get("/class.zip").status_code == 409
    with monkeypatch.context() as m:
        m.setattr(lesson_archive, "MAX_BYTES", 10)
        assert built.get("/teacher.zip").status_code == 409

    def during_build(*_, **kwargs):
        built.update("UPDATE lesson_plans SET status='discarded' WHERE plan_id=%s", built.plan)
        return b"never released"

    monkeypatch.setattr(lesson_archive, "archive", during_build)
    response = built.get("/class.zip")
    assert response.status_code == 409 and b"never released" not in response.content
