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
