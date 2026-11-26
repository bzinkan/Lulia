"""Find a grade-appropriate YouTube lesson with evidence of what it actually teaches."""
import re
import textwrap
from urllib.parse import parse_qs, urlsplit
from dataclasses import dataclass

from src.lms_agents.tools.google_integration_sync import transaction
from src.lms_agents.tools.standards_alignment import _grade_to_band
from src.lms_agents.tools.standards_match import match_stems


MAX_TRANSCRIPT_CHARS = 12_000
MAX_SECONDS = 720



def youtube_watch_id(link: str) -> str | None:
    url = urlsplit(link)
    if url.scheme != "https" or url.username is not None or url.password is not None:
        return None
    if url.netloc.casefold() == "youtu.be":
        video_id = url.path.removeprefix("/")
    elif url.netloc.casefold() in {"youtube.com", "www.youtube.com", "m.youtube.com"} and url.path == "/watch":
        values = parse_qs(url.query).get("v", [])
        video_id = values[0] if len(values) == 1 else ""
    else:
        return None
    return video_id if re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id) else None


class VideoClassUnavailable(ValueError):
    pass


class VideoGradeUnavailable(ValueError):
    pass


@dataclass(frozen=True)
class YouTubeLesson:
    youtube_id: str
    title: str
    evidence: str
    evidence_kind: str = "transcript"
    private_catalog: bool = False
    creator: str | None = None

    def __post_init__(self):
        if not re.fullmatch(r"[A-Za-z0-9_-]{11}", self.youtube_id):
            raise ValueError("Invalid YouTube video ID.")
        if not self.title.strip() or not self.evidence.strip():
            raise ValueError("The video needs a title and instructional evidence.")

    @property
    def url(self) -> str:
        return f"https://www.youtube.com/watch?v={self.youtube_id}"


def class_grade(value) -> str:
    grade = str(value or "").strip().lower()
    grade = re.sub(r"^grade\s+|\s+grade$", "", grade)
    if grade in {"k", "kg", "kindergarten", "0"}:
        return "K"
    number = re.fullmatch(r"(1[0-2]|[1-9])(?:st|nd|rd|th)?", grade)
    if number:
        return number[1]
    raise VideoGradeUnavailable("Set a grade from K through 12 for this class to find a suitable video.")


def worksheet_sources(evidence: str, kind: str) -> list[dict]:
    """Assign stable references before generation. Only media observations carry playback times."""
    sources = []
    if kind == "video_observations":
        for line in evidence.splitlines():
            if not line.strip():
                continue
            moment = re.fullmatch(r"(\d{2}):([0-5]\d) — (.+)", line.strip())
            seconds = int(moment[1]) * 60 + int(moment[2]) if moment else None
            if seconds is not None and seconds < MAX_SECONDS:
                sources.append({"text": moment[3], "seconds": seconds})
            else:
                sources.append({"text": line.strip()})
    else:
        for excerpt in evidence.split("\n[…]\n"):
            for passage in textwrap.wrap(" ".join(excerpt.split()), width=480, break_on_hyphens=False):
                sources.append({"text": passage})
    return [dict(item, id=f"v{i}") for i, item in enumerate(sources, 1)]


def video_answer_sources(assignment: dict) -> list[dict]:
    """Resolve the teacher's actual grading key against saved evidence, never model-supplied links."""
    from src.lms_agents.tools.answer_rules import grading_key

    material = (assignment.get("work_order") or {}).get("browser_material") or {}
    reference = material.get("reference") or {}
    evidence = {s["id"]: s for s in reference.get("sources") or [] if isinstance(s, dict)
                and isinstance(s.get("id"), str) and isinstance(s.get("text"), str)}
    url = (material.get("video") or {}).get("url", "")
    if not evidence or not re.fullmatch(r"https://www\.youtube\.com/watch\?v=[\w-]{11}", url, re.ASCII):
        return []
    rubric = assignment.get("answer_key") or {}
    if not isinstance(rubric, dict):
        return []
    refs = {str(entry.get("question_number")): entry.get("source_ref") for entry in rubric.get("answer_key", [])
            if isinstance(entry, dict) and isinstance(entry.get("source_ref"), str)}
    rows = []
    for item in grading_key(assignment):
        n = str(item["question_number"])
        question = item["question"]
        corrected = n in (assignment.get("key_corrections") or {})
        row = {"number": item["question_number"], "question": question.get("question_text") or question.get("text"),
               "answer": item["correct_answer"], "corrected": corrected}
        source = evidence.get(refs.get(n))
        if source and not corrected:
            row["source_text"] = source["text"]
            row["kind"] = reference.get("evidence_kind")
            seconds = source.get("seconds")
            if row["kind"] == "video_observations" and type(seconds) is int and 0 <= seconds < MAX_SECONDS:
                row.update(seconds=seconds, url=f"{url}&t={seconds}s")
        rows.append(row)
    return rows


