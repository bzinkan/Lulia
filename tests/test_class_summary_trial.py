"""The stored-paper trial must never save a label or record model usage."""
import os
from unittest.mock import MagicMock

from scripts import class_summary_try as cli


def test_trial_releases_read_only_snapshot_before_naming_and_prints_no_names(monkeypatch, capsys):
    conn = MagicMock()
    cur = conn.cursor.return_value.__enter__.return_value
    cur.fetchone.return_value = {"teacher_id": "teacher"}
    monkeypatch.setattr(cli, "get_connection", lambda: conn)
    monkeypatch.setattr(cli, "llm_api_key", lambda: "test")
    monkeypatch.setenv("LLM_USAGE_RECORD", "1")
    summary = {"counted": 5, "left_out": 0, "average": 75, "questions": [],
               "patterns": [{"id": "g", "example": {"n": 6}, "papers": [{"name": "Private Name"}]}]}
    monkeypatch.setattr(cli.class_summary, "build", lambda *args: summary)
    monkeypatch.setattr(cli, "load_roster", lambda *args: object())
    monkeypatch.setattr(cli.readings, "naming_items", lambda *args: [
        {"id": "g", "answer": "STUDENT_1_4", "key": "5/7"}])

    def ask(*args):
        assert os.environ["LLM_USAGE_RECORD"] == "0"
        assert conn.rollback.called and conn.close.called
        return {"g": {"label": "Added fractions"}}
    monkeypatch.setattr(cli.readings, "ask", ask)
    assert cli.trial("sheet", "class", name=True) == 0
    assert cur.execute.call_args_list[0].args == ("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY",)
    assert not conn.commit.called and os.environ["LLM_USAGE_RECORD"] == "1"
    output = capsys.readouterr().out
    assert "'[name]' (key '5/7') -> Added fractions" in output
    assert "Private Name" not in output and "STUDENT_" not in output
