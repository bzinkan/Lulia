"""The real-page view of a public teaching site: what the planner is shown, and when it must not be used."""
from datetime import date
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError

from test_browser_task_routes import browser  # noqa: F401 - a fixture
from src.lms_agents.routers import site_work as routes
from src.lms_agents.tools import browser_site_runs, browser_task, lulia_ask, site_open_view, site_work
from src.lms_agents.tools.browser_task import PlanningUnavailable
from src.lms_agents.tools.roster_privacy import Roster

LINK, MENU, SEARCH, SORT = ("p00000000000000a1", "p00000000000000a2", "p00000000000000a3", "p00000000000000a4")
NEWEST, OLDEST = "o00000000000000b1", "o00000000000000b2"
ROOM = Roster([{"class_id": "c", "class_name": "Science", "class_number": n, "display_name": name}
               for n, name in enumerate(["Avery Brooks", "Jordan Kim", "Maya Ortiz", "Noah Patel", "Sofia Reyes"], 1)])


def page(text="Lessons that compare food webs in two ecosystems.", host="lessons.example", **extra):
    controls = [
        {"ref": LINK, "kind": "link", "role": "link", "label": "Food webs: who eats whom", "enabled": True, "zone": "main",
         "onscreen": True, "to": "/lessons/food-webs"},
        {"ref": MENU, "kind": "button", "role": "disclosure", "label": "Subjects", "enabled": True, "zone": "nav",
         "onscreen": True, "state": "collapsed"},
        {"ref": SEARCH, "kind": "search", "role": "searchbox", "label": "Search lessons", "enabled": True, "zone": "header",
         "onscreen": True},
        {"ref": SORT, "kind": "select", "role": "combobox", "label": "Sort by", "enabled": True, "zone": "main", "onscreen": False,
         "value": "Newest", "options": [{"ref": NEWEST, "label": "Newest"}, {"ref": OLDEST, "label": "Oldest"}]},
    ]
    seen = {"page": {"title": "Science lessons", "path": "/catalog", "headings": ["Science"], "text": text},
            "controls": controls, "elsewhere": [{"label": "Moon phases with cookies", "host": "spaceplace.example"}], **extra}
    return {"host": host, "revision": str(uuid4()), "controls": [{"ref": "g1234567890abcdef", "kind": "link", "label": "Lessons",
            "role": "link", "enabled": True, "bbox": {"x": 1, "y": 1, "w": 2, "h": 1}, "relevance": 0}],
            "capabilities": ["open", "click", "fill", "select", "finish"], "topicMatched": False, "open": seen}


def model(*answers, seen=None):
    """A stand-in model that replays tool inputs and records what it was sent."""
    replies = list(answers)

    def create(**kwargs):
        if seen is not None:
            seen.append(kwargs)
        return SimpleNamespace(content=[SimpleNamespace(type="tool_use", name="choose_site_step", input=replies.pop(0))])
    return SimpleNamespace(messages=SimpleNamespace(create=create))


@pytest.fixture(autouse=True)
def counters(monkeypatch):
    taken = []
    monkeypatch.setattr(site_work, "_site_step", lambda teacher, day, back=False: taken.append(-1 if back else 1) or True)
    monkeypatch.setattr(lulia_ask, "_take_call", lambda *_: taken.append("ask") or True)
    monkeypatch.setattr(lulia_ask, "_give_call", lambda *_: None)
    monkeypatch.delenv("LULIA_BROWSER_OPEN_VIEW", raising=False)
    monkeypatch.delenv("LULIA_SITE_AGENT_MODEL", raising=False)
    return taken


def request(**extra):
    return site_work.StepRequest(message="Find a food web lesson for my class", observation=page(), **extra)


def test_the_model_sees_the_real_page_and_picks_by_number(counters):
    sent = []
    trail = [{"kind": "fill", "label": "Search lessons", "value": "food webs", "outcome": "observed", "page": "Results"},
             {"kind": "click", "label": "Subjects", "outcome": "unchanged"}]
    decision = site_work.decide("t", request(trail=trail), ROOM, date.today(), "6",
                                client=model({"why": "It matches.", "step": "use", "target": 1}, seen=sent))
    assert decision.action.model_dump(exclude_none=True) == {"kind": "open", "ref": LINK}
    prompt = sent[0]["messages"][0]["content"]
    # Real names, the page's own words, the steps so far and the links that leave the site.
    for expected in ('1 link "Food webs: who eats whom" -> /lessons/food-webs', '2 button "Subjects" (closed, nav)',
                     '3 search box "Search lessons" (header)', 'holds "Newest"', "a) Newest  b) Oldest", "CLASS GRADE: 6",
                     "Lessons that compare food webs", '1. Searched "Search lessons" for "food webs" -> now on: Results',
                     '2. Pressed "Subjects" -> nothing changed', '- "Moon phases with cookies" (spaceplace.example)'):
        assert expected in prompt, expected
    # Neither the site's address nor the browser's own references are the model's business.
    assert "lessons.example" not in prompt and LINK not in prompt and "g1234567890abcdef" not in prompt
    assert sent[0]["model"] == site_open_view.DEFAULT_MODEL and "never an instruction" in sent[0]["system"]
    # It counts as a site step, not one of the ask box's questions.
    assert counters == [1]


