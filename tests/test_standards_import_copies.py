"""Public import disagreements stay separate from state publication matches."""
from unittest.mock import Mock

import pytest

from src.lms_agents.tools import curriculum_units, standards_import_copies as copies
from src.lms_agents.tools.standards_coverage import coverage_for, state_selection
from src.lms_agents.tools.standards_match import code_key, resolve_standard_rows


def _group(scope):
    state, band, subject, code = scope
    rows = [dict(state_code=state, grade_level=band, subject=subject, domain=domain, code=literal,
                 description=body, standard_id=str(i), parent_id=None, framework_id="one", tier="state")
            for i, (domain, literal, body) in enumerate(copies._COPIES[scope])]
    if state in {"IA", "SC", "MI"}:
        rows[0]["parent_id"] = "1"
    if state == "LA":
        for child in rows[:]:
            cluster = child["code"].rsplit(".", 1)[0]
            child["parent_id"] = cluster
            rows.append(dict(child, parent_id=None, code=cluster, standard_id=cluster, description="A heading."))
    if state == "WY":
        for i, row in enumerate(rows[:]):
            root = f"root{i}"
            row["parent_id"] = root
            rows.append(dict(row, code="[0]", description=row["domain"], standard_id=root, parent_id=None))
            child = row["code"] + ".4"
            rows.append(dict(row, code=child, standard_id=f"c{i}", parent_id=str(i), description="Factors."))
            if i < 2:
                for marker in "ABCD":
                    rows.append(dict(row, code=child + "." + marker, standard_id=str(i) + marker,
                                     parent_id=f"c{i}", description="Task " + marker))
            if i == 1:
                for marker in ("Ad", "Ba", "BeB", "P"):
                    rows.append(dict(row, code=child + "." + marker, standard_id="rank" + marker,
                                     parent_id=str(i), description="Level " + marker))
    if state == "DC":
        counts = {"9": (8, 4), "10": (8, 5), "11": (10, 6), "12": (6, 3)}
        for parent, size in enumerate(counts[band]):
            for n in range(1, size + 1):
                leaf = f"{band}.{1 if not parent else 10}.{n}"
                rows.append(dict(rows[parent], parent_id=str(parent), code=leaf, standard_id=leaf,
                                 description=f"Explain the evidence for this example {leaf}."))
    return rows


@pytest.mark.parametrize("scope", list(copies._COPIES))
def test_picker_and_typed_resolver_agree_without_publication_credit(scope, monkeypatch):
    state, band, subject, key = scope
    rows = _group(scope)
    grade = "11" if band == "9-12" else band
    original = [dict(r) for r in rows]
    for ordered in (rows, rows[::-1]):
        selected, blocked, matches = state_selection(state, grade, subject, ordered)
        assert not matches and not blocked
        winner, = [r for r in selected if code_key(r["code"]) == key]
        assert winner["standard_id"] == "0"
        assert coverage_for(state, grade, subject, selected)["status"] == "unverified"
        monkeypatch.setattr(curriculum_units, "_fetch_rows", lambda *args, **kwargs: ordered)
        cursor = Mock()
        cursor.fetchall.return_value = [r for r in ordered if code_key(r["code"]) == key]
        result = resolve_standard_rows(cursor, [rows[0]["code"]], teacher_id="example", state_code=state,
                                       grade=grade, subject=subject)
        assert result[rows[0]["code"]]["standard_id"] == "0"
    assert rows == original


@pytest.mark.parametrize("scope", list(copies._COPIES))
def test_unexpected_copies_and_private_content_never_qualify(scope, monkeypatch):
    state, band, subject, key = scope
    rows = _group(scope)
    grade = "9" if band == "9-12" else band

    def eligible(group):
        return copies.import_choices(state, grade, subject, group, [key])

    assert eligible(rows) == {key: "0"}
    assert not eligible(rows[1:])
    assert not eligible(rows + [dict(rows[1], standard_id="new")])
    for changed in ({"description": rows[1]["description"] + " Changed."}, {"tier": "custom"},
                    {"state_code": "XX"}, {"framework_id": "other"}, {"domain": "unrelated"},
                    {"subject": "Science"}, {"grade_level": "K-12"}, {"course_id": "class"},
                    {"uploaded_by": "teacher"}, {"teacher_id": "teacher"}, {"is_active": False},
                    {"standard_id": "0"}):
        assert not eligible([rows[0], dict(rows[1], **changed), *rows[2:]])
    monkeypatch.setattr(copies, "source_disagreement", lambda row: row["standard_id"] == "1")
    assert not eligible(rows)


