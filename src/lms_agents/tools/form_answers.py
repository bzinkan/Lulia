"""A Google Forms quiz read back for grading (Grade from Classroom).

Brian, 2026-12-15: "I want Lulia to be able to grade Google Forms quizzes as well." A Classroom assignment that
holds a Form is graded the way student slides are (``classroom_work``): on the teacher's tap, as drafts, with
Lulia's own key. This module is the part that knows Forms. It calls no network, and the one model call here drafts
the answers a teacher's own Form has no key for.

Reading needs nothing new from Google. A Form Lulia made is Lulia's own file, and one the teacher made is opened
after they choose it in Google's chooser, so ``drive.file`` is enough for the questions and for the responses.

What is code and what is not (decision 38): a pick from a list is exact, so code marks it, the same way Google
does. A typed answer goes through the rules every typed answer goes through, and what they cannot prove goes to the
judge. A response is a student's only when the name on it is theirs (``match_people``); anything less is the
teacher's to say.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional
from urllib.parse import urlsplit

from src.lms_agents.tools import match_list
from src.lms_agents.tools.answer_rules import _decided
from src.lms_agents.tools.google_exports import _choice_answer, _choice_answers, _norm, _one_line
from src.lms_agents.tools.slide_answers import Answers

KIND = "form"
FORM_MIME = "application/vnd.google-apps.form"
MAX_QUESTIONS = 120
MAX_TEXT = 4000

NOT_ANSWERED = "This student left this question blank in the Form."
FILE_SENT = "This student sent a file for this question. Open their response to mark it."
NO_PART_CREDIT = "A Google Form gives no credit for part of a pick-all answer, so this is 0 unless you change it."

PICKS = ("choice", "multi")


# ---------------------------------------------------------------------------
# Which Form an address names
# ---------------------------------------------------------------------------
_FORM_PATH = re.compile(r"/(?:a/[^/]+/)?forms/(?:u/\d+/)?d/(e/)?([A-Za-z0-9_-]{5,256})(?:/[A-Za-z]*)?/?")
_FILE_ID = re.compile(r"[A-Za-z0-9_-]{5,256}")


def form_key(url: Any) -> Optional[str]:
    """What names the Form at an address: "file:<id>" (Drive's id), "link:<id>" (the id in the link students open,
    which is a different one), "short:<code>" (forms.gle, which names neither), or None for any other address."""
    try:
        parts = urlsplit(str(url or "").strip())
    except ValueError:
        return None
    if parts.scheme != "https":
        return None
    if parts.netloc == "forms.gle":
        code = parts.path.strip("/")
        return f"short:{code}" if re.fullmatch(r"[A-Za-z0-9_-]{4,64}", code) else None
    if parts.netloc != "docs.google.com":
        return None
    found = _FORM_PATH.fullmatch(parts.path)
    return f"{'link' if found.group(1) else 'file'}:{found.group(2)}" if found else None


def in_material(material: Any) -> Optional[dict]:
    """The Form one Classroom material holds: ``{keys, id, title, url}``, or None. Classroom shows a Form as a
    ``form`` when a teacher attaches one, and as a ``link`` or a ``form`` when Lulia sends one. ``id`` is Drive's id
    when the material gives it; the link students open does not."""
    material = material if isinstance(material, dict) else {}
    form = material.get("form") if isinstance(material.get("form"), dict) else {}
    link = material.get("link") if isinstance(material.get("link"), dict) else {}
    drive = (material.get("driveFile") or {}).get("driveFile") if isinstance(material.get("driveFile"), dict) else None
    drive = drive if isinstance(drive, dict) else {}
    urls = [form.get("formUrl"), form.get("responseUrl"), link.get("url"), drive.get("alternateLink")]
    keys = list(dict.fromkeys(key for key in map(form_key, urls) if key))
    if not keys:
        return None
    file_id = next((key[5:] for key in keys if key.startswith("file:")), None)
    title = next((t for t in (_one_line(s.get("title")) for s in (form, link, drive)) if t), None)
    opens = next((str(u) for u in (form.get("formUrl"), link.get("url"), drive.get("alternateLink")) if form_key(u)), None)
    return {"keys": keys, "id": file_id, "title": (title or "")[:200] or None, "url": opens}


def keys_of(form: dict) -> set[str]:
    """Every name of a Form Google has just handed over."""
    keys = {f"file:{form['formId']}"} if form.get("formId") else set()
    if link := form_key(form.get("responderUri")):
        keys.add(link)
    return keys


def is_the_one(form: dict, keys: list[str]) -> bool:
    """Whether a Form the teacher chose is the one the assignment gives. A short link says nothing about which Form
    it opens, so with only that the teacher's choice is taken."""
    known = [key for key in keys if not key.startswith("short:")]
    return not known or bool(keys_of(form) & set(known))