def _worksheet_passages(transcript: str, topic: str) -> tuple[str, str]:
    if len(transcript) <= MAX_TRANSCRIPT_CHARS:
        return transcript, "transcript"
    # Choose a topic-relevant passage from each sixth of the video. Keeping the
    # selections in playback order preserves examples and conclusions late in a lesson.
    separator = "\n[…]\n"
    width = (MAX_TRANSCRIPT_CHARS - 5 * len(separator)) // 6
    passages = [part for part in textwrap.wrap(transcript, width=width, break_long_words=False,
                                                break_on_hyphens=False) if len(part) <= width]
    stems = match_stems(topic)
    excerpts = []
    count = min(6, len(passages))
    for section in range(count):
        start = section * len(passages) // count
        end = (section + 1) * len(passages) // count
        midpoint = (start + end - 1) / 2

        def relevance(index):
            text = passages[index].casefold()
            return sum(stem in text for stem in stems), -abs(index - midpoint)

        excerpts.append(passages[max(range(start, end), key=relevance)])
    return separator.join(excerpts), "transcript_excerpts"


def find_youtube_lesson(teacher_id, class_id, topic: str, excluded_ids=(), video_id=None) -> tuple[str, YouTubeLesson | None]:
    """Return the selected class's grade and best transcript-backed catalog match, if any."""
    with transaction() as cur:
        cur.execute("SELECT grade_level FROM classes WHERE teacher_id=%s AND class_id=%s AND archived_at IS NULL",
                    (str(teacher_id), str(class_id)))
        classroom = cur.fetchone()
        if not classroom:
            raise VideoClassUnavailable("Class unavailable.")
        grade = class_grade(classroom["grade_level"])
        # The catalog's YouTube importer writes actual caption text (empty when unavailable).
        # Require the title or classified domain to identify the topic and the captions
        # to cover it. A brief mention in a lesson about something else is insufficient.
        cur.execute("""
            WITH search AS (SELECT plainto_tsquery('english', %(topic)s) AS query)
            SELECT v.youtube_video_id, v.title, v.transcript_text, v.scope FROM videos v CROSS JOIN search
            WHERE v.hosting_type='youtube_embed' AND v.status IN ('ready', 'complete')
              AND v.youtube_video_id ~ '^[A-Za-z0-9_-]{11}$' AND btrim(v.title)<>''
              AND NOT (v.youtube_video_id = ANY(%(skipped)s::text[]))
              AND (%(video_id)s::text IS NULL OR v.youtube_video_id=%(video_id)s)
              AND (v.scope='public' OR (v.scope='teacher' AND v.teacher_id=%(teacher)s)
                   OR (v.scope='class' AND v.class_id=%(class)s AND
                       (v.teacher_id IS NULL OR v.teacher_id=%(teacher)s)))
              AND (upper(btrim(v.grade_level))=%(grade)s OR %(band)s=ANY(v.grade_bands))
              AND to_tsvector('english', concat_ws(' ', v.title, v.domain)) @@ search.query
              AND length(btrim(v.transcript_text)) >= 120
              AND to_tsvector('english', v.transcript_text) @@ search.query
            ORDER BY (upper(btrim(v.grade_level))=%(grade)s) DESC NULLS LAST,
                     ts_rank_cd(to_tsvector('english', v.transcript_text), search.query, 1) DESC,
                     v.duration_seconds ASC NULLS LAST, v.video_id
            LIMIT 1
        """, {"topic": topic, "grade": grade, "band": _grade_to_band(grade),
              "teacher": str(teacher_id), "class": str(class_id), "skipped": list(excluded_ids), "video_id": video_id})
        video = cur.fetchone()
    if not video:
        return grade, None
    evidence, kind = _worksheet_passages(video["transcript_text"].strip(), topic)
    if not evidence:
        return grade, None
    return grade, YouTubeLesson(video["youtube_video_id"], video["title"].strip(), evidence, kind,
                                private_catalog=video["scope"] != "public")
