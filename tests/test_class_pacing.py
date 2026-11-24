"""Pacing import, source links, class isolation, and progress."""
import unittest

from src.lms_agents.tools import class_pacing


CSV_HEADER = "unit,title,objective,periods,target_standards,review_standards,hmh_url,kind\n"
HMH_URL = "https://www.hmhco.com/ui/#/allResources/IM_NL20_G6/pCID/3E81DA97C7C2CE582D2F754278B02E7B"


class PacingInputTests(unittest.TestCase):
    def test_csv_keeps_order_and_reports_bad_rows_without_losing_good_rows(self):
        result = class_pacing.parse_import(
            CSV_HEADER
            + f"Fractions,Fraction models,Explain a quotient,2,6.NS.1,5.NF.4a,{HMH_URL},lesson\n"
            + "Fractions,Bad row,Explain a quotient,0,,,,\n"
            + "Fractions,Exit ticket,Show understanding,1,6.NS.1,,,assessment\n"
            + "Ratios,Ratio language,Describe a ratio,1,6.RP.1,,,\n"
        )
        self.assertEqual([unit["name"] for unit in result["units"]], ["Fractions", "Ratios"])
        first_unit = result["units"][0]["lessons"]
        self.assertEqual([lesson["title"] for lesson in first_unit], ["Fraction models", "Exit ticket"])
        self.assertEqual(first_unit[0]["periods"], 2)
        self.assertEqual(first_unit[0]["target_standards"], ["6.NS.1"])
        self.assertEqual(first_unit[0]["review_standards"], ["5.NF.4a"])
        self.assertEqual(first_unit[1]["kind"], "assessment")
        self.assertEqual([error["row"] for error in result["errors"]], [3])

    def test_links_cannot_include_credentials_tokens_or_other_sites(self):
        self.assertEqual(class_pacing.safe_hmh_url(HMH_URL), HMH_URL)
        for value in (
            HMH_URL.replace("www.hmhco.com", "www.hmhco.com.example"),
            HMH_URL.replace("www.hmhco.com", "foo@www.hmhco.com"),
            HMH_URL.replace("/ui/", "/ui/?token=secret"),
            HMH_URL + "?ticket=secret",
            "http://hmhco.com/ui/#/discover/IM_NL20_G6",
        ):
            with self.subTest(value=value), self.assertRaises(class_pacing.PacingProblem):
                class_pacing.safe_hmh_url(value)

    def test_csv_reports_actual_line_after_blank_and_multiline_entries(self):
        result = class_pacing.parse_import(
            CSV_HEADER
            + 'Cells,Observation,"Observe\n and compare",1,,,,\n'
            + "\nCells,Model,Explain what you see,0,,,,\n"
        )
        self.assertEqual(result["units"][0]["lessons"][0]["objective"], "Observe and compare")
        self.assertEqual([error["row"] for error in result["errors"]], [5])

    def test_pacing_uses_database_progress_and_retires_omitted_lessons(self):
        first = {"id": "a", "title": "Start", "archived": False, "status": "completed", "periods_taught": 2}
        second = {"id": "b", "title": "Review", "archived": False, "status": "pending", "periods_taught": 1}
        saved = [{"id": "module", "name": "Fractions", "lessons": [first, second]}]
        draft = [{"id": "module", "name": "Fractions", "lessons": [
            {**second, "status": "completed", "periods_taught": 99},
        ]}]
        lessons = class_pacing.reconcile_units(draft, saved)[0]["lessons"]
        self.assertEqual([lesson["id"] for lesson in lessons], ["b", "a"])
        self.assertEqual((lessons[0]["status"], lessons[0]["periods_taught"]), ("pending", 1))
        self.assertEqual((lessons[1]["status"], lessons[1]["periods_taught"]), ("completed", 2))
        self.assertTrue(lessons[1]["archived"])