def response_url(form_id: str, response_id: str) -> str:
    """Where a teacher reads one response in Google Forms."""
    return f"https://docs.google.com/forms/d/{form_id}/edit#response={response_id}"


def response_in(url: Any) -> Optional[str]:
    found = re.search(r"#response=([A-Za-z0-9_-]+)$", str(url or ""))
    return found.group(1) if found else None


# ---------------------------------------------------------------------------
# A Form's questions
# ---------------------------------------------------------------------------
@dataclass
class Question:
    id: str
    title: str
    detail: str = ""
    kind: str = "text"                  # choice, multi, text, long, scale, date, time, file
    options: list[str] = field(default_factory=list)
    rights: list[str] = field(default_factory=list)     # what the Form's own key accepts
    points: Optional[float] = None
    section: int = 0
    picture: bool = False


def _number(value: Any) -> Optional[float]:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _question(raw: dict, title: str, detail: str, section: int, picture: bool, columns: Optional[dict] = None) -> Optional[Question]:
    if not raw.get("questionId"):
        return None
    grading = raw.get("grading") if isinstance(raw.get("grading"), dict) else {}
    rights = [str(a.get("value")) for a in (grading.get("correctAnswers") or {}).get("answers") or []
              if isinstance(a, dict) and a.get("value") not in (None, "")]
    choice = columns or raw.get("choiceQuestion")
    kind, options = "text", []
    if isinstance(choice, dict):
        kind = "multi" if choice.get("type") == "CHECKBOX" else "choice"
        options = [str(o["value"]) for o in choice.get("options") or [] if isinstance(o, dict) and o.get("value")]
    elif isinstance(raw.get("textQuestion"), dict):
        kind = "long" if raw["textQuestion"].get("paragraph") else "text"
    elif "scaleQuestion" in raw or "ratingQuestion" in raw:
        kind = "scale"
    elif "dateQuestion" in raw:
        kind = "date"
    elif "timeQuestion" in raw:
        kind = "time"
    elif "fileUploadQuestion" in raw:
        kind = "file"
    return Question(id=str(raw["questionId"]), title=title[:MAX_TEXT], detail=detail[:MAX_TEXT], kind=kind, options=options,
                    rights=rights, points=_number(grading.get("pointValue")), section=section, picture=picture)


def read_form(form: dict) -> tuple[list[Question], list[dict]]:
    """(every question in order, the Form's sections). A section's ``lines`` are the words between its questions:
    a passage, directions. Each row of a grid is a question of its own, as Forms keeps and marks it."""
    info = form.get("info") if isinstance(form.get("info"), dict) else {}
    sections = [{"title": _one_line(info.get("title")), "lines": [str(info.get("description") or "").strip()]}]
    questions: list[Question] = []
    for item in form.get("items") or []:
        if not isinstance(item, dict):
            continue
        title, detail = _one_line(item.get("title")), str(item.get("description") or "").strip()
        if "pageBreakItem" in item:
            sections.append({"title": title, "lines": [detail]})
        elif isinstance(item.get("questionItem"), dict):
            holder = item["questionItem"]
            found = _question(holder.get("question") or {}, title, detail, len(sections) - 1, "image" in holder)
            if found:
                questions.append(found)
        elif isinstance(item.get("questionGroupItem"), dict):
            holder = item["questionGroupItem"]
            columns = (holder.get("grid") or {}).get("columns")
            for raw in holder.get("questions") or []:
                row = _one_line((raw.get("rowQuestion") or {}).get("title"))
                found = _question(raw, " — ".join(part for part in (title, row) if part), detail, len(sections) - 1,
                                  "image" in holder, columns)
                if found:
                    questions.append(found)
        elif "textItem" in item:
            sections[-1]["lines"].append("\n".join(part for part in (title, detail) if part))
    for section in sections:
        section["lines"] = [line[:MAX_TEXT] for line in section["lines"] if line]
    return questions, sections


