"""One public NASA Scientific Visualization Studio record and its English captions."""
import html
import json
import re
from dataclasses import dataclass

import httpx

from src.lms_agents.tools.browser_video import _worksheet_passages
from src.lms_agents.tools.create_video import VideoProblem

ORIGIN = "https://svs.gsfc.nasa.gov"
STUDIO = "NASA Scientific Visualization Studio"
UNAVAILABLE = ("I couldn’t confirm one English caption track for that NASA video. "
               "Try another video, or make material from your own notes in Create.")
CLOCK = r"(?:(\d{2,3}):)?([0-5]\d):([0-5]\d)\.\d{3}"
CUE = re.compile(rf"{CLOCK}\s+-->\s+{CLOCK}(?:\s+.*)?")


@dataclass(frozen=True)
class NasaLesson:
    nasa_id: str
    title: str
    evidence: str
    evidence_kind: str
    partial: bool
    creator = STUDIO
    warning = ""
    duration_seconds = None  # Caption end times are not a verified playback duration.

    def __post_init__(self):
        if (not re.fullmatch(r"[1-9][0-9]{3,5}", self.nasa_id) or not self.title.strip()
                or not self.evidence.strip() or self.evidence_kind not in {"transcript", "transcript_excerpts"}):
            raise ValueError("Invalid NASA lesson.")

    @property
    def url(self):
        return f"{ORIGIN}/{self.nasa_id}/"


def _get(path, mime, limit):
    # Neither request follows redirects or accepts URLs, hosts or headers from the teacher's browser.
    with httpx.stream("GET", ORIGIN + path, headers={"Accept": mime}, timeout=6, follow_redirects=False) as response:
        if response.status_code != 200 or response.headers.get("content-type", "").split(";")[0].strip() != mime:
            raise VideoProblem(UNAVAILABLE)
        raw = bytearray()
        for chunk in response.iter_bytes(chunk_size=16384):
            if len(raw) + len(chunk) > limit:
                raise VideoProblem(UNAVAILABLE)
            raw.extend(chunk)
        return raw.decode("utf-8-sig")


def _caption_path(record, number):
    groups = [g for g in record["media_groups"] if g["widget"] == "Video player"]
    if record["id"] != number or len(groups) != 1:
        raise VideoProblem(UNAVAILABLE)
    items = [i["instance"] for i in groups[0]["items"] if i.get("type") == "media" and i.get("instance")]
    captions = {i["url"] for i in items if i["media_type"] == "Captions" and i.get("label") == "English"
                and i["url"].endswith(".vtt")}
    if len(captions) != 1 or not any(i["media_type"] == "Movie" for i in items):
        raise VideoProblem(UNAVAILABLE)
    # SVS returns http URLs even for HTTPS API calls. Reconstruct only the exact official product directory.
    directory = f"/vis/a{number // 10000 * 10000:06d}/a{number // 100 * 100:06d}/a{number:06d}/"
    match = re.fullmatch(r"https?://svs\.gsfc\.nasa\.gov" + directory + r"([\w-][\w.-]{0,200}\.vtt)",
                         captions.pop(), re.ASCII)
    if not match:
        raise VideoProblem(UNAVAILABLE)
    return directory + match[1]


def _seconds(h, m, s):
    return int(h or 0) * 3600 + int(m) * 60 + int(s)


def _transcript(data):
    blocks = re.split(r"\n[ \t]*\n+", data.replace("\r\n", "\n").strip())
    if not re.match(r"^WEBVTT(?:\s|$)", blocks[0]):
        raise VideoProblem(UNAVAILABLE)
    parts = []
    last, gap = None, 0
    for block in blocks[1:]:
        lines = block.strip().splitlines()
        if not lines or lines[0].split()[0] in {"NOTE", "STYLE", "REGION"}:
            continue
        if "-->" not in lines[0]:
            lines.pop(0)  # Cue identifier
        match = CUE.fullmatch(lines[0]) if lines else None
        if not match or len(lines) < 2:
            raise VideoProblem(UNAVAILABLE)
        start, end = _seconds(*match.groups()[:3]), _seconds(*match.groups()[3:])
        if end < start or (last is not None and end < last):
            raise VideoProblem(UNAVAILABLE)
        text = html.unescape(re.sub(r"<[^>]*>", "", " ".join(lines[1:]))).strip()
        if text and text != (parts[-1] if parts else None):
            parts.append(text)
        gap = max(gap, start - (last or 0))
        last = end
    text = " ".join(" ".join(parts).split())
    if len(text.split()) < 15:
        raise VideoProblem(UNAVAILABLE)
    return text, gap > 60


def read(nasa_id, roster, focus):
    if not re.fullmatch(r"[1-9][0-9]{3,5}", nasa_id):
        raise VideoProblem(UNAVAILABLE)
    try:
        record = json.loads(_get(f"/api/{nasa_id}/", "application/json", 2_000_000))
        path = _caption_path(record, int(nasa_id))
        title = roster.hide(" ".join(record["title"].split())[:180])
        words, partial = _transcript(_get(path, "text/vtt", 1_000_000))
        evidence, kind = _worksheet_passages(roster.hide(words), focus or title)
        return NasaLesson(nasa_id, title, evidence, kind, partial)
    except VideoProblem:
        raise
    except (KeyError, AttributeError, ValueError, TypeError, httpx.HTTPError) as exc:
        raise VideoProblem(UNAVAILABLE) from exc
