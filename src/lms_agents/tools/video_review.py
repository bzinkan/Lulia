"""A short-lived, encrypted handoff for a teacher's review of one specific video."""
import base64
import hmac
import json
from dataclasses import asdict

from cryptography.fernet import Fernet, InvalidToken

from src.lms_agents.tools.auth import _jwt_secret
from src.lms_agents.tools.browser_video import YouTubeLesson
from src.lms_agents.tools.reader_nasa import NasaLesson


def _cipher():
    # A distinct purpose key prevents a review token being accepted as a session credential.
    key = hmac.digest(_jwt_secret().encode(), b"lulia.browser.video-grade-review.v1", "sha256")
    return Fernet(base64.urlsafe_b64encode(key))


def issue(scope: list[str], lesson: YouTubeLesson | NasaLesson) -> str:
    payload = json.dumps({"scope": scope, "lesson": asdict(lesson)}, ensure_ascii=False).encode()
    return _cipher().encrypt(payload).decode()


def redeem(token: str, scope: list[str]) -> YouTubeLesson | NasaLesson:
    try:
        data = json.loads(_cipher().decrypt(token.encode(), ttl=600))
        if data["scope"] != scope:
            raise InvalidToken
        if "nasa_id" in data["lesson"] and scope[0] == "create-video":
            return NasaLesson(**data["lesson"])
        return YouTubeLesson(**data["lesson"])
    except (InvalidToken, ValueError, TypeError, KeyError) as exc:
        raise ValueError("This video preview has expired or the class or request changed. Start a new preview.") from exc