# ---------------------------------------------------------------------------
# Who sent a response
# ---------------------------------------------------------------------------
_ASKING = set("your student students full the a please enter type write in here what is whats and of my put s initial middle "
              "preferred print answer required choose select pick find click on from list".split())
_CLASS_WORDS = set("class period hour homeroom section block date teacher teachers".split())
_STUDENT_WORDS = set("id number grade".split())          # "Student ID", "What grade are you in": never alone
_BESIDE = _CLASS_WORDS | _STUDENT_WORDS | set("which are you today todays room".split())


def _words(title: str) -> list[str]:
    return re.sub(r"[^a-z0-9 ]+", " ", title.lower().replace("’", "").replace("'", "").replace("-", "")).split()


def asks_name(question: Question) -> Optional[str]:
    """"full", "first" or "last" for a question that asks who the student is; None for any other. "Name the
    process" is a question about the lesson: every word has to be one a Form uses to ask for a name."""
    words = _words(question.title)
    if question.kind not in ("text", "choice") or not {"name", "names"} & set(words):      # typed, or picked from a list
        return None
    if not set(words) <= _ASKING | {"name", "names", "first", "last"}:
        return None
    first, last = "first" in words, "last" in words
    return "full" if first == last else "first" if first else "last"


def _asks_email(question: Question) -> bool:
    words = _words(question.title)
    return question.kind == "text" and "email" in words and set(words) <= _ASKING | {"email", "address", "school"}


def _asks_class(question: Question) -> bool:
    """The class, the period, the date: about the student, not about the lesson. A question the Form gives points
    to is always part of the quiz."""
    words = set(_words(question.title))
    about = bool(words & _CLASS_WORDS) or bool(words & _STUDENT_WORDS and words & {"student", "your", "you"})
    return about and not question.points and not question.rights and words <= _ASKING | _BESIDE


def about_student(questions: list[Question]) -> set[str]:
    """The questions that say who a student is. Never graded, and never sent to a model."""
    return {q.id for q in questions if asks_name(q) or _asks_email(q) or _asks_class(q)}


def values(response: dict, question_id: str) -> list[str]:
    answer = (response.get("answers") or {}).get(question_id) or {}
    return [str(a.get("value")) for a in (answer.get("textAnswers") or {}).get("answers") or []
            if isinstance(a, dict) and str(a.get("value") or "").strip()]


def _sent_file(response: dict, question_id: str) -> bool:
    answer = (response.get("answers") or {}).get(question_id) or {}
    return bool((answer.get("fileUploadAnswers") or {}).get("answers"))


@dataclass
class Response:
    """One response: who it says it is from, when it was last sent, and what it holds."""
    id: str
    sent: str
    name: str
    email: str
    raw: dict


def response_time(sent: Any) -> str:
    """Sortable UTC timestamp. Google can return zero, three, six or nine fractional digits."""
    if not isinstance(sent, str) or not sent:
        return ""
    try:
        stamp = datetime.fromisoformat(sent.replace("Z", "+00:00"))
        if not stamp.tzinfo:
            return ""
        stamp = stamp.astimezone(timezone.utc)
    except (ValueError, OverflowError):
        return ""
    fraction = re.search(r"\.(\d+)", sent)
    return stamp.strftime("%Y-%m-%dT%H:%M:%S.") + (fraction[1] if fraction else "").ljust(9, "0")[:9]