def test_pacing_routes_enforce_ownership_before_returning_a_map():
    import httpx
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import API, _auth, _new_class, _register

    owner, other = _register("pacing-owner"), _register("pacing-other")
    class_id = _new_class(owner)
    path = f"{API}/api/v1/classes/{class_id}/pacing"
    assert httpx.get(path, headers=_auth(owner), timeout=15).status_code == 404
    for teacher in (owner, other):
        _sql("INSERT INTO teacher_feature_overrides VALUES (%s::uuid, 'class_pacing', true)", teacher["teacher_id"])
    assert httpx.get(path, headers=_auth(other), timeout=15).status_code == 403
    assert httpx.put(path, headers=_auth(other), timeout=15, json={
        "revision": 0, "program": "Own curriculum", "edition": "2026", "units": [],
    }).status_code == 403
    assert httpx.get(path, headers=_auth(owner), timeout=15).json()["revision"] == 0


def test_import_save_and_progress_use_one_revision_and_do_not_mark_standards_taught():
    import uuid

    import httpx
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import API, _auth, _new_class, _register

    teacher = _register("pacing-save")
    class_id = _new_class(teacher)
    headers = _auth(teacher)
    path = f"{API}/api/v1/classes/{class_id}/pacing"
    _sql("INSERT INTO teacher_feature_overrides VALUES (%s::uuid, 'class_pacing', true)", teacher["teacher_id"])
    framework = str(uuid.uuid4())
    stem = f"PAC{uuid.uuid4().hex[:8].upper()}"
    _sql(
        """INSERT INTO standards_frameworks (framework_id, name, tier, priority, uploaded_by)
           VALUES (%s::uuid, 'Pacing test', 'custom', 1, %s::uuid)""",
        framework, teacher["teacher_id"],
    )
    for code, grade in ((f"{stem}.1", "1"), (f"{stem}.2", "2")):
        _sql(
            """INSERT INTO standards (framework_id, code, description, grade_level, subject)
               VALUES (%s::uuid, %s, 'A pacing fixture.', %s, 'Math')""",
            framework, code, grade,
        )
    try:
        csv_text = CSV_HEADER + f"Fractions,Fraction models,Explain a quotient,2,{stem}.1,{stem}.2,,lesson\n"
        invalid = httpx.post(
            path + "/import-preview",
            headers=headers,
            json={"csv_text": csv_text.replace(f"{stem}.1,{stem}.2", f"{stem}.2,{stem}.1")},
            timeout=15,
        ).json()
        assert invalid["errors"][0]["row"] == 2
        draft = httpx.post(
            path + "/import-preview", headers=headers, json={"csv_text": csv_text}, timeout=15,
        ).json()
        assert draft["errors"] == []
        assert httpx.get(path, headers=headers, timeout=15).json()["revision"] == 0
        body = {"revision": 0, "program": "Own curriculum", "edition": "2026", "units": draft["units"]}
        save = httpx.put(path, headers=headers, json=body, timeout=15)
        assert save.status_code == 200, save.text
        saved = save.json()
        assert saved["revision"] == 1
        assert httpx.put(path, headers=headers, json=body, timeout=15).status_code == 409
        lesson = saved["units"][0]["lessons"][0]
        progress = httpx.put(
            path + f"/progress/{lesson['id']}", headers=headers, timeout=15,
            json={"revision": 1, "periods_taught": 2, "status": "completed"},
        ).json()
        assert progress["revision"] == 2
        assert progress["units"][0]["lessons"][0]["status"] == "completed"
        assert _sql("SELECT COUNT(*) FROM class_standards_taught WHERE class_id = %s::uuid", class_id) == [(0,)]
        assert httpx.post(
            path + "/import-preview", headers=headers, json={"csv_text": csv_text}, timeout=15,
        ).status_code == 409
    finally:
        _sql("DELETE FROM standards WHERE framework_id = %s::uuid", framework)
        _sql("DELETE FROM standards_frameworks WHERE framework_id = %s::uuid", framework)
