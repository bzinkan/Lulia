"""Local rules for a teacher-selected video. Nothing here reads a URL or calls a model."""
import os
import re
from dataclasses import dataclass

from src.lms_agents.tools import create_slides
from src.lms_agents.tools.browser_video import youtube_watch_id

LINK = re.compile(r"""(?<![\w@])(?:[a-z][a-z0-9+.-]*://|www\.|(?:m\.)?youtube\.com/|youtu\.be/)[^\s<>"']+""", re.I)
SHEET_FORMATS = ("worksheet", "quiz_test")
FORMATS = ("worksheet", "slide_deck", "quiz_test")
QUIZ = re.compile(r"\b(?:quiz(?:zes)?|tests?)\b", re.I)
SHEET = re.compile(r"\b(?:work\s?sheets?|sheets?)\b", re.I)
COUNT = re.compile(r"\b(\d+)[\s-]*(?:discussion\s+|comprehension\s+)?(?:questions?|problems?|items?)\b", re.I)
REQUEST = re.compile(
    r"\b(?:make|give|prepare|build|create|write|generate|turn|use|using|based|from|for|of|in|into|out|with|and|or|"
    r"on|about|covering|focus(?:ing)?|the|this|that|it|me|my|a|an|some|video|youtube|watch|link|clip|"
    r"please|i|need|want|could|can|would|you|students?|class|kids|quiz(?:zes)?|tests?|work\s?sheets?|sheets?|"
    r"slides?(?:how)?s?|deck|power\s?point|presentations?|google|pptx?|questions?|answers?|key|discussion|"
    r"comprehension|printable|pdf|word|docx?|easy|easier|short|simple|quick|grade|\d+(?:st|nd|rd|th)\s+graders?)\b", re.I)
FOCUS = re.compile(r"\b(?:focus(?:ing)? on|about|covering|on)\s+(?!(?:this|the) video\b)(.+)", re.I)


@dataclass(frozen=True)
class Request:
    video_id: str
    directions: str
    kind: str | None
    topic: str
    count: int | None


class VideoProblem(ValueError):
    """A teacher-facing explanation."""


def parse(message, template_id=None, question_count=None):
    links = LINK.findall(message)
    if len(links) != 1:
        raise VideoProblem("Which video should I use? Send one link at a time.")
    link = links[0].rstrip(".,;:!?)]}")
    nasa = re.fullmatch(r"https://svs\.gsfc\.nasa\.gov/([1-9][0-9]{3,5})/?", link)
    try:
        video_id = "nasa:" + nasa[1] if nasa else youtube_watch_id(link)
    except ValueError:
        video_id = None
    if not video_id:
        raise VideoProblem("Use Lulia Reader on the video page, or paste a public YouTube or NASA SVS video link.")
    words = " ".join(LINK.sub(" ", message).split()).strip(" ,.-")
    # A selected card is authoritative, even for a focus such as "microscope slides".
    kind = template_id if template_id in FORMATS else None
    if not kind:
        sheet = bool(SHEET.search(words))
        slides = create_slides.kind(words, sheet_named=sheet)
        if slides in (create_slides.TEACH, create_slides.ASK) or (slides and not sheet and
                not re.search(r"\b(?:fill in|students? (?:type|fill)|student slides|fillable)\b", words, re.I)):
            kind = "slide_deck"
        elif sheet:
            kind = "worksheet"
        elif QUIZ.search(words):
            kind = "quiz_test"
    count_match = COUNT.search(words)
    count = question_count
    if count_match and count is None:
        digits = count_match[1].lstrip("0") or "0"
        if len(digits) > 2:
            raise VideoProblem("Choose between 1 and 50 questions.")
        count = int(digits)
    if count is not None and not 1 <= count <= 50:
        raise VideoProblem("Choose between 1 and 50 questions.")
    text = COUNT.sub(" ", words)
    text = re.sub(r"\b(?:for\s+)?(?:my\s+)?(?:\d+(?:st|nd|rd|th)?\s+grad(?:e|ers?)|grade\s+\d+)\b", " ", text, flags=re.I)
    # Keep phrasing inside a named subject, e.g. "causes of the Civil War".
    focus = FOCUS.search(text)
    if focus:
        text = re.split(r"\s+(?:with|from|using|based on|for my)(?:\s+|$)", focus[1], maxsplit=1, flags=re.I)[0]
    else:
        text = REQUEST.sub(" ", text)
    topic = " ".join(text.split()).strip(" .,:;!?-")
    if not REQUEST.sub(" ", topic).strip(" .,:;!?-"):
        topic = ""
    return Request(video_id, words, kind, topic, count)


def take_check(teacher_id):
    """Reserve one attempt per check. Search and observation have separate usage records."""
    from src.lms_agents.tools.google_integration_sync import transaction
    from src.lms_agents.tools.lulia_drafts import take

    try:
        cap = int(os.getenv("CREATE_VIDEO_DAILY_CHECKS", "20"))
    except ValueError:
        cap = 20
    if cap == 0:
        return
    if cap < 0:
        cap = 20
    with transaction() as cur:
        cur.execute("SELECT CURRENT_DATE AS today")
        if not take(cur, teacher_id, "create_video", cur.fetchone()["today"], cap):
            raise VideoProblem(f"You’ve used today’s {cap} video checks, so please try again tomorrow.")


def public_context(ctx):
    """The encrypted reading stays on the server, including when history is reopened."""
    return {k: v for k, v in ctx.items() if k != "video_review"}


def coverage_issue(sources, entries):
    """The teacher's actual questions must draw from across the available lesson."""
    parts = {s["id"]: s["section"] for s in sources or [] if s.get("section")}
    if not parts:
        return ""
    order = {ref: index for index, ref in enumerate(parts)}
    refs = [entry.get("source_ref") for entry in entries]
    if not refs or any(ref not in parts for ref in refs):
        return "Give every question a supporting video moment."
    used = [parts[ref] for ref in refs]
    if len(set(used)) < min(len(set(parts.values())), len(used)):
        return "Spread the questions across the available beginning, middle and end of the video."
    if refs != sorted(refs, key=order.get):
        return "Put the questions in the order their examples occur in the video."
    return ""