def read_responses(rows: list[dict], questions: list[Question]) -> list[Response]:
    """Every response, newest first."""
    asked: dict[str, str] = {}
    email_id = next((q.id for q in questions if _asks_email(q)), None)
    for question in questions:
        part = asks_name(question)
        if part:
            asked.setdefault(part, question.id)
    out = []
    for raw in rows:
        if not isinstance(raw, dict) or not raw.get("responseId"):
            continue
        def said(part: str) -> str:
            return " ".join(" ".join(values(raw, asked[part])).split()) if part in asked else ""
        name = said("full") or " ".join(part for part in (said("first"), said("last")) if part)
        typed_email = values(raw, email_id) if email_id else []
        email = str(raw.get("respondentEmail") or (typed_email[0] if typed_email else ""))
        out.append(Response(id=str(raw["responseId"]), sent=str(raw.get("lastSubmittedTime") or raw.get("createTime") or ""),
                            name=name[:120], email=email.strip().lower()[:200], raw=raw))
    return sorted(out, key=lambda r: response_time(r.sent), reverse=True)


def who_keys(teacher_id: str, class_id: str, response: Response) -> dict[str, str]:
    """One-way marks of the name and the email a response gives, kept with its paper so the same student is known on
    the next quiz without asking again. Neither the name nor the email can be read back from them."""
    from src.lms_agents.tools.school_gradebook import name_words

    said = {"name": " ".join(name_words(response.name)), "email": response.email}
    return {part: hashlib.sha256(f"{teacher_id}:{class_id}:{part}:{words}".encode()).hexdigest()[:40]
            for part, words in said.items() if words}


def match_people(groups: list[dict], people: dict[str, list[str]], known: dict[str, str]) -> None:
    """Gives each group of responses the one person it is from, or leaves it for the teacher (``person`` None).

    ``groups`` are ``grouped``'s, with ``person`` already set where a paper says so. ``people`` are
    ``{id: the names they go by}`` (Classroom's, the class list's); ``known`` is who earlier quizzes the teacher
    approved showed a mark of ``who_keys`` to be. ``how``: "same" (the same words in any order), "close" (a middle
    name or an initial between them), "first" (a first name alone, which only one of these people has)."""
    from src.lms_agents.tools.school_gradebook import name_words, pair

    firsts: dict[str, set[str]] = {}
    fulls: dict[str, set[str]] = {}
    for person, names in people.items():
        for name in filter(None, names):
            fulls.setdefault(" ".join(sorted(name_words(name))), set()).add(person)
            for word in _first_names(name):
                firsts.setdefault(word, set()).add(person)

    def taken() -> set[str]:
        return {g["person"] for g in groups if g["person"]}

    def settle(claims: list[tuple[dict, str, str]]) -> None:
        """A person two groups claim in one pass is nobody's: the teacher says."""
        for group, person, how in claims:
            if sum(p == person for _, p, _ in claims) == 1:
                group.update(person=person, how=how)

    def open_groups() -> list[dict]:
        return [g for g in groups if not g["person"]]

    def remembered(group: dict) -> set[str]:
        marks = dict(group["whos"])
        if len(firsts.get(group["key"], ())) > 1:          # "Emma" was one student's last time; two have it here
            marks.pop("name", None)
        return {known[mark] for mark in marks.values() if known.get(mark) in people} - taken()

    settle([(g, next(iter(found)), "same") for g in open_groups() if len(found := remembered(g)) == 1])
    most = max((len(names) for names in people.values()), default=0)
    for spelling in range(most):            # the name Classroom has first, then the one on the class list
        waiting = [g for g in open_groups() if len(name_words(g["name"])) >= 2]
        roster = [{"student_id": person, "display_name": names[spelling]} for person, names in people.items()
                  if person not in taken() and len(names) > spelling and names[spelling]]
        rows = pair([{"name": g["name"]} for g in waiting], roster)
        settle([(g, row["student_id"], row["how"]) for g, row in zip(waiting, rows) if row["student_id"]])
    claims = []
    for group in open_groups():
        said = name_words(group["name"])
        fits = firsts.get(said[0], set()) if len(said) == 1 and len(said[0]) >= 2 else set()
        if len(fits) == 1 and not fits & taken():
            claims.append((group, next(iter(fits)), "first"))
    settle(claims)
    for group in open_groups():             # the same full name once more: a student who sent the Form twice
        fits = fulls.get(group["key"], set()) if " " in group["key"] else set()
        if len(fits) == 1:
            group.update(person=next(iter(fits)), how="same")


