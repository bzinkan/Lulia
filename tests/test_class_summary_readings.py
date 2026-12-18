"""The optional naming pass sees anonymized examples and leaves grades alone."""

import json
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from types import SimpleNamespace

import pytest

from src.lms_agents.tools import class_summary_readings as readings
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.roster_privacy import Roster
from tests.test_class_summary import paper, room  # noqa: F401 -- shared synthetic database fixture


class LabelsClient:
    def __init__(self, label="Added the denominators", entered=None, release=None):
        self.messages = self
        self.calls = []
        self.label = label
        self.entered = entered
        self.release = release

    def create(self, **kwargs):
        items = json.loads(kwargs["messages"][0]["content"])["items"]
        self.calls.append(items)
        if self.entered:
            self.entered.set()
            assert self.release.wait(10)
        labels = [{"id": item["id"], "label": self.label} for item in items]
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps({"labels": labels}))])


def test_rejected_readings():
    roster = Roster([])
    for label in ("Mentioned STUDENT_1_2", "Asked [name]", "AI guessed", "Lulia says so",
                  "one two three four five six seven eight nine", ""):
        assert readings.clean_label(label, roster) is None
    assert readings.clean_label("Added the denominators", roster) == "Added the denominators"


def _seed(room):
    cur, teacher, _, course, _, _, assignment, kids = room
    for i, kid in enumerate(kids[:5]):
        paper(cur, assignment, course, kid, [(1, "Learner 1 says 1/4", 0, 2),
                                             (2, "1/4" if i < 2 else "3/4", 0 if i < 2 else 1, 1)])
    cur.connection.commit()
    return teacher, assignment, course


def _name(scope, client):
    conn = get_connection()
    try:
        return readings.name_mistakes(conn, *scope, client=client)
    finally:
        conn.close()


def test_cache_only_new_groups_and_abstentions(room):
    scope = _seed(room)
    cur, _, _, course, _, _, assignment, kids = room
    client = LabelsClient()
    result = _name(scope, client)
    assert result["to_name"] == 0 and result["patterns"][0]["label"] == client.label
    items = client.calls[0]
    assert len(items) == 1 and set(items[0]) == {"id", "question", "drawing", "key", "answer"}
    assert "Learner" not in str(items) and "STUDENT_" in items[0]["answer"]
    _name(scope, client)
    assert len(client.calls) == 1

    paper(cur, assignment, course, kids[5], [(2, "1/4", 0, 1)])
    cur.connection.commit()
    client.label = "Lulia guessed"
    result = _name(scope, client)
    assert len(client.calls) == 2 and [i["answer"] for i in client.calls[1]] == ["1/4"]
    assert result["to_name"] == 0 and any(p["label"] is None for p in result["patterns"])
    _name(scope, client)
    assert len(client.calls) == 2


def test_naming_daily_limit(room, monkeypatch):
    scope = _seed(room)
    cur = room[0]
    cur.execute("INSERT INTO llm_usage(teacher_id, agent, model) VALUES (%s, 'class_summary', 'test')", (scope[0],))
    cur.connection.commit()
    monkeypatch.setenv("CLASS_SUMMARY_DAILY_READS", "1")
    client = LabelsClient()
    with pytest.raises(readings.DailyLimit, match="today's limit"):
        _name(scope, client)
    assert not client.calls


def test_preceding_prose_and_provider_failure(room):
    scope = _seed(room)

    class Broken(LabelsClient):
        def create(self, **kwargs):
            raise RuntimeError("provider unavailable")

    fallback = _name(scope, Broken())
    assert fallback["counted"] == 5 and fallback["to_name"] == 1
    assert fallback["patterns"][0]["label"] is None

    class Wrapped(LabelsClient):
        def create(self, **kwargs):
            result = super().create(**kwargs)
            result.content[0].text = "Here are the labels.\n```json\n" + result.content[0].text + "\n```"
            return result

    assert _name(scope, Wrapped())["patterns"][0]["label"] == "Added the denominators"


def test_key_changed_while_model_was_working(room):
    scope = _seed(room)

    class ChangedKey(LabelsClient):
        def create(self, **kwargs):
            result = super().create(**kwargs)
            cur = room[0]
            cur.execute("UPDATE assignments SET key_corrections=%s WHERE assignment_id=%s",
                        (json.dumps({"1": "1/4"}), scope[1]))
            cur.connection.commit()
            return result

    summary = _name(scope, ChangedKey())
    assert summary["to_name"] == 1
    assert summary["patterns"][0]["example"]["key"] == "1/4"
    assert summary["patterns"][0]["label"] is None
    held = LabelsClient()
    _name(scope, held)
    assert not held.calls


def test_simultaneous_opens_share_call(room):
    scope = _seed(room)
    entered, release = Event(), Event()
    client = LabelsClient(entered=entered, release=release)
    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(_name, scope, client)
        assert entered.wait(10)
        second = executor.submit(_name, scope, client)
        release.set()
        assert first.result(timeout=15) == second.result(timeout=15)
    assert len(client.calls) == 1
