"""Every period of a Studio course shares its teacher's selected, state-specific catalog."""
import io
import json
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from src.lms_agents.main import app
from src.lms_agents.tools.auth import make_token
from src.lms_agents.tools.db import get_connection
from tests.test_curriculum_tabs import lists  # noqa: F401 - shared fixture
from tests.test_print_for_class import _sql


@pytest.fixture
def catalog():
    teacher, other, course, p2, p4, frame, algebra, matrices, grade7 = [str(uuid4()) for _ in range(9)]
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            for owner in (teacher, other):
                cur.execute("""INSERT INTO teachers (teacher_id, email, name, state_code, workspace_environment)
                               VALUES (%s, %s, 'Teacher', 'OH', 'high_school')""", (owner, owner+'@example.com'))
            cur.execute("INSERT INTO teacher_courses (course_id, teacher_id, name, subject) VALUES (%s,%s,'Algebra I','Mathematics')",
                        (course, teacher))
            for period, grade, section in [('2', '9', p2), ('4', '10', p4)]:
                cur.execute("""INSERT INTO classes (class_id, teacher_id, name, course_id, subject, period, grade_level, school_year)
                               VALUES (%s,%s,'Algebra I',%s,'Math',%s,%s,'2026-2027')""", (section, teacher, course, period, grade))
            cur.execute("""INSERT INTO standards_frameworks (framework_id, name, tier, state_code, priority)
                           VALUES (%s,'Test Ohio Math','state','OH',2)""", (frame,))
            for key, code, grade in [(algebra, 'A.REI.5', '9-12'), (matrices, '(+)A.REI.8', '11'), (grade7,'7.RP.2','7')]:
                cur.execute("""INSERT INTO standards (standard_id,framework_id,code,description,grade_level,subject,domain)
                               VALUES (%s,%s,%s,%s,%s,'Math','Equations')""", (key, frame, code, code+' test wording', grade))
        conn.commit()
        yield TestClient(app), (teacher, other), (p2, p4), (algebra, matrices, grade7)
    finally:
        conn.rollback()
        with conn.cursor() as cur:
            cur.execute("DELETE FROM standards_frameworks WHERE framework_id=%s", (frame,))
            cur.execute("DELETE FROM lesson_plans WHERE teacher_id=%s", (teacher,))
            cur.execute("DELETE FROM create_threads WHERE teacher_id=%s", (teacher,))
            cur.execute("DELETE FROM assignments WHERE teacher_id=%s", (teacher,))
            cur.execute("DELETE FROM class_intelligence WHERE class_id IN (%s,%s)", (p2,p4))
            cur.execute("DELETE FROM curriculum_calendar WHERE class_id IN (%s,%s)", (p2,p4))
            cur.execute("DELETE FROM classes WHERE teacher_id=%s", (teacher,))
            cur.execute("DELETE FROM teachers WHERE teacher_id IN (%s,%s)", (teacher, other))
        conn.commit()
        conn.close()