def _first_names(name: str) -> set[str]:
    from src.lms_agents.tools.school_gradebook import first_last

    first = first_last(name)[0]
    return {first} if first else set()


def grouped(responses: list[Response], teacher_id: str, class_id: str) -> list[dict]:
    """Responses that say they are from the same student, together: the same email, or the same full name where the
    emails do not say otherwise. Newest first inside each."""
    from src.lms_agents.tools.school_gradebook import name_words

    groups: list[dict] = []
    for response in responses:
        name = " ".join(sorted(name_words(response.name)))
        for group in groups:
            same_email = response.email and response.email == group["email"]
            same_name = name and " " in name and name == group["key"] and not (response.email and group["email"])
            if same_email or same_name:
                group["responses"].append(response)
                break
        else:
            groups.append({"name": response.name, "key": name, "email": response.email, "responses": [response],
                           "whos": who_keys(teacher_id, class_id, response), "person": None, "how": None})
    return groups


# ---------------------------------------------------------------------------
# What each question of the sheet is, in the Form
# ---------------------------------------------------------------------------
@dataclass
class Ask:
    """One question of the key: the Form's question, or a question a part for a matching exercise."""
    number: int
    parts: list[tuple[Question, list[str]]]         # (the Form's question, the choices that are right)
    matching: bool = False


_LABEL = re.compile(r"^(?:question )?(\d+)([a-z])?(?:[.)](?: |$)| —|$)")


def _same_words(text: str) -> str:
    return " ".join(str(text or "").split()).casefold()


def lulia_asks(plan: dict, questions: list[Question]) -> tuple[list[Ask], list[int]]:
    """(what to read for each question of a Form Lulia made, the questions the Form no longer has).

    ``plan`` is ``google_exports.form_plan`` of the sheet as its key stands now, so a key the teacher corrected in
    Lulia is the key used here. An item is found by its words, then by its number: a teacher may fix a word in the
    Form, and the question is still question 3."""
    by_title: dict[str, list[Question]] = {}
    by_label: dict[str, list[Question]] = {}
    for question in questions:
        title = _same_words(question.title)
        by_title.setdefault(title, []).append(question)
        if label := _LABEL.match(title):
            by_label.setdefault(f"{label.group(1)}{label.group(2) or ''}", []).append(question)
    used: set[str] = set()
    found: dict[int, Ask] = {}
    gone: set[int] = set()
    for index, (number, part) in sorted(plan["asks"].items()):
        item = plan["items"][index]
        title = _same_words(item.get("title"))
        hits = [q for q in by_title.get(title, []) if q.id not in used]
        if not hits and (label := _LABEL.match(title)):
            same = [q for q in by_label.get(f"{label.group(1)}{label.group(2) or ''}", []) if q.id not in used]
            hits = same if len(same) == 1 else []
        if not hits:
            gone.add(number)
            continue
        question = hits[0]
        used.add(question.id)
        planned = (item.get("questionItem") or {}).get("question") or {}
        rights = [str(a["value"]) for a in ((planned.get("grading") or {}).get("correctAnswers") or {}).get("answers") or []]
        ask = found.setdefault(number, Ask(number, [], part is not None))
        ask.parts.append((question, rights if question.kind in PICKS and set(rights) <= set(question.options) else []))
    # A matching exercise with a part taken out cannot be marked out of its points, so it goes with the missing ones.
    return [ask for number, ask in sorted(found.items()) if number not in gone], sorted(gone)


