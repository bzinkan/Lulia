"""The look of a sheet, by grade band (Phase 39).

One skin for every grade read as machine-made: kindergarten printed in the same
small type, teal band and standards chips as fifth grade. Four looks replace it
for the sheet family (worksheet, exit ticket, quiz, task cards, packet, study
guide) and the slide deck, one for each age:

  cut_paper   K-2. Bulletin-board cut-outs: a scalloped trim, chunky rounded
              headings, large literacy letterforms, every question a card with
              a corner tab, the house art in colour.
  workbook    3-5, and grade 6. A page from a printed workbook: black plus one
              ink, a grade tab, thin rules, the house art printed in that ink.
  field_notes 7-9 (Phase 87). Grown-up but not a test: Space Grotesk titles,
              Inter text, one orange stripe, outlined numbers, dotted lines.
  academic    10-12 (Phase 87). An AP or college handout: serif text, a double
              rule under the title, "1." numbering, small-caps labels.

The two secondary looks carry a "Grade 8 · Science" line over the title and no
house art, which reads as young for teenagers. Brian chose all four from mockups.

A look is chosen from the sheet's grade, never from a measurement, so a stored
sheet renders the same every time. It applies when the theme is the default
(`retro_earth`); a theme a teacher picked on purpose keeps the classic sheet.
`SHEET_LOOKS=0` turns the looks off.

A teacher can change the look of a sheet that is already made (Phase 51, the
"Change look" chip on the Create page). The choices are `TEACHER_LOOKS`: the
grade's own look, and `ink_saver`, the same page with every fill and colour
taken out for a teacher who pays for toner. Ink saver is a stylesheet added
after the render (`apply_ink_saver`), so the layout, the questions and the page
count are the grade look's own. It is stored as the sheet's `design_theme`.

The renderers call `activate()` around one render and read `current()` /
`meta()`; the state is a ContextVar because durable steps render on worker
threads. Grade, subject and topic come from the work order (`meta_from`).

The grade decides a page's shape and the subject its colours (Phase 178): the
workbook, field notes and academic looks wear one of `subject_themes`' six themes
(`theme()`), chosen from the sheet's subject, topic and standard codes, and the
workbook takes the theme's title type and a header with a coloured bar, a grade
pill and a name card. K-2's cut paper keeps its own colours. A deck wears the
theme `subject_themes.use()` set around its build (`slide_css`).
"""
from __future__ import annotations

import html
import os
import re
from contextvars import ContextVar

from src.lms_agents.tools import sheet_art, subject_themes, week_story

INK = "#3b2a1e"
SPOT = "#2F7F8C"
DEFAULT_THEMES = (None, "", "retro_earth")
INK_SAVER = "ink_saver"
FULL_COLOUR = "full_colour"
# What the "Change look" chip offers, in order: {id: label}. The grade look is the default.
# Full colour (Phase 86) is for a teacher with a colour printer: drawings and pictures in colour.
MANUAL_LAYOUTS = {"illustrated": "cut_paper", "workbook": "workbook", "academic": "academic"}
TEACHER_LOOKS = {"retro_earth": "Standard", "illustrated": "Illustrated", "workbook": "Workbook",
                 "academic": "Academic", FULL_COLOUR: "Full colour", INK_SAVER: "Ink saver"}
PRINT_LOOKS = tuple(TEACHER_LOOKS)
LOOK_FOR_BAND = {"k2": "cut_paper", "g35": "workbook", "g79": "field_notes", "g1012": "academic"}
ART_LOOKS = ("cut_paper", "workbook")                # the house art is for younger children
EYEBROW_LOOKS = ("field_notes", "academic")         # a "Grade 8 · Science" line over the title
# The looks a subject theme recolours (Phase 178), each with the table of its own colours.
THEMED_LOOKS = {"workbook": subject_themes.TEAL_LOOK, "field_notes": subject_themes.FIELD_NOTES_LOOK,
                "academic": subject_themes.ACADEMIC_LOOK}
TWO_COLUMN_STEM = {"cut_paper": 75}      # large type: a stem of up to three lines still sits two across
PLAIN_KICKERS = {"worksheet", "quiz", "exit ticket", "task cards", "study guide", "homework packet", "answer key"}

_ACTIVE: ContextVar[dict | None] = ContextVar("sheet_look", default=None)


def enabled() -> bool:
    return (os.environ.get("SHEET_LOOKS") or "1").strip().lower() not in ("0", "false", "off", "no")


def band_of(grade) -> str | None:
    g = str(grade or "").strip().upper().replace("GRADE", "").strip()
    if g in ("K", "KG", "KINDERGARTEN", "0", "1", "2"):
        return "k2"
    if g in ("3", "4", "5"):
        return "g35"
    return None


def _grade_number(grade) -> int | None:
    g = str(grade or "").strip().upper().replace("GRADE", "").strip()
    m = re.fullmatch(r"(\d{1,2})(?:ST|ND|RD|TH)?", g)
    return int(m.group(1)) if m else None


def look_band(grade) -> str | None:
    """The band whose look a grade wears: its own for K-2 and 3-5, 3-5 for grade
    6 (Brian, 2026-11-11: 6th graders get the workbook page), 7-9 and 10-12 for
    the secondary grades (Brian, 2026-11-26: "all should look somewhat different
    according to age level"). These are look bands only: slide sizes still follow
    the deck's own band (6-8, 9-12)."""
    from src.lms_agents.tools.grade_levels import grade_label

    # The catalog also supplies combined ranges. Preserve individual grade
    # choices (especially 6 and 9) when a teacher selects one specific grade.
    ranges = {"K-2": "k2", "3-5": "g35", "6-8": "g79", "9-12": "g1012"}
    band = ranges.get(grade_label(grade)) or band_of(grade)
    if band:
        return band
    n = _grade_number(grade)
    if n == 6:
        return "g35"
    if n in (7, 8, 9):
        return "g79"
    if n in (10, 11, 12):
        return "g1012"
    return None


def base_theme(theme):
    """The theme a render runs in. Ink saver and full colour are the default theme
    (so the grade look applies) with a stylesheet on top; a deck never wears them."""
    return "retro_earth" if theme in (INK_SAVER, FULL_COLOUR) else theme


def look_label(theme) -> str:
    return TEACHER_LOOKS.get(theme or "retro_earth", "Standard")


_INK_SAVER_CSS = """
<style id="ink-saver">
/* Ink saver: the same page with no fills and no colour. Drawings keep their
   shading as grey, because a shaded fraction bar means something. */
*, *::before, *::after { color: #000 !important; background: transparent !important; background-image: none !important;
  border-color: #000 !important; box-shadow: none !important; text-shadow: none !important; }
html, body, .page { background: #fff !important; }
svg, img { filter: grayscale(1) contrast(1.15); }
.pic-flat { display: none !important; }
.pic-ink { display: inline !important; }
img.lk-art { display: none !important; }
body.look-cut_paper .lk-head:not(.slim) { grid-template-columns: minmax(0,1fr) 2.3in !important; }
body.look-cut_paper .lk-head.is-key { grid-template-columns: minmax(0,1fr) !important; }
.lk-bar { display: none !important; }
.lk-pill { border: 1.4px solid #000 !important; }
</style>
"""


def apply_ink_saver(html_doc: str) -> str:
    """Add the ink saver stylesheet to a rendered sheet. Last in <head>, so it wins."""
    if 'id="ink-saver"' in html_doc:
        return html_doc
    if "</head>" in html_doc:
        return html_doc.replace("</head>", _INK_SAVER_CSS + "</head>", 1)
    return _INK_SAVER_CSS + html_doc


_FULL_COLOUR_CSS = """
<style id="full-colour">
/* Full colour (Phase 86), for a colour printer: a library diagram prints its colour
   copy and a picture its flat colour at every grade, as slides show them. The page
   is the grade's own look; only the drawings change. */
.library-diagram .diagram-colour { display: inline !important; }
.library-diagram .diagram-ink { display: none !important; }
.pic-flat { display: inline !important; }
.pic-ink { display: none !important; }
.fig-plates .fig-colour { display: block !important; }   /* the week's figures (Phase 175) */
.fig-plates .fig-ink { display: none !important; }
</style>
"""


def apply_full_colour(html_doc: str) -> str:
    """Add the full colour stylesheet to a rendered sheet. Last in <head>, so it wins."""
    if 'id="full-colour"' in html_doc:
        return html_doc
    if "</head>" in html_doc:
        return html_doc.replace("</head>", _FULL_COLOUR_CSS + "</head>", 1)
    return _FULL_COLOUR_CSS + html_doc


def apply_print_look(html_doc: str, theme) -> str:
    """A sheet's print look on top of its render: ink saver, full colour, or nothing."""
    if theme == INK_SAVER:
        return apply_ink_saver(html_doc)
    if theme == FULL_COLOUR:
        return apply_full_colour(html_doc)
    return html_doc


