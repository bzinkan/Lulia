"""Reader reports use the file import pipeline without merging duplicate grade rows."""
import pytest

from src.lms_agents.tools import score_file as sf
from src.lms_agents.tools.school_gradebook import FileProblem


def test_reader_preview_withholds_all_duplicates_and_preserves_blank_and_zero():
    content = (
        'Student Name,Score\n'
        'Una West,8/10\n'
        '"West, Una",9/10\n'
        'Jordan Reed,0/10\n'
        'Avery Stone,\n'
        'Maya Flint,Excused\n'
        '王小明,9/10\n'
    ).encode()
    roster = [{"student_id": "s1", "class_number": 1, "display_name": "Jordan Reed"}]
    result = sf.read_score_table(content, "SmartScore review", roster)
    assert result["hint"] is None
    assert result["site"] == sf.READER_TABLE_SITE
    assert result["conflicts"] == ["Una West", "West, Una"]
    people = {row["name"]: row for row in result["people"]}
    assert set(people) == {"Jordan Reed", "Avery Stone", "Maya Flint", "王小明"}
    assert people["王小明"]["student_id"] is None
    assert people["Jordan Reed"]["student_id"] == "s1"
    scores = result["columns"][0]
    assert scores["title"] == "SmartScore review"
    assert scores["values"][people["Jordan Reed"]["key"]] == "0/10"
    assert scores["values"][people["Maya Flint"]["key"]] == "Excused"
    assert people["Avery Stone"]["key"] not in scores["values"]


@pytest.mark.parametrize("contents", [
    "Student Name,Score,Notes\nJordan Reed,10%,Other\n",
    "Student Name,Score\nJordan Reed,10\n",
    "Student Name,Score\nJordan Reed,8/10\nMaya Flint,90%\n",
    "Student Name,Score\nJordan Reed,8/10\nJordan Reed,9/10\n",
])
def test_reader_rejects_wrong_shape_invalid_scale_or_only_duplicate_rows(contents):
    with pytest.raises(FileProblem):
        sf.read_score_table(contents.encode(), "Quiz", [])

def test_reader_review_never_promotes_near_or_repeated_names():
    roster = [{"student_id": "s1", "class_number": 1, "display_name": "Jordan Reed"}]
    reading = sf.read_score_table(
        b'Student Name,Score\nJordon Reed,10%\nAda Crow,2%\n"Crow, Ada",2%\nAmir Vale,80%',
        "Practice", roster)
    assert all(p["student_id"] is None for p in reading["people"])
    assert reading["conflicts"] == ["Ada Crow", "Crow, Ada"]


def test_private_review_requires_an_enabled_reader_and_never_queries_grades(monkeypatch):
    import asyncio
    from io import BytesIO
    from uuid import uuid4
    from fastapi import HTTPException, UploadFile
    from src.lms_agents.routers import score_files as api

    class ReadOnly:
        def cursor(self, **kwargs):
            return self

        def execute(self, sql, params):
            assert "FROM students" in sql and "SELECT" in sql

        def fetchall(self):
            return [{"student_id": "s1", "class_number": 1, "display_name": "Jordan Reed"}]

        def close(self):
            pass

    def review():
        f = UploadFile(BytesIO(b"Student Name,Score\nJordan Reed,0/10"), filename="report.csv")
        return asyncio.run(api.read_score_file(uuid4(), f, None, "teacher", ReadOnly(), "reader-table",
                                               "Practice", support_review=True))

    monkeypatch.setattr(api, "_class", lambda *args: {"name": "Math"})
    monkeypatch.setenv("LULIA_READER_SCORE_TABLE_MODE", "pilot")
    monkeypatch.setenv("LULIA_READER_GRADE_SUPPORT", "off")
    with pytest.raises(HTTPException) as error:
        review()
    assert error.value.status_code == 404
    monkeypatch.setenv("LULIA_READER_GRADE_SUPPORT", "public")
    reading = review()
    assert reading["people"][0]["student_id"] == "s1"
    assert not reading["fillable"]
