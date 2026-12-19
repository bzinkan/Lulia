"""
Interactive Activity Generator — creates self-contained HTML activities
that students access via a link. No build step needed — React loads via CDN.

Each activity is a single HTML file with embedded content data that runs
a React component for the selected interaction type.
"""
from html import escape
from src.lms_agents.tools import educational_author
import json
import logging
import os
import random
import string
from uuid import uuid4

from psycopg2.extras import Json

from src.lms_agents.tools import storage
from src.lms_agents.tools.db import get_connection

log = logging.getLogger(__name__)

INTERACTIVE_TEMPLATES = {
    "multiple_choice_quiz": {"name": "Multiple Choice Quiz", "group": "Quiz", "desc": "Click-to-answer with instant feedback"},
    "drag_drop_sort": {"name": "Drag & Drop Sort", "group": "Drag-Drop", "desc": "Drag items into categories"},
    "drag_drop_sequence": {"name": "Sequence Order", "group": "Drag-Drop", "desc": "Drag items into correct order"},
    "matching_pairs": {"name": "Matching Pairs", "group": "Matching", "desc": "Match items in two columns"},
    "fill_in_blank": {"name": "Fill in the Blank", "group": "Text", "desc": "Click word bank or type answer"},
    "click_to_reveal": {"name": "Click to Reveal", "group": "Study", "desc": "Click cards to reveal answers"},
    "flash_cards_interactive": {"name": "Flashcards", "group": "Study", "desc": "Swipe to flip cards"},
    "category_sort": {"name": "Category Sort", "group": "Drag-Drop", "desc": "Drop items into buckets"},
    "word_search_interactive": {"name": "Word Search", "group": "Puzzle", "desc": "Find hidden words"},
    "crossword_interactive": {"name": "Crossword", "group": "Puzzle", "desc": "Type answers into grid"},
    "number_line": {"name": "Number Line", "group": "Math", "desc": "Place values on number line"},
    "slider_estimation": {"name": "Estimation Slider", "group": "Math", "desc": "Slide to estimate values"},
    "timeline_builder": {"name": "Timeline Builder", "group": "Social Studies", "desc": "Drag events chronologically"},
    "whiteboard_response": {"name": "Whiteboard Response", "group": "Open", "desc": "Free-text or drawing"},
    "hotspot_labeling": {"name": "Hotspot Labeling", "group": "Science", "desc": "Click to label parts"},
    "label_diagram": {"name": "Label the Diagram", "group": "Science", "desc": "Pick each numbered part's name from a dropdown"},
}

# Activities built from the diagram library (tools/diagram_activity.py): no
# model call makes or changes them, so the Sonnet refine does not apply.
NOT_REFINABLE = {"label_diagram"}


def _generate_access_code() -> str:
    """Generate a 6-char access code like BEAR23."""
    words = ["BEAR", "LION", "STAR", "MOON", "TREE", "FISH", "BIRD", "FROG", "LEAF", "WAVE"]
    return random.choice(words) + "".join(random.choices(string.digits, k=2))


def _strip_bracketed_visual_refs(text: str) -> str:
    """
    Remove bracketed visual placeholder text that occasionally leaks past the
    QA Agent's filter. Covers phrasings like '[Visual shows ...]', '[Image:
    water cycle]', '[Diagram of cell]'. Keeps the surrounding question stem
    intact so the student can still answer.
    """
    if not isinstance(text, str):
        return text
    import re as _re
    return _re.sub(
        r"\[(?:image|picture|diagram|illustration|graphic|visual|drawing|figure|photo|chart)[^\]]*\]",
        "",
        text,
        flags=_re.IGNORECASE,
    ).replace("  ", " ").strip()


def _synthesize_hotspot_diagram(content: dict) -> dict:
    """
    Fallback for hotspot_labeling activities where the Content Agent didn't
    emit a top-level `diagram_visual` (or it was stripped during assignment
    persistence). Derives one from the questions: `parts` = deduped answers,
    `subject` = title (stripped of the ':'-suffix, so "Plant Cell Organelles:
    Structure and Function" → "plant cell organelles"). Runs only when the
    caller sets content['_template_id'] == 'hotspot_labeling'.
    """
    if content.get("diagram_visual"):
        return content
    if content.get("_template_id") != "hotspot_labeling":
        return content
    questions = content.get("questions") or []
    answers = []
    seen = set()
    for q in questions:
        if not isinstance(q, dict):
            continue
        ans = str(q.get("answer", "")).strip()
        # Reject answers that don't look like diagram part labels —
        # real labels are short nouns (e.g. "nucleus", "cell wall"), not
        # percentages, measurements, or prose. Require: ≤25 chars, ≤3
        # words, and contains at least one alphabetic character.
        if not ans or len(ans) > 25 or len(ans.split()) > 3:
            continue
        if not any(ch.isalpha() for ch in ans):
            continue
        key = ans.lower()
        if key not in seen:
            seen.add(key)
            answers.append(ans)
    # Need at least 3 distinct label-shaped answers — otherwise the
    # Content Agent likely produced reading-comprehension / numeric
    # answers and this isn't really a label-the-parts activity.
    if len(answers) < 3:
        log.info(
            f"[Interactive] Skipping diagram synthesis — only {len(answers)} "
            f"label-shaped answers (need 3+)"
        )
        return content
    title = str(content.get("title", "") or "").strip()
    subject = title.split(":")[0].strip() if title else ""
    subject = subject or "labeled diagram"
    out = dict(content)
    out["diagram_visual"] = {
        "type": "hotspot_diagram",
        "subject": subject,
        "parts": answers,
    }
    return out


def _prepare_targets(content: dict) -> dict:
    """Use the same checked SVG for display and interaction. Never commission an unused raster."""
    from src.lms_agents.tools.diagram_targets import validate
    if "diagram_svg" in content:
        return validate(content)
    from src.lms_agents.tools.gemini_interactive_generator import _template_directive
    source = _synthesize_hotspot_diagram({**content, "_template_id": "hotspot_labeling"})
    visual = source.get("diagram_visual")
    if not isinstance(visual, dict) or not isinstance(visual.get("parts"), list) or not visual["parts"]:
        raise ValueError("Choose a labeled diagram or supply its parts before creating this activity.")
    labels = visual["parts"]
    if not all(isinstance(label, str) and label.strip() for label in labels):
        raise ValueError("Supply a short name for each diagram part.")
    prompt = _template_directive("hotspot_labeling") + (
        "\nCreate a diagram for these exact labels. Preserve spelling. Ask about each label once. "
        "Do not add or remove parts.\n" + json.dumps({"subject": visual.get("subject"), "labels": labels})
    )
    draft = validate(educational_author.activity(prompt, diagram=True))
    parts = draft["diagram_svg"]["parts"]
    if (sorted(p["label"].strip().casefold() for p in parts) != sorted(s.strip().casefold() for s in labels)
            or sorted(q["answer_id"] for q in draft["questions"]) != sorted(p["id"] for p in parts)):
        raise ValueError("The diagram did not cover each requested part exactly once.")
    return {**draft, "title": content.get("title") or draft.get("title") or "Label the diagram",
            "standards": content.get("standards", [])}


def _clean_content_for_activity(content: dict) -> dict:
    """
    Pre-process content before embedding in the activity HTML:
    - Strip [Visual ...] placeholder text from question stems
    - Pre-render structured `visual` objects to inline SVG/HTML so the
      React template can show them via dangerouslySetInnerHTML. Python
      stays the single source of truth for the 20 canonical visual types
      (ten_frame, number_bond, fraction_bar, array, bar_model, area_model,
      number_line, coordinate_grid, function_table, equation_box,
      base_ten_blocks, counting_objects, data_table, labeled_diagram,
      letter_box, word_box, handwriting_lines, picture_choice,
      hotspot_diagram, plus any registered additions).
    """
    from src.lms_agents.tools.visual_renderer import render_visual

    questions = content.get("questions", [])
    cleaned = []
    for q in questions:
        q_copy = dict(q) if isinstance(q, dict) else {}
        if "question_text" in q_copy:
            q_copy["question_text"] = _strip_bracketed_visual_refs(q_copy["question_text"])
        # Pre-render the structured `visual` (if any) to an HTML string.
        # Renderer returns empty string when visual is missing or malformed.
        for src_key, dst_key in (("visual", "visual_html"), ("answer_visual", "answer_visual_html")):
            v = q_copy.get(src_key)
            if v:
                try:
                    svg_html = render_visual(v)
                    if svg_html:
                        q_copy[dst_key] = svg_html
                except Exception as e:
                    log.warning(f"[Interactive] {src_key} render failed: {e}")
        cleaned.append(q_copy)
    out = dict(content)
    out["questions"] = cleaned
    # Label the Diagram: the library drawing with its numbered callouts, drawn
    # when the page is built (never stored in content_json).
    if isinstance(content.get("diagram_activity"), dict):
        from src.lms_agents.tools.diagram_activity import diagram_html, is_wide
        out["diagram_html"] = diagram_html(content)
        out["diagram_wide"] = is_wide(out["diagram_html"])
    return out