def option_named(options: list[str], answer: Any) -> Optional[str]:
    """The choice an answer names: its own words, else its words however they are typed, or its letter."""
    said = _one_line(answer)
    exact = next((o for o in options if _one_line(o) == said), None)
    if exact is not None or not said:
        return exact
    folded = [_norm(o) for o in options]
    return _choice_answer(options, said) if all(folded) and len(set(folded)) == len(folded) else None


def own_asks(layout: dict, row: dict, questions: list[Question]) -> tuple[list[Ask], list[int]]:
    """The same for a teacher's own Form: the questions they chose to grade, found by Google's own id."""
    from src.lms_agents.tools.answer_rules import grading_key

    by_id = {q.id: q for q in questions}
    boxes = {box["number"]: box for box in layout.get("boxes") or []}
    items = layout.get("items") or {}
    corrections = row.get("key_corrections") if isinstance(row.get("key_corrections"), dict) else {}
    asks, gone = [], []
    for entry in grading_key(row):
        number = entry["question_number"]
        question = by_id.get(str((boxes.get(number) or {}).get("question_id") or ""))
        if question is None:
            gone.append(number)
            continue
        rights: list[str] = []
        if question.kind in PICKS:
            if str(number) not in corrections:
                said = (items.get(str(number)) or {}).get("answers") or []
            elif question.kind == "multi":
                said = _choice_answers(question.options, corrections[str(number)]) or []
            else:
                said = [corrections[str(number)]]
            named = [option_named(question.options, answer) for answer in said]
            rights = list(dict.fromkeys(named)) if named and all(named) else []
        asks.append(Ask(number, [(question, rights)]))
    return asks, gone


# ---------------------------------------------------------------------------
# One response, read
# ---------------------------------------------------------------------------
def _quoted(words: list[str]) -> str:
    quoted = [f'"{word}"' for word in words]
    return quoted[0] if len(quoted) == 1 else f"{', '.join(quoted[:-1])} and {quoted[-1]}" if quoted else ""


def mark_pick(question: Question, picked: list[str], rights: list[str]) -> Optional[dict]:
    """Full or no credit for a pick, as Google marks it; None when the key names no choice, or the student wrote an
    answer of their own under Other. Part of a pick-all answer is flagged, because a teacher may give part credit."""
    if not rights or not picked or not set(picked) <= set(question.options):
        return None
    if question.kind == "choice":
        if picked[0] in rights:
            return _decided(1.0, f"Picked {_quoted(picked)}, which matches the key.")
        key = " or ".join(f'"{right}"' for right in rights)
        return _decided(0.0, f"Picked {_quoted(picked)}. The key is {key}.")
    if set(picked) == set(rights):
        return _decided(1.0, f"Picked {_quoted(picked)}, which matches the key.")
    right = [p for p in picked if p in rights]
    if not right:
        return _decided(0.0, f"Picked {_quoted(picked)}. The key is {_quoted(rights)}.")
    wrong = len(picked) - len(right)
    said = f"Picked {len(right)} of the {len(rights)} right choices" + (f" and {wrong} wrong" if wrong else "")
    return _decided(0.0, f"{said}. The key is {_quoted(rights)}. {NO_PART_CREDIT}", True)


def _mark_matching(ask: Ask, picked: list[str]) -> Optional[dict]:
    """A matching exercise out of its parts, or None when the key does not name a choice for every part."""
    if not all(rights for _, rights in ask.parts):
        return None
    wrong = [(match_list.label(i), said, rights) for i, (said, (_, rights)) in enumerate(zip(picked, ask.parts))
             if said not in rights]
    total = len(ask.parts)
    if not wrong:
        return _decided(1.0, f"All {total} parts match the key.")
    why = "; ".join(f'{part} is "{rights[0]}", not "{said}"' if said else f'{part} was left blank ("{rights[0]}")'
                    for part, said, rights in wrong)
    return _decided((total - len(wrong)) / total, f"{total - len(wrong)} of {total} parts right: {why}.",
                    any(not said for _, said, _ in wrong))


