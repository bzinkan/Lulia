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
    warning: str = ""
    partial: bool = False
    duration_seconds: int | None = None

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


SECTIONS = ("beginning", "middle", "end")


def playback_seconds(clock) -> int | None:
    """The media reader uses minute:second strings, never ambiguous numeric MMSS."""
    match = re.fullmatch(r"([0-9]{2,4}):([0-5][0-9])", clock) if isinstance(clock, str) else None
    return int(match[1]) * 60 + int(match[2]) if match else None


def worksheet_sources(evidence: str, kind: str, *, create=False, duration_seconds=None) -> list[dict]:
    """Assign stable references before generation. Only media observations carry playback times."""
    sources = []
    if kind == "video_observations":
        last = -1
        for line in evidence.splitlines():
            if not line.strip():
                continue
            clock, separator, text = line.strip().partition(" — ")
            seconds = playback_seconds(clock) if separator and text else None
            if create:
                if (type(duration_seconds) is not int or seconds is None
                        or not last < seconds < duration_seconds):
                    continue
                last = seconds
                sources.append({"text": text, "seconds": seconds,
                                "section": SECTIONS[3 * seconds // duration_seconds]})
            elif seconds is not None and len(clock) == 5 and seconds < MAX_SECONDS:
                sources.append({"text": text, "seconds": seconds})
            else:
                sources.append({"text": line.strip()})
    else:
        excerpts = evidence.split("\n[…]\n")
        # Long transcripts already contain ordered excerpts. Divide a continuous transcript by
        # word position before wrapping so even a short video has a beginning, middle and end.
        if create and len(excerpts) == 1:
            words = evidence.split()
            excerpts = [" ".join(words[i * len(words) // 3:(i + 1) * len(words) // 3]) for i in range(3)]
        for index, excerpt in enumerate(excerpts):
            section = {"section": SECTIONS[3 * index // len(excerpts)]} if create else {}
            for passage in textwrap.wrap(" ".join(excerpt.split()), width=480, break_on_hyphens=False):
                sources.append({"text": passage, **section})
    return [dict(item, id=f"v{i}") for i, item in enumerate(sources, 1)]


def create_coverage(lesson) -> str:
    if getattr(lesson, "nasa_id", None):
        if lesson.partial:
            return "NASA captions with gaps"
        return ("Passages from across NASA’s captions" if lesson.evidence_kind == "transcript_excerpts"
                else "NASA’s published captions")
    if lesson.partial and lesson.evidence_kind in {"transcript", "transcript_excerpts"}:
        return "Available transcript passages only"
    if lesson.evidence_kind == "transcript_excerpts":
        return "Selected passages from across the transcript"
    if lesson.evidence_kind == "transcript":
        return "Video transcript"
    if not lesson.partial:
        return "Beginning, middle and end"
    sources = worksheet_sources(lesson.evidence, lesson.evidence_kind, create=True,
                                duration_seconds=lesson.duration_seconds)
    sections = list(dict.fromkeys(source["section"] for source in sources))
    if 0 < len(sections) < 3:
        return " and ".join(sections).capitalize() + " only"
    return "Only parts of the video could be checked"


def video_answer_sources(assignment: dict) -> list[dict]:
    """Resolve the teacher's actual grading key against saved evidence, never model-supplied links."""
    from src.lms_agents.tools.answer_rules import grading_key

    material = (assignment.get("work_order") or {}).get("browser_material") or {}
    reference = material.get("reference") or {}
    evidence = {s["id"]: s for s in reference.get("sources") or [] if isinstance(s, dict)
                and isinstance(s.get("id"), str) and isinstance(s.get("text"), str)}
    video = material.get("video") or {}
    url = video.get("url", "")
    limit = video.get("duration_seconds") if video.get("create_video") is True else MAX_SECONDS
    nasa = (video.get("create_video") is True and
            re.fullmatch(r"https://svs\.gsfc\.nasa\.gov/[1-9][0-9]{3,5}/", url))
    if not evidence or not (nasa or re.fullmatch(r"https://www\.youtube\.com/watch\?v=[\w-]{11}", url, re.ASCII)):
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
            if (not nasa and row["kind"] == "video_observations" and type(limit) is int
                    and type(seconds) is int and 0 <= seconds < limit):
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


def _owned_grade(cur, teacher_id, class_id):
    cur.execute("SELECT grade_level FROM classes WHERE teacher_id=%s AND class_id=%s AND archived_at IS NULL",
                (str(teacher_id), str(class_id)))
    classroom = cur.fetchone()
    if not classroom:
        raise VideoClassUnavailable("Class unavailable.")
    return class_grade(classroom["grade_level"])


def public_youtube_video(teacher_id, class_id, video_id):
    """A pasted link identifies one public video. Grade and topic do not decide whether it exists."""
    with transaction() as cur:
        grade = _owned_grade(cur, teacher_id, class_id)
        cur.execute("""
            SELECT transcript_text, duration_seconds FROM videos
            WHERE hosting_type = 'youtube_embed' AND status IN ('ready', 'complete')
              AND scope = 'public' AND youtube_video_id = %s
            ORDER BY length(transcript_text) DESC NULLS LAST, video_id
            LIMIT 1
        """, (video_id,))
        return grade, cur.fetchone()


def find_youtube_lesson(teacher_id, class_id, topic: str, excluded_ids=(), video_id=None) -> tuple[str, YouTubeLesson | None]:
    """Return the selected class's grade and best transcript-backed catalog match, if any."""
    with transaction() as cur:
        grade = _owned_grade(cur, teacher_id, class_id)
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