def test_indiana_publication_matches_need_an_explicit_save_across_periods(catalog, monkeypatch):
    from copy import deepcopy
    from src.lms_agents.tools import indiana_course_evidence as evidence
    from src.lms_agents.tools.standards_sources import wording_digest

    client, (owner, other), (p2, p4), (exact, previous, _) = catalog
    sample = deepcopy(evidence.registry())
    source = sample["courses"]["Economics"]
    source["wording"]["E.1.1"] = wording_digest("Compare two choices.")
    source["normalized_words"]["E.1.1"] = wording_digest("compare two choices")
    monkeypatch.setattr(evidence, "registry", lambda: sample)
    _sql("UPDATE teachers SET state_code='IN' WHERE teacher_id=%s", owner)
    _sql("UPDATE teacher_courses SET name='Economics', subject='Social Studies' WHERE teacher_id=%s", owner)
    _sql("UPDATE classes SET name='Economics', subject='Social Studies' WHERE teacher_id=%s", owner)
    _sql("""UPDATE standards_frameworks SET state_code='IN' WHERE framework_id=(
            SELECT framework_id FROM standards WHERE standard_id=%s)""", exact)
    for key, text in [(previous, "An older statement."), (exact, "Compare two choices.")]:
        _sql("""UPDATE standards SET code='E.1.1', subject='Social Studies', domain='Choices', description=%s
                WHERE standard_id=%s""", text, key)

    headers = {"Authorization": "Bearer " + make_token(owner, owner+"@example.com")}
    foreign = {"Authorization": "Bearer " + make_token(other, other+"@example.com")}
    path = f"/api/v1/classes/{p2}/course-standards"
    options = client.get(path, params={"include_available": True}, headers=headers).json()
    assert options["standards"] == [] and options["course_evidence"]["pages"][exact] == 5
    assert exact in options["suggested_standard_ids"] and previous not in options["suggested_standard_ids"]
    assert client.get(path, params={"include_available": True}, headers=foreign).status_code == 404
    assert client.get(path, headers=headers).json()["standards"] == []
    assert client.put(path, headers=headers, json={"standard_ids": [exact]}).status_code == 200
    applied = client.get(f"/api/v1/classes/{p4}/course-standards", headers=headers).json()
    assert applied["source"] == "teacher" and "course_evidence" not in applied
    assert [s["standard_id"] for s in applied["standards"]] == [exact]

    # Simulate a teacher who saved a previous edition before the new import.
    _sql("UPDATE course_standard_selections SET standard_ids=ARRAY[%s::uuid] WHERE course_id=%s",
         previous, applied["course_id"])
    options = client.get(path, params={"include_available": True}, headers=headers).json()
    assert [s["standard_id"] for s in options["standards"]] == [previous]
    assert exact not in options["suggested_standard_ids"]
    assert options["course_evidence"]["updates"][previous] == {
        "standard_id": exact, "description": "Compare two choices.", "page": 5,
    }
    assert client.put(path, headers=headers, json={"standard_ids": [exact, previous]}).status_code == 422
    assert client.put(path, headers=foreign, json={"standard_ids": [exact]}).status_code == 404
    assert client.get(path, headers=headers).json()["standards"][0]["standard_id"] == previous
    assert client.put(path, headers=headers, json={"standard_ids": [exact]}).status_code == 200
    reopened = client.get(f"/api/v1/classes/{p4}/course-standards", headers=headers).json()
    assert [s["standard_id"] for s in reopened["standards"]] == [exact]


def test_edit_course_for_both_periods_and_keep_it_private(catalog):
    client, (owner, other), (p2, p4), (algebra, matrices, grade7) = catalog
    headers = {"Authorization": "Bearer " + make_token(owner, owner+'@example.com')}
    foreign = {"Authorization": "Bearer " + make_token(other, other+'@example.com')}
    def path(section):
        return f"/api/v1/classes/{section}/course-standards"

    def get(section):
        return client.get(path(section), headers=headers).json()

    def put(ids):
        return client.put(path(p2), headers=headers, json={"standard_ids": ids})

    defaults = get(p2)
    assert defaults["source"] == "recommended"
    assert "A.REI.5" in {s["code"] for s in defaults["standards"]}
    assert "(+)A.REI.8" not in {s["code"] for s in defaults["standards"]}
    assert "available_standards" not in defaults
    options = client.get(path(p2), params={"include_available": True}, headers=headers).json()
    # The state may contain additional fixtures on a loaded developer database.
    available = {s["code"]: s["standard_id"] for s in options["available_standards"]}
    assert "7.RP.2" not in available
    selected = available["(+)A.REI.8"]
    assert put([selected]).status_code == 200
    assert [s["standard_id"] for s in get(p4)["standards"]] == [selected]
    assert put([grade7]).status_code == 422
    assert client.get(path(p4), headers=foreign).status_code == 404
    assert client.put(path(p4), headers=foreign, json={"standard_ids":[]}).status_code == 404
    assert get(p4)["source"] == "teacher"
    assert put([]).status_code == 200
    assert get(p4)["standards"] == []  # saving an empty selection does not reinstate state defaults


