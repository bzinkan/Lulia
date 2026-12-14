"""Look for public YouTube candidates using only a teacher-confirmed title and publisher."""
import re
import unicodedata
from uuid import uuid4

from src.lms_agents.tools import youtube_worksheet
from src.lms_agents.tools.create_video import VideoProblem, take_check
from src.lms_agents.tools.llm_usage import usage_context
from src.lms_agents.tools.roster_privacy import TOKEN_RE


# Native page titles are untrusted, even after the teacher confirms the selection.
_PRIVATE = re.compile(
    r"@|://|[/\\]{2}|www\.|\b[\w-]+\.[a-z]{2,}\b|[<>]|%[0-9a-f]{2}|[?&]\S+=|"
    r"\b(?:mailto|blob|javascript|file):|\bdata:[^,\s]+,|\bnasa:\d{4,6}\b|"
    r"\b(?:password|passcode|bearer|authorization|session(?:[_ -]?id)?|(?:secret[_ -]?|access[_ -]?)?token|"
    r"api[_ -]?key|(?:user|student|teacher|class|video)[_ -]?id|cookie|auth|signature|id|v)\s*[:=]|\bbearer\s+\S+|"
    r"\b[\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12}\b|\d{7,}|(?:\d[ .()-]*){10,}|"
    r"\b[A-Za-z0-9_-]{24,}\b",
    re.I,
)
_CHANNEL = re.compile(r"^(?:ted ?ed(?:ucation)?|(?:the )?amoeba ?sisters|khan ?academy(?:kids)?)\b")
_PLAYER_LABELS = {"vimeo", "brightcove", "wistia", "independent video"}
_FALLBACK = "You can also describe the topic in your own words."


class LookupProblem(VideoProblem):
    """This title or publisher should stay out of model requests."""


def _text(value):
    return " ".join(unicodedata.normalize("NFKC", value or "").split())


def check_publisher(creator):
    """Apply publisher restrictions to the channel identity, never a title's subject."""
    identity = re.sub(r"[\W_]+", " ", _text(creator).casefold()).strip()
    if identity in {"ted", "ted talks", "tedtalks"} or _CHANNEL.match(identity):
        raise LookupProblem("I can’t analyze this publisher’s videos. Describe the topic in your own words instead.")


def _safe(text):
    return text and text.isprintable() and not _PRIVATE.search(text) and any(c.isalpha() for c in text)


def _words(text):
    return set(re.findall(r"[^\W_]+", text.casefold())) - {
        "a", "the", "in", "of", "and", "to", "on", "for", "how", "what", "is", "why", "video",
    }


def find(teacher_id, roster, title, publisher):
    """Search only the confirmed text. A candidate still needs the normal exact-link check in Create."""
    title, publisher = _text(title), _text(publisher)
    check_publisher(publisher)
    if any(not _safe(s) or roster.hide(s) != s or TOKEN_RE.search(s) for s in (title, publisher)):
        raise LookupProblem("Use only a public title and publisher, without links or private information. " + _FALLBACK)
    if publisher.casefold() == "private page":
        raise LookupProblem("I can’t search for a private video. " + _FALLBACK)

    wanted = _words(title) - _words(publisher) or _words(title)
    if not wanted:
        raise LookupProblem("Enter a more specific title. " + _FALLBACK)
    query = title if publisher.casefold() in _PLAYER_LABELS else f"{title} {publisher}"
    take_check(teacher_id)
    with usage_context(agent="reader_video_lookup", teacher_id=str(teacher_id), work_order_id=str(uuid4())):
        # A blank ID selects the title-only search and keeps its cited YouTube candidates.
        ids = youtube_worksheet._search(None, None, requested_id="", search_title=query)

    matches = []
    candidates = [v for v in dict.fromkeys(ids) if re.fullmatch(r"[A-Za-z0-9_-]{11}", v)]
    unavailable = False
    for video_id in candidates[:3]:
        try:
            name, creator = youtube_worksheet._metadata(video_id, create=True)
        except Exception:
            unavailable = True
            continue
        try:
            check_publisher(creator)
        except LookupProblem:
            continue
        name, creator = _text(name), _text(creator)
        if not _safe(name) or not _safe(creator) or not wanted.intersection(_words(name)):
            continue
        matches.append({"video_id": video_id, "title": TOKEN_RE.sub("[name removed]", roster.hide(name)),
                        "creator": TOKEN_RE.sub("[name removed]", roster.hide(creator))})
    if unavailable and not matches:
        raise youtube_worksheet.VideoLessonUnavailable(503, "YouTube is unavailable.")
    message = ("These are possible matches. Preview the video and choose the one you meant." if matches
               else "I couldn’t find a matching public YouTube video. " + _FALLBACK)
    return {"matches": matches, "message": message}