def meta_from(work_order) -> dict:
    """Grade, subject and topic of a sheet, from a work order (a dict or a model)."""
    def get(key):
        if isinstance(work_order, dict):
            return work_order.get(key)
        return getattr(work_order, key, None)
    if not work_order:
        return {}
    subject = get("subject")
    measured = False
    cover = {}
    if get("package_mode") == "unit" and get("output_template_id") in ("worksheet", "homework_packet"):
        from src.lms_agents.tools import unit_references
        context = {k: get(k) for k in ("package_mode", "output_template_id", "lesson_collection", "unit_sequence")}
        if record := unit_references.approved(context):
            cover = {"practice_record": record}
    if (get("package_mode") == "unit" and get("output_template_id") == "slide_deck"
            and not get("slide_image_style") and not get("art_subject")):
        from src.lms_agents.tools import lesson_collection
        record = lesson_collection.table_fields(get("lesson_collection")).get("record")
        if record:
            cover = {"cover_record": record}
    if get("package_mode") == "unit" and get("output_template_id") == "exit_ticket":
        from src.lms_agents.tools import lesson_collection, rectangle_plate
        shared = get("lesson_collection")
        if isinstance(shared, dict) and not shared.get("teacher_only") and rectangle_plate.supports(shared):
            # Only the approved dimension rows. Never forward examples, captions or scoring notes.
            cover = {"ticket_record": lesson_collection.table_fields(shared)["record"]}
    if (get("package_mode") == "unit" and get("illustrate_worksheet")
            and band_of(get("grade_level")) == "g35"):
        from src.lms_agents.tools import rectangle_plate
        # Use the original record so a reduced copy retains the same layout.
        measured = rectangle_plate.supports(get("lesson_collection"))
    return {"grade": get("grade_level"), "subject": None if subject == "General" else subject,     # a subject nobody named is not printed
            **({"measured_unit": True} if measured else {}),
            **cover,
            "topic": get("topic") or get("original_prompt"),
            **({"art_subject": get("art_subject")} if get("art_subject") else {}),
            **({"class_name": get("course_name") or get("class_name")} if get("class_name") or get("course_name") else {}),
            **({"catalog_standards": get("catalog_standards")} if get("standards_origin") == "catalog" else {}),
            **({"codes": [str(c) for c in list(get("standards_ids"))[:6]]} if get("standards_ids") else {})}


def look_for(meta: dict | None, theme) -> str | None:
    if enabled() and theme in MANUAL_LAYOUTS:
        return MANUAL_LAYOUTS[theme]
    if not enabled() or theme not in DEFAULT_THEMES:
        return None
    return LOOK_FOR_BAND.get(look_band((meta or {}).get("grade")) or "")


def _theme_for(look: str | None, m: dict, *texts) -> "subject_themes.Theme | None":
    if look not in THEMED_LOOKS:
        return None
    return subject_themes.pick(m.get("subject"), m.get("topic"), *texts, codes=m.get("codes") or ())


def subject_theme(meta: dict | None, theme="retro_earth", *texts) -> "subject_themes.Theme | None":
    """The subject theme a sheet, deck, guide or board of this grade, subject, topic and codes wears (Phase 178), the
    same rule a sheet's render uses: None for K-2, a missing grade or a theme picked on purpose."""
    m = dict(meta or {})
    return _theme_for(look_for(m, base_theme(theme)), m, *texts)


def theme_of_row(row: dict | None) -> "subject_themes.Theme | None":
    """The subject theme a stored row wears, from its work order (a deck's own meta when it has none) and title."""
    import json
    row = row or {}
    wo = row.get("work_order")
    if isinstance(wo, str):
        try:
            wo = json.loads(wo)
        except ValueError:
            wo = None
    wo = wo if isinstance(wo, dict) else {}
    content = row.get("content_json") if isinstance(row.get("content_json"), dict) else {}
    deck = content.get("deck") if isinstance(content.get("deck"), dict) else {}
    dm = deck.get("meta") if isinstance(deck.get("meta"), dict) else {}
    m = meta_from(wo) if wo else {}
    m["grade"] = m.get("grade") or dm.get("grade")
    m["subject"] = m.get("subject") or (None if dm.get("subject") == "General" else dm.get("subject"))
    m["codes"] = m.get("codes") or [str(c) for c in (dm.get("codes") or [])][:6]
    return subject_theme(m, row.get("design_theme") or "retro_earth", row.get("title"), content.get("title"))


def wear(doc: str, look: str | None = None, worn=None) -> str:
    """A whole rendered page in its subject theme: every colour of the look's own, `:root` and fallbacks included.
    Reads the active sheet's look and theme unless given them."""
    look = look or current()
    worn = worn if worn is not None else theme()
    table = THEMED_LOOKS.get(look or "")
    # The teal every page shared before Phase 178 goes too, where a field notes or academic page still had it.
    return subject_themes.recolour(doc, worn, {**subject_themes.TEAL_LOOK, **table}) if worn and table else doc


def activate(meta: dict | None, theme):
    look = look_for(meta, theme)
    m = dict(meta or {})
    return _ACTIVE.set({"look": look, "meta": m, "theme": _theme_for(look, m)} if look or meta else None)


def deactivate(token) -> None:
    _ACTIVE.reset(token)


def current() -> str | None:
    state = _ACTIVE.get()
    return state["look"] if state else None


def meta() -> dict:
    state = _ACTIVE.get()
    return state["meta"] if state else {}


def theme() -> "subject_themes.Theme | None":
    """The subject theme the sheet being rendered wears, or None (K-2, the classic sheet)."""
    state = _ACTIVE.get()
    return state.get("theme") if state else None


def stem_limit(default: int) -> int:
    return TWO_COLUMN_STEM.get(current() or "", default)


def body_class() -> str:
    look = current()
    return f" look-{look}" if look else ""


# ---------------------------------------------------------------------------
# What stays on the student's copy
# ---------------------------------------------------------------------------
def student_view(content: dict, organizer_asks: bool) -> dict:
    """The content as the student's copy shows it. Vocabulary lists, strategy
    steps and (for K-2) the worked example are for the teacher: they stay on
    the answer key. An organizer that asks questions is a task and stays. A box
    in ``student_sees`` stays too: code sets it when the teacher's own sheet,
    shown to Lulia, printed that box for the student (Phase 185)."""
    look = current()
    sc = content.get("scaffolds") if isinstance(content, dict) else None
    if not look or not isinstance(sc, dict):
        return content
    keep = dict(sc)
    sees = content.get("student_sees") if isinstance(content.get("student_sees"), list) else []
    if "vocabulary_box" not in sees:
        keep.pop("vocabulary_box", None)
    if not organizer_asks:
        keep.pop("graphic_organizer", None)
    if look == "cut_paper":
        keep.pop("worked_example", None)
    return {**content, "scaffolds": keep}


# ---------------------------------------------------------------------------
# The header: title, name and date, art, and for the workbook a grade tab
# ---------------------------------------------------------------------------
def _subject_label(subject) -> str:
    return {"math": "Math", "ela": "Reading", "science": "Science", "social": "Social studies"}.get(sheet_art.subject_key(subject), "")


def _grade_label(grade) -> str:
    g = str(grade or "").strip().upper().replace("GRADE", "").strip()
    return "K" if g in ("K", "KG", "KINDERGARTEN", "0") else g


# A secondary class's subject is often a course ("Chemistry", "Algebra I"): it prints
# as the teacher named it, and only the long generic names are shortened.
_SUBJECT_NAMES = {"math": "Math", "mathematics": "Math", "ela": "English", "english language arts": "English",
                  "language arts": "English", "english": "English", "reading": "Reading", "science": "Science",
                  "social studies": "Social Studies", "social": "Social Studies"}


def course_label(m: dict) -> str:
    n = _grade_number(m.get("grade")) or 0
    return " ".join(str(m.get("class_name") or "").split()) if 9 <= n <= 12 else ""


def _eyebrow(m: dict) -> str:
    """The "Grade 8 · Science" line over a secondary sheet's title."""
    n = _grade_number(m.get("grade"))
    raw = " ".join(str(m.get("subject") or "").split())
    subject = _SUBJECT_NAMES.get(raw.lower(), raw[:40])
    subject = course_label(m) or subject
    # A science week's day and step ride on the same line (Phase 176): "Grade 8 · Science · Tuesday · Compare".
    text = " · ".join(p for p in (f"Grade {n}" if n else "", subject, week_story.step_line(m.get("story"))) if p)
    return f'<div class="lk-eyebrow">{html.escape(text)}</div>' if text else ""