def test_missing_state_catalog_requires_explicit_national_choice(catalog, lists, monkeypatch):
    from src.lms_agents.crews import assignment_crew, planning_crew
    from src.lms_agents.routers import assignments
    from src.lms_agents.tools import class_standards, create_orchestrator, curriculum_generator, plan_ahead, week_focus, year_plan
    from tests.test_week_focus import FakeModel, _day

    client, (owner, _), (p2, p4), (_, _, grade7) = catalog
    headers = {"Authorization": "Bearer " + make_token(owner, owner+'@example.com')}
    path = f"/api/v1/classes/{p2}/course-standards"
    other_period = f"/api/v1/classes/{p4}/course-standards"
    # Deliberately use a test state code with no local high school math catalog.
    _sql("UPDATE teachers SET state_code='ZZ' WHERE teacher_id=%s", owner)
    code = 'CCSS.Math.Content.HSA.REI.B.3'
    lists('national', [(code, "Solve a linear equation.", 'High School', 'Math', ''),
                       ('CCSS.Math.Content.HSG.CO.A.2', 'Model transformations.', '11–12', 'Math', 'Geometry'),
                       ('7.ONLY', 'A middle school skill.', '7', 'Math', 'Algebra'),
                       ('CHEM.ONLY', 'A chemistry skill.', '9-12', 'Science', 'Chemistry')], name='National math')
    catalog_options = client.get(path, params={'include_available': True}, headers=headers).json()
    assert catalog_options['source'] == 'unmapped' and catalog_options['standards'] == []
    assert catalog_options['available_tier'] == 'national' and not catalog_options['is_fallback']
    options = {s['code']: s for s in catalog_options['available_standards']}
    assert '7.ONLY' not in options and 'CHEM.ONLY' not in options
    selected = options[code]
    assert selected['standard_id'] in catalog_options['suggested_standard_ids']
    assert options['CCSS.Math.Content.HSG.CO.A.2']['standard_id'] not in catalog_options['suggested_standard_ids']
    def put(ids, **extra):
        return client.put(path, headers=headers, json={'standard_ids': ids, **extra})
    assert put([selected['standard_id']]).status_code == 422
    assert put([grade7], tier='national').status_code == 422
    assert put([selected['standard_id']], tier='national').status_code == 200
    chosen = client.get(other_period, headers=headers).json()
    assert chosen['is_fallback'] and chosen['source'] == 'teacher'
    assert chosen['standards'][0]['standard_id'] == selected['standard_id']
    assert chosen['standards'][0]['state_code'] is None
    assert chosen['units'][0]['unit_id'] and chosen['units'][0]['name'] == 'Algebra I'
    picker = curriculum_generator.units_for_class(p2, '9', 'Math', 'ZZ')
    assert picker['is_fallback'] and picker['framework_name'] == selected['framework_name']
    assert picker['available_tier'] == 'national'
    info = {'teacher_id': owner, 'state_code': 'ZZ', 'grade_level': '9', 'subject': 'Math'}
    assert [group['codes'] for group in year_plan._groups(p2, info, 'state', set())] == [[code]]
    week = week_focus.focus_options(p2)
    assert week['source'] == 'national' and week['framework_name'] == selected['framework_name']

    # Loading a state edition bearing the same printed code does not rewrite this course's choice.
    state_frame = lists('state', [(code, 'Different state wording.', '9-12', 'Math', 'Algebra')], state='ZZ')
    current = client.get(path, params={'include_available': True}, headers=headers).json()
    assert current['available_tier'] == 'state' and current['is_fallback']
    assert current['standards'][0]['framework_id'] == selected['framework_id']
    detail = class_standards.standard_detail(p4, code)
    assert detail['framework_name'] == selected['framework_name'] and detail['description'] == selected['description']
    posted = []
    async def capture(_, work_order):
        posted.append(work_order)
    monkeypatch.setattr(assignments, 'dispatch_generation', capture)
    monkeypatch.setattr(create_orchestrator, 'shelf_cards', lambda *args: [])
    turn = client.post('/api/v1/create/turns', headers=headers, json={
        'action': 'from_catalog', 'class_id': p4, 'template_id': 'worksheet', 'catalog_standard_id': selected['standard_id'],
    })
    assert turn.status_code == 200, turn.text
    assert posted[0]['catalog_standards'][0]['framework_id'] == selected['framework_id']
    shelf_turn = client.post('/api/v1/create/turns', headers=headers, json={
        'action': 'from_standard', 'class_id': p4, 'template_id': 'worksheet', 'standard_code': code,
    })
    assert shelf_turn.status_code == 200, shelf_turn.text
    assert posted[-1]['catalog_standards'][0]['framework_id'] == selected['framework_id']
    assert len(posted) == 2
    lesson_codes = []
    def capture_lesson(info, name, chosen, *args, **kwargs):
        lesson_codes.extend(chosen)
        return [{"days": 1, "title": "Equations"}]
    monkeypatch.setattr(plan_ahead, 'write_lessons', capture_lesson)
    year_plan._lulia_lessons({**info, 'class_id': p4, 'course_id': chosen['course_id']}, owner,
                             {'name': 'Algebra'}, [code], 1)
    assert lesson_codes == [{'code': code, 'description': selected['description']}]
    model = FakeModel({'daily_plans': [_day('mon', 'Linear equations', (code,))]})
    monkeypatch.setattr(planning_crew, '_get_client', lambda: model)
    monkeypatch.setattr(planning_crew, 'generate_brief', lambda **kw: None)
    plan = planning_crew.run_planner(p2, owner, selected_days=['mon'])
    assert selected['framework_name'] in model.sent[-1]['messages'][0]['content']
    order = planning_crew._build_plan_work_orders('testplan', plan, p2, owner, 'Math', '9')[0]['work_order']
    assert order['catalog_standards'][0]['standard_id'] == selected['standard_id']
    assert assignment_crew.run_curriculum_agent(None, order)['standards'][0]['framework_id'] == selected['framework_id']

    # A calendar can store the abbreviated spelling of the teacher's national choice.
    # A state edition that happens to share this code must not replace the chosen row.
    short = 'HSA.REI.B.3'
    unit_id = str(uuid4())
    _sql("""INSERT INTO curriculum_calendar
            (calendar_id, class_id, week_number, unit_name, standards_scheduled, sort_order, generation_source)
            VALUES (%s, %s, 1, 'Equations', %s::jsonb, 1, 'ai_generated')""", unit_id, p2, json.dumps([short]))
    _sql("""INSERT INTO class_intelligence (class_id, has_curriculum, current_calendar_id)
            VALUES (%s, true, %s) ON CONFLICT (class_id) DO UPDATE SET has_curriculum=true,
            current_calendar_id=EXCLUDED.current_calendar_id""", p2, unit_id)
    focus = week_focus.resolve_focus(p2, unit_id, [short], '')
    assert focus['standards'][0]['standard_id'] == selected['standard_id']
    assert class_standards.standard_detail(p2, short)['description'] == selected['description']
    saved = {'daily_plans': [_day('mon', 'Linear equations', (short,))], 'focus': focus}
    later = planning_crew._build_plan_work_orders('testplan', saved, p2, owner, 'Math', '9')[0]['work_order']
    assert later['standards_ids'] == [short]
    actual = assignment_crew.run_curriculum_agent(None, later)['standards'][0]
    assert (actual['code'], actual['framework_id']) == (short, selected['framework_id'])

    assert put([selected['standard_id']], tier='national').status_code == 422
    assert put([current['available_standards'][0]['standard_id']]).status_code == 200
    changed = client.get(other_period, headers=headers).json()
    assert not changed['is_fallback'] and changed['standards'][0]['framework_id'] == state_frame

    # The saved week still prints the national wording after the teacher changes the course.
    from openpyxl import load_workbook
    from src.lms_agents.tools import week_exports
    from tests.test_week_focus import _stored_plan
    plan_id = _stored_plan({'class_id': p2, 'teacher': {'teacher_id': owner}}, saved['daily_plans'], focus)
    view = week_exports.load_week(plan_id, owner)
    sheet = load_workbook(io.BytesIO(week_exports.week_xlsx(view)))['Standards']
    assert (sheet['A2'].value, sheet['B2'].value) == (short, selected['description'])