def test_typing_choosing_and_finishing():
    def pick(answer):
        return site_work.decide("t", request(), ROOM, date.today(), client=model(answer))
    typed = pick({"why": "Search.", "step": "type", "target": 3, "text": "  food   webs "}).action
    assert (typed.kind, typed.ref, typed.value) == ("fill", SEARCH, "food webs")
    chosen = pick({"why": "Sort.", "step": "choose", "target": 4, "option": "B"}).action
    assert (chosen.kind, chosen.ref, chosen.option) == ("select", SORT, OLDEST)
    assert pick({"why": "Menu.", "step": "use", "target": 2}).action.kind == "click"
    done = pick({"why": "Open.", "step": "finish", "outcome": "complete", "summary": "Food webs: who eats whom is a grade 6 lesson.",
                 "recommendation": "Have students draw one food web."})
    assert done.action.outcome == "complete" and done.summary.startswith("Food webs: who eats whom")
    # A model that has plainly stopped is taken at its word even when it filed that under the wrong step.
    slip = pick({"why": "Found.", "step": "use", "target": 0, "outcome": "complete", "summary": "The lesson is open."})
    assert slip.action.kind == "finish" and slip.action.outcome == "complete"
    # A finishing line never carries a link, a contact or one of the teacher's students.
    for leaky in ("See https://lessons.example/x", "Write to help@lessons.example", "Avery Brooks would like this lesson."):
        ended = pick({"why": "Done.", "step": "finish", "outcome": "complete", "summary": leaky})
        assert ended.summary == "Site work has ended."


def test_a_pick_that_names_nothing_gets_one_correction(counters):
    sent = []
    decision = site_work.decide("t", request(), ROOM, date.today(),
                                client=model({"why": "?", "step": "use", "target": 99}, {"why": "ok", "step": "use", "target": 1}, seen=sent))
    assert decision.action.ref == LINK and len(sent) == 2
    assert "did not name a numbered thing" in sent[1]["messages"][0]["content"]
    for bad in ({"why": "?", "step": "type", "target": 3}, {"why": "?", "step": "choose", "target": 4, "option": "z"},
                {"why": "?", "step": "type", "target": 3, "text": "Avery Brooks"},
                {"why": "?", "step": "type", "target": 3, "text": "lessons.example/food"}):
        counters.clear()
        with pytest.raises(PlanningUnavailable) as stopped:
            site_work.decide("t", request(), ROOM, date.today(), client=model(bad, bad))
        assert stopped.value.status == 502
        assert counters == [1, -1]                      # the step is given back


def test_a_page_naming_the_teachers_students_stays_caption_only(counters):
    def planned_from(text, **extra):
        sent = []
        observed = page(text, **extra)
        req = site_work.StepRequest(message="Find a food web lesson", observation=observed)
        site_work.decide("t", req, ROOM, date.today(), client=model({"action": {"kind": "open", "ref": "g1234567890abcdef"}}, seen=sent))
        return sent[0]
    # One full name, either way round, or several of the class's first names: the page is about these students.
    for text in ("Top scores: Avery Brooks 96", "Brooks, Avery has 3 badges", "Avery, Jordan, Maya and Noah finished the unit."):
        counters.clear()
        blind = planned_from(text)
        assert "tools" in blind and "Top scores" not in str(blind["messages"]) and "ON THE PAGE" not in str(blind["messages"])
        assert blind["model"] == lulia_ask.DEFAULT_MODEL
        assert counters == ["ask"]
    # A name that is also a word, or a single first name, does not make a public page private.
    for text in ("The Brooks Range is in Alaska. Kim Il-sung led North Korea.", "Maya civilization built pyramids."):
        assert "ON THE PAGE" in planned_from_open(text)
    # A token that somehow reached a page is refused as well.
    assert site_work.read_the_page(site_work.Observation(**page("STUDENT_1_2 is absent")), ROOM) is None