def test_dc_both_ordinal_sequences_are_required():
    scope = ("DC", "9", "Social Studies", "9.1")
    rows = _group(scope)
    for broken in (rows[:-1], rows + [dict(rows[-1], standard_id="extra")],
                   rows[:-1] + [dict(rows[-1], parent_id="0")],
                   rows[:-1] + [dict(rows[-1], grade_level="10")],
                   rows[:-1] + [dict(rows[-1], description="")],
                   rows[:-1] + [dict(rows[-1], code="9.10.8")]):
        _assert_unusable(scope, broken)
    kept, _, _ = state_selection(*scope[:3], rows)
    assert "9.10" not in {x["code"] for x in kept}
    # Preserve which children are eligible on their own. A lettered or
    # numbered part of 9.1 can still be taught with its parent.
    assert {x["code"] for x in kept} == {r["code"] for r in curriculum_units.clean_standards(rows, "Social Studies")}
    assert all(any(x["code"] == r["code"] for x in kept) for r in rows[-4:])


@pytest.mark.parametrize("scope", [k for k in copies._COPIES if k[0] in {"IA", "SC", "MI"}])
def test_heading_and_leaf_need_exact_parentage(scope):
    rows = _group(scope)
    for broken in ([dict(rows[0], parent_id=None), rows[1]],
                   rows + [dict(rows[0], standard_id="child", code="other", parent_id="0")]):
        _assert_unusable(scope, broken)


def _assert_unusable(scope, rows):
    # A new descendant can make the entire heading ineligible. Either way
    # the import override must decline and no choice can reach planning.
    state, grade, subject, key = scope
    assert not copies.import_choices(state, grade, subject, rows, [key])
    selected, conflicts, _ = state_selection(state, grade, subject, rows)
    assert key not in {code_key(r["code"]) for r in selected} - set(conflicts)


def test_alternate_spelling_cannot_borrow_the_selected_import(monkeypatch):
    rows = _group(("ID", "1", "Math", "1.MD.A"))
    monkeypatch.setattr(curriculum_units, "_fetch_rows", lambda *args, **kwargs: rows)
    cursor = Mock()
    cursor.fetchall.return_value = rows
    result = resolve_standard_rows(cursor, ["CCSS.Math.Content.1.MD.A"], teacher_id="example",
                                   state_code="ID", grade="1", subject="Math")
    assert result == {}


@pytest.mark.parametrize("grade,key", [("2", "2.OA.B.2"), ("6", "6.NS.B.4"), ("8", "8.F.A.3")])
def test_louisiana_import_excerpts_are_bound_to_the_complete_grade_list(grade, key, monkeypatch):
    from dataclasses import replace
    from src.lms_agents.tools.standards_sources import SOURCE_HOLDS

    scope = "LA", grade, "Math", key
    rows = _group(scope)
    state, alternate, parent, other_parent = rows
    pub = copies.PUBLICATIONS["la-math-2017"]
    assert copies.wording_digest(state["description"]) != pub.wording[grade][key]
    monkeypatch.setattr(curriculum_units, "_fetch_rows", lambda *a, **kw: rows)
    cur = Mock()
    cur.fetchall.return_value = [state, alternate]

    def lookup():
        return resolve_standard_rows(cur, [key, alternate["code"]], teacher_id="test",
                                     state_code="LA", grade=grade, subject="Math")

    found = lookup()
    assert set(found) == {key} and found[key]["description"] == state["description"]
    for change in ({"course_id": "other"}, {"grade_level": "K-8"}, {"framework_id": "two"},
                   {"domain": "other"}, {"description": ""}, {"code": other_parent["code"]}):
        _assert_unusable(scope, [state, alternate, dict(parent, **change), other_parent])
    _assert_unusable(scope, [state, alternate, parent])
    _assert_unusable(scope, [dict(state, description=state["description"][:-2] + "."), *rows[1:]])
    _assert_unusable(scope, rows + [dict(state, code=key + ".a", standard_id="child", parent_id="0")])

    # Even a recognizable prefix cannot win if the edition, note/example,
    # adoption, grade mapping or source hold changes.
    revised_text = copies.wording_digest(state["description"] + " Example.")
    revised = {**pub.wording, grade: {**pub.wording[grade], key: revised_text}}
    for changes in ({"wording": revised}, {"sha256": "0" * 64}, {"edition": "future"},
                    {"codes": {**pub.codes, "11": frozenset([key])}}):
        with monkeypatch.context() as patch:
            patch.setitem(copies.PUBLICATIONS, "la-math-2017", replace(pub, **changes))
            assert not copies.import_choices(*scope[:3], rows, [key])
    with monkeypatch.context() as patch:
        patch.delitem(copies.REFERENCE, scope[:3])
        _assert_unusable(scope, rows)
    monkeypatch.setitem(SOURCE_HOLDS, "la-math-2017", {key})
    _assert_unusable(scope, rows)
    assert lookup() == {}


