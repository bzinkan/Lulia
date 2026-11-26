"""Select evidence using real catalog rows, with all fixtures rolled back."""
from contextlib import closing, nullcontext
from uuid import uuid4

import pytest
from psycopg2.extras import RealDictCursor

from src.lms_agents.tools import browser_video
from src.lms_agents.tools.db import get_connection


@pytest.fixture
def catalog(monkeypatch):
    with closing(get_connection()) as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        monkeypatch.setattr(browser_video, "transaction", lambda: nullcontext(cur))
        teachers = [str(uuid4()), str(uuid4())]
        for teacher in teachers:
            cur.execute("INSERT INTO teachers(teacher_id, email, name) VALUES (%s,%s,'Test teacher')",
                        (teacher, teacher + "@test.example"))
        classes = [str(uuid4()) for _ in range(2)]
        for classroom, grade in zip(classes, ["Grade 3", "7th Grade"]):
            cur.execute("INSERT INTO classes(class_id, teacher_id, name, grade_level, subject, school_year) "
                        "VALUES (%s,%s,'Test class',%s,'Science','2026-27')",
                        (classroom, teachers[0], grade))
        yield cur, teachers, classes
        conn.rollback()


def test_class_grade_and_transcript_determine_selected_video(catalog):
    cur, (teacher, other), (elementary, middle) = catalog
    topic = "testcycle" + uuid4().hex[:8]
    title = topic + " - where water goes"
    evidence = (f"The {topic} begins when liquid water evaporates. "
                "Water vapor then cools on the cold lid until droplets form. "
                "Watch a droplet roll into the paper cup underneath, like precipitation filling a lake.")
    def insert(youtube_id, grade, scope, owner, classroom, transcript, *, bands=None):
        cur.execute("""INSERT INTO videos (title, hosting_type, source_lane, youtube_video_id, status,
                           grade_level, grade_bands, scope, teacher_id, class_id, transcript_text)
                       VALUES (%s,'youtube_embed','youtube_embed',%s,'ready',%s,%s,%s,%s,%s,%s)""",
                    (title, youtube_id, grade, bands or [], scope, owner, classroom, transcript))

    # Metadata alone, a missing grade match and other people's private sources are insufficient.
    insert("NoCaptions1", "3", "public", None, None, "")
    insert("OtherOwner2", "3", "teacher", other, None, evidence)
    insert("OlderClass3", "3", "class", teacher, middle, evidence)
    insert("HighSchool4", "11", "public", None, None, evidence)
    insert("WrongTopic5", "3", "public", None, None,
           "For this fraction demonstration we separate equally sized groups of counters "
           "into three bowls and then remove the same number of counters from each bowl.")
    insert("MentionOnly", "3", "public", None, None,
           f"Next month we will be studying the {topic}. Today we will learn about fractions. "
           "Sharing a cake in equal slices gives us a simple example of a half and a quarter.")
    cur.execute("UPDATE videos SET title='Sharing a cake', domain='Fractions' WHERE youtube_video_id='MentionOnly' "
                "AND title=%s", (title,))
    assert browser_video.find_youtube_lesson(teacher, elementary, topic) == ("3", None)

    insert("BeginCycle1", "3", "teacher", teacher, None, evidence)
    insert("UpperCycle2", "8", "public", None, None, evidence.replace("cold lid", "cooled air"), bands=["6-8"])
    grade, lesson = browser_video.find_youtube_lesson(teacher, elementary, topic)
    assert (grade, lesson.title, lesson.evidence, lesson.evidence_kind) == ("3", title, evidence, "transcript")
    assert lesson.url == "https://www.youtube.com/watch?v=BeginCycle1"
    assert browser_video.find_youtube_lesson(teacher, elementary, topic, video_id="OtherOwner2") == ("3", None)
    assert browser_video.find_youtube_lesson(teacher, elementary, topic, video_id="BeginCycle1")[1] == lesson
    assert browser_video.find_youtube_lesson(teacher, elementary, topic, [lesson.youtube_id]) == ("3", None)
    grade, older = browser_video.find_youtube_lesson(teacher, middle, topic)
    assert (grade, older.youtube_id) == ("7", "UpperCycle2")
    assert "cooled air" in older.evidence


def test_selection_requires_owned_active_class_with_supported_grade(catalog):
    cur, (teacher, other), (classroom, _) = catalog
    with pytest.raises(browser_video.VideoClassUnavailable):
        browser_video.find_youtube_lesson(other, classroom, "water cycle")
    cur.execute("UPDATE classes SET grade_level = 'mixed' WHERE class_id = %s", (classroom,))
    with pytest.raises(browser_video.VideoGradeUnavailable):
        browser_video.find_youtube_lesson(teacher, classroom, "water cycle")
    cur.execute("UPDATE classes SET archived_at = NOW() WHERE class_id = %s", (classroom,))
    with pytest.raises(browser_video.VideoClassUnavailable):
        browser_video.find_youtube_lesson(teacher, classroom, "water cycle")


def test_long_transcript_keeps_topic_passages_across_the_lesson(catalog):
    cur, (teacher, _), (classroom, _) = catalog
    topic = "watercycle" + uuid4().hex[:6]
    marker_words = ["evaporation", "condensation", "precipitation"]
    sections = ["Observing" + " observations" * 370 + f" {topic} {word} "
                + "measurements " * 335 for word in marker_words]
    transcript = " ".join(sections)
    cur.execute("""INSERT INTO videos(title, hosting_type, youtube_video_id, status, grade_level,
                   scope, transcript_text) VALUES (%s,'youtube_embed','LongSource1','ready','3','public',%s)""",
                (topic, transcript))
    _, video = browser_video.find_youtube_lesson(teacher, classroom, topic)
    assert video.evidence_kind == "transcript_excerpts"
    assert len(video.evidence) <= 12_000
    positions = [video.evidence.index(word) for word in marker_words]
    assert positions == sorted(positions)
    assert set(video.evidence.replace("[…]", "").split()) <= set(transcript.split())