def _build_activity_html(template_id: str, content: dict, activity_id: str, api_url: str) -> str:
    """
    Build a self-contained HTML file for the interactive activity.
    Uses React via CDN — no build step needed.
    """
    from src.lms_agents.tools.visual_renderer import get_visual_css

    if template_id == "hotspot_labeling":
        from src.lms_agents.tools.diagram_targets import validate
        content = validate(content)
    content = _clean_content_for_activity(content)
    title = content.get("title", "Activity")
    questions = content.get("questions", [])
    instructions = content.get("instructions", "")

    # Serialize content for embedding
    content_json = json.dumps(content).replace("</", r"<\/")
    template_json = json.dumps(template_id).replace("</", r"<\/")
    # CSS for structured visuals — uses CSS variable fallbacks so it inherits
    # whatever colors the activity shell defines. Kept separate so the
    # visual_renderer is the single source of truth.
    visual_css = get_visual_css()

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{escape(str(title))} — Lulia</title>
<script src="https://unpkg.com/react@18/umd/react.production.min.js" crossorigin></script>
<script src="https://unpkg.com/react-dom@18/umd/react-dom.production.min.js" crossorigin></script>
<script src="https://unpkg.com/@babel/standalone/babel.min.js"></script>
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Serif+Display&family=DM+Sans:wght@400;500;600;700&display=swap');
* {{ margin: 0; padding: 0; box-sizing: border-box; }}
body {{ font-family: 'DM Sans', sans-serif; background: #F5DEC3; min-height: 100vh; display: flex; align-items: center; justify-content: center; padding: 16px; }}
.app {{ max-width: 680px; width: 100%; background: #FEF9F2; border-radius: 20px; padding: 24px; box-shadow: 0 4px 20px rgba(0,0,0,0.08); }}
h1 {{ font-family: 'DM Serif Display', serif; color: #1C1917; font-size: 22px; margin-bottom: 4px; }}
h2 {{ font-family: 'DM Serif Display', serif; color: #78350F; font-size: 16px; margin-bottom: 12px; }}
.subtitle {{ font-size: 13px; color: #78716C; margin-bottom: 16px; }}
.btn-primary {{ background: #F97316; color: white; border: none; padding: 12px 24px; border-radius: 12px; font-size: 14px; font-weight: 600; cursor: pointer; width: 100%; font-family: 'DM Sans'; }}
.btn-primary:hover {{ background: #EA580C; }}
.btn-primary:disabled {{ background: #FDBA74; cursor: not-allowed; }}
.btn-secondary {{ background: white; color: #78350F; border: 1px solid #E7E5E4; padding: 10px 20px; border-radius: 12px; font-size: 13px; font-weight: 500; cursor: pointer; font-family: 'DM Sans'; }}
.input {{ width: 100%; border: 1px solid #E7E5E4; border-radius: 12px; padding: 12px 16px; font-size: 14px; outline: none; font-family: 'DM Sans'; }}
.input:focus {{ border-color: #F97316; box-shadow: 0 0 0 3px rgba(249,115,22,0.1); }}
.question-card {{ background: white; border-radius: 14px; padding: 16px; margin-bottom: 12px; }}
.option {{ display: block; width: 100%; text-align: left; padding: 12px 16px; border: 2px solid #E7E5E4; border-radius: 10px; margin-bottom: 8px; cursor: pointer; font-size: 14px; font-family: 'DM Sans'; background: white; transition: all 0.2s; }}
.option:hover {{ border-color: #FDBA74; background: #FFF7ED; }}
.option.selected {{ border-color: #F97316; background: #FFF7ED; }}
.option.correct {{ border-color: #22C55E; background: #DCFCE7; }}
.option.wrong {{ border-color: #EF4444; background: #FEF2F2; }}
.feedback {{ padding: 8px 12px; border-radius: 8px; font-size: 13px; margin-top: 8px; }}
.feedback.correct {{ background: #DCFCE7; color: #16A34A; }}
.feedback.wrong {{ background: #FEF2F2; color: #EF4444; }}
.progress {{ height: 6px; background: #E7E5E4; border-radius: 3px; margin-bottom: 16px; overflow: hidden; }}
.progress-bar {{ height: 100%; background: #F97316; border-radius: 3px; transition: width 0.3s; }}
.score-card {{ text-align: center; padding: 24px; }}
.score-big {{ font-size: 48px; font-weight: 700; color: #F97316; }}
.score-label {{ font-size: 14px; color: #78716C; }}
.badge {{ display: inline-block; font-size: 11px; padding: 2px 8px; border-radius: 4px; background: #FFF7ED; color: #9A3412; border: 1px solid #FDBA74; margin: 2px; }}
.logo {{ text-align: center; font-size: 11px; color: #A8A29E; margin-top: 16px; }}
/* The diagram and its controls stay wide enough for projection and touch. */
#root:has(.hs-app) {{ width: 100%; display: flex; justify-content: center; }}
.hs-app .question-card h2 {{ color: #103d36; font: 700 clamp(21px, 2.3vw, 30px)/1.2 Georgia, serif; }}
.hs-app .progress-bar {{ background: #146457; }}
.hs-app .hs-part-item {{ min-height: 42px; background: #fff; width: 100%; color: #153b32; border: 1px solid transparent; text-align: left; }}
.hs-app .hs-hint-btn {{ color: #164f42; font: 600 14px system-ui; padding: 8px 12px; }}
.hs-app .hs-info-empty, .hs-app .hs-info-desc {{ color: #465851; font-size: 14px; }}
.hs-app .hs-list-header {{ color: #465851; }}
.hs-app .hs-info-panel {{ background: #eef5ee; border-color: #cfddcd; }}
.hs-app .hs-svg-wrap {{ background: white; border-color: #cddbd0; }}
.hs-app .hs-part-dot {{ width: 16px; height: 16px; }}
.hs-app .hs-part-item:focus-visible, .hs-svg-wrap [role=button]:focus-visible {{ outline: 3px solid #164f42; outline-offset: 3px; }}
@media (max-width: 640px) {{
  .app.hs-app {{ padding: 14px; }}
  .hs-app .question-card {{ padding: 12px; }}
  .hs-app .hs-layout {{ gap: 10px; }}
  .hs-app .hs-info-panel {{ min-height: 0; }}
}}
/* Hotspot SVG + sidebar layout */
.hs-layout {{ display: flex; gap: 16px; align-items: stretch; }}
.hs-svg-wrap {{ flex: 1 1 auto; min-width: 0; background: #FEFBF5; border-radius: 10px; padding: 8px; border: 1px solid #F5DEC3; }}
.hs-sidebar {{ flex: 0 0 220px; display: flex; flex-direction: column; gap: 10px; }}
.hs-info-panel {{ background: white; border: 1px solid #E7E5E4; border-radius: 10px; padding: 12px; min-height: 80px; }}
.hs-info-dot {{ display: inline-block; width: 12px; height: 12px; border-radius: 999px; margin-right: 8px; vertical-align: middle; }}
.hs-info-label {{ display: inline-block; font-weight: 700; font-size: 14px; color: #1C1917; vertical-align: middle; }}
.hs-info-desc {{ margin-top: 8px; font-size: 12px; color: #57534E; line-height: 1.4; }}
.hs-info-empty {{ font-size: 12px; color: #A8A29E; }}
.hs-list-header {{ display: flex; align-items: center; justify-content: space-between; font-size: 12px; font-weight: 600; color: #78716C; text-transform: uppercase; letter-spacing: 0.04em; padding: 0 4px; }}
.hs-hint-btn {{ background: none; border: 1px solid #E7E5E4; border-radius: 999px; padding: 2px 10px; font-size: 11px; color: #78350F; cursor: pointer; font-family: 'DM Sans'; }}
.hs-hint-btn:hover {{ background: #FFF7ED; }}
.hs-part-list {{ display: flex; flex-direction: column; gap: 4px; background: white; border-radius: 10px; padding: 6px; border: 1px solid #E7E5E4; max-height: 260px; overflow-y: auto; }}
.hs-part-item {{ display: flex; align-items: center; gap: 8px; padding: 6px 8px; border-radius: 6px; cursor: pointer; font-size: 13px; transition: background 0.15s; }}
.hs-part-item:hover {{ background: #FFF7ED; }}
.hs-part-item.done {{ opacity: 0.6; background: #DCFCE7; }}
.hs-part-dot {{ width: 10px; height: 10px; border-radius: 999px; flex: 0 0 auto; }}
.hs-part-label {{ flex: 1 1 auto; color: #1C1917; }}
.hs-part-check {{ color: #16A34A; font-weight: 700; }}
.hs-flash {{ position: relative; margin: 12px auto 0; padding: 8px 18px; border-radius: 999px; color: white; font-size: 14px; font-weight: 700; text-align: center; max-width: 200px; box-shadow: 0 2px 8px rgba(0,0,0,0.2); }}
@media (max-width: 640px) {{
  .hs-layout {{ flex-direction: column; }}
  .hs-sidebar {{ flex: 1 1 auto; }}
  .hs-part-list {{ max-height: 180px; }}
}}
/* Label the Diagram: drawing with numbered callouts, one dropdown per number */
.ld-app {{ max-width: 1000px; width: min(1000px, calc(100vw - 32px)); }}
.ld-layout {{ display: flex; gap: 20px; align-items: flex-start; margin: 8px 0 16px; }}
.ld-drawing {{ flex: 1 1 60%; min-width: 0; background: white; border-radius: 14px; padding: 10px; border: 1px solid #F5DEC3; }}
.ld-drawing svg.library-diagram {{ width: 100%; height: auto; display: block; }}
.ld-drawing .diagram-colour {{ display: inline; }}
.ld-drawing .diagram-ink {{ display: none; }}
.ld-drawing .diagram-callout {{ cursor: pointer; }}
.ld-drawing .callout-num {{ transition: fill 0.15s, stroke 0.15s; }}
.ld-drawing .diagram-callout.is-active .callout-num {{ fill: #F97316; stroke: #9A3412; }}
.ld-drawing .diagram-callout.is-active text {{ fill: white; }}
.ld-drawing .diagram-leader.is-active line:last-child {{ stroke: #F97316; stroke-width: 2.4; }}
.ld-drawing .diagram-callout.is-right .callout-num {{ fill: #DCFCE7; stroke: #16A34A; }}
.ld-drawing .diagram-callout.is-wrong .callout-num {{ fill: #FEE2E2; stroke: #DC2626; }}
.ld-list {{ flex: 0 0 300px; list-style: none; display: flex; flex-direction: column; gap: 6px; }}
.ld-row {{ display: flex; align-items: flex-start; gap: 10px; padding: 6px 8px; border-radius: 10px; border: 2px solid transparent; }}
.ld-row.active {{ border-color: #FDBA74; background: #FFF7ED; }}
.ld-row.right {{ background: #DCFCE7; }}
.ld-row.wrong {{ background: #FEF2F2; }}
.ld-num {{ flex: 0 0 30px; height: 30px; border-radius: 999px; border: 2px solid #1C1917; display: flex; align-items: center; justify-content: center; font-weight: 700; font-size: 14px; background: white; margin-top: 4px; }}
.ld-row.active .ld-num {{ background: #F97316; border-color: #9A3412; color: white; }}
.ld-row.right .ld-num {{ background: #16A34A; border-color: #15803D; color: white; }}
.ld-row.wrong .ld-num {{ background: #DC2626; border-color: #B91C1C; color: white; }}
.ld-pick {{ flex: 1 1 auto; min-width: 0; display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }}
.ld-select {{ flex: 1 1 150px; min-width: 0; font-size: 16px; font-family: 'DM Sans', sans-serif; padding: 8px 10px; border: 2px solid #E7E5E4; border-radius: 10px; background: white; color: #1C1917; cursor: pointer; }}
.ld-select:focus {{ outline: none; border-color: #F97316; box-shadow: 0 0 0 3px rgba(249,115,22,0.15); }}
.ld-select:disabled {{ cursor: default; opacity: 1; color: #1C1917; }}
.ld-fix {{ flex-basis: 100%; font-size: 13px; color: #B91C1C; }}
.ld-score {{ font-weight: 700; font-size: 16px; padding: 8px 12px; border-radius: 10px; background: #FFF7ED; color: #9A3412; margin-bottom: 8px; }}
.ld-score.all {{ background: #DCFCE7; color: #166534; }}
.ld-layout:not(.wide) .ld-drawing svg.library-diagram {{ max-height: 72vh; }}
.ld-layout.wide {{ flex-direction: column; align-items: stretch; }}
.ld-layout.wide .ld-drawing {{ flex: none; width: 100%; }}
.ld-layout.wide .ld-drawing svg.library-diagram {{ max-height: 58vh; }}
.ld-layout.wide .ld-list {{ flex: none; display: grid; grid-template-columns: repeat(auto-fill, minmax(215px, 1fr)); gap: 6px 10px; }}
@media (max-width: 760px) {{
  .ld-layout {{ flex-direction: column; }}
  .ld-drawing {{ position: sticky; top: 8px; z-index: 2; width: 100%; }}
  .ld-layout .ld-drawing svg.library-diagram, .ld-layout.wide .ld-drawing svg.library-diagram {{ max-height: 42vh; }}
  .ld-list {{ flex: 1 1 auto; width: 100%; }}
}}
.drag-item {{ padding: 10px 16px; background: white; border: 2px solid #E7E5E4; border-radius: 10px; margin: 4px; cursor: grab; font-size: 13px; display: inline-block; }}
.drag-item:active {{ cursor: grabbing; }}
.drop-zone {{ min-height: 60px; border: 2px dashed #FDBA74; border-radius: 12px; padding: 8px; margin-bottom: 8px; }}
.drop-zone.over {{ background: #FFF7ED; border-color: #F97316; }}
.match-col {{ display: flex; flex-direction: column; gap: 8px; }}
.match-item {{ padding: 10px; border: 2px solid #E7E5E4; border-radius: 10px; cursor: pointer; text-align: center; font-size: 13px; transition: all 0.2s; }}
.match-item.active {{ border-color: #F97316; background: #FFF7ED; }}
.match-item.matched {{ border-color: #22C55E; background: #DCFCE7; cursor: default; }}
.match-item.wrong {{ border-color: #EF4444; background: #FEF2F2; animation: shake 0.4s; }}
@keyframes shake {{ 0%, 100% {{ transform: translateX(0); }} 25% {{ transform: translateX(-4px); }} 75% {{ transform: translateX(4px); }} }}
.flip-card {{ perspective: 1000px; cursor: pointer; }}
.flip-inner {{ transition: transform 0.5s; transform-style: preserve-3d; position: relative; min-height: 120px; }}
.flip-card.flipped .flip-inner {{ transform: rotateY(180deg); }}
.flip-front, .flip-back {{ position: absolute; width: 100%; backface-visibility: hidden; border-radius: 14px; padding: 20px; display: flex; align-items: center; justify-content: center; text-align: center; }}
.flip-front {{ background: white; border: 2px solid #E7E5E4; }}
.flip-back {{ background: #FFF7ED; border: 2px solid #F97316; transform: rotateY(180deg); }}

/* ── Structured visuals (ten_frame, number_bond, fraction_bar, etc.) ── */
/* Inlined from visual_renderer.get_visual_css() so interactive activities
   render visuals the same way worksheets do. */
{visual_css}
</style>
</head>
<body>
<div id="root"></div>
<script>
window.LULIA_DATA = {content_json};
window.LULIA_ACTIVITY_ID = "{activity_id}";
window.LULIA_API = "{api_url}";
window.LULIA_TEMPLATE = {template_json};
</script>
<script type="text/babel">
const {{ useState, useEffect }} = React;
const data = window.LULIA_DATA;
const activityId = window.LULIA_ACTIVITY_ID;
const apiUrl = window.LULIA_API;

function App() {{
  const [screen, setScreen] = useState('welcome');
  const [name, setName] = useState('');
  const [current, setCurrent] = useState(0);
  const [answers, setAnswers] = useState({{}});
  const [score, setScore] = useState(null);
  const [startTime] = useState(Date.now());
  const questions = data.questions || [];

  function handleAnswer(qNum, answer) {{
    setAnswers(prev => ({{...prev, [qNum]: answer}}));
  }}

  function submitAll() {{
    let correct = 0;
    questions.forEach(q => {{
      const resp = answers[q.question_number];
      if (resp && resp.toLowerCase().trim() === (q.answer || '').toLowerCase().trim()) correct++;
    }});
    const pct = Math.round(correct / Math.max(questions.length, 1) * 100);
    setScore({{ correct, total: questions.length, percentage: pct }});
    setScreen('results');
    // POST to API
    fetch(apiUrl + '/api/v1/interactive/' + activityId + '/submit', {{
      method: 'POST',
      headers: {{ 'Content-Type': 'application/json' }},
      body: JSON.stringify({{
        student_name: name,
        responses: answers,
        time_spent: Math.round((Date.now() - startTime) / 1000),
      }}),
    }}).catch(() => {{}});
  }}

  if (screen === 'welcome') return (
    <div className="app">
      <h1>{{data.title}}</h1>
      <p className="subtitle">{{data.instructions || `${{questions.length}} questions`}}</p>
      <div style={{{{marginBottom: 16}}}}>
        <input className="input" placeholder="Enter your name" value={{name}} onChange={{e => setName(e.target.value)}} />
      </div>
      <button className="btn-primary" disabled={{!name.trim()}} onClick={{() => setScreen('play')}}>Start Activity</button>
      <div className="logo">Powered by Lulia AI</div>
    </div>
  );

  const targetGame = window.LULIA_TEMPLATE === 'hotspot_labeling';
  const right = q => targetGame
    ? Boolean(q.answer_id) && score?.responses?.[q.question_number] === q.answer_id
    : String(answers[q.question_number] ?? '').toLowerCase().trim() === String(q.answer ?? '').toLowerCase().trim();

  if (screen === 'results') return (
    <div className="app">
      <div className="score-card">
        <h2>{{targetGame ? 'Practice complete' : 'Great work, ' + name + '!'}}</h2>
        <div className="score-big">{{score.percentage}}%</div>
        <div className="score-label">{{score.correct}} of {{score.total}} {{targetGame ? 'correct on the first try' : 'correct'}}</div>
        <div style={{{{marginTop: 16}}}}>
          {{(data.questions || []).map(q => (
            <span key={{q.question_number}} className="badge" style={{{{
              background: right(q) ? '#DCFCE7' : '#FEF2F2',
              color: right(q) ? '#16A34A' : '#EF4444',
              borderColor: right(q) ? '#22C55E' : '#EF4444',
            }}}}>
              Q{{q.question_number}}: {{right(q) ? '✓' : '✗'}}
            </span>
          ))}}
        </div>
      </div>
      <div className="logo">Powered by Lulia AI</div>
    </div>
  );

  // ── Play screen dispatch ──────────────────────────────────────────────
  // Each template type gets its own renderer. MCQ is the fallback for
  // types that haven't been specialized yet (keeps them working).
  const template = window.LULIA_TEMPLATE || 'multiple_choice_quiz';

  function postScore(s) {{
    fetch(apiUrl + '/api/v1/interactive/' + activityId + '/submit', {{
      method: 'POST', headers: {{'Content-Type': 'application/json'}},
      body: JSON.stringify({{
        student_name: name,
        responses: s.responses || {{}},
        time_spent: Math.round((Date.now() - startTime) / 1000),
      }}),
    }}).catch(() => {{}});
  }}

  function finishWithScore(s) {{
    setScore(s);
    setScreen('results');
    postScore(s);
  }}

  if (template === 'label_diagram') {{
    // Submitted when the student checks; Done only moves to the score page.
    return <PlayLabelDiagram data={{data}} name={{name}} onSubmit={{postScore}}
      onFinish={{s => {{ setAnswers(s.responses || {{}}); setScore(s); setScreen('results'); }}}} />;
  }}
  if (template === 'matching_pairs') {{
    return <PlayMatchingPairs data={{data}} name={{name}} onComplete={{finishWithScore}} />;
  }}
  if (template === 'number_line') {{
    return <PlayNumberLine data={{data}} name={{name}} onComplete={{finishWithScore}} />;
  }}
  if (template === 'hotspot_labeling' && data.diagram_svg?.parts?.length) {{
    return <PlayHotspotLabeling data={{data}} name={{name}} onComplete={{finishWithScore}} />;
  }}

  // ── MCQ (fallback for all other templates until specialized) ─────────
  const q = questions[current];
  const progress = ((current + 1) / questions.length) * 100;
  return (
    <div className="app">
      <div className="progress"><div className="progress-bar" style={{{{width: progress + '%'}}}} /></div>
      <div style={{{{display: 'flex', justifyContent: 'space-between', marginBottom: 8}}}}>
        <span style={{{{fontSize: 12, color: '#A8A29E'}}}}>Question {{current + 1}} of {{questions.length}}</span>
        <span style={{{{fontSize: 12, color: '#A8A29E'}}}}>{{name}}</span>
      </div>
      <div className="question-card">
        <h2>{{q?.question_text}}</h2>
        {{q?.visual_html && (
          <div dangerouslySetInnerHTML={{{{ __html: q.visual_html }}}} />
        )}}
        {{Array.isArray(q?.options) && q.options.length >= 2 ? (
          ['A', 'B', 'C', 'D'].slice(0, q.options.length).map((letter, i) => {{
            const optionText = q.options[i];
            const selected = answers[q?.question_number] === optionText;
            return (
              <button key={{letter}} className={{`option ${{selected ? 'selected' : ''}}`}}
                onClick={{() => handleAnswer(q.question_number, optionText)}}>
                <strong>{{letter}}.</strong> {{optionText}}
              </button>
            );
          }})
        ) : (
          <input className="input" placeholder="Type your answer..." autoFocus
            value={{answers[q?.question_number] || ''}}
            onChange={{e => handleAnswer(q?.question_number, e.target.value)}} />
        )}}
      </div>
      <div style={{{{display: 'flex', gap: 8}}}}>
        {{current > 0 && <button className="btn-secondary" onClick={{() => setCurrent(c => c - 1)}}>Back</button>}}
        {{current < questions.length - 1 ? (
          <button className="btn-primary" onClick={{() => setCurrent(c => c + 1)}}>Next</button>
        ) : (
          <button className="btn-primary" onClick={{submitAll}}>Submit</button>
        )}}
      </div>
      <div className="logo">Powered by Lulia AI</div>
    </div>
  );
}}

// ── Matching Pairs renderer ────────────────────────────────────────────
// Content shape: uses the same questions[] — each entry becomes a pair
// where question_text is the left side and answer is the right side.
// Either side can carry an optional structured visual which was
// pre-rendered to visual_html / answer_visual_html at build time.
function PlayMatchingPairs({{ data, name, onComplete }}) {{
  const allPairs = (data.questions || []).map((q, i) => ({{
    id: q.question_number || i,
    left: q.question_text || '',
    leftHtml: q.visual_html || null,
    right: q.answer || '',
    rightHtml: q.answer_visual_html || null,
  }}));

  // Shuffled columns
  const [leftOrder] = useState(() => allPairs.map(p => p.id).sort(() => Math.random() - 0.5));
  const [rightOrder] = useState(() => allPairs.map(p => p.id).sort(() => Math.random() - 0.5));
  const pairById = Object.fromEntries(allPairs.map(p => [p.id, p]));

  const [selectedLeft, setSelectedLeft] = useState(null);
  const [selectedRight, setSelectedRight] = useState(null);
  const [matched, setMatched] = useState(new Set());
  const [wrongFlash, setWrongFlash] = useState(null);
  const [attempts, setAttempts] = useState(0);
  const [correctHits, setCorrectHits] = useState(0);

  function tryMatch(leftId, rightId) {{
    setAttempts(a => a + 1);
    if (leftId === rightId) {{
      setCorrectHits(h => h + 1);
      const next = new Set(matched);
      next.add(leftId);
      setMatched(next);
      setSelectedLeft(null);
      setSelectedRight(null);
      if (next.size === allPairs.length) {{
        setTimeout(() => onComplete({{
          correct: next.size,
          total: allPairs.length,
          percentage: Math.round((next.size / allPairs.length) * 100),
          attempts: attempts + 1,
          accuracy: Math.round(((correctHits + 1) / (attempts + 1)) * 100),
          responses: {{}},
        }}), 400);
      }}
    }} else {{
      setWrongFlash({{ left: leftId, right: rightId }});
      setTimeout(() => {{
        setWrongFlash(null);
        setSelectedLeft(null);
        setSelectedRight(null);
      }}, 500);
    }}
  }}

  function clickLeft(id) {{
    if (matched.has(id)) return;
    setSelectedLeft(id);
    if (selectedRight !== null) tryMatch(id, selectedRight);
  }}
  function clickRight(id) {{
    if (matched.has(id)) return;
    setSelectedRight(id);
    if (selectedLeft !== null) tryMatch(selectedLeft, id);
  }}

  function tileClass(id, side) {{
    const isSel = side === 'L' ? selectedLeft === id : selectedRight === id;
    const isMatched = matched.has(id);
    const isWrong = wrongFlash && (side === 'L' ? wrongFlash.left === id : wrongFlash.right === id);
    if (isMatched) return 'match-item matched';
    if (isWrong) return 'match-item wrong';
    if (isSel) return 'match-item active';
    return 'match-item';
  }}

  const progress = Math.round((matched.size / Math.max(allPairs.length, 1)) * 100);
  return (
    <div className="app">
      <div className="progress"><div className="progress-bar" style={{{{width: progress + '%'}}}} /></div>
      <div style={{{{display: 'flex', justifyContent: 'space-between', marginBottom: 8}}}}>
        <span style={{{{fontSize: 12, color: '#A8A29E'}}}}>Matched {{matched.size}} of {{allPairs.length}}</span>
        <span style={{{{fontSize: 12, color: '#A8A29E'}}}}>{{name}}</span>
      </div>
      <h2 style={{{{marginBottom: 12}}}}>{{data.title || 'Matching Pairs'}}</h2>
      {{data.instructions && <p className="subtitle">{{data.instructions}}</p>}}
      <div style={{{{display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12}}}}>
        <div className="match-col">
          {{leftOrder.map(id => {{
            const p = pairById[id];
            return (
              <div key={{'L' + id}} className={{tileClass(id, 'L')}} onClick={{() => clickLeft(id)}}>
                {{p.leftHtml
                  ? <div dangerouslySetInnerHTML={{{{ __html: p.leftHtml }}}} />
                  : <span>{{p.left}}</span>}}
              </div>
            );
          }})}}
        </div>
        <div className="match-col">
          {{rightOrder.map(id => {{
            const p = pairById[id];
            return (
              <div key={{'R' + id}} className={{tileClass(id, 'R')}} onClick={{() => clickRight(id)}}>
                {{p.rightHtml
                  ? <div dangerouslySetInnerHTML={{{{ __html: p.rightHtml }}}} />
                  : <span>{{p.right}}</span>}}
              </div>
            );
          }})}}
        </div>
      </div>
      <div className="logo">Powered by Lulia AI</div>
    </div>
  );
}}

// ── Number Line renderer — click to place a value ──────────────────────
// Content shape:
//   {{ number_line_config: {{min, max, interval}},
//      questions: [{{question_text, answer: <number>}}, ...] }}
// Student clicks the number line to place each target value. Scored by
// proximity — within 5% of the total range = correct.
function PlayNumberLine({{ data, name, onComplete }}) {{
  const cfg = data.number_line_config || {{ min: 0, max: 10, interval: 1 }};
  const questions = data.questions || [];
  const [current, setCurrent] = useState(0);
  const [placements, setPlacements] = useState({{}}); // {{qNum: value}}
  const [committed, setCommitted] = useState(new Set());
  const svgRef = React.useRef(null);

  const nmin = Number(cfg.min);
  const nmax = Number(cfg.max);
  const range = nmax - nmin;
  const tolerance = range * 0.05;

  // Geometry must match visual_renderer._render_number_line
  const SVG_WIDTH = 460;
  const SVG_HEIGHT = 70;
  const MARGIN_X = 30;
  const LINE_Y = 40;
  const LINE_W = SVG_WIDTH - MARGIN_X * 2;

  function handleClick(e) {{
    if (!svgRef.current) return;
    const q = questions[current];
    if (!q || committed.has(q.question_number)) return;
    const rect = svgRef.current.getBoundingClientRect();
    const xFrac = (e.clientX - rect.left) / rect.width;
    const pxOnSvg = xFrac * SVG_WIDTH;
    const valFromPx = ((pxOnSvg - MARGIN_X) / LINE_W) * range + nmin;
    const clamped = Math.max(nmin, Math.min(nmax, valFromPx));
    setPlacements(prev => ({{ ...prev, [q.question_number]: clamped }}));
  }}

  function xForValue(v) {{
    return MARGIN_X + ((v - nmin) / range) * LINE_W;
  }}

  function confirmAndNext() {{
    const q = questions[current];
    if (!q) return;
    const next = new Set(committed);
    next.add(q.question_number);
    setCommitted(next);
    if (current < questions.length - 1) {{
      setCurrent(c => c + 1);
    }} else {{
      // Score
      let correct = 0;
      questions.forEach(qq => {{
        const placed = placements[qq.question_number];
        if (placed !== undefined && Math.abs(placed - Number(qq.answer)) <= tolerance) correct++;
      }});
      onComplete({{
        correct, total: questions.length,
        percentage: Math.round((correct / Math.max(questions.length, 1)) * 100),
        responses: placements,
      }});
    }}
  }}

  // Build tick marks at each interval
  const ticks = [];
  for (let v = nmin; v <= nmax + 0.0001; v += Number(cfg.interval)) {{
    ticks.push(Math.round(v * 1000) / 1000);
  }}

  const q = questions[current];
  const currentValue = q ? placements[q.question_number] : undefined;
  const progress = ((current + (currentValue !== undefined ? 1 : 0)) / Math.max(questions.length, 1)) * 100;

  return (
    <div className="app">
      <div className="progress"><div className="progress-bar" style={{{{width: progress + '%'}}}} /></div>
      <div style={{{{display: 'flex', justifyContent: 'space-between', marginBottom: 8}}}}>
        <span style={{{{fontSize: 12, color: '#A8A29E'}}}}>Question {{current + 1}} of {{questions.length}}</span>
        <span style={{{{fontSize: 12, color: '#A8A29E'}}}}>{{name}}</span>
      </div>
      <div className="question-card">
        <h2>{{q?.question_text || 'Click to place the value'}}</h2>
        <p style={{{{fontSize: 13, color: '#78716C', marginBottom: 12}}}}>
          Tap the number line below to place your answer.
        </p>
        <svg ref={{svgRef}} viewBox={{`0 0 ${{SVG_WIDTH}} ${{SVG_HEIGHT}}`}} width="100%"
             style={{{{display: 'block', cursor: 'crosshair', userSelect: 'none'}}}}
             onClick={{handleClick}}>
          {{/* Line */}}
          <line x1={{MARGIN_X}} y1={{LINE_Y}} x2={{SVG_WIDTH - MARGIN_X}} y2={{LINE_Y}}
                stroke="#78716C" strokeWidth="2" />
          {{/* Arrows */}}
          <polygon points={{`${{MARGIN_X - 8}},${{LINE_Y}} ${{MARGIN_X}},${{LINE_Y - 6}} ${{MARGIN_X}},${{LINE_Y + 6}}`}} fill="#78716C" />
          <polygon points={{`${{SVG_WIDTH - MARGIN_X + 8}},${{LINE_Y}} ${{SVG_WIDTH - MARGIN_X}},${{LINE_Y - 6}} ${{SVG_WIDTH - MARGIN_X}},${{LINE_Y + 6}}`}} fill="#78716C" />
          {{/* Ticks and labels */}}
          {{ticks.map((v, i) => (
            <g key={{i}}>
              <line x1={{xForValue(v)}} y1={{LINE_Y - 5}} x2={{xForValue(v)}} y2={{LINE_Y + 5}} stroke="#78716C" strokeWidth="1.5" />
              <text x={{xForValue(v)}} y={{LINE_Y + 20}} fontSize="11" textAnchor="middle" fill="#78716C">{{v}}</text>
            </g>
          ))}}
          {{/* Placed marker */}}
          {{currentValue !== undefined && (
            <g>
              <circle cx={{xForValue(currentValue)}} cy={{LINE_Y}} r="8" fill="#F97316" stroke="white" strokeWidth="2" />
              <text x={{xForValue(currentValue)}} y={{LINE_Y - 14}} fontSize="11" textAnchor="middle" fill="#F97316" fontWeight="bold">
                {{Math.round(currentValue * 1000) / 1000}}
              </text>
            </g>
          )}}
        </svg>
      </div>
      <button className="btn-primary" disabled={{currentValue === undefined}} onClick={{confirmAndNext}}>
        {{current < questions.length - 1 ? 'Next' : 'Finish'}}
      </button>
      <div className="logo">Powered by Lulia AI</div>
    </div>
  );
}}

// ── Hotspot Labeling renderer — inline SVG with clickable labeled groups ─
// Content shape (new SVG-based):
//   {{ diagram_svg: {{
//        viewBox: "0 0 800 600",
//        background: "<svg markup for decorative non-click shapes>",
//        parts: [{{id, label, description, color, shape}}],
//     }},
//     questions: [{{question_text: "Click the control center", answer_id: "nucleus"}}] }}
// Each part's `shape` is a single SVG element (ellipse/circle/rect/path).
// We wrap it in a <g> with onClick — the group catches bubbled clicks from
// the inner shape, so hit regions are pixel-perfect by definition (no vision
// annotation required).
function PlayHotspotLabeling({{ data, name, onComplete }}) {{
  const dv = data.diagram_svg || {{}};
  const parts = dv.parts || [];
  const viewBox = dv.viewBox || '0 0 800 600';
  const background = dv.background || '';
  const questions = data.questions || [];
  const partById = React.useMemo(() => {{
    const m = {{}};
    for (const p of parts) m[p.id] = p;
    return m;
  }}, [parts]);

  const [current, setCurrent] = useState(0);
  const [results, setResults] = useState({{}}); // completed after any retries
  const firstChoices = React.useRef({{}});
  const [flash, setFlash] = useState(null); // {{kind, partId}}
  const [hoverId, setHoverId] = useState(null);
  const [showHints, setShowHints] = useState(false); // toggle sidebar labels

  const q = questions[current];
  const answered = q && results[q.question_number];

  function handlePartClick(partId) {{
    if (!q || answered || flash) return;
    // Practice can continue after a miss. The score describes the first response.
    firstChoices.current[q.question_number] ??= partId;
    const correct = partId === q.answer_id;
    setFlash({{ kind: correct ? 'correct' : 'wrong', partId }});
    if (correct) {{
      setResults(r => ({{ ...r, [q.question_number]: 'correct' }}));
      setTimeout(() => {{
        setFlash(null);
        if (current < questions.length - 1) setCurrent(c => c + 1);
        else {{
          const correctCount = questions.filter(item =>
            firstChoices.current[item.question_number] === item.answer_id).length;
          onComplete({{
            correct: correctCount, total: questions.length,
            percentage: Math.round((correctCount / Math.max(questions.length, 1)) * 1000) / 10,
            responses: firstChoices.current,
          }});
        }}
      }}, 800);
    }} else {{
      setTimeout(() => setFlash(null), 700);
    }}
  }}

  const progress = ((current + (answered ? 1 : 0)) / Math.max(questions.length, 1)) * 100;
  const selectedPart = flash ? partById[flash.partId] : (hoverId ? partById[hoverId] : null);

  return (
    <div className="app hs-app" style={{{{maxWidth: 960}}}}>
      <div className="progress"><div className="progress-bar" style={{{{width: progress + '%'}}}} /></div>
      <div style={{{{display: 'flex', justifyContent: 'space-between', gap: 12, color: '#40564d', marginBottom: 10}}}}>
        <span>Question {{current + 1}} of {{questions.length}}</span>
        <span>{{name}}</span>
      </div>
      <div className="question-card">
        <h2 aria-live="polite">{{q?.question_text || 'Click the labeled part'}}</h2>

        <div className="hs-layout">
          {{/* SVG diagram — left side */}}
          <div className="hs-svg-wrap">
            <svg viewBox={{viewBox}} width="100%" style={{{{display: 'block', userSelect: 'none'}}}}>
              {{background && (
                <g dangerouslySetInnerHTML={{{{ __html: background }}}} />
              )}}
              {{parts.map(p => {{
                const isFlashCorrect = flash && flash.kind === 'correct' && flash.partId === p.id;
                const isFlashWrong = flash && flash.kind === 'wrong' && flash.partId === p.id;
                const isHover = hoverId === p.id && !answered;
                const fill = isFlashCorrect ? '#22C55E' : (isFlashWrong ? '#EF4444' : p.color);
                const opacity = answered && results[q?.question_number] === 'correct' && q?.answer_id === p.id ? 0.9 : (isHover ? 0.85 : 0.75);
                return (
                  <g key={{p.id}}
                     role="button" tabIndex={{0}} aria-label={{showHints ? p.label : "Part " + (parts.indexOf(p) + 1)}}
                     onKeyDown={{e => {{ if (e.key === 'Enter' || e.key === ' ') {{ e.preventDefault(); handlePartClick(p.id); }} }}}}
                     onFocus={{() => setHoverId(p.id)}} onBlur={{() => setHoverId(null)}}
                     onClick={{() => handlePartClick(p.id)}}
                     onMouseEnter={{() => setHoverId(p.id)}}
                     onMouseLeave={{() => setHoverId(null)}}
                     style={{{{ cursor: 'pointer', transition: 'opacity 0.2s' }}}}>
                    {{React.createElement(p.geometry.tag, {{
                      ...p.geometry.attrs, fill, opacity,
                      stroke: isHover || isFlashCorrect ? '#103D36' : '#35453e',
                      strokeWidth: isHover || isFlashCorrect ? 5 : 2
                    }})}}
                  </g>
                );
              }})}}
            </svg>
          </div>

          {{/* Sidebar — right side */}}
          <div className="hs-sidebar">
            <div className="hs-info-panel" role="status">
              {{selectedPart ? (
                <>
                  <div className="hs-info-dot" style={{{{background: selectedPart.color}}}} />
                  <div className="hs-info-label">{{flash?.kind === 'correct' || showHints ? selectedPart.label : 'Part ' + (parts.indexOf(selectedPart) + 1)}}</div>
                  {{showHints && selectedPart.description && (
                    <div className="hs-info-desc">{{selectedPart.description}}</div>
                  )}}
                </>
              ) : (
                <div className="hs-info-empty">Select a part on the drawing or in the list. Your first try counts.</div>
              )}}
            </div>
            <div className="hs-list-header">
              <span>Parts</span>
              <button className="hs-hint-btn" onClick={{() => setShowHints(h => !h)}}>
                {{showHints ? 'Hide labels' : 'Show labels'}}
              </button>
            </div>
            <div className="hs-part-list">
              {{parts.map(p => {{
                const done = q?.answer_id === p.id && results[q.question_number] === 'correct';
                return (
                  <button type="button" key={{p.id}} className={{'hs-part-item' + (done ? ' done' : '')}}
                       onMouseEnter={{() => setHoverId(p.id)}}
                       onMouseLeave={{() => setHoverId(null)}}
                       onClick={{() => handlePartClick(p.id)}}>
                    <span className="hs-part-dot" style={{{{background: p.color}}}} />
                    <span className="hs-part-label">
                      {{showHints ? p.label : 'Part ' + (parts.indexOf(p) + 1)}}
                    </span>
                    {{done && <span className="hs-part-check">✓</span>}}
                  </button>
                );
              }})}}
            </div>
          </div>
        </div>

        {{/* Flash banner */}}
        {{flash && (
          <div role="status" className="hs-flash" style={{{{background: flash.kind === 'correct' ? '#146457' : '#A43221'}}}}>
            {{flash.kind === 'correct' ? '✓ Correct!' : 'Try again'}}
          </div>
        )}}
      </div>
      <div className="logo">Powered by Lulia AI</div>
    </div>
  );
}}

// ── Label the Diagram ─────────────────────────────────────────────────────
// A library drawing with numbered callouts and one dropdown of a few choices
// per number (nothing is dragged). Choosing for a number lights it up on the
// drawing, and clicking a number on the drawing opens its dropdown. One check:
// right numbers turn green; wrong ones turn red with the right word beside
// them. The check is what is submitted.
function PlayLabelDiagram({{ data, name, onSubmit, onFinish }}) {{
  const qs = data.questions || [];
  const [picks, setPicks] = useState({{}});
  const [active, setActive] = useState(null);
  const [checked, setChecked] = useState(null);
  const drawRef = React.useRef(null);

  useEffect(() => {{
    const root = drawRef.current;
    if (!root) return;
    root.querySelectorAll('[data-n]').forEach(el => {{
      const n = el.getAttribute('data-n');
      const mark = checked ? checked.marks[n] : undefined;
      el.classList.toggle('is-active', String(active) === n);
      el.classList.toggle('is-right', mark === true);
      el.classList.toggle('is-wrong', mark === false);
    }});
  }}, [active, checked]);

  useEffect(() => {{
    const root = drawRef.current;
    if (!root) return;
    root.querySelectorAll('.diagram-callout').forEach(el => {{
      el.addEventListener('click', () => {{
        const sel = document.getElementById('ld-pick-' + el.getAttribute('data-n'));
        if (sel && !sel.disabled) sel.focus();
      }});
    }});
  }}, []);

  const left = qs.filter(q => !picks[q.question_number]).length;

  function check() {{
    const marks = {{}};
    let correct = 0;
    qs.forEach(q => {{
      const ok = (picks[q.question_number] || '').toLowerCase().trim() === (q.answer || '').toLowerCase().trim();
      marks[q.question_number] = ok;
      if (ok) correct++;
    }});
    const s = {{ correct, total: qs.length, percentage: Math.round(correct / Math.max(qs.length, 1) * 100), responses: picks, marks }};
    setChecked(s);
    setActive(null);
    onSubmit(s);
  }}

  if (!data.diagram_html) return (
    <div className="app">
      <h1>{{data.title}}</h1>
      <p className="subtitle">This drawing could not be shown. Ask your teacher for a new link.</p>
    </div>
  );

  return (
    <div className="app ld-app">
      <div style={{{{display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', gap: 12}}}}>
        <h1>{{data.title}}</h1>
        <span style={{{{fontSize: 12, color: '#A8A29E'}}}}>{{name}}</span>
      </div>
      <p className="subtitle">{{data.instructions}}</p>
      {{checked && (
        <div className={{'ld-score' + (checked.correct === checked.total ? ' all' : '')}}>
          {{checked.correct === checked.total ? 'All right! ' : ''}}{{checked.correct}} of {{checked.total}} right
        </div>
      )}}
      <div className={{'ld-layout' + (data.diagram_wide ? ' wide' : '')}}>
        <div className="ld-drawing" ref={{drawRef}} dangerouslySetInnerHTML={{{{ __html: data.diagram_html }}}} />
        <ol className="ld-list">
          {{qs.map(q => {{
            const n = q.question_number;
            const mark = checked ? checked.marks[n] : null;
            return (
              <li key={{n}}
                  className={{'ld-row' + (mark === true ? ' right' : mark === false ? ' wrong' : '') + (active === n ? ' active' : '')}}
                  onMouseEnter={{() => setActive(n)}} onMouseLeave={{() => setActive(null)}}>
                <span className="ld-num" title={{mark === true ? 'Right' : mark === false ? 'Not right' : undefined}}>{{n}}</span>
                <div className="ld-pick">
                  <select id={{'ld-pick-' + n}} className="ld-select" value={{picks[n] || ''}} disabled={{!!checked}}
                          aria-label={{'Number ' + n}}
                          onFocus={{() => setActive(n)}} onBlur={{() => setActive(null)}}
                          onChange={{e => setPicks(p => ({{ ...p, [n]: e.target.value }}))}}>
                    <option value="" disabled>Choose…</option>
                    {{(q.options || []).map(o => <option key={{o}} value={{o}}>{{o}}</option>)}}
                  </select>
                  {{mark === false && <div className="ld-fix">Answer: <b>{{q.answer}}</b></div>}}
                </div>
              </li>
            );
          }})}}
        </ol>
      </div>
      {{!checked ? (
        <button className="btn-primary" disabled={{left > 0}} onClick={{check}}>
          {{left > 0 ? `Choose ${{left}} more` : 'Check my answers'}}
        </button>
      ) : (
        <button className="btn-primary" onClick={{() => onFinish(checked)}}>Done</button>
      )}}
      <div className="logo">Powered by Lulia AI</div>
    </div>
  );
}}

ReactDOM.createRoot(document.getElementById('root')).render(<App />);
</script>
</body>
</html>"""


def generate_interactive_activity(
    assignment_id: str,
    teacher_id: str,
    interactive_template_id: str = "multiple_choice_quiz",
    class_id: str | None = None,
    max_attempts: int = 3,
    show_answers_after: bool = True,
    time_limit: int | None = None,
    content_override: dict | None = None,
) -> dict:
    """
    Generate and deploy an interactive activity.
    Returns activity_id, access_code, and access_url.

    When content_override is provided, skip the DB assignment lookup and use
    the supplied content directly. Used by the interactive author
    which produces content with diagram_svg in one shot — the assignments
    table has no column for diagram_visual so round-tripping loses it.
    """
    log.info(f"[Interactive] Generating {interactive_template_id} for assignment {assignment_id}")

    if content_override:
        content = content_override
    else:
        # Get assignment content
        conn = get_connection()
        from psycopg2.extras import RealDictCursor
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("SELECT * FROM assignments WHERE assignment_id = %s AND teacher_id = %s",
                    (assignment_id, teacher_id))
        assignment = cur.fetchone()
        cur.close()
        conn.close()

        if not assignment or (class_id and str(assignment.get("class_id")) != str(class_id)):
            return {"error": "Assignment not found"}

        content = {
            "title": assignment["title"],
            "instructions": "",
            "questions": assignment["questions"] if isinstance(assignment["questions"], list) else [],
            "standards": assignment.get("standards_ids", []),
        }
        if interactive_template_id == "label_diagram":
            # From a sheet: its library diagram, its own labels and numbering.
            from src.lms_agents.tools.diagram_activity import DiagramActivityError, content_from_questions
            stored = assignment.get("content_json") if isinstance(assignment.get("content_json"), dict) else {}
            questions = content["questions"] or stored.get("questions") or []
            try:
                content = content_from_questions(assignment["title"], questions)
            except DiagramActivityError as exc:
                return {"error": str(exc)}

    activity_id = str(uuid4())
    access_code = _generate_access_code()
    api_url = os.environ.get("API_URL", "http://localhost:8000")

    if interactive_template_id == "hotspot_labeling":
        try:
            content = _prepare_targets(content)
        except ValueError as exc:
            return {"error": str(exc)}

    # Build the HTML
    html = _build_activity_html(interactive_template_id, content, activity_id, api_url)

    # Deploy to MinIO
    access_url = None
    try:
        bucket = os.environ.get("S3_BUCKET_ACTIVITIES", "lulia-activities")
        key = f"activities/{activity_id}/index.html"
        storage.put_bytes(bucket, key, html.encode(), content_type="text/html")
        # Browser-facing URL MUST use the public endpoint (localhost:9000 in
        # dev, CloudFront/S3 domain in prod). S3_ENDPOINT is the Docker-internal
        # hostname that only boto3 inside the api container can resolve.
        access_url = storage.public_url(bucket, key)
        log.info(f"[Interactive] Deployed to {access_url}")
    except Exception as e:
        log.error(f"[Interactive] Deploy failed: {e}")
        access_url = f"/activities/{activity_id}"

    # Store in DB
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """INSERT INTO interactive_activities
               (activity_id, assignment_id, teacher_id, class_id,
                interactive_template_id, content_json, access_code, access_url,
                max_attempts, time_limit_seconds, show_answers_after, status)
               VALUES (%s, %s::uuid, %s::uuid, %s, %s, %s, %s, %s, %s, %s, %s, 'live')""",
            (activity_id, assignment_id, teacher_id, class_id,
             interactive_template_id, Json(content), access_code, access_url,
             max_attempts, time_limit, show_answers_after),
        )
        conn.commit()
    except Exception as e:
        conn.rollback()
        log.error(f"[Interactive] DB insert failed: {e}")
    finally:
        cur.close()
        conn.close()

    return {
        "activity_id": activity_id,
        "access_code": access_code,
        "access_url": access_url,
        "template": interactive_template_id,
        "question_count": len(content["questions"]),
        "status": "live",
    }


# ---------------------------------------------------------------------------
# Refinement (Pattern C — post-generation chips)
# ---------------------------------------------------------------------------
# Given an existing activity and a refinement instruction, produce a NEW
# activity with the refinement applied. Preserves the original for
# before/after comparison. Uses Claude Sonnet to rewrite content_json.

REFINE_INSTRUCTIONS = {
    "make_harder":         "Increase cognitive demand. Add application or multi-step reasoning, use more precise vocabulary, and make distractors (if any) harder to eliminate.",
    "simpler_vocabulary":  "Use simpler words — aim for 1-2 grade levels below the listed grade. Shorten sentences. Keep the same concept.",
    "trickier_distractors":"Keep the same questions, but replace wrong-answer distractors with common misconceptions students at this grade actually have.",
    "add_visuals":         "Where natural, add structured visual elements (fraction bars, number lines, ten-frames, labeled diagrams) inline with the questions. Use the structured `visual` field, not bracketed text.",
    "different_examples":  "Keep the same topic and difficulty, but swap every specific example for a fresh one. Do not reuse any numbers, names, or wording from the original.",
    "more_items":          "Increase the item count by 50%. Maintain the current difficulty distribution.",
    "fewer_items":         "Reduce to the strongest 60% of items. Drop the weakest — keep the ones that best assess the objective.",
    "more_clues":          "Increase the number of words or clues by 50%. Maintain difficulty.",
    "simpler_clues":       "Rewrite the clues to use simpler vocabulary and shorter phrasing. Keep the same answer words.",
    "picture_clues":       "Where applicable, add a structured visual to each clue so students can answer from a picture as well as the text.",
    "more_pairs":          "Add 50% more pairs, keeping the same pair-type relationship.",
    "visual_cues":         "Add a small structured visual alongside each pair so the relationship is visible, not just readable.",
    "trickier_matches":    "Keep the same topic, but pick pairs where the relationship is less obvious — students must actually think, not just pattern-match.",
    "simpler_pairs":       "Replace pairs with more familiar, high-frequency examples at a grade level below the listed grade.",
    "more_labels":         "Increase the number of hotspots/labels by 50%. Cover more parts of the diagram.",
    "different_diagram":   "Swap the diagram for a different image covering the same concept (e.g. different cell type, different map region).",
}


def refine_activity(
    activity_id: str,
    teacher_id: str,
    instruction_id: str,
    custom_instructions: str | None = None,
) -> dict:
    """
    Produce a refined copy of an existing activity. Creates a NEW activity row
    so the original is preserved for before/after comparison.

    Args:
        activity_id: the activity to refine (source)
        instruction_id: one of the keys in REFINE_INSTRUCTIONS, or "custom"
        custom_instructions: free-form text when instruction_id == "custom"

    Returns: same shape as generate_interactive_activity()
    """
    from psycopg2.extras import RealDictCursor

    instruction_text = REFINE_INSTRUCTIONS.get(instruction_id)
    if instruction_id == "custom":
        instruction_text = (custom_instructions or "").strip()
    if not instruction_text:
        return {"error": f"Unknown refinement instruction: {instruction_id}"}

    # Load existing activity
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        "SELECT * FROM interactive_activities WHERE activity_id = %s AND teacher_id = %s",
        (activity_id, teacher_id),
    )
    original = cur.fetchone()
    cur.close(); conn.close()
    if not original:
        return {"error": "Activity not found"}

    template_id = original["interactive_template_id"]
    if template_id in NOT_REFINABLE:
        return {"error": "This activity is drawn from Lulia's diagram library. Make a new one with different parts instead."}
    original_content = original["content_json"]

    prompt = (
        f"You are refining an interactive {template_id} activity based on teacher feedback.\n\n"
        f"ORIGINAL CONTENT JSON:\n{json.dumps(original_content, indent=2)}\n\n"
        f"TEACHER REFINEMENT REQUEST:\n{instruction_text}\n\n"
        f"Produce the refined content JSON in EXACTLY the same schema as the original. "
        f"Preserve the overall topic and activity type. Only change what the refinement "
        f"request asks you to change. Return ONLY valid JSON — no preamble, no markdown."
    )

    try:
        diagram = template_id == "hotspot_labeling"
        new_content = educational_author.activity(prompt, diagram=diagram)
        if diagram:
            from src.lms_agents.tools.diagram_targets import validate
            new_content = validate(new_content)
    except Exception as e:
        log.error(f"[Refine] OpenAI call failed: {type(e).__name__}")
        return {"error": "This revision could not be verified. The original activity is unchanged."}

    # Deploy refined activity as a NEW row + new HTML upload
    new_activity_id = str(uuid4())
    new_access_code = _generate_access_code()
    api_url = os.environ.get("API_URL", "http://localhost:8000")
    html = _build_activity_html(template_id, new_content, new_activity_id, api_url)

    access_url = None
    try:
        bucket = os.environ.get("S3_BUCKET_ACTIVITIES", "lulia-activities")
        key = f"activities/{new_activity_id}/index.html"
        storage.put_bytes(bucket, key, html.encode(), content_type="text/html")
        access_url = storage.public_url(bucket, key)
    except Exception as e:
        log.error(f"[Refine] Deploy failed: {e}")
        access_url = f"/activities/{new_activity_id}"

    # Insert new row linked back to the original via content_json metadata
    conn = get_connection()
    cur = conn.cursor()
    try:
        new_content["_refined_from"] = activity_id
        new_content["_refinement_instruction"] = instruction_id
        cur.execute(
            """INSERT INTO interactive_activities
               (activity_id, assignment_id, teacher_id, class_id,
                interactive_template_id, content_json, access_code, access_url,
                max_attempts, time_limit_seconds, show_answers_after, status)
               VALUES (%s, %s, %s::uuid, %s, %s, %s, %s, %s, %s, %s, %s, 'live')""",
            (new_activity_id, original["assignment_id"], original["teacher_id"], original["class_id"],
             template_id, Json(new_content), new_access_code, access_url,
             original["max_attempts"], original["time_limit_seconds"], original["show_answers_after"]),
        )
        conn.commit()
    except Exception as e:
        conn.rollback()
        log.error(f"[Refine] DB insert failed: {e}")
        return {"error": f"DB insert failed: {e}"}
    finally:
        cur.close(); conn.close()

    return {
        "activity_id": new_activity_id,
        "access_code": new_access_code,
        "access_url": access_url,
        "template": template_id,
        "refined_from": activity_id,
        "instruction_id": instruction_id,
        "status": "live",
    }


def submit_interactive_response(
    activity_id: str,
    student_name: str,
    responses: dict,
    time_spent: int = 0,
) -> dict:
    """Process and store a student's interactive submission."""
    conn = get_connection()
    from psycopg2.extras import RealDictCursor
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("""SELECT * FROM interactive_activities WHERE activity_id = %s
                   AND status='live' AND (expires_at IS NULL OR expires_at>now())""", (activity_id,))
    activity = cur.fetchone()
    cur.close()

    if not activity:
        conn.close()
        return {"error": "Activity not found"}

    content = activity["content_json"]
    questions = content.get("questions", [])

    # Grade responses
    correct = 0
    max_score = len(questions)
    standards_mastery = {}

    is_target = activity.get("interactive_template_id") == "hotspot_labeling"
    for q in questions:
        qnum = q.get("question_number", 0)
        expected = q.get("answer_id") if is_target else q.get("answer")
        correct_answer = str(expected if expected is not None else "").lower().strip()
        student_resp = (str(responses.get(str(qnum), responses.get(qnum, ""))) or "").lower().strip()

        is_correct = bool(correct_answer) and student_resp == correct_answer
        if is_correct:
            correct += 1

        std = q.get("standard_code", "")
        if std:
            if std not in standards_mastery:
                standards_mastery[std] = {"total": 0, "correct": 0}
            standards_mastery[std]["total"] += 1
            if is_correct:
                standards_mastery[std]["correct"] += 1

    percentage = round(correct / max(max_score, 1) * 100, 1)

    # Store submission
    submission_id = str(uuid4())
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO interactive_submissions
           (submission_id, activity_id, student_name, responses_json,
            score, max_score, percentage, time_spent_seconds, standards_mastery_json)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
        (submission_id, activity_id, student_name, Json(responses),
         correct, max_score, percentage, time_spent, Json(standards_mastery)),
    )
    conn.commit()
    cur.close()
    conn.close()

    return {
        "submission_id": submission_id,
        "score": correct,
        "max_score": max_score,
        "percentage": percentage,
        "time_spent": time_spent,
    }
