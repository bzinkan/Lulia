"""Legacy section titles and collapsed math codes must never pick an arbitrary statement."""
from unittest.mock import Mock

import pytest

from src.lms_agents.tools import curriculum_units
from src.lms_agents.tools.standards_coverage import state_selection
from src.lms_agents.tools.standards_match import code_key, resolve_standard_rows


def _fixture(state, grade, subject, key):
    rows = []

    def add(code, text, parent=None, band=None):
        identity = str(len(rows))
        rows.append(dict(standard_id=identity, code=code, parent_id=parent, description=text, domain=domain,
                         framework_id="public", tier="state", grade_level=band or grade, subject=subject, state_code=state))
        return identity

    if state == "AZ":
        domain = "Respiration"
        chapter = add("12", domain)
        first = add("12.1", domain, chapter)
        second = add("12.2:", "Aerobic respiration", chapter)
        add(key, "State that respiration involves the action of enzymes in cells", first)
        add(key, "State the uses of evergy in the body of humans: muscle contraction, protein synthesis, cell division, "
            "active transport, growth, the passage of nerve impulses, and the maintenance of a constant body temperature", first)
        add(key, "Define aerobic respiration as the chemical reactions in cells that use oxygen to break down "
            "nutrient molecules to release energy", second)
        add(key, "State the word equation for aerobic respiration as glucose + oxygen = carbon dioxide + water", second)
    elif state == "HI":
        domain = "Political Science/Civics"
        parent = add("[0]", domain)
        lead = "Participation and Citizenship — Understand roles, rights (personal, economic, political), and responsibilities of "
        add(key, lead + "the Ali'i, Kahuna, Maka'ainana and Kaua classes and how they participated in civic life", parent)
        add(key, lead + "American citizens and exercise them in civic action", parent)
        section = add("4:", "Government", parent)
        topic = add("[2]", "Civic Participation", section)
        add("SS.4.5.1", "Describe the roles, rights, and responsibilities of each class in pre-contact Hawaii", topic)
    elif key == "EE.N.CN.2":
        domain = None
        descriptions = ["Use the commutative, associative, and distributive properties to add, subtract, and multiply whole numbers.",
                        "Solve real-world problems involving addition and subtraction of decimals, using models when needed.",
                        "Solve real-world problems involving multiplication of decimals and whole numbers, using models when needed."]
        for text in descriptions:
            add(key, text, band="9-12")
        if grade == "9":
            domain = "Students demonstrate increasingly complex understanding of number sense."
            parent = add("[1]", "Number and Quantity")
            for label, text in zip("abc", descriptions):
                add("EE.N-CN.2." + label, text, parent)
    else:
        domain = "Geometry - " + ("Expressing Geometric Properties with Equations" if grade == "9"
                                 else "Geometric Measurement and Dimension")
        text = ("Find perimeters and areas of squares and rectangles to solve real world problems." if grade == "9"
                else "Identify the shapes of two dimensional cross-sections of three dimensional objects.")
        add(key, text, add("[0]", domain, band="9-12"), "9-12")
        domain = "Students demonstrate increasingly complex spatial reasoning and understanding of geometric principles."
        add(key, text.replace("real world", "real-world") if grade == "9" else ": " + text.replace(" dimensional", "-dimensional"),
            add("[1]", "Geometry"))
    return rows


@pytest.mark.parametrize("state,grade,subject,key", [
    ("AZ", "9", "Science", "Core"), ("HI", "4", "Social Studies", "5:"),
    *(("MI", str(n), "Math", "EE.N.CN.2") for n in range(9, 13)),
    ("MI", "9", "Math", "EE.G-GPE.7"), ("MI", "10", "Math", "EE.G-GMD.4"),
])
def test_legacy_codes_in_picker_and_typed_lookup(monkeypatch, state, grade, subject, key):
    rows = _fixture(state, grade, subject, key)
    before = [r.copy() for r in rows]
    for group in (rows, rows[::-1]):
        cleaned, conflicts, matched = state_selection(state, grade, subject, group)
        assert not conflicts and not matched
        codes = {r["code"] for r in cleaned}
        monkeypatch.setattr(curriculum_units, "_fetch_rows", lambda *args, **kwargs: group)
        cursor = Mock()
        cursor.fetchall.return_value = [r for r in group if r["code"] == key]
        same_code = cursor.fetchall.return_value[0]
        cursor.fetchall.return_value.append(dict(same_code, tier="national", state_code=None, standard_id="fallback",
                                                 framework_id="national", description="A national code."))
        scope = dict(teacher_id="teacher", state_code=state, grade=grade, subject=subject)
        result = resolve_standard_rows(cursor, [key], **scope)
        if key.startswith("EE.G-"):
            assert result[key]["standard_id"] == next(r["standard_id"] for r in cleaned if r["code"] == key)
        else:
            assert key not in result and key not in codes
            if state == "HI":
                assert "SS.4.5.1" in codes
            if state == "MI":
                assert codes == ({"EE.N-CN.2.a", "EE.N-CN.2.b", "EE.N-CN.2.c"} if grade == "9" else set())
        cursor.fetchall.return_value.append(dict(same_code, tier="custom", standard_id="private", grade_level=grade,
                                                 uploaded_by="teacher", framework_id="own", description="My lesson."))
        assert resolve_standard_rows(cursor, [key], **scope)[key]["standard_id"] == "private"
    assert rows == before
    target = next(r for r in rows if r["code"] == key)
    for change in (dict(tier="custom"), dict(state_code="OH"), dict(grade_level="1"), dict(uploaded_by="teacher"),
                   dict(teacher_id="teacher"), dict(is_active=False), dict(course_id="course"), dict(domain="Other"),
                   dict(description="Other outcome."), dict(framework_id="second"), dict(parent_id="unknown")):
        altered = [dict(r, **change) if r is target else r for r in rows]
        assert code_key(key) in state_selection(state, grade, subject, altered)[1], change
    for extra in (dict(target, standard_id="extra"), dict(target, standard_id="extra", code="x", parent_id=target["standard_id"])):
        assert code_key(key) in state_selection(state, grade, subject, rows + [extra])[1]
    if state == "HI" or (grade == "9" and key == "EE.N.CN.2"):
        assert code_key(key) in state_selection(state, grade, subject, rows[:-1])[1]