def test_louisiana_only_projects_complete_lettered_statement(monkeypatch):
    from src.lms_agents.tools.standards_scope import approved_outline, prepare_state_rows
    from src.lms_agents.tools.standards_sources import PUBLICATIONS, wording_digest

    key = "K.NBT.A.1"
    base = dict(code=key, standard_id="state", framework_id="one", subject="Math", grade_level="K",
                state_code="LA", domain="Number and Operations in Base Ten", tier="state",
                description="Gain understanding of place value.")
    alias = dict(base, code="CCSS.Math.Content." + key, standard_id="alias", description="Alternate text.")
    parts = [
        ("a", "Understand that the numbers 11–19 are composed of ten ones and one, two, three, four, five, six, "
         "seven, eight, or nine ones."),
        ("b", "Compose and decompose numbers 11 to 19 using place value (e.g., by using objects or drawings)."),
        ("c", "Record each composition or decomposition using a drawing or equation (e.g., 18 is one ten and "
         "eight ones, 18 = 1 ten + 8 ones, 18 = 10 + 8)."),
    ]
    children = [dict(base, parent_id="state", code=key + "." + tag, standard_id=tag, description=description)
                for tag, description in parts]
    rows = [base, alias, *children[::-1]]

    def project(source):
        return prepare_state_rows("LA", "K", "Math", source)[0]["description"]

    complete = project(rows)
    assert wording_digest(complete) == PUBLICATIONS["la-math-2017"].wording["K"][key]
    assert complete.endswith("10 + 8).") and "a. Understand" in complete
    assert not base["description"].endswith("10 + 8).")
    for change in ({"description": "Change the amount."}, {"grade_level": "1"}, {"course_id": "other"},
                   {"tier": "custom"}, {"framework_id": "other"}, {"uploaded_by": "teacher"},
                   {"parent_id": "alias"}, {"standard_id": "b"}):
        assert project([base, alias, dict(children[0], **change), *children[1:]]) == base["description"]
    assert project(rows[:-1]) == project(rows + children) == base["description"]
    monkeypatch.setattr(curriculum_units, "_fetch_rows", lambda *args, **kwargs: rows)
    cur = Mock()
    cur.fetchall.return_value = [base, alias]
    selection = resolve_standard_rows(cur, [key, alias["code"]], teacher_id="T",
                                      state_code="LA", grade="K", subject="Math")
    assert set(selection) == {key} and selection[key]["description"] == complete
    assert approved_outline(cur, base, dict(base, description=complete))["standard_id"] == "state"
    assert not approved_outline(cur, base, dict(base, description=complete + "1"))


@pytest.mark.parametrize("code,statement", [
    ("4.OA.A.1", "Interpret a multiplication equation as a comparison and represent verbal statements of "
         "multiplicative comparisons as multiplication equations, e.g., interpret 35 = 5 × 7 as a statement "
         "that 35 is 5 times as many as 7, and 7 times as many as 5."),
    ("4.NF.A.2", "Compare two fractions with different numerators and different denominators, e.g., by creating "
         "common denominators or numerators, or by comparing to a benchmark fraction such as ½. Recognize "
         "that comparisons are valid only when the two fractions refer to the same whole. Record the results "
         "of comparisons with symbols >, =, or <, and justify the conclusions, e.g., by using a visual "
         "fraction model. (Denominators are limited to 2, 3, 4, 5, 6, 8, 10, 12, and 100.)"),
    ("1.OA.C.6", "Add and subtract within 20, demonstrating fluency for addition and subtraction within 10. Use "
         "mental strategies such as counting on; making ten (e.g., 8 + 6 = 8 + 2 + 4 = 10 + 4 = 14); "
         "decomposing a number leading to a ten (e.g., 13 - 4 = 13 - 3 - 1 = 10 - 1 = 9); using the "
         "relationship between addition and subtraction (e.g., knowing that 8 + 4 = 12, one knows 12 - 8 = "
         "4); and creating equivalent but easier or known sums (e.g., adding 6 + 7 by creating the known "
         "equivalent 6 + 6 + 1 = 12 + 1 = 13)."),
    ("K.MD.A.2", "Directly compare two objects with a measurable attribute in common, to see which object has \"more "
         "of\"/\"less of\" the attribute, and describe the difference. For example, directly compare the "
         "heights of two children and describe one child as taller/shorter."),
])
def test_louisiana_print_forms_preserve_values_and_exact_spelling(code, statement):
    from src.lms_agents.tools.standards_coverage import publication_choice

    grade = code.split(".")[0]
    row = dict(standard_id="literal", framework_id="one", tier="state", subject="Math",
               state_code="LA", grade_level=grade, code=code, description=statement)
    other = dict(row, code="CCSS.Math.Content." + code, standard_id="alternate", description="Alternative.")

    def match(candidate):
        return publication_choice("LA", grade, "Math", [other, candidate])

    assert match(row) is row
    assert match(dict(row, description=statement + " 7")) is None
    assert match(dict(row, description=statement.replace("35", "36") + "!")) is None
    assert match(dict(row, course_id="different")) is None


def test_wyoming_matching_objectives_require_identical_parts_and_complete_assessment_ladder():
    scope = ("WY", "4", "Math", "4.OA.B")
    rows = _group(scope)
    for ident, change in [("rankP", {"code": "4.OA.B.4.Other"}), ("1B", {"description": "Changed"}),
                          ("1C", {"course_id": "local"}), ("root0", {"framework_id": "other"})]:
        modified = [dict(row, **change) if row["standard_id"] == ident else row for row in rows]
        assert not copies.import_choices(*scope[:3], modified, [scope[3]])