def test_short_codes_keep_the_owning_teachers_row_and_reject_changed_identity(catalog, lists):
    from src.lms_agents.crews import assignment_crew
    from src.lms_agents.tools.create_catalog import reference
    from src.lms_agents.tools.curriculum_units import standard_details

    _, (owner, other), _, _ = catalog
    short = 'HSA.REI.B.3'
    full = 'CCSS.Math.Content.' + short
    def insert(tier, text, **scope):
        return lists(tier, [(full, text, '9-12', 'Math', 'Equations')], **scope)
    insert('state', 'State alternative.', state='OH')
    insert('custom', 'A different teacher.', owner=other)
    own = insert('custom', 'My own wording.', owner=owner)
    row = standard_details([short], 'OH', '9', 'Math', owner)[short]
    ref = reference(row)
    assert ref['framework_id'] == own
    order = {'standards_ids': [short], 'catalog_standards': [ref], 'teacher_id': owner,
             'subject': 'Math', 'grade_level': '9'}
    item = assignment_crew.run_curriculum_agent(None, order)['standards'][0]
    assert (item['code'], item['description']) == (short, 'My own wording.')
    for change in [{'teacher_id': other}, {'catalog_standards': [{**ref, 'code': 'HSA.REI.B.4'}]},
                   {'catalog_standards': [{**ref, 'catalog_code': short}]}]:
        with pytest.raises(ValueError, match='no longer available'):
            assignment_crew.run_curriculum_agent(None, {**order, **change})