def read_answers(response: dict, asks: list[Ask]) -> tuple[Answers, dict[int, dict]]:
    """(what the student answered, the marks code has already proved) for one response."""
    out, marks = Answers(), {}
    for ask in asks:
        out.found += 1
        said = [values(response, question.id) for question, _ in ask.parts]
        if not any(said):
            out.answers[ask.number] = ""
            sent = any(_sent_file(response, question.id) for question, _ in ask.parts)
            out.note(ask.number, FILE_SENT if sent else NOT_ANSWERED)
            continue
        if ask.matching:
            picked = [(v or [""])[0] for v in said]
            out.answers[ask.number] = match_list.key_text([p or "(blank)" for p in picked])
            mark = _mark_matching(ask, picked)
        else:
            question, rights = ask.parts[0]
            picked = [o for o in question.options if o in said[0]] + [v for v in said[0] if v not in question.options]
            out.answers[ask.number] = "; ".join(picked)                      # in the Form's order, so the same picks read the same
            mark = mark_pick(question, picked, rights) if question.kind in PICKS else None
        if mark:
            marks[ask.number] = mark
    return out, marks


# ---------------------------------------------------------------------------
# Setting up a Form the teacher made
# ---------------------------------------------------------------------------
NOT_IN_QUIZ = "The Form gives this question no points, so it is not graded. Tick it to grade it."
NO_RIGHT_ANSWER = "A rating has no right answer, so it is not graded. Tick it to grade it."
HAS_PICTURE = "This question has a picture Lulia did not look at."
NO_CHOICE_NAMED = "Lulia could not tell which choice is right."


def find_questions(form: dict) -> dict:
    """What grading needs to keep of a teacher's own Form, in the shape an own-slides setup is kept in: the Form's
    sections as ``slides`` and its questions as ``boxes``, numbered in order. A question that asks for the student's
    name, email or class is not one of them."""
    questions, sections = read_form(form)
    skip = about_student(questions)
    boxes = []
    for question in questions:
        if question.id in skip or len(boxes) >= MAX_QUESTIONS:
            continue
        label = "\n".join(part for part in (question.title, question.detail) if part) or "A question with no words"
        boxes.append({"number": len(boxes) + 1, "slide": question.section, "label": label, "question_id": question.id,
                      "type": question.kind, "options": question.options, "picture": question.picture,
                      "rights": question.rights, "points": question.points})
    return {"kind": KIND, "slides": [{"title": s["title"], "lines": [{"text": line} for line in s["lines"]]} for s in sections],
            "boxes": boxes}


def _why_off(box: dict, scored: bool) -> Optional[str]:
    """Why a question starts ungraded: in a quiz with points, one with none, and a rating with no right answer."""
    if box.get("points") or box.get("rights"):
        return None
    return NOT_IN_QUIZ if scored else NO_RIGHT_ANSWER if box["type"] == "scale" else None