def _ordinal(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def _pill(m: dict, kicker: str) -> str:
    """The workbook's grade pill over the title (Phase 178): "6th Grade Science · Worksheet"."""
    n = _grade_number(m.get("grade"))
    lead = " ".join(p for p in (f"{_ordinal(n)} Grade" if n else "", _subject_label(m.get("subject"))) if p)
    kind = " ".join((kicker or "").split("·", 1)[0].split())
    text = " · ".join(p for p in (lead, kind) if p)
    return f'<div class="lk-pill">{html.escape(text)}</div>' if text else ""


def head(title: str, kicker: str = "", *, answer_key: bool = False, slim: bool = False, score: str | None = None) -> str:
    """The look's header in place of the classic band and name bar. `title` is
    trusted HTML-safe text as the renderers pass it."""
    look, m = current(), meta()
    detail = kicker.split("·", 1)[1].strip() if "·" in (kicker or "") else ""
    if not detail and (kicker or "").strip().lower() not in PLAIN_KICKERS:
        detail = (kicker or "").strip()
    cover = not detail or detail.lower() == "this week"
    ak = " — Answer Key" if answer_key else ""
    n = len(html.unescape(title + ak))
    size = "t-s" if n <= 14 else "t-m" if n <= 28 else "t-l" if n <= 44 else "t-xl"
    name = '<span>Name<i></i></span><span>Date<i></i></span>'
    if score:
        name += f'<span class="lk-score">Score<i></i>/ {html.escape(str(score))}</span>'
    art, worn = "", theme()
    if not slim and cover and look in ART_LOOKS:
        ink = (worn.primary if worn else SPOT) if look == "workbook" else None
        art = sheet_art.img(sheet_art.pick(title, m.get("topic"), m.get("subject")), ink)
    tab = ""
    if look == "workbook" and not slim and not worn:
        grade, subject = _grade_label(m.get("grade")), _subject_label(m.get("subject"))
        tab = f'<div class="lk-tab"><b>{html.escape(grade)}</b><span>{html.escape(subject)}</span></div>' if grade else ""
    # With a subject theme the workbook's grade tab is a pill over the title: "6th Grade Science · Worksheet".
    # An assessment title can already include its purpose. Print it in one place.
    named = score and kicker and re.search(r"\b" + re.escape(kicker) + r"\b", title, re.I)
    pill = _pill(m, "" if named else kicker) if look == "workbook" and worn and not slim else ""
    if score and (pill or named) and detail == kicker:
        detail = ""
    eyebrow = _eyebrow(m) if look in EYEBROW_LOOKS and not slim and cover else ""
    # The day and step of a science week's story over the title, which is the day's question (Phase 176).
    step = week_story.step_line(m.get("story")) if look not in EYEBROW_LOOKS and not slim and cover else ""
    eyebrow += f'<div class="lk-step">{html.escape(step)}</div>' if step else ""
    if answer_key and not slim and cover and m.get("catalog_standards"):
        selected = m["catalog_standards"][0]
        detail = " · ".join(filter(None, (detail, selected["framework_name"],
                                          f"Grade {selected['grade_level']} standard {selected['code']}")))
    # Keep the cover art and the assessment type, even for titles without "Quiz".
    if score and not pill and not slim and kicker == "Quiz" and not named:
        detail = " · ".join(filter(None, (kicker, detail)))
    kick = f'<div class="lk-kicker">{html.escape(detail)}</div>' if detail else ""
    cls = "lk-head" + (" slim" if slim or not cover else "") + ("" if art else " no-art") + ("" if tab else " no-tab")
    if answer_key:
        cls += " is-key"
    title_html = f'<div class="lk-title {size}">{pill}{eyebrow}<h1>{title}{ak}</h1>{kick}</div>'
    name_html = "" if answer_key else f'<div class="lk-name">{name}</div>'
    if look == "workbook":
        bar = '<div class="lk-bar"></div>' if worn and not slim else ""
        return f'{bar}<div class="{cls}">{tab}{title_html}{name_html}{art}</div>'
    return f'<div class="{cls}">{art}{title_html}{name_html}</div>'


# ---------------------------------------------------------------------------
# CSS. Each block restyles the sheet family's existing classes; it loads after
# `_base_css`, so equal selectors win by the `body.look-*` prefix.
# ---------------------------------------------------------------------------
_SCALLOP = ("url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='36' height='30'%3E"
            "%3Cpath d='M0 -4 H36 V10 A18 18 0 0 1 0 10 Z' fill='%23E7B53C' stroke='%233b2a1e' stroke-width='3'/%3E%3C/svg%3E\")")

_CUT_PAPER = """
@import url('https://fonts.googleapis.com/css2?family=Baloo+2:wght@600;800&family=Andika:wght@400;700&display=swap');
body.look-cut_paper { --t-primary: #E0674B; --t-primary-light: #EE9A85; --t-primary-lighter: #F4C2B5; --t-primary-lightest: #FBE6E0;
  --t-primary-bg: #FFF6E2; --t-primary-dark: #B5512F; --t-primary-darkest: #3b2a1e; --t-heading-font: 'Baloo 2', sans-serif;
  --t-body-font: 'Andika', sans-serif; --t-bg: #fff; --t-bg-tint: #FFF6E2; --t-text: #3b2a1e; --t-text-secondary: #6f5d50; --t-text-muted: #8d7b6c;
  --t-border: #3b2a1e; --t-border-light: #e6d9c8; --t-band: #3b2a1e; --t-band2: #E7B53C; --t-accent2: #6BA88A; --t-success: #B5512F; }
body.look-cut_paper .page.sheet { font-family: 'Andika', sans-serif; font-size: 14pt; color: #3b2a1e; background: #fff; }
body.look-cut_paper .page.sheet::before { content: ""; display: block; height: 30px; margin: 0 0 12px; background: SCALLOP repeat-x left top / 36px 30px; }
body.look-cut_paper .sheet-namebar { display: none; }
body.look-cut_paper .lk-head { display: grid; grid-template-columns: auto 1fr 2.3in; gap: 6px 16px; align-items: center; margin: 0 0 12px; }
body.look-cut_paper .lk-head.no-art { grid-template-columns: 1fr 2.3in; }
body.look-cut_paper .lk-art { display: block; width: 1.2in; max-height: 1.3in; object-fit: contain; }
body.look-cut_paper .lk-title h1 { font: 800 34pt/0.98 'Baloo 2', sans-serif; margin: 0; color: #3b2a1e; }
body.look-cut_paper .lk-title { min-width: 0; overflow-wrap: anywhere; text-wrap: balance; }
body.look-cut_paper .lk-title.t-s h1 { font-size: 34pt; line-height: 1.04; }
body.look-cut_paper .lk-head.is-key { grid-template-columns: auto minmax(0, 1fr); }
body.look-cut_paper .lk-head.is-key.no-art { grid-template-columns: minmax(0, 1fr); }
body.look-cut_paper .lk-head.is-key .lk-title.t-m h1 { font-size: 28pt; line-height: 1.08; }
body.look-cut_paper .lk-title.t-l h1 { font-size: 26pt; line-height: 1.02; }
body.look-cut_paper .lk-title.t-xl h1 { font-size: 21pt; line-height: 1.05; }
body.look-cut_paper .lk-kicker { font: 800 13pt 'Baloo 2', sans-serif; color: #8a5a3a; margin-top: 3px; }
body.look-cut_paper .lk-step { font: 800 12pt 'Baloo 2', sans-serif; color: #8a5a3a; margin: 0 0 1px; }
body.look-cut_paper .lk-name { font: 800 12.5pt 'Baloo 2', sans-serif; display: grid; gap: 8px; align-self: start; padding-top: 4px; }
body.look-cut_paper .lk-name span { display: flex; align-items: flex-end; gap: 8px; white-space: nowrap; }
body.look-cut_paper .lk-name i { flex: 1; min-width: 40px; height: 24px; border-bottom: 3px solid #3b2a1e; }
body.look-cut_paper .lk-head.slim { grid-template-columns: 1fr 2.1in; margin-bottom: 8px; }
body.look-cut_paper .lk-head.slim .lk-title h1 { font-size: 20pt; line-height: 1.05; }
body.look-cut_paper .lk-head.slim .lk-name { grid-template-columns: 1fr 1fr; gap: 4px 12px; font-size: 11pt; }
body.look-cut_paper .sheet .instructions { display: inline-block; background: #FFF1BF; border: 3px solid #3b2a1e; border-radius: 20px;
  padding: 6px 18px 8px; margin: 0 0 18px; font: 700 max(15pt, var(--accommodation-font-min, 0pt))/1.3 'Andika', sans-serif; color: #3b2a1e; }
body.look-cut_paper .sheet .question, body.look-cut_paper .sheet .question:last-of-type { position: relative; border: 3px solid #3b2a1e;
  border-radius: 22px; padding: 12px 14px 14px 16px; margin: 0 0 16px; background: #fff; }
body.look-cut_paper .sheet .q-row { gap: 18px; }
body.look-cut_paper .sheet .q-row > .question { flex: 0 0 calc(50% - 9px); min-height: 3in; display: flex; flex-direction: column; border-bottom: 3px solid #3b2a1e; }
body.look-cut_paper .sheet .question > div:first-child { padding-left: 44px; min-height: 36px; }
body.look-cut_paper .sheet .qnum { position: absolute; top: -3px; left: -3px; width: 50px; height: 46px; margin: 0; border-radius: 20px 0 20px 0;
  background: #E7B53C; border: 3px solid #3b2a1e; color: #3b2a1e; font: 800 19pt/1 'Baloo 2', sans-serif; padding-top: 2px; }
body.look-cut_paper .sheet .question-text { font: 700 max(17pt, var(--accommodation-font-min, 0pt))/1.25 'Andika', sans-serif; }
body.look-cut_paper .sheet .question-visual { margin: 10px 0 6px; align-items: center; }
body.look-cut_paper .sheet .q-row .question-visual { margin: auto 0; padding: 8px 0; }
body.look-cut_paper .sheet .answer-line { margin: 12px 0 0; height: 34px; border-bottom: 3px solid #3b2a1e; }
body.look-cut_paper .sheet .answer-lines-multi { margin: 10px 0 0; }
body.look-cut_paper .sheet .answer-lines-multi .line { height: 34px; border-bottom: 3px solid #3b2a1e; }
body.look-cut_paper .sheet .key-answer { margin: 8px 0 0; font: 700 14pt 'Andika', sans-serif; }
body.look-cut_paper .sheet .ticket { break-inside: auto; page-break-inside: auto; }
body.look-cut_paper .sheet .ticket .instructions { font-size: max(12pt, var(--accommodation-font-min, 0pt)); padding: 3px 12px 5px; margin-bottom: 10px; border-width: 2.5px; }
body.look-cut_paper .sheet .ticket .question { padding: 8px 12px 10px 14px; margin-bottom: 10px; border-width: 2.5px; border-radius: 16px; }
body.look-cut_paper .sheet .ticket .qnum { top: -2.5px; left: -2.5px; width: 38px; height: 34px; border-width: 2.5px; border-radius: 14px 0 14px 0; font-size: 14pt; }
body.look-cut_paper .sheet .ticket .question > div:first-child { padding-left: 34px; min-height: 28px; }
body.look-cut_paper .sheet .ticket .question-text { font-size: max(13pt, var(--accommodation-font-min, 0pt)); }
body.look-cut_paper .sheet .ticket .answer-line { height: 24px; margin-top: 6px; }
body.look-cut_paper .sheet .ticket .grid-responses .question-text {
  display: block; white-space: pre-line; line-height: 1.35;
}
@media print, screen and (min-width: 768px) {
  body.look-cut_paper .sheet .ticket .grid-responses .question {
    display: grid; grid-template-columns: auto minmax(0, 1fr); column-gap: 18px; align-items: center;
  }
  body.look-cut_paper .sheet .ticket .grid-responses .question > div:first-child { grid-column: 1/-1; }
  body.look-cut_paper .sheet .ticket .grid-responses .question-visual { margin: 4px 0 0; }
  body.look-cut_paper .sheet .ticket .grid-responses .answer-lines-multi { margin: 0; }
}
/* The same reference already prints beside the first grid. Spend space on the drawing
   and the full-width writing area instead of a second table and a decorative top edge. */
@media print {
  body.look-cut_paper .sheet.quiz-grid-start::before,
  body.look-cut_paper .quiz-grid-start > .instructions + .keep { display: none; }
  body.look-cut_paper .quiz-grid-start .lk-head { margin-bottom: 6px; gap: 8px; }
  body.look-cut_paper .quiz-grid-start .lk-art { width: 54px; }
  body.look-cut_paper .quiz-grid-start .lk-name { gap: 4px; }
  body.look-cut_paper .quiz-grid-start .lk-title h1 { font-size: 20pt; line-height: 1; }
  body.look-cut_paper .sheet.quiz-grid-start .instructions { padding: 4px 8px; margin-bottom: 5px; line-height: 1.2; }
  body.look-cut_paper .quiz-grid-start > .keep + .question { padding-top: 6px; padding-bottom: 8px; margin-bottom: 6px; }
  body.look-cut_paper .quiz-grid-start > .keep + .question .question-visual { padding: 0; margin: 4px 0; }
  body.look-cut_paper .quiz-grid-start > .keep + .question .quiz-visuals :is(th,td) { padding: 2px 6px; }
  body.look-cut_paper .quiz-grid-start > .keep + .question .answer-lines-multi { margin-top: 0; }
}
body.look-cut_paper .sheet .packet-grid .question { border: 3px solid #3b2a1e; border-radius: 18px; padding: 10px 12px 12px; margin: 0; }
body.look-cut_paper .sheet .packet-grid .qnum { width: 42px; height: 38px; font-size: 15pt; border-radius: 16px 0 16px 0; }
body.look-cut_paper .sheet .packet-grid .question > div:first-child { padding-left: 36px; min-height: 30px; }
body.look-cut_paper .sheet .packet-grid .closing-cell > div:first-child { padding-left: 0; }
body.look-cut_paper .sheet .packet-grid .question-text { font-size: max(13.5pt, var(--accommodation-font-min, 0pt)); }
body.look-cut_paper .sheet .packet-grid .answer-line { margin: auto 0 0; height: 28px; }
body.look-cut_paper .sheet .card.task-card { border: 3px solid #3b2a1e; border-radius: 18px; }
body.look-cut_paper .sheet .card.task-card .qnum { top: -3px; right: -3px; left: auto; border-radius: 0 16px 0 18px; }
body.look-cut_paper .sheet .card.task-card,
body.look-cut_paper .page.sheet .card-grid.cut-six .task-card .question-text { font-size: max(13.5pt, var(--accommodation-font-min, 0pt)); }
body.look-cut_paper .sheet .rec-box .qnum { position: static; width: 36px; height: 36px; border-radius: 50%; font-size: 14pt; }
body.look-cut_paper .sheet .scaffold, body.look-cut_paper .sheet .study-box, body.look-cut_paper .sheet .passage.reading,
body.look-cut_paper .sheet .word-bank { border: 3px solid #3b2a1e; border-radius: 18px; }
body.look-cut_paper .sheet .scaffold { font-size: 12.5pt; }
body.look-cut_paper .sheet .scaffold-title, body.look-cut_paper .sheet .study-box .box-title, body.look-cut_paper .sheet .passage-title,
body.look-cut_paper .sheet .week-title, body.look-cut_paper .sheet .try-label { font-family: 'Baloo 2', sans-serif; font-weight: 800; color: #3b2a1e; }
body.look-cut_paper .sheet .passage.reading { font-size: max(14pt, var(--accommodation-font-min, 0pt)); }
body.look-cut_paper .sheet .pnum { background: #E7B53C; color: #3b2a1e; }
body.look-cut_paper .sheet .day-head { background: #FFF1BF; border: 2.5px solid #3b2a1e; border-radius: 14px; }
body.look-cut_paper .sheet .day-head .day-name { font-family: 'Baloo 2', sans-serif; font-weight: 800; color: #3b2a1e; }
body.look-cut_paper .sheet .footer { font: 400 8pt 'Andika', sans-serif; color: #8d7b6c; border-top: none; padding-top: 0; margin-top: 10px; }
body.look-cut_paper .sheet .footer .standard-badge, body.look-cut_paper .sheet .footer .code { border: none; background: none; padding: 0 3px; color: inherit; font-weight: 400; font-size: inherit; }
/* Hooks drawn by visual_renderer (LOOK HOOKS there): flat shapes take a paper colour by position and show their faces. */
body.look-cut_paper .shape-c0 { --shape-fill: #E7B53C; }
body.look-cut_paper .shape-c1 { --shape-fill: #6BA88A; }
body.look-cut_paper .shape-c2 { --shape-fill: #4E96A3; }
body.look-cut_paper .shape-c3 { --shape-fill: #E0674B; }
body.look-cut_paper .shape-face { display: inline; }
body.look-cut_paper .pic-flat { display: inline; }
body.look-cut_paper .pic-ink { display: none; }
""".replace("SCALLOP", _SCALLOP)

_WORKBOOK = """
@import url('https://fonts.googleapis.com/css2?family=Lexend:wght@300;400;600;800&display=swap');
body.look-workbook { --t-primary: #2F7F8C; --t-primary-light: #6FB1BB; --t-primary-lighter: #A9D1D6; --t-primary-lightest: #DCEDEF;
  --t-primary-bg: #F1F8F9; --t-primary-dark: #12414b; --t-primary-darkest: #12414b; --t-heading-font: 'Lexend', sans-serif;
  --t-body-font: 'Lexend', sans-serif; --t-bg: #fff; --t-bg-tint: #F1F8F9; --t-text: #111; --t-text-secondary: #4b5a5d; --t-text-muted: #6b7a7d;
  --t-border: #A9D1D6; --t-border-light: #DCEDEF; --t-band: #2F7F8C; --t-band2: #DCEDEF; --t-accent2: #2F7F8C; --t-success: #12414b; }
body.look-workbook .page.sheet { font: 300 10.5pt/1.5 'Lexend', sans-serif; color: #111; background: #fff; }
body.look-workbook .sheet-namebar { display: none; }
body.look-workbook .lk-head { display: grid; grid-template-columns: auto 1fr auto auto; gap: 4px 18px; align-items: start; border-bottom: 3px solid #111;
  padding-bottom: 12px; margin: 0 0 14px; }
body.look-workbook .lk-head.no-tab.no-art { grid-template-columns: 1fr auto; }
body.look-workbook .lk-head.no-art { grid-template-columns: auto 1fr auto; }
body.look-workbook .lk-head.no-tab { grid-template-columns: 1fr auto auto; }
body.look-workbook .lk-tab { background: #2F7F8C; color: #fff; padding: 11px 14px 10px; border-radius: 0 0 14px 14px; text-align: center; min-width: 0.9in; }
body.look-workbook .lk-tab b { display: block; font: 800 28pt/1 'Lexend', sans-serif; }
body.look-workbook .lk-tab span { font: 600 9pt 'Lexend', sans-serif; }
body.look-workbook .lk-title h1 { font: 800 21pt/1.1 'Lexend', sans-serif; letter-spacing: -0.015em; margin: 6px 0 2px; color: #111; }
body.look-workbook .lk-title.t-s h1 { font-size: 30pt; } body.look-workbook .lk-title.t-m h1 { font-size: 25pt; }
body.look-workbook .lk-title.t-xl h1 { font-size: 17pt; }
body.look-workbook .lk-kicker { font: 400 12pt 'Lexend', sans-serif; color: #2F7F8C; }
body.look-workbook .lk-step { font: 700 9pt 'Lexend', sans-serif; letter-spacing: .12em; text-transform: uppercase; color: #2F7F8C; margin-top: 5px; }
body.look-workbook .lk-name { font: 400 9.5pt 'Lexend', sans-serif; display: grid; gap: 4px; padding-top: 6px; }
body.look-workbook .lk-name span { display: block; }
body.look-workbook .lk-name i { display: block; width: 1.9in; height: 18px; border-bottom: 1.4px solid #111; }
body.look-workbook .lk-name .lk-score i { display: inline-block; width: 0.6in; margin: 0 6px; vertical-align: bottom; }
body.look-workbook .lk-art { display: block; width: 0.9in; max-height: 1in; object-fit: contain; }
body.look-workbook .lk-head.slim { padding-bottom: 8px; margin-bottom: 10px; border-bottom-width: 2px; }
body.look-workbook .lk-head.slim .lk-title h1 { font-size: 15pt; margin-top: 2px; }
body.look-workbook .lk-head.slim .lk-name { grid-template-columns: auto auto; gap: 2px 14px; padding-top: 0; }
body.look-workbook .lk-head.slim .lk-name i { width: 1.3in; }
body.look-workbook .sheet .instructions { background: none; border: none; border-radius: 0; padding: 0; margin: 0 0 12px; font: 400 max(11pt, var(--accommodation-font-min, 0pt))/1.4 'Lexend', sans-serif; color: #111; }
body.look-workbook .sheet .question, body.look-workbook .sheet .question:last-of-type { border-bottom: 1.4px solid #A9D1D6; margin: 0; padding: 12px 0 13px; }
body.look-workbook .sheet .q-row { gap: 30px; }
body.look-workbook .sheet .q-row > .question { flex: 0 0 calc(50% - 15px); border-bottom: 1.4px solid #A9D1D6; }
body.look-workbook .sheet .question > div:first-child { display: flex; align-items: flex-start; gap: 10px; }
body.look-workbook .sheet .qnum { flex: none; width: 25px; height: 25px; margin: 0; background: #2F7F8C; font: 800 10.5pt/1 'Lexend', sans-serif; }
body.look-workbook .sheet .question-text { flex: 1; font: 400 max(10.5pt, var(--accommodation-font-min, 0pt))/1.45 'Lexend', sans-serif; padding-top: 3px; }
body.look-workbook .sheet .question-visual { margin: 8px 0 6px 35px; }
body.look-workbook .sheet .q-row .question-visual { margin-left: 35px; }
body.look-workbook .sheet .answer-line { margin: 8px 0 0 35px; height: 26px; border-bottom: 1.3px solid #6FB1BB; }
body.look-workbook .sheet .q-row .answer-line { margin-left: 35px; }
body.look-workbook .sheet .answer-lines-multi { margin: 8px 0 0 35px; }
body.look-workbook .sheet .answer-lines-multi .line { height: 26px; border-bottom: 1.3px solid #6FB1BB; }
body.look-workbook .sheet .key-answer { margin: 6px 0 0 35px; font-size: 10.5pt; font-weight: 600; }
body.look-workbook .sheet .pts { font: 600 8.5pt 'Lexend', sans-serif; margin: 4px 0 0 8px; flex: none; }
body.look-workbook .sheet .scaffold, body.look-workbook .sheet .study-box { background: #DCEDEF; border: none; border-left: 7px solid #2F7F8C; border-radius: 0;
  padding: 10px 16px 10px; font: 300 10.5pt/1.5 'Lexend', sans-serif; }
body.look-workbook .sheet .scaffold-title, body.look-workbook .sheet .study-box .box-title { font: 800 12pt/1.2 'Lexend', sans-serif; color: #111; }
body.look-workbook .sheet .passage.reading { border: 1.4px solid #A9D1D6; border-radius: 6px; font: 300 max(11pt, var(--accommodation-font-min, 0pt))/1.65 'Lexend', sans-serif; }
body.look-workbook .sheet .passage-title, body.look-workbook .sheet .week-title, body.look-workbook .sheet .try-label { font: 800 13pt 'Lexend', sans-serif; color: #111; }
body.look-workbook .sheet .pnum { background: #2F7F8C; color: #fff; }
body.look-workbook .sheet .word-bank { border: 1.4px solid #2F7F8C; border-radius: 6px; background: #fff; }
body.look-workbook .sheet .word-bank-word { border: 1.4px solid #2F7F8C; border-radius: 6px; font-weight: 600; }
body.look-workbook .sheet .day-head { background: #DCEDEF; border-left: 7px solid #2F7F8C; border-radius: 0; }
body.look-workbook .sheet .day-head .day-name { font: 800 15pt 'Lexend', sans-serif; color: #111; }
body.look-workbook .sheet .ticket .question { padding: 7px 0 8px; }
body.look-workbook .sheet .ticket .question-text { font-size: max(10pt, var(--accommodation-font-min, 0pt)); }
body.look-workbook .sheet .packet-grid .question { border: 1.4px solid #2F7F8C; border-radius: 8px; padding: 10px 12px 12px; margin: 0; }
body.look-workbook .sheet .packet-grid .question-visual, body.look-workbook .sheet .packet-grid .answer-line { margin-left: 0; }
body.look-workbook .sheet .packet-grid .answer-line { margin-top: auto; }
body.look-workbook .sheet .packet-grid .closing-cell > div:first-child { display: block; }
body.look-workbook .sheet .card.task-card { border: 1.4px solid #2F7F8C; border-radius: 8px; }
body.look-workbook .sheet .card.task-card .question-text { font-size: max(10pt, var(--accommodation-font-min, 0pt)); }
body.look-workbook .sheet .card.task-card .answer-line { margin-left: 0; }
body.look-workbook .sheet .footer { font: 400 8.5pt 'Lexend', sans-serif; color: #555; border-top: 1.4px solid #A9D1D6; padding-top: 6px; margin-top: 12px; }
body.look-workbook .sheet .footer .standard-badge, body.look-workbook .sheet .footer .code { border: none; background: none; padding: 0 3px; color: inherit; font-weight: 400; font-size: inherit; }
/* Hooks drawn by visual_renderer (LOOK HOOKS there): flat shapes in tints of the one ink, pictures on a pale tile. */
body.look-workbook .shape-c0, body.look-workbook .shape-c3 { --shape-fill: #A9D1D6; }
body.look-workbook .shape-c1 { --shape-fill: #6FB1BB; }
body.look-workbook .shape-c2 { --shape-fill: #DCEDEF; }
body.look-workbook { --pic-tile: #DCEDEF; --pic-tile-radius: 8px; }
"""

_FIELD_NOTES = """
@import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@500;700&family=Inter:wght@400;500;600&display=swap');
body.look-field_notes { --t-primary: #D9622B; --t-primary-light: #EBA27F; --t-primary-lighter: #F6D3C0; --t-primary-lightest: #FCEDE4;
  --t-primary-bg: #FFF7F2; --t-primary-dark: #9E3F14; --t-primary-darkest: #151515; --t-heading-font: 'Space Grotesk', sans-serif;
  --t-body-font: 'Inter', sans-serif; --t-bg: #fff; --t-bg-tint: #FFF7F2; --t-text: #151515; --t-text-secondary: #555; --t-text-muted: #777;
  --t-border: #DADADA; --t-border-light: #F0F0F0; --t-band: #151515; --t-band2: #FCEDE4; --t-accent2: #D9622B; --t-success: #9E3F14; }
body.look-field_notes .page.sheet { font: 400 10.5pt/1.5 'Inter', sans-serif; color: #151515; background: #fff; }
body.look-field_notes .sheet-namebar { display: none; }
body.look-field_notes .lk-head { display: grid; grid-template-columns: 1fr auto; gap: 4px 24px; align-items: end; border-left: 10px solid #D9622B;
  padding: 2px 0 2px 16px; margin: 0 0 18px; }
body.look-field_notes .lk-eyebrow { font: 700 9pt 'Space Grotesk', sans-serif; letter-spacing: .14em; text-transform: uppercase; color: #D9622B; }
body.look-field_notes .lk-title h1 { font: 700 23pt/1.08 'Space Grotesk', sans-serif; letter-spacing: -0.02em; margin: 2px 0 0; color: #151515; }
body.look-field_notes .lk-title.t-s h1 { font-size: 28pt; }
body.look-field_notes .lk-title.t-xl h1 { font-size: 18pt; }
body.look-field_notes .lk-kicker { font: 500 10pt 'Inter', sans-serif; color: #555; margin-top: 2px; }
body.look-field_notes .lk-name { font: 600 9pt 'Inter', sans-serif; display: grid; gap: 6px; }
body.look-field_notes .lk-name span { display: flex; gap: 8px; align-items: flex-end; white-space: nowrap; }
body.look-field_notes .lk-name i { display: block; width: 1.8in; height: 16px; border-bottom: 1.4px solid #151515; }
body.look-field_notes .lk-name .lk-score i { width: 0.6in; }
body.look-field_notes .lk-head.slim { border-left-width: 6px; padding-left: 12px; margin-bottom: 10px; }
body.look-field_notes .lk-head.slim .lk-title h1 { font-size: 15pt; }
body.look-field_notes .lk-head.slim .lk-name { grid-template-columns: auto auto; gap: 2px 14px; }
body.look-field_notes .lk-head.slim .lk-name i { width: 1.3in; }
body.look-field_notes .sheet .instructions { background: #FFF7F2; border: none; border-radius: 6px; padding: 8px 12px; margin: 0 0 12px;
  font: 500 max(10.5pt, var(--accommodation-font-min, 0pt))/1.45 'Inter', sans-serif; color: #151515; }
body.look-field_notes .sheet .question, body.look-field_notes .sheet .question:last-of-type { border: none; border-top: 1px solid #E5E5E5;
  margin: 0; padding: 12px 0; }
body.look-field_notes .sheet .q-row { gap: 28px; }
body.look-field_notes .sheet .q-row > .question { flex: 0 0 calc(50% - 14px); border-bottom: none; }
body.look-field_notes .sheet .question > div:first-child { display: flex; align-items: flex-start; gap: 10px; }
body.look-field_notes .sheet .qnum { flex: none; width: 24px; height: 24px; margin: 0; background: #fff; color: #151515; border: 2px solid #151515;
  border-radius: 5px; font: 700 10.5pt/1 'Space Grotesk', sans-serif; }
body.look-field_notes .sheet .question-text { flex: 1; font: 500 max(10.5pt, var(--accommodation-font-min, 0pt))/1.5 'Inter', sans-serif; padding-top: 2px; }
body.look-field_notes .sheet .pts { font: 600 8.5pt 'Inter', sans-serif; color: #777; margin: 4px 0 0 8px; flex: none; }
body.look-field_notes .sheet .question-visual, body.look-field_notes .sheet .q-row .question-visual { margin: 8px 0 6px 34px; }
body.look-field_notes .sheet .answer-line, body.look-field_notes .sheet .q-row .answer-line { margin: 8px 0 0 34px; height: 26px;
  border-bottom: 1.4px dotted #555; }
body.look-field_notes .sheet .answer-lines-multi { margin: 6px 0 0 34px; }
body.look-field_notes .sheet .answer-lines-multi .line { height: 26px; border-bottom: 1.4px dotted #555; }
body.look-field_notes .sheet .cer .answer-lines-multi { margin: 6px 0 0; }
body.look-field_notes .sheet .key-answer { margin: 6px 0 0 34px; font: 600 10.5pt 'Inter', sans-serif; }
body.look-field_notes .sheet .scaffold, body.look-field_notes .sheet .study-box { background: #FFF7F2; border: none; border-left: 5px solid #D9622B;
  border-radius: 0; padding: 10px 14px; font: 400 10pt/1.5 'Inter', sans-serif; }
body.look-field_notes .sheet .scaffold-title, body.look-field_notes .sheet .study-box .box-title { font: 700 11pt 'Space Grotesk', sans-serif; color: #151515; }
body.look-field_notes .sheet .passage.reading { background: #fff; border: 1px solid #DADADA; border-radius: 6px; font: 400 max(10.5pt, var(--accommodation-font-min, 0pt))/1.65 'Inter', sans-serif; }
body.look-field_notes .sheet .passage-title, body.look-field_notes .sheet .week-title, body.look-field_notes .sheet .try-label {
  font: 700 12pt 'Space Grotesk', sans-serif; color: #151515; }
body.look-field_notes .sheet .pnum { background: #D9622B; color: #fff; }
body.look-field_notes .sheet .word-bank { border: 1px solid #DADADA; border-radius: 6px; background: #fff; }
body.look-field_notes .sheet .word-bank-word { border: 1.4px solid #151515; border-radius: 5px; font-weight: 600; }
body.look-field_notes .sheet .day-head { background: #FFF7F2; border-left: 5px solid #D9622B; border-radius: 0; }
body.look-field_notes .sheet .day-head .day-name { font: 700 15pt 'Space Grotesk', sans-serif; color: #151515; }
body.look-field_notes .sheet .ticket .question { padding: 7px 0 8px; }
body.look-field_notes .sheet .ticket .question-text { font-size: max(10pt, var(--accommodation-font-min, 0pt)); }
body.look-field_notes .sheet .packet-grid .question { border: 1px solid #BDBDBD; border-radius: 6px; padding: 10px 12px 12px; margin: 0; }
body.look-field_notes .sheet .packet-grid .question-visual, body.look-field_notes .sheet .packet-grid .answer-line { margin-left: 0; }
body.look-field_notes .sheet .packet-grid .answer-line { margin-top: auto; }
body.look-field_notes .sheet .packet-grid .closing-cell > div:first-child { display: block; }
body.look-field_notes .sheet.packet-key .question,
body.look-field_notes .sheet.packet-key .question:last-of-type { padding: 6px 0; }
body.look-field_notes .sheet.packet-key .question-visual { margin-top: 4px; margin-bottom: 3px; }
body.look-field_notes .sheet.packet-key .question-visual :is(th, td) { padding: 4px 8px; }
body.look-field_notes .sheet.packet-key .key-answer { margin-top: 3px; }
body.look-field_notes .sheet.packet-key .day-head { padding: 6px 10px; }
body.look-field_notes .sheet .card.task-card { border: 1.4px solid #151515; border-radius: 6px; }
body.look-field_notes .sheet .card.task-card .question-text { font-size: max(10pt, var(--accommodation-font-min, 0pt)); }
body.look-field_notes .sheet .card.task-card .answer-line, body.look-field_notes .sheet .card.task-card .key-answer { margin-left: 0; }
body.look-field_notes .sheet .rec-box .fill { border-bottom: 1.4px dotted #555; }
body.look-field_notes .sheet .footer { font: 400 8pt 'Inter', sans-serif; color: #777; border-top: 1px solid #E5E5E5; padding-top: 6px; margin-top: 12px; }
body.look-field_notes .sheet .footer .standard-badge, body.look-field_notes .sheet .footer .code { border: none; background: none; padding: 0 3px; color: inherit; font-weight: 400; font-size: inherit; }
"""

_ACADEMIC = """
@import url('https://fonts.googleapis.com/css2?family=Source+Serif+4:ital,opsz,wght@0,8..60,400;0,8..60,600;0,8..60,700;1,8..60,400&family=Source+Sans+3:wght@600&display=swap');
body.look-academic { --t-primary: #1B2A4A; --t-primary-light: #5B6B8C; --t-primary-lighter: #C9CFDB; --t-primary-lightest: #EEF0F4;
  --t-primary-bg: #F7F7F5; --t-primary-dark: #111B30; --t-primary-darkest: #111; --t-heading-font: 'Source Serif 4', Georgia, serif;
  --t-body-font: 'Source Serif 4', Georgia, serif; --t-bg: #fff; --t-bg-tint: #F7F7F5; --t-text: #111; --t-text-secondary: #444; --t-text-muted: #666;
  --t-border: #BBB; --t-border-light: #DDD; --t-band: #111; --t-band2: #EEF0F4; --t-accent2: #1B2A4A; --t-success: #1B2A4A; }
body.look-academic .page.sheet { font: 400 11pt/1.55 'Source Serif 4', Georgia, serif; color: #111; background: #fff; }
body.look-academic .sheet-namebar { display: none; }
body.look-academic .lk-head { display: grid; grid-template-columns: 1fr auto; gap: 4px 28px; align-items: end; border-bottom: 3px double #111;
  padding: 0 0 10px; margin: 0 0 16px; }
body.look-academic .lk-eyebrow { font: 600 8.5pt 'Source Sans 3', sans-serif; letter-spacing: .16em; text-transform: uppercase; color: #1B2A4A; }
body.look-academic .lk-title h1 { font: 700 21pt/1.12 'Source Serif 4', Georgia, serif; margin: 3px 0 0; color: #111; }
body.look-academic .lk-title.t-s h1 { font-size: 26pt; }
body.look-academic .lk-title.t-xl h1 { font-size: 17pt; }
body.look-academic .lk-kicker { font: italic 400 11pt 'Source Serif 4', Georgia, serif; color: #444; margin-top: 2px; }
body.look-academic .lk-name { font: 400 10pt 'Source Serif 4', Georgia, serif; display: grid; gap: 6px; }
body.look-academic .lk-name span { display: flex; gap: 8px; align-items: flex-end; white-space: nowrap; }
body.look-academic .lk-name i { display: block; width: 1.9in; height: 16px; border-bottom: 0.9px solid #111; }
body.look-academic .lk-name .lk-score i { width: 0.6in; }
body.look-academic .lk-head.slim { padding-bottom: 6px; margin-bottom: 10px; }
body.look-academic .lk-head.slim .lk-title h1 { font-size: 15pt; }
body.look-academic .lk-head.slim .lk-name { grid-template-columns: auto auto; gap: 2px 14px; }
body.look-academic .lk-head.slim .lk-name i { width: 1.3in; }
body.look-academic .sheet .instructions { background: none; border: none; border-radius: 0; padding: 0; margin: 0 0 12px;
  font: italic 400 max(11pt, var(--accommodation-font-min, 0pt))/1.45 'Source Serif 4', Georgia, serif; color: #222; }
body.look-academic .sheet .question, body.look-academic .sheet .question:last-of-type { border: none; margin: 0; padding: 9px 0 11px; }
body.look-academic .sheet .q-row { gap: 28px; }
body.look-academic .sheet .q-row > .question { flex: 0 0 calc(50% - 14px); border-bottom: none; }
body.look-academic .sheet .question > div:first-child { display: flex; align-items: baseline; gap: 6px; }
body.look-academic .sheet .qnum { display: inline-block; flex: none; width: auto; min-width: 26px; height: auto; margin: 0; background: none;
  color: #111; border-radius: 0; font: 700 11pt/1.55 'Source Serif 4', Georgia, serif; }
body.look-academic .sheet .qnum::after { content: "."; }
body.look-academic .sheet .question-text { flex: 1; font: 400 max(11pt, var(--accommodation-font-min, 0pt))/1.55 'Source Serif 4', Georgia, serif; }
body.look-academic .sheet .pts { font: italic 400 9.5pt 'Source Serif 4', Georgia, serif; color: #444; margin: 0 0 0 8px; flex: none; }
body.look-academic .sheet .question-visual, body.look-academic .sheet .q-row .question-visual { margin: 8px 0 6px 32px; }
body.look-academic .sheet .answer-line, body.look-academic .sheet .q-row .answer-line { margin: 8px 0 0 32px; height: 26px; border-bottom: 0.9px solid #888; }
body.look-academic .sheet .answer-lines-multi { margin: 6px 0 0 32px; }
body.look-academic .sheet .answer-lines-multi .line { height: 26px; border-bottom: 0.9px solid #888; }
body.look-academic .sheet .cer .answer-lines-multi { margin: 6px 0 0; }
body.look-academic .sheet .key-answer { margin: 6px 0 0 32px; font: 600 11pt 'Source Serif 4', Georgia, serif; }
body.look-academic .sheet .scaffold, body.look-academic .sheet .study-box { background: none; border: 1px solid #111; border-radius: 0; padding: 10px 14px;
  font: 400 10.5pt/1.5 'Source Serif 4', Georgia, serif; }
body.look-academic .sheet .scaffold-title, body.look-academic .sheet .study-box .box-title { font: 600 8.5pt 'Source Sans 3', sans-serif;
  letter-spacing: .14em; text-transform: uppercase; color: #1B2A4A; }
body.look-academic .sheet .passage.reading { background: none; border: none; border-left: 2px solid #1B2A4A; border-radius: 0; padding: 4px 0 4px 16px;
  font: 400 10.5pt/1.6 'Source Serif 4', Georgia, serif; }
body.look-academic .sheet .passage-title, body.look-academic .sheet .week-title, body.look-academic .sheet .try-label {
  font: 700 12pt 'Source Serif 4', Georgia, serif; color: #111; }
body.look-academic .sheet .pnum { background: none; color: #666; font: 600 8pt 'Source Sans 3', sans-serif; }
body.look-academic .sheet .word-bank { border: 1px solid #111; border-radius: 0; background: #fff; }
body.look-academic .sheet .word-bank-word { border: 0.9px solid #888; border-radius: 0; font-weight: 600; }
body.look-academic .sheet .day-head { background: none; border: none; border-bottom: 1px solid #111; border-radius: 0; padding: 4px 0 6px; }
body.look-academic .sheet .day-head .day-name { font: 700 14pt 'Source Serif 4', Georgia, serif; color: #111; }
body.look-academic .sheet .ticket .question { padding: 6px 0 7px; }
body.look-academic .sheet .ticket .question-text { font-size: max(10.5pt, var(--accommodation-font-min, 0pt)); }
body.look-academic .sheet .packet-grid .question { border: 1px solid #111; border-radius: 0; padding: 10px 12px 12px; margin: 0; }
body.look-academic .sheet .packet-grid .question-visual, body.look-academic .sheet .packet-grid .answer-line { margin-left: 0; }
body.look-academic .sheet .packet-grid .answer-line { margin-top: auto; }
body.look-academic .sheet .packet-grid .closing-cell > div:first-child { display: block; }
body.look-academic .sheet .card.task-card { border: 1px solid #111; border-radius: 0; }
body.look-academic .sheet .card.task-card .question-text { font-size: max(10.5pt, var(--accommodation-font-min, 0pt)); }
body.look-academic .sheet .card.task-card .answer-line, body.look-academic .sheet .card.task-card .key-answer { margin-left: 0; }
body.look-academic .sheet .rec-box .fill { border-bottom: 0.9px solid #111; }
body.look-academic .sheet .footer { font: 400 8pt 'Source Serif 4', Georgia, serif; color: #666; border-top: 0.8px solid #999; padding-top: 6px; margin-top: 12px; }
body.look-academic .sheet .footer .standard-badge, body.look-academic .sheet .footer .code { border: none; background: none; padding: 0 3px; color: inherit; font-weight: 400; font-size: inherit; }
"""

_CSS = {"cut_paper": _CUT_PAPER, "workbook": _WORKBOOK, "field_notes": _FIELD_NOTES, "academic": _ACADEMIC}

# The workbook in a subject theme (Phase 178, from Gemini 4 Neon's sample sheet): a bar in the theme's colours over
# the header, the grade pill, the theme's title type, the name and date in a card, square numbers.
_THEMED_WORKBOOK = """
body.look-workbook .lk-bar {{ height: 7px; border-radius: 4px; margin: 0 0 12px; background: linear-gradient(90deg, {dark}, {primary} 55%, {accent}); }}
body.look-workbook .lk-head {{ border-bottom: 3px solid {dark}; }}
body.look-workbook .lk-pill {{ display: inline-block; background: {primary}; color: #fff; border-radius: 5px; padding: 4px 11px 3px;
  font: 700 8.5pt/1.4 'Lexend', sans-serif; letter-spacing: .08em; text-transform: uppercase; }}
body.look-workbook .lk-title h1 {{ font-family: {display}; color: {dark}; letter-spacing: -.01em; margin-top: 8px; }}
body.look-workbook .lk-head.slim .lk-title h1 {{ margin-top: 2px; }}
body.look-workbook .lk-name {{ background: {surface}; border: 1.4px solid {border}; border-radius: 10px; padding: 6px 14px 10px; }}
body.look-workbook .lk-head.slim .lk-name {{ background: none; border: none; padding: 0; }}
body.look-workbook .sheet .qnum {{ border-radius: 6px; }}
"""


def css() -> str:
    look = current()
    if not look:
        return ""
    worn, table = theme(), THEMED_LOOKS.get(look)
    if not (worn and table):
        return f"<style>{_CSS[look]}</style>"
    body = subject_themes.recolour(_CSS[look], worn, table)
    if look == "workbook":
        values = {**{k: getattr(worn, k) for k in ("primary", "dark", "accent", "surface", "border", "display")}}
        body = "\n" + subject_themes.fonts_import(worn) + body + _THEMED_WORKBOOK.format(**values)   # imports first
    return f"<style>{body}</style>"


# ---------------------------------------------------------------------------
# Slides: the same two looks on a 1920 x 1080 slide, chosen by the deck's band
# ---------------------------------------------------------------------------
_SLIDE_TRIM = ("url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='80' height='70'%3E"
               "%3Cpath d='M0 -6 H80 V22 A40 40 0 0 1 0 22 Z' fill='%23E0674B' stroke='%233b2a1e' stroke-width='5'/%3E%3C/svg%3E\")")

_SLIDE_CUT_PAPER = """
.slide{background:#F7E4A6;font-family:'Andika',sans-serif;color:#3b2a1e;--t-primary:#E0674B;--t-primary-light:#EE9A85;--t-primary-lighter:#F4C2B5;
  --t-primary-lightest:#FBE6E0;--t-primary-bg:#F7E4A6;--t-primary-dark:#8a5a3a;--t-primary-darkest:#3b2a1e;--t-text:#3b2a1e;--t-border:#3b2a1e;--t-bg:#fff;--t-bg-tint:#fff;}
.accent{height:70px;background:TRIM repeat-x left top / 80px 70px;}
.chip{font-family:'Baloo 2',sans-serif;font-weight:800;color:#8a5a3a;}
.chip .q{color:#B5512F;}
.title-main,.teach-title,.passage-title,.prompt,.objective,.closing,.problem{font-family:'Baloo 2',sans-serif;font-weight:800;color:#3b2a1e;}
.title-sub{color:#8a5a3a;font-family:'Baloo 2',sans-serif;}
.title-brand{color:#8a5a3a;}
.bullets{gap:22px;}
.bullets li{background:#fff;border:5px solid #3b2a1e;border-radius:12px;padding:16px 26px 18px 86px;box-shadow:8px 9px 0 rgba(59,42,30,.2);font-family:'Andika',sans-serif;}
.bullets li::before{left:24px;top:50%;margin-top:-22px;width:44px;height:44px;background:#E7B53C;border:5px solid #3b2a1e;box-sizing:border-box;}
.bullets li:nth-child(3n+2)::before{background:#6BA88A;} .bullets li:nth-child(3n)::before{background:#4E96A3;}
.vcol{background:#fff;border:5px solid #3b2a1e;border-radius:14px;padding:28px;box-shadow:10px 12px 0 rgba(59,42,30,.2);}
.objective .lead{color:#B5512F;font-family:'Baloo 2',sans-serif;}
.vocab span{background:#fff;border:5px solid #3b2a1e;color:#3b2a1e;}
.steps{font-family:'Andika',sans-serif;} .steps li::marker{color:#B5512F;}
.result{background:#E0674B;border:5px solid #3b2a1e;}
.answerbox{background:#fff;border:5px dashed #3b2a1e;color:#8a5a3a;font-family:'Baloo 2',sans-serif;}
.answerbox.teacher{border-style:solid;color:#3b2a1e;} .answerbox.teacher .lab{color:#B5512F;}
.key-row{border-bottom-color:#3b2a1e;} .key-row .n{background:#E7B53C;color:#3b2a1e;border:5px solid #3b2a1e;box-sizing:border-box;}
.passage-text{font-family:'Andika',sans-serif;} .passage-text .pn{color:#B5512F;}
""".replace("TRIM", _SLIDE_TRIM)

_SLIDE_WORKBOOK = """
.slide{background:#fff;font-family:'Lexend',sans-serif;color:#111;--t-primary:#2F7F8C;--t-primary-light:#6FB1BB;--t-primary-lighter:#A9D1D6;
  --t-primary-lightest:#DCEDEF;--t-primary-bg:#F1F8F9;--t-primary-dark:#12414b;--t-primary-darkest:#111;--t-text:#111;--t-border:#A9D1D6;--t-bg:#fff;--t-bg-tint:#F1F8F9;}
.slide::before{content:"";position:absolute;left:0;top:0;bottom:0;width:64px;background:#2F7F8C;}
.accent{display:none;}
.wrap{padding-left:150px;padding-top:70px;}
.chip{font-family:'Lexend',sans-serif;font-weight:600;color:#2F7F8C;text-transform:none;letter-spacing:0;}
.chip .q{color:#111;font-weight:800;}
.title-main,.teach-title,.passage-title{font-family:'Lexend',sans-serif;font-weight:800;letter-spacing:-.025em;color:#111;}
.title-main{padding-left:70px;} .title-sub{padding-left:70px;color:#2F7F8C;font-weight:400;}
.title-brand{left:150px;color:#2F7F8C;}
.teach-title{border-bottom:6px solid #111;padding-bottom:22px;}
.bullets li{font-weight:300;padding-left:60px;}
.bullets li::before{border-radius:0;width:28px;height:28px;top:.36em;background:#2F7F8C;}
.vcol{background:#DCEDEF;padding:40px;}
.prompt,.objective,.closing,.problem{font-family:'Lexend',sans-serif;font-weight:600;color:#111;}
.objective .lead{color:#2F7F8C;letter-spacing:.06em;}
.vocab span{background:#DCEDEF;border:none;border-radius:8px;color:#12414b;font-weight:600;}
.steps{font-weight:300;} .steps li::marker{color:#2F7F8C;font-weight:800;}
.result{background:#2F7F8C;border-radius:8px;}
.answerbox{background:#F1F8F9;border:3px dashed #6FB1BB;border-radius:8px;color:#2F7F8C;}
.answerbox.teacher{border:3px solid #2F7F8C;color:#111;} .answerbox.teacher .lab{color:#2F7F8C;}
.key-row{border-bottom:2px solid #A9D1D6;} .key-row .n{background:#2F7F8C;}
.passage-text{font-weight:300;} .passage-text .pn{color:#2F7F8C;}
"""

_SLIDE_FIELD_NOTES = """
.slide{background:#fff;font-family:'Inter',sans-serif;color:#151515;--t-primary:#D9622B;--t-primary-light:#EBA27F;--t-primary-lighter:#F6D3C0;
  --t-primary-lightest:#FCEDE4;--t-primary-bg:#FFF7F2;--t-primary-dark:#9E3F14;--t-primary-darkest:#151515;--t-text:#151515;--t-border:#DADADA;--t-bg:#fff;--t-bg-tint:#FFF7F2;}
.accent{height:16px;background:#D9622B;}
.chip{font-family:'Space Grotesk',sans-serif;font-weight:700;color:#D9622B;letter-spacing:.14em;}
.chip .q{color:#151515;}
.title-main,.teach-title,.passage-title{font-family:'Space Grotesk',sans-serif;font-weight:700;letter-spacing:-.02em;color:#151515;}
.title-main{border-left:22px solid #D9622B;padding-left:40px;}
.title-sub{padding-left:62px;color:#555;font-family:'Inter',sans-serif;font-weight:500;}
.title-brand{color:#D9622B;font-family:'Space Grotesk',sans-serif;}
.teach-title{border-left:14px solid #D9622B;padding-left:28px;}
.bullets li{font-weight:500;padding-left:64px;}
.bullets li::before{border-radius:6px;width:30px;height:30px;top:.32em;background:#fff;border:4px solid #151515;box-sizing:border-box;}
.vcol{background:#FFF7F2;border-radius:12px;padding:36px;}
.prompt,.objective,.closing,.problem{font-family:'Space Grotesk',sans-serif;font-weight:700;color:#151515;}
.objective .lead{color:#D9622B;font-family:'Space Grotesk',sans-serif;}
.vocab span{background:#fff;border:4px solid #151515;border-radius:10px;color:#151515;font-family:'Space Grotesk',sans-serif;}
.steps{font-weight:500;} .steps li::marker{color:#D9622B;font-weight:700;}
.result{background:#D9622B;border-radius:10px;}
.answerbox{background:#FFF7F2;border:4px dotted #D9622B;border-radius:10px;color:#9E3F14;font-family:'Space Grotesk',sans-serif;}
.answerbox.teacher{border:4px solid #151515;color:#151515;} .answerbox.teacher .lab{color:#D9622B;}
.key-row{border-bottom:3px dotted #BDBDBD;} .key-row .n{background:#fff;color:#151515;border:4px solid #151515;border-radius:10px;box-sizing:border-box;}
.passage-text{font-weight:400;} .passage-text .pn{color:#D9622B;}
"""

_SLIDE_ACADEMIC = """
.slide{background:#FBFAF7;font-family:'Source Serif 4',Georgia,serif;color:#111;--t-primary:#1B2A4A;--t-primary-light:#5B6B8C;--t-primary-lighter:#C9CFDB;
  --t-primary-lightest:#EEF0F4;--t-primary-bg:#F7F7F5;--t-primary-dark:#111B30;--t-primary-darkest:#111;--t-text:#111;--t-border:#BBB;--t-bg:#fff;--t-bg-tint:#F7F7F5;}
.accent{height:12px;background:none;border-top:2px solid #111;border-bottom:2px solid #111;margin:56px 80px 0;box-sizing:border-box;}
.chip{font-family:'Source Sans 3',sans-serif;font-weight:600;color:#1B2A4A;letter-spacing:.16em;}
.chip .q{color:#111;}
.title-main,.teach-title,.passage-title{font-family:'Source Serif 4',Georgia,serif;font-weight:700;color:#111;}
.title-sub{font-family:'Source Serif 4',Georgia,serif;font-style:italic;font-weight:400;color:#444;}
.title-brand{color:#1B2A4A;font-family:'Source Sans 3',sans-serif;}
.teach-title{border-bottom:2px solid #111;padding-bottom:18px;}
.bullets li{font-weight:400;padding-left:56px;}
.bullets li::before{content:"\\2014";background:none;width:auto;height:auto;top:0;border-radius:0;color:#1B2A4A;font-weight:700;}
.vcol{background:#fff;border:2px solid #111;padding:36px;}
.prompt,.objective,.closing,.problem{font-family:'Source Serif 4',Georgia,serif;font-weight:600;color:#111;}
.objective .lead{font-family:'Source Sans 3',sans-serif;color:#1B2A4A;}
.vocab span{background:#fff;border:2px solid #111;border-radius:0;color:#111;font-weight:600;}
.steps{font-weight:400;} .steps li::marker{color:#1B2A4A;font-weight:700;}
.result{background:#1B2A4A;border-radius:0;}
.answerbox{background:#fff;border:3px dashed #5B6B8C;border-radius:0;color:#1B2A4A;font-family:'Source Sans 3',sans-serif;}
.answerbox.teacher{border:3px solid #111;color:#111;font-family:'Source Serif 4',Georgia,serif;}
.answerbox.teacher .lab{color:#1B2A4A;font-family:'Source Sans 3',sans-serif;}
.key-row{border-bottom:2px solid #DDD;} .key-row .n{background:none;color:#111;border:3px solid #111;}
.passage-text{font-weight:400;} .passage-text .pn{color:#666;font-family:'Source Sans 3',sans-serif;}
"""

_SLIDE_CSS = {"k2": _SLIDE_CUT_PAPER, "g35": _SLIDE_WORKBOOK, "g79": _SLIDE_FIELD_NOTES, "g1012": _SLIDE_ACADEMIC}
_SLIDE_FONTS = {
    "k2": "@import url('https://fonts.googleapis.com/css2?family=Baloo+2:wght@600;800&family=Andika:wght@400;700&display=swap');",
    "g35": "@import url('https://fonts.googleapis.com/css2?family=Lexend:wght@300;400;600;800&display=swap');",
    "g79": "@import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@500;700&family=Inter:wght@400;500;600&display=swap');",
    "g1012": ("@import url('https://fonts.googleapis.com/css2?family=Source+Serif+4:ital,opsz,wght@0,8..60,400;0,8..60,600;"
              "0,8..60,700;1,8..60,400&family=Source+Sans+3:wght@600&display=swap');"),
}


_SLIDE_TABLES = {"g35": subject_themes.TEAL_LOOK, "g79": subject_themes.FIELD_NOTES_LOOK,
                 "g1012": subject_themes.ACADEMIC_LOOK}


def slide_css(band: str, theme) -> str:
    """Extra slide CSS for the deck's grade band; empty for other bands or a chosen theme. A deck built inside
    `subject_themes.use()` wears that theme's colours, and on grades 3 to 6 its title type (Phase 178)."""
    if not _slide_on(band, theme):
        return ""
    css, worn = _SLIDE_CSS.get(band, ""), subject_themes.active()
    if worn and band in _SLIDE_TABLES:
        css = subject_themes.recolour(css, worn, _SLIDE_TABLES[band])
        if band == "g35":
            css += f".title-main,.teach-title,.passage-title{{font-family:{worn.display};color:{worn.dark};}}"
    return css


def slide_fonts(band: str, theme) -> str:
    """The look's font import. It must open the stylesheet: a late @import is ignored."""
    if not _slide_on(band, theme):
        return ""
    worn = subject_themes.active()
    extra = subject_themes.fonts_import(worn) if worn and band == "g35" else ""
    return extra + _SLIDE_FONTS.get(band, "")


def _slide_on(band: str, theme) -> bool:
    return enabled() and (theme in DEFAULT_THEMES or theme == LOOK_FOR_BAND.get(band))


def slide_theme(band: str, theme):
    """The theme a deck's diagrams and variables use: the band's look, unless a theme was picked on purpose."""
    return LOOK_FOR_BAND.get(band, theme) if enabled() and theme in DEFAULT_THEMES else theme