@pytest.mark.parametrize("name,subject,match,other", [
    ("Algebra II", "Math", "CCSS.Math.Content.HSA.APR.B.3", "CCSS.Math.Content.HSA.REI.B.3"),
    ("English 9", "ELA", "CCSS.ELA-Literacy.RL.9-10.2", "CCSS.ELA-Literacy.RL.11-12.2"),
    ("English 12", "ELA", "CCSS.ELA-Literacy.W.11-12.1", "CCSS.ELA-Literacy.RH.11-12.2"),
    ("Honors Biology", "Science", "HS-LS2-3", "HS-PS1-3"),
    ("Chemistry", "Science", "HS-PS1-2", "HS-LS1-2"),
    ("Physics", "Science", "HS-PS2-1", "HS-PS1-2"),
    ("US History", "Social Studies", "LOCAL.1", "LOCAL.2"),
])
def test_starters_follow_loaded_codes_or_the_catalogs_course_heading(name, subject, match, other):
    from src.lms_agents.tools.course_standards import _starter_ids
    rows = [
        {"code": match, "strand": name if subject == "Social Studies" else "", "standard_id": "wanted"},
        {"code": other, "strand": "", "standard_id": "other"},
    ]
    assert _starter_ids(name, subject, rows) == ["wanted"]


def test_empty_catalog_keeps_an_unknown_subject_empty(catalog, lists):
    client, (owner, _), (p2, _), _ = catalog
    _sql("UPDATE teacher_courses SET subject=%s WHERE teacher_id=%s", "%", owner)
    lists("national", [("HS-LS1-3", "Life science.", "9-12", "Science", "Biology")])
    headers = {"Authorization": "Bearer " + make_token(owner, owner+'@example.com')}
    result = client.get(f"/api/v1/classes/{p2}/course-standards", headers=headers, params={"include_available": True}).json()
    assert result["available_tier"] is None and result["available_standards"] == result["suggested_standard_ids"] == []
    assert not result["standards"] and "own curriculum" in result["note"]
    from src.lms_agents.tools.week_focus import focus_options
    assert focus_options(p2)["available_tier"] is None