def own_items(layout: dict, drafted: Optional[dict[int, dict]] = None) -> dict[int, dict]:
    """A first key for every question: the Form's own answers and points, and Lulia's draft where it has none."""
    boxes = layout["boxes"]
    scored = any(box.get("points") for box in boxes)
    out = {}
    for box in boxes:
        draft = (drafted or {}).get(box["number"]) or {}
        rights = [str(r) for r in box.get("rights") or []]
        item = {"answer": "", "answers": [], "alternatives": [], "unsure": None, "points": box.get("points") or 1,
                "kind": "open" if box["type"] in ("long", "file") else "exact", "graded": True, "from_form": bool(rights)}
        if rights:
            item["answer"], item["alternatives"] = rights[0], rights[1:7]
        elif draft:
            item.update(answer=draft.get("answer", ""), alternatives=draft.get("alternatives") or [],
                        unsure=draft.get("unsure"))
            if box["type"] in ("text", "long"):
                item["kind"] = draft.get("kind", item["kind"])
        if box["type"] in PICKS:
            said = rights or draft.get("answers") or ([draft["answer"]] if draft.get("answer") else [])
            named = [option_named(box["options"], answer) for answer in said]
            item["answers"] = list(dict.fromkeys(named)) if named and all(named) else []
            if said and not item["answers"]:
                item["unsure"], item["from_form"] = NO_CHOICE_NAMED, False
            item.update(pick_key(box["type"], item["answers"]), kind="exact")
        if box["type"] == "file" and not item["answer"]:
            item["answer"] = "A file the student sends. You mark it."
        if box.get("picture") and not rights and not item["unsure"]:
            item["unsure"] = HAS_PICTURE
        if why := _why_off(box, scored):
            item.update(graded=False, why_off=why)
        out[box["number"]] = item
    return out


def pick_key(kind: str, answers: list[str]) -> dict:
    """The key's words for the choices ticked: all of them for a pick-all question, any one of them otherwise."""
    if kind == "multi":
        return {"answer": "; ".join(answers), "alternatives": []}
    return {"answer": answers[0] if answers else "", "alternatives": answers[1:7]}


FORM_KEY_SYSTEM = """You write answer keys for a teacher's own Google Forms quiz. The teacher checks every answer you give.

You get the Form's sections in order: the words on each one, which may hold a story, a passage or directions that later questions ask about, and the questions that still need an answer. For every question give:
- "n": the question number.
- "answer": what a full-credit answer is, as a student would type it. For a question that asks the student to explain, describe or answer in a sentence, what a full-credit answer must include.
- "answers": only for a question with "choices": the right choices, copied word for word. One for a question with one answer, every right one when "pick_all" is true.
- "kind": "exact" for a word, number, choice or short answer that is right or wrong; "open" for a sentence, an explanation or an opinion.
- "alternatives": other typed answers that also earn full credit, at most 4. None for a question with choices.
- "unsure": a short note when the Form does not give enough to know the answer (a picture, a video, or a passage that is not in the Form), else null.

Opinions ("Would you rather...") have no wrong choice: the answer says so and what the explanation must use.
Respond with ONLY JSON: {"answers": [{"n": 1, "answer": "", "answers": [], "kind": "exact", "alternatives": [], "unsure": null}]}"""


def draft_key(layout: dict, *, roster=None, teacher_id: Optional[str] = None, client=None) -> dict[int, dict]:
    """Answers for the questions the Form has no key for, from the Form's own words. One call, and none at all when
    the Form's key is whole. Names on the class lists are hidden first (decision 10)."""
    from src.lms_agents.tools import own_slides

    scored = any(box.get("points") for box in layout["boxes"])
    wanted = [box for box in layout["boxes"] if not box.get("rights") and box["type"] != "file" and not _why_off(box, scored)]
    if not wanted:
        return {}
    sections = []
    for index, section in enumerate(layout["slides"]):
        asked = []
        for box in wanted:
            if box["slide"] != index:
                continue
            entry: dict[str, Any] = {"n": box["number"], "question": box["label"][:1500]}
            if box["options"]:
                entry.update(choices=box["options"][:30], pick_all=box["type"] == "multi")
            if box.get("picture"):
                entry["has_a_picture_you_cannot_see"] = True
            asked.append(entry)
        words = " / ".join(line["text"] for line in section["lines"])[:own_slides.PASSAGE_WORDS]
        if asked or words:
            sections.append({"section": index + 1, "title": section["title"], "words": words, "questions": asked})
    return own_slides.ask_key(FORM_KEY_SYSTEM, {"sections": sections}, {box["number"] for box in wanted},
                              roster=roster, teacher_id=teacher_id, client=client)