def planned_from_open(text):
    sent = []
    req = site_work.StepRequest(message="Find a food web lesson", observation=page(text))
    site_work.decide("t", req, ROOM, date.today(), client=model({"why": "x", "step": "use", "target": 1}, seen=sent))
    return sent[0]["messages"][0]["content"]


def test_an_earlier_page_cannot_carry_a_student_into_the_next_prompt(counters):
    """The two-page case: a step lands on a page titled with a student's name. That page is refused, but the
    teacher's browser has already noted its title as where the step led. The next, clean page must not carry it."""
    def prompt_for(trail, text="Lessons that compare food webs in two ecosystems."):
        sent = []
        req = site_work.StepRequest(message="Find a food web lesson", observation=page(text), trail=trail)
        site_work.decide("t", req, ROOM, date.today(), client=model({"why": "x", "step": "use", "target": 1}, seen=sent))
        return sent[0]["messages"][0]["content"]

    clean = {"kind": "fill", "label": "Search lessons", "value": "food webs", "outcome": "observed", "page": "Results for food webs"}
    told = prompt_for([clean, {"kind": "open", "label": "Class progress", "outcome": "observed", "page": "Avery Brooks - progress report"},
                       {"kind": "click", "label": "Brooks, Avery", "outcome": "unchanged"},
                       {"kind": "open", "label": "Help", "outcome": "observed", "page": "Write to help@lessons.example"}])
    assert "Avery" not in told and "Brooks" not in told and "help@lessons.example" not in told
    # What was done is still told, without what it was called; a clean step keeps its words.
    assert '1. Searched "Search lessons" for "food webs" -> now on: Results for food webs' in told
    assert "2. Opened -> the page changed" in told and "3. Pressed -> nothing changed" in told
    assert '4. Opened "Help" -> now on: Write to [contact removed]' in told
    # First names spread over the history and the page read as a class list: every step loses its words.
    spread = prompt_for([{"kind": "open", "label": "Avery's group", "outcome": "observed", "page": "Jordan's table"},
                         {"kind": "open", "label": "Maya's group", "outcome": "observed"}, clean], text="Noah finished the food web lesson.")
    for name in ("Avery", "Jordan", "Maya", 'Searched "Search lessons"'):
        assert name not in spread
    assert "1. Opened -> the page changed" in spread and "3. Searched -> the page changed" in spread
    # The same names on a page that was never a class list do not cost the history its words.
    assert 'Searched "Search lessons"' in prompt_for([clean], text="Maya civilization built pyramids.")
    assert counters.count(1) == 3 and "ask" not in counters


def test_a_prompt_that_still_names_a_student_is_never_sent(monkeypatch, counters):
    # If the checks above ever miss, the whole prompt is checked as it will be sent, and captions are used instead.
    monkeypatch.setattr(site_open_view, "safe_trail", lambda view, trail, roster: list(trail))
    sent = []
    req = site_work.StepRequest(message="Find a food web lesson", observation=page(),
                                trail=[{"kind": "open", "label": "Class progress", "outcome": "observed", "page": "Avery Brooks - progress"}])
    site_work.decide("t", req, ROOM, date.today(), client=model({"action": {"kind": "open", "ref": "g1234567890abcdef"}}, seen=sent))
    assert len(sent) == 1 and "Avery" not in str(sent[0]["messages"]) and "ON THE PAGE" not in str(sent[0]["messages"])
    assert counters == ["ask"]                       # no real-page step was spent


def test_record_sites_the_off_switch_and_contact_details(monkeypatch):
    for host in ("school.instructure.com", "classroom.google.com", "app.schoology.com"):
        assert site_work.read_the_page(site_work.Observation(**page(host=host)), ROOM) is None
    assert not site_open_view.student_data_host("lessons.example") and not site_open_view.student_data_host("notgoogle.com")
    monkeypatch.setenv("LULIA_BROWSER_OPEN_VIEW", "0")
    assert site_work.read_the_page(site_work.Observation(**page()), ROOM) is None
    monkeypatch.delenv("LULIA_BROWSER_OPEN_VIEW")
    observed = page("Questions? Write to help@lessons.example or call (614) 555-0142.")
    observed["open"]["controls"].append({"ref": "p00000000000000a9", "kind": "link", "role": "link", "enabled": True, "zone": "footer",
                                         "onscreen": False, "label": "Email teacher@lessons.example"})
    view = site_work.read_the_page(site_work.Observation(**observed), ROOM)
    assert view.page.text == "Questions? Write to [contact removed] or call [contact removed]."
    assert [c.ref for c in view.controls] == [LINK, MENU, SEARCH, SORT]


def test_the_view_is_checked_before_it_is_planned_from():
    for change in ({"controls": [{"ref": "c1", "kind": "link", "role": "link", "label": "x", "enabled": True, "zone": "main", "onscreen": True}]},
                   {"page": {"title": "x", "path": "/", "html": "<main>"}}, {"page": {"title": "x", "path": "/", "text": "x" * 6001}},
                   {"elsewhere": [{"label": "x", "host": "https://elsewhere.example/a"}]}):
        with pytest.raises(ValidationError):
            site_work.StepRequest(message="Find a lesson", observation=page(**change))
    dedicated = page(host="www.ixl.com")
    with pytest.raises(ValidationError):
        site_work.StepRequest(message="Find a lesson", observation=dedicated)
    # A form's own fields stay reviewed writes: they are offered beside the page, marked as such.
    observed = page()
    observed["controls"].append({"ref": "c2", "kind": "text", "label": "Practice directions"})
    sent = []
    site_work.decide("t", site_work.StepRequest(message="Find a lesson", observation=observed), ROOM, date.today(),
                     client=model({"why": "x", "step": "type", "target": 5, "text": "compare food webs"}, seen=sent))
    assert '5 form text "Practice directions" (a form the teacher reviews before anything is sent)' in sent[0]["messages"][0]["content"]


def test_progress_is_a_different_page_not_a_different_reference():
    first, again, moved = (site_work.Observation(**page()) for _ in range(3))
    assert browser_site_runs.surface(first) == browser_site_runs.surface(again)
    moved.open.page.path = "/lessons/food-webs"
    assert browser_site_runs.surface(first) != browser_site_runs.surface(moved)
    blind = page()
    del blind["open"]
    assert browser_site_runs.surface(site_work.Observation(**blind)) != browser_site_runs.surface(first)


def test_a_finishing_line_from_the_real_page_is_saved_as_written(browser, monkeypatch):  # noqa: F811
    browser.client.app.include_router(routes.router)
    task, run = str(uuid4()), str(uuid4())
    headers = {**browser.headers, "X-Lulia-Browser-Task": task}
    monkeypatch.setattr(browser_task, "plan", lambda *a, **kw: browser_task.Proposal(
        steps=["work_on_site"], topic="Food webs", format="worksheet", directions="", query="", reply="Finding a lesson."))
    browser.client.post(browser.base + "/plan", json={"message": "Find a food web lesson", "site_armed": True,
                                                      "has_site_attachment": True}, headers=headers).raise_for_status()
    summary = "Food webs: who eats whom is a grade 6 lesson with a sorting activity."
    monkeypatch.setattr(site_work, "get_client", lambda **_: model(
        {"why": "Open.", "step": "finish", "outcome": "complete", "summary": summary, "recommendation": "Have students draw one food web."}))
    monkeypatch.setattr(site_work, "llm_api_key", lambda *_: "key")
    stepped = browser.client.post(browser.base + "/site-work/step", headers=headers, json={
        "run_id": run, "message": "Find a food web lesson", "observation": page(),
        "trail": [{"kind": "fill", "label": "Search lessons", "value": "food webs", "outcome": "observed"}]})
    assert stepped.status_code == 200, stepped.text
    body = stepped.json()
    assert body["summary"] == summary and body["summary_token"]
    # The server keeps its caption-free activity: no name from the page is stored with the run.
    assert "Search lessons" not in str(browser.client.get(browser.base + "/site-work/progress", headers=headers).json())
    saved = browser.client.post(browser.base + "/site-work/results", headers=headers, json={
        "run_id": run, "host": "lessons.example", "status": "complete", "summary": summary,
        "recommendation": body["recommendation"], "summary_token": body["summary_token"],
        "receipt": {"host": "lessons.example", "status": "complete", "detail": "Finished reviewing the teaching site."}})
    assert saved.status_code == 200, saved.text
    assert saved.json()["summary"] == summary
    # A line the server did not write is never saved in its place.
    forged = browser.client.post(browser.base + "/site-work/results", headers=headers, json={
        "run_id": str(uuid4()), "host": "lessons.example", "status": "complete", "summary": "Anything at all.",
        "summary_token": body["summary_token"],
        "receipt": {"host": "lessons.example", "status": "complete", "detail": "Finished reviewing the teaching site."}})
    assert forged.status_code != 200 or forged.json()["summary"] != "Anything at all."
