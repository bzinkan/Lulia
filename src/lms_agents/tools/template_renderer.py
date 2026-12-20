"""
Template Renderer — fills HTML templates with structured content JSON.

Each template in src/lms_agents/templates/{template_id}/ has:
  - template.html: the base HTML with CSS (used as reference only)
  - config.json: parameters like questions_per_page, layout_type, etc.

The renderer builds complete HTML documents from content data using
Python string formatting. Templates are self-contained (inline CSS,
print-ready, no external dependencies).

Questions may carry a structured `visual` field that the visual_renderer
module converts into inline SVG. This replaces the older pattern of LLMs
embedding bracketed text like "[Image: ten-frame with 5 dots]" in
question_text — see visual_renderer.py for the supported types.

The sheet family (worksheet, exit ticket, quiz, task cards, homework packet,
study guide) shares the Retro Earth band / name bar / question block helpers
below (Phase 34). `packet_day_plan` and `shape_brief` are also used by the
Content Agent and refine prompts so a generated packet and a switched-to
packet have the same shape.
"""
import json
import logging
import math
import os
import re
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

from src.lms_agents.tools.mermaid_renderer import MERMAID_TYPES
from src.lms_agents.tools.visual_renderer import (LABEL_TASK_TYPES, for_answer_key, get_visual_css, grid_floor, is_grid,
                                                  natural_size, render_visual)
from src.lms_agents.tools import sheet_looks as looks
from src.lms_agents.tools import printed_support
from src.lms_agents.tools import unit_references
from src.lms_agents.tools import week_story
from src.lms_agents.tools import subject_themes

log = logging.getLogger(__name__)

TEMPLATES_DIR = Path(__file__).parent.parent / "templates"
THEMES_DIR = TEMPLATES_DIR / "shared_themes"

_current_theme = ContextVar("template_theme", default="retro_earth")


def current_theme() -> str:
    return _current_theme.get()


@contextmanager
def using_theme(theme: str):
    """Set the palette for this render and restore the caller's palette afterward."""
    token = _current_theme.set(theme)
    try:
        yield
    finally:
        _current_theme.reset(token)


def get_template_config(template_id: str) -> dict:
    """Load config.json for a template."""
    config_path = TEMPLATES_DIR / template_id / "config.json"
    if config_path.exists():
        return json.loads(config_path.read_text())
    return {}


THEMES = {
    "modern_clean": {
        "name": "Modern Clean",
        "primary": "#F97316", "primary_light": "#FB923C", "primary_lighter": "#FDBA74",
        "primary_lightest": "#FED7AA", "primary_bg": "#FFF7ED", "primary_dark": "#EA580C",
        "primary_darkest": "#9A3412",
        "heading_font": "'DM Serif Display', serif", "body_font": "'DM Sans', sans-serif",
        "bg": "#FFFFFF", "bg_tint": "#FEF9F2", "text": "#1C1917", "text_secondary": "#78716C",
        "text_muted": "#A8A29E", "border": "#E7E5E4", "border_light": "#F5F5F4",
        "success": "#16A34A", "success_bg": "#DCFCE7",
    },
    "playful_primary": {
        "name": "Playful Primary",
        "primary": "#E11D48", "primary_light": "#FB7185", "primary_lighter": "#FECDD3",
        "primary_lightest": "#FFF1F2", "primary_bg": "#FFF1F2", "primary_dark": "#BE123C",
        "primary_darkest": "#881337",
        "heading_font": "'Fredoka', 'DM Sans', sans-serif", "body_font": "'DM Sans', sans-serif",
        "bg": "#FFFFFF", "bg_tint": "#FFFBEB", "text": "#1C1917", "text_secondary": "#78716C",
        "text_muted": "#A8A29E", "border": "#FECDD3", "border_light": "#FFF1F2",
        "success": "#16A34A", "success_bg": "#DCFCE7",
    },
    "bold_bright": {
        "name": "Bold & Bright",
        "primary": "#7C3AED", "primary_light": "#A78BFA", "primary_lighter": "#C4B5FD",
        "primary_lightest": "#EDE9FE", "primary_bg": "#F5F3FF", "primary_dark": "#6D28D9",
        "primary_darkest": "#4C1D95",
        "heading_font": "'DM Serif Display', serif", "body_font": "'DM Sans', sans-serif",
        "bg": "#FFFFFF", "bg_tint": "#F5F3FF", "text": "#1C1917", "text_secondary": "#6B7280",
        "text_muted": "#9CA3AF", "border": "#C4B5FD", "border_light": "#EDE9FE",
        "success": "#059669", "success_bg": "#D1FAE5",
    },
    "nature_earth": {
        "name": "Nature & Earth",
        "primary": "#059669", "primary_light": "#34D399", "primary_lighter": "#6EE7B7",
        "primary_lightest": "#D1FAE5", "primary_bg": "#ECFDF5", "primary_dark": "#047857",
        "primary_darkest": "#064E3B",
        "heading_font": "'DM Serif Display', serif", "body_font": "'DM Sans', sans-serif",
        "bg": "#FFFFFF", "bg_tint": "#F0FDF4", "text": "#1C1917", "text_secondary": "#6B7280",
        "text_muted": "#9CA3AF", "border": "#6EE7B7", "border_light": "#D1FAE5",
        "success": "#B45309", "success_bg": "#FEF3C7",
    },
    # The app's own palette (dashboard-frontend skill) and the look of the
    # worksheet shelf (Worksheets/_tools/wsgen.py): coral question circles,
    # teal title band, mustard name bar, warm paper. Default since Phase 31.
    "retro_earth": {
        "name": "Retro Earth",
        "primary": "#D86C52", "primary_light": "#E8A0A8", "primary_lighter": "#F0C4B8",
        "primary_lightest": "#F8E3DB", "primary_bg": "#FFF6F1", "primary_dark": "#B8533C",
        "primary_darkest": "#3A322C",
        "heading_font": "'DM Serif Display', Georgia, serif", "body_font": "'Nunito', system-ui, sans-serif",
        "bg": "#FFFCF6", "bg_tint": "#F5EDE0", "text": "#3A322C", "text_secondary": "#6B5E52",
        "text_muted": "#9C8F7C", "border": "#D9CDBA", "border_light": "#EDE4D3",
        "success": "#4E8C96", "success_bg": "#E6F0F1",
        "band": "#4E8C96", "band2": "#DAB04E", "accent2": "#6BA08A",
    },
    # Grade-band looks (tools/sheet_looks.py). Chosen from the sheet's grade, not offered as a theme.
    "cut_paper": {
        "name": "Cut paper (K-2)",
        "primary": "#E0674B", "primary_light": "#EE9A85", "primary_lighter": "#F4C2B5",
        "primary_lightest": "#FBE6E0", "primary_bg": "#FFF6E2", "primary_dark": "#B5512F",
        "primary_darkest": "#3b2a1e",
        "heading_font": "'Baloo 2', sans-serif", "body_font": "'Andika', sans-serif",
        "bg": "#FFFFFF", "bg_tint": "#FFF6E2", "text": "#3b2a1e", "text_secondary": "#6f5d50",
        "text_muted": "#8d7b6c", "border": "#3b2a1e", "border_light": "#e6d9c8",
        "success": "#B5512F", "success_bg": "#FBE6E0",
        "band": "#3b2a1e", "band2": "#E7B53C", "accent2": "#6BA88A",
    },
    "workbook": {
        "name": "Workbook (3-5)",
        "primary": "#2F7F8C", "primary_light": "#6FB1BB", "primary_lighter": "#A9D1D6",
        "primary_lightest": "#DCEDEF", "primary_bg": "#F1F8F9", "primary_dark": "#12414b",
        "primary_darkest": "#12414b",
        "heading_font": "'Lexend', sans-serif", "body_font": "'Lexend', sans-serif",
        "bg": "#FFFFFF", "bg_tint": "#F1F8F9", "text": "#111111", "text_secondary": "#4b5a5d",
        "text_muted": "#6b7a7d", "border": "#A9D1D6", "border_light": "#DCEDEF",
        "success": "#12414b", "success_bg": "#DCEDEF",
        "band": "#2F7F8C", "band2": "#DCEDEF", "accent2": "#2F7F8C",
    },
    "field_notes": {
        "name": "Field notes (7-9)",
        "primary": "#D9622B", "primary_light": "#EBA27F", "primary_lighter": "#F6D3C0",
        "primary_lightest": "#FCEDE4", "primary_bg": "#FFF7F2", "primary_dark": "#9E3F14",
        "primary_darkest": "#151515",
        "heading_font": "'Space Grotesk', sans-serif", "body_font": "'Inter', sans-serif",
        "bg": "#FFFFFF", "bg_tint": "#FFF7F2", "text": "#151515", "text_secondary": "#555555",
        "text_muted": "#777777", "border": "#DADADA", "border_light": "#F0F0F0",
        "success": "#9E3F14", "success_bg": "#FCEDE4",
        "band": "#151515", "band2": "#FCEDE4", "accent2": "#D9622B",
    },
    "academic": {
        "name": "Academic (10-12)",
        "primary": "#1B2A4A", "primary_light": "#5B6B8C", "primary_lighter": "#C9CFDB",
        "primary_lightest": "#EEF0F4", "primary_bg": "#F7F7F5", "primary_dark": "#111B30",
        "primary_darkest": "#111111",
        "heading_font": "'Source Serif 4', Georgia, serif", "body_font": "'Source Serif 4', Georgia, serif",
        "bg": "#FFFFFF", "bg_tint": "#F7F7F5", "text": "#111111", "text_secondary": "#444444",
        "text_muted": "#666666", "border": "#BBBBBB", "border_light": "#DDDDDD",
        "success": "#1B2A4A", "success_bg": "#EEF0F4",
        "band": "#111111", "band2": "#EEF0F4", "accent2": "#1B2A4A",
    },
}


def _base_css(theme: str | None = None) -> str:
    """Shared CSS for all templates with theme support via CSS custom properties."""
    t = THEMES.get(theme or current_theme(), THEMES["modern_clean"])
    css_vars = (
        f"@import url('https://fonts.googleapis.com/css2?family=DM+Serif+Display&family=DM+Sans:wght@400;500;600;700&family=Fredoka:wght@400;500;600&family=Nunito:wght@400;700;800&display=swap');\n"
        f":root {{\n"
        f"  --t-primary: {t['primary']}; --t-primary-light: {t['primary_light']};\n"
        f"  --t-primary-lighter: {t['primary_lighter']}; --t-primary-lightest: {t['primary_lightest']};\n"
        f"  --t-primary-bg: {t['primary_bg']}; --t-primary-dark: {t['primary_dark']};\n"
        f"  --t-primary-darkest: {t['primary_darkest']};\n"
        f"  --t-heading-font: {t['heading_font']}; --t-body-font: {t['body_font']};\n"
        f"  --t-bg: {t['bg']}; --t-bg-tint: {t['bg_tint']};\n"
        f"  --t-text: {t['text']}; --t-text-secondary: {t['text_secondary']};\n"
        f"  --t-text-muted: {t['text_muted']}; --t-border: {t['border']};\n"
        f"  --t-border-light: {t['border_light']};\n"
        f"  --t-success: {t['success']}; --t-success-bg: {t['success_bg']};\n"
        f"  --t-band: {t.get('band', t['primary'])}; --t-band2: {t.get('band2', t['primary_lightest'])};\n"
        f"  --t-accent2: {t.get('accent2', t['primary_light'])};\n"
        f"}}\n"
    )
    return """
    <style>
      """ + css_vars + """
      * { margin: 0; padding: 0; box-sizing: border-box; }
      body {
        font-family: var(--t-body-font);
        font-size: 14px;
        color: var(--t-text);
        line-height: 1.6;
        background: var(--t-bg);
      }
      .page {
        --pad-y: 0.6in; --pad-x: 0.7in;
        width: 8.5in;
        min-height: 11in;
        padding: var(--pad-y) var(--pad-x);
        margin: 0 auto;
        position: relative;
      }
      h1, h2, h3 { font-family: var(--t-heading-font); }
      h1 { font-size: 22px; margin-bottom: 4px; }
      h2 { font-size: 16px; margin-bottom: 8px; color: var(--t-primary-darkest); }
      h3 { font-size: 13px; margin-bottom: 4px; }
      .header {
        display: flex;
        justify-content: space-between;
        align-items: flex-start;
        border-bottom: 2px solid var(--t-primary);
        padding-bottom: 10px;
        margin-bottom: 16px;
      }
      .header-left h1 { color: var(--t-text); }
      .header-left .subtitle { font-size: 12px; color: var(--t-text-secondary); margin-top: 2px; }
      .header-right {
        text-align: right;
        font-size: 12px;
        color: var(--t-text-secondary);
      }
      .header-right .field-line {
        display: flex;
        align-items: center;
        gap: 4px;
        margin-bottom: 4px;
        justify-content: flex-end;
      }
      .header-right .field-label { font-weight: 600; color: var(--t-primary-darkest); font-size: 11px; }
      .header-right .field-blank {
        border-bottom: 1px solid var(--t-border);
        width: 140px;
        display: inline-block;
        height: 18px;
      }
      .standards-bar {
        display: flex;
        flex-wrap: wrap;
        gap: 6px;
        margin-bottom: 14px;
      }
      .standard-badge {
        font-size: 10px;
        padding: 2px 8px;
        border-radius: 4px;
        background: var(--t-primary-bg);
        color: var(--t-primary-darkest);
        border: 1px solid var(--t-primary-lighter);
        font-weight: 500;
      }
      .instructions {
        background: var(--t-primary-bg);
        border-left: 3px solid var(--t-primary);
        padding: 8px 12px;
        font-size: max(12px, var(--accommodation-font-min, 0pt));
        color: var(--t-primary-darkest);
        margin-bottom: 16px;
        border-radius: 0 8px 8px 0;
      }
      .scaffold {
        border: 1px solid var(--t-primary-lighter);
        border-radius: 8px;
        padding: 10px 12px;
        margin-bottom: 14px;
        font-size: 12px;
        page-break-inside: avoid;
      }
      .scaffold-title {
        font-weight: 700;
        color: var(--t-primary-darkest);
        margin-bottom: 6px;
      }
      .scaffold ol, .scaffold ul { margin: 4px 0 0 18px; padding: 0; }
      .scaffold li { margin-bottom: 3px; }
      .scaffold .vocab-term { font-weight: 700; }
      .scaffold .scaffold-answer { margin-top: 6px; font-weight: 600; }
      .question {
        margin-bottom: 14px;
        page-break-inside: avoid;
      }
      .question-number {
        font-weight: 700;
        color: var(--t-primary);
        margin-right: 6px;
      }
      .question-text { font-size: max(13px, var(--accommodation-font-min, 0pt)); color: var(--t-text); }
      .answer-line {
        border-bottom: 1px solid var(--t-border);
        height: 24px;
        margin-top: 6px;
        margin-left: 20px;
      }
      .answer-lines-multi {
        margin-top: 6px;
        margin-left: 20px;
      }
      .answer-lines-multi .line {
        border-bottom: 1px solid var(--t-border);
        height: 22px;
      }
      .mc-options {
        margin-top: 4px;
        margin-left: 20px;
        font-size: 13px;
      }
      .mc-options .option { margin-bottom: 2px; }
      .mc-options .option-letter { font-weight: 600; color: var(--t-primary-darkest); margin-right: 8px; }
      .word-bank {
        border: 1px solid var(--t-border);
        border-radius: 10px;
        padding: 10px 14px;
        margin-bottom: 16px;
        background: var(--t-bg-tint);
      }
      .word-bank-title { font-size: 11px; font-weight: 600; color: var(--t-primary-darkest); margin-bottom: 6px; text-transform: uppercase; letter-spacing: 1px; }
      .word-bank-words { display: flex; flex-wrap: wrap; gap: 8px; }
      .word-bank-word { font-size: 13px; color: var(--t-text); padding: 2px 10px; background: white; border-radius: 6px; border: 1px solid var(--t-primary-lighter); }
      .q-section { break-inside: avoid; page-break-inside: avoid; }
      .q-section-head { font-size: 14px; font-weight: 800; color: var(--t-primary-darkest); margin: 14px 0 4px;
        padding-bottom: 3px; border-bottom: 2px solid var(--t-primary-lighter); }
      .difficulty-badge {
        display: inline-block;
        font-size: 9px;
        padding: 1px 6px;
        border-radius: 4px;
        font-weight: 600;
        margin-left: 6px;
        text-transform: uppercase;
      }
      .diff-easy { background: #DCFCE7; color: #16A34A; }
      .diff-medium { background: #FEF3C7; color: #D97706; }
      .diff-hard { background: #FEF2F2; color: #EF4444; }
      .points { font-size: 10px; color: var(--t-text-muted); float: right; }
      .answer-key-answer { color: var(--t-success); font-weight: 600; }
      .footer {
        position: absolute;
        bottom: 0.4in;
        left: 0.7in;
        right: 0.7in;
        text-align: center;
        font-size: 9px;
        color: var(--t-text-muted);
        border-top: 1px solid var(--t-border-light);
        padding-top: 6px;
      }
      /* Sheet look (render_worksheet): the shelf's band + name bar + coral
         question circles, scoped to .sheet so other templates are untouched. */
      body.sheet-body { background: var(--t-bg-tint); padding: 18px 0; }
      .page.sheet { background: var(--t-bg); border-radius: 14px; overflow: hidden;
        box-shadow: 0 6px 26px rgba(58,50,44,.14); font-size: 15px; }
      .sheet-band { background: var(--t-band); color: #fff;
        margin: calc(-1 * var(--pad-y)) calc(-1 * var(--pad-x)) 0;
        padding: 18px var(--pad-x) 16px; }
      .sheet-band .kicker { font-size: 11px; letter-spacing: .16em; text-transform: uppercase;
        opacity: .92; font-weight: 800; margin: 0 0 4px; }
      .sheet-band h1 { color: #fff; font-weight: 400; font-size: 27px; line-height: 1.05; margin: 0 0 8px; }
      .sheet-band .meta { display: flex; flex-wrap: wrap; gap: 6px 10px; font-size: 12px; font-weight: 700; }
      .sheet-band .chip { background: rgba(255,255,255,.22); padding: 3px 10px; border-radius: 20px; }
      .sheet-namebar { display: flex; gap: 26px; margin: 0 calc(-1 * var(--pad-x)) 18px;
        padding: 11px var(--pad-x); background: var(--t-band2); color: var(--t-primary-darkest);
        font-weight: 800; font-size: 14px; }
      .sheet-namebar .fill { flex: 1; border-bottom: 2px dotted currentColor; min-width: 80px; }
      .sheet .instructions { background: #fff; border-left: 5px solid var(--t-primary); border-radius: 6px;
        padding: 11px 16px; font-size: max(14.5px, var(--accommodation-font-min, 0pt)); color: var(--t-text); margin-bottom: 18px; }
      .sheet .question { margin: 0 0 10px; padding: 0 0 10px; border-bottom: 1px dashed var(--t-border); }
      .sheet .question:last-of-type { border-bottom: none; }
      .sheet .qnum { display: inline-flex; align-items: center; justify-content: center;
        width: 29px; height: 29px; border-radius: 50%; background: var(--t-primary); color: #fff;
        font-weight: 800; font-size: 15px; margin-right: 9px; vertical-align: middle; }
      .sheet .question-text { font-size: max(14.5px, var(--accommodation-font-min, 0pt)); font-weight: 700; }
      .sheet .answer-line { height: 30px; border-bottom: 2px solid var(--t-border); margin: 10px 0 0 38px; }
      .sheet .question-visual { margin: 6px 0 6px 38px; padding: 2px 0; }
      .sheet .word-bank { background: #fff; border: 2px solid var(--t-accent2); border-radius: 12px; }
      .sheet .word-bank-word { border: 2px solid var(--t-accent2); border-radius: 10px; font-weight: 800; }
      .sheet .scaffold { background: #fff; border: 2px solid var(--t-border); border-radius: 12px; font-size: 13.5px; }
      .sheet .scaffold-title { font-family: var(--t-heading-font); font-weight: 400; font-size: 17px; color: var(--t-band); }
      .sheet .answer-key-answer { color: var(--t-primary-dark); }
      .sheet .footer { position: static; margin-top: 18px; text-align: left; font-weight: 700; }
      /* Sheet family (Phase 34): exit ticket, quiz, task cards, packet, study guide. */
      .sheet-band.slim { margin-top: 0; padding: 12px var(--pad-x) 10px; }
      .sheet-band.slim h1 { font-size: 21px; margin-bottom: 4px; }
      .sheet-band.slim .meta { font-size: 11px; }
      .sheet-namebar.slim { padding: 7px var(--pad-x); font-size: 12.5px; margin-bottom: 12px; }
      /* Two tickets per page as two cards: the band keeps inside the card (no bleed,
         nothing clipped) and a ticket never splits across pages. */
      .sheet .half-page { min-height: 4.2in; max-height: none; overflow: visible; }
      .sheet .ticket { break-inside: avoid; page-break-inside: avoid; }
      .sheet .ticket .sheet-band.slim { margin: 0; padding: 9px 16px 8px; border-radius: 12px 12px 0 0; }
      .sheet .ticket .sheet-band.slim h1 { font-size: 19px; margin-bottom: 3px; }
      .sheet .ticket .sheet-band.slim .meta { font-size: 10px; }
      .sheet .ticket .sheet-band.slim .chip { padding: 1px 8px; }
      .sheet .ticket .sheet-namebar.slim { margin: 0 0 8px; padding: 5px 16px; font-size: 12px; }
      .sheet .ticket .instructions { padding: 6px 12px; font-size: max(12.5px, var(--accommodation-font-min, 0pt)); margin-bottom: 8px; }
      .sheet .ticket .question { margin: 0 0 6px; padding: 0 0 6px; }
      .sheet .ticket .keep > .footer { margin-top: 4px; padding-top: 2px; }
      .sheet .ticket .question-text { font-size: max(13.5px, var(--accommodation-font-min, 0pt)); }
      .sheet .ticket .qnum { width: 25px; height: 25px; font-size: 13px; }
      .sheet .ticket .answer-line { height: 22px; margin-top: 6px; }
      /* One ticket to a page the teacher asked for (Phase 182): the page's spare room goes over each answer line. */
      .sheet .ticket .once .question > .answer-line { height: calc(22px + var(--ticket-room, 0in)); }
      /* A drawing prints at its own size, as in the Word copy (Phase 183). Only two tickets that share a page, with
         the cut line between them, draw theirs at 60%: a coded copy keeps one ticket and no cut line
         (`sheet_codes.one_ticket`), and a ticket with a coordinate grid never prints twice (`ticket_fits_twice`). */
      .sheet .ticket .question-visual { margin: 2px 0 4px 38px; padding: 0; }
      .sheet .ticket:has(+ .sheet-cut) .question-visual, .sheet .sheet-cut + .ticket .question-visual { zoom: .6; }
      .sheet .sheet-cut { border-top: 2px dashed var(--t-border); margin: 14px 0 16px; }
      .sheet .answer-lines-multi { margin: 10px 0 0 38px; }
      .sheet .answer-lines-multi .line { height: 28px; border-bottom: 2px solid var(--t-border); }
      .sheet .key-answer { margin: 6px 0 0 38px; font-size: 14px; }
      .sheet .key-why { color: var(--t-text-secondary); font-weight: 400; }
      .sheet .pts { float: right; font-size: 11.5px; font-weight: 800; color: var(--t-text-muted); margin-top: 6px; }
      .sheet .scorebox { margin-left: auto; display: inline-flex; align-items: center; gap: 8px;
        background: #fff; border: 2px solid var(--t-primary-darkest); border-radius: 10px; padding: 2px 12px; font-weight: 800; }
      .sheet .scorebox .blank { display: inline-block; width: 44px; border-bottom: 2px solid var(--t-text); height: 16px; }
      .sheet .section-total { text-align: right; font-size: 12px; font-weight: 800; color: var(--t-text-muted); margin: 4px 0 16px; }
      .sheet .section-total.grand { font-size: 14px; color: var(--t-text); border-top: 2px solid var(--t-border); padding-top: 8px; }
      .sheet .day-head { display: flex; align-items: flex-start; gap: 14px; margin: 0 0 14px; padding: 10px 14px;
        background: var(--t-primary-bg); border-left: 5px solid var(--t-accent2); border-radius: 6px; break-inside: avoid; }
      .sheet .day-head .day-name { font-family: var(--t-heading-font); font-size: 20px; line-height: 1.1; color: var(--t-band); white-space: nowrap; }
      .sheet .day-head .day-focus { font-size: 12.5px; color: var(--t-text-secondary); line-height: 1.45; }
      .sheet .day-head .focus-item { margin: 1px 0; }
      .sheet .code { display: inline-block; font-weight: 800; color: var(--t-primary-darkest); background: #fff;
        border: 1px solid var(--t-border); border-radius: 6px; padding: 0 6px; margin-right: 6px; font-size: 11px; }
      .sheet .week { margin: 0 0 14px; }
      .sheet .week-title { font-family: var(--t-heading-font); font-size: 17px; color: var(--t-band); margin: 0 0 4px; }
      .sheet .week-row { display: flex; gap: 12px; padding: 5px 0; border-bottom: 1px dashed var(--t-border);
        font-size: 12.5px; align-items: baseline; }
      .sheet .week-day { width: 112px; flex: none; font-weight: 800; color: var(--t-primary-darkest); }
      .sheet .week-focus { flex: 1; color: var(--t-text-secondary); line-height: 1.45; }
      .sheet .week-focus .focus-item { margin: 1px 0; }
      .sheet .week-count { font-size: 11px; color: var(--t-text-muted); font-weight: 800; margin-left: 4px; }
      .sheet .standards-list .focus-item { margin: 3px 0; font-size: 12.5px; color: var(--t-text-secondary); }
      .sheet .packet-note { font-size: 12.5px; color: var(--t-text-secondary); margin: -6px 0 14px; }
      .sheet .sign-block { margin-top: 14px; padding-top: 10px; border-top: 2px solid var(--t-border); display: flex; gap: 18px;
        align-items: flex-end; font-weight: 800; font-size: 13px; break-inside: avoid; }
      .sheet .sign-block .fill, .sheet .sign-note .fill { flex: 1; display: inline-block; border-bottom: 2px solid var(--t-text); min-width: 120px; height: 16px; }
      .sheet .sign-note { display: flex; gap: 10px; margin-top: 8px; font-size: 12px; font-weight: 800; color: var(--t-text-secondary); }
      .sheet .study-section { margin: 0 0 20px; }
      .sheet .study-box { background: #fff; border: 2px solid var(--t-border); border-radius: 12px; padding: 10px 14px; margin: 0 0 12px;
        font-size: 13.5px; break-inside: avoid; }
      .sheet .study-box .box-title { font-family: var(--t-heading-font); font-size: 16px; color: var(--t-band); margin-bottom: 4px; }
      .sheet .study-box ol, .sheet .study-box ul { margin: 4px 0 0 18px; }
      .sheet .study-box li { margin-bottom: 3px; }
      .sheet .study-box .vocab-term { font-weight: 800; }
      .sheet .study-box .scaffold-answer { margin-top: 6px; font-weight: 800; color: var(--t-primary-dark); }
      .sheet .try-label { font-family: var(--t-heading-font); font-size: 16px; color: var(--t-primary); margin: 4px 0 8px; }
      .sheet .card.task-card { border: 2px solid var(--t-border); border-radius: 14px; padding: 14px 40px 12px 14px; background: #fff; }
      .sheet .card.task-card .qnum { position: absolute; top: 10px; right: 10px; margin: 0; }
      .sheet .card.task-card .answer-line { margin-left: 0; height: 26px; }
      .sheet .card.task-card .key-answer { margin-left: 0; }
      .sheet .card-grid-6 + .keep { margin-top: 12px; }
      .sheet .card-grid-6.cut-six + .keep { margin-top: 14px; }
      .sheet .card-grid.cut-six { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
      .page.sheet .card-grid.cut-six .card.task-card { min-height: 2.14in; padding: 19px 46px 14px 16px;
          display: flex; flex-direction: column; overflow-wrap: anywhere; border-style: dashed; }
      .page.sheet .card-grid.cut-six .task-card .question-text { font-size: max(11.5pt, var(--accommodation-font-min, 0pt)); line-height: 1.43; }
      .page.sheet .card-grid.cut-six .task-card .answer-line { margin-top: auto; height: 25px; flex-shrink: 0; }
      .sheet .rec-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 10px 22px; }
      .sheet .rec-box { display: flex; align-items: flex-end; gap: 8px; }
      .sheet .rec-box .fill { flex: 1; border-bottom: 2px solid var(--t-border); height: 26px; }
      .sheet .rec-grid.roomy { gap: 16px; }
      .sheet .rec-grid.roomy .rec-box { break-inside: avoid; align-items: flex-start; border: 1px solid #9baea6;
          border-radius: 9px; padding: 13px; min-height: 1.69in; }
      .sheet .rec-grid.roomy .fill { align-self: flex-end; border-color: #667a70; height: 36px; border-top: 1px solid #82958d; }
      .sheet .rec-grid.roomy .qnum { flex-shrink: 0; }
      /* Packet nights: questions as a 2-column grid of work boxes that fill the
         page, so a night with four visuals still prints on one page. */
      .sheet.packet-page .sheet-band { padding: 12px var(--pad-x) 11px; }
      .sheet.packet-page .sheet-band h1 { font-size: 23px; margin-bottom: 6px; }
      .sheet.packet-page .day-head { margin-bottom: 10px; padding: 8px 12px; }
      .sheet.packet-page .instructions { margin-bottom: 12px; padding: 9px 14px; }
      .sheet .packet-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin: 0 0 10px; }
      .sheet .packet-grid.one { grid-template-columns: 1fr; }
      .sheet .packet-grid .question { display: flex; flex-direction: column; margin: 0; padding: 10px 12px 12px;
        border: 2px solid var(--t-border); border-radius: 12px; background: #fff; min-height: 2.45in; break-inside: avoid; }
      .sheet .packet-grid .question-text { font-size: max(14px, var(--accommodation-font-min, 0pt)); }
      .sheet .packet-grid .question-visual { margin: 8px 0 4px; padding: 2px 0; align-self: center; max-width: 100%; }
      .sheet .packet-grid .question-visual svg { max-width: 100%; max-height: 2.1in; width: auto; height: auto; }
      /* The last night also carries the self-check and the signature. */
      .sheet.packet-page.last-night .packet-grid .question { min-height: 1.7in; }
      /* The cover in two columns (week and standards, then the helps), so it is one page. */
      .sheet .cover-cols { column-count: 2; column-gap: 24px; margin: 0 0 6px; }
      .sheet .cover-cols > * { break-inside: avoid; page-break-inside: avoid; }
      .sheet .cover-cols .week-day { width: 96px; }
      .sheet .cover-cols .scaffold { overflow-wrap: anywhere; }
      .sheet .cover-cols .example-data { border-collapse: collapse; width: 100%; margin: 6px 0; }
      .sheet .cover-cols .example-data th, .sheet .cover-cols .example-data td {
        padding: 4px; border: 1px solid var(--t-text-secondary); text-align: center; font-size: inherit; }
      .sheet.packet-key .day-head { break-after: avoid; margin-bottom: 5px; padding: 6px 10px; }
      .sheet.packet-key .section-total { margin: 2px 0 8px; }
      .sheet.packet-key .section-total.grand { padding-top: 5px; }
      .sheet.packet-key .footer { margin-top: 8px; }
      .sheet.packet-page .footer { margin-top: 8px; padding-top: 4px; }
      .sheet.packet-page .keep > .packet-grid { margin-bottom: 6px; }
      /* An odd night's last question spans both columns, picture beside the words. */
      .sheet .packet-grid .question.wide { grid-column: 1 / -1; display: grid; grid-template-columns: minmax(0, 1fr) auto;
        column-gap: 20px; min-height: 1.9in; }
      .sheet .packet-grid .question.wide > .question-visual { grid-column: 2; grid-row: 1 / span 2; align-self: center;
        margin: 0; max-width: 3.4in; }
      .sheet .packet-grid .question.wide > .answer-line { grid-column: 1; grid-row: 2; align-self: end; margin: 18px 0 0; }
      /* The closing cell of the last night (self-check, signature, teacher note). */
      .sheet .packet-grid .closing-cell .scaffold { border: none; padding: 0; margin: 0 0 auto; background: none; }
      .sheet .packet-grid .closing-cell .sign-block { flex-wrap: wrap; row-gap: 18px; margin-top: 14px; }
      .sheet .packet-grid .closing-cell .fill { min-width: 90px; }
      .sheet .packet-grid .answer-line { margin: auto 0 0; height: 26px; }
      /* Reading passage and the claim / evidence / reasoning frame (Phase 4). */
      .sheet .passage.reading { background: #fff; border: 2px solid var(--t-border); border-radius: 12px; padding: 14px 18px;
        margin: 0 0 16px; font-size: max(14px, var(--accommodation-font-min, 0pt)); line-height: 1.7; }
      .sheet .passage-title { font-family: var(--t-heading-font); font-size: 18px; color: var(--t-band); margin-bottom: 8px; }
      .sheet .passage.reading p { margin: 0 0 8px; }
      .sheet .pnum { display: inline-flex; align-items: center; justify-content: center; width: 20px; height: 20px; border-radius: 50%;
        background: var(--t-primary-lightest); color: var(--t-primary-dark); font-size: 11px; font-weight: 800; margin-right: 8px; vertical-align: middle; }
      .sheet .passage-source { font-size: 11.5px; color: var(--t-text-muted); text-align: right; margin-top: 4px; }
      .sheet .cer-question { font-weight: 700; margin-bottom: 8px; }
      .sheet .cer-row { display: flex; gap: 12px; margin: 8px 0; }
      .sheet .cer-label { width: 92px; flex: none; font-weight: 800; color: var(--t-primary-darkest); }
      .sheet .cer-body { flex: 1; }
      .sheet .cer-starter { font-style: italic; color: var(--t-text-secondary); }
      .sheet .cer .answer-lines-multi { margin: 6px 0 0; }
      .sheet .cer-exemplar { margin-top: 8px; padding-top: 8px; border-top: 1px dashed var(--t-border); }
      /* Page breaks: a heading stays with what it introduces. The last question,
         the self-check and the footer print as one block (`_keep`), so a sheet
         never ends on a page that holds only its footer. */
      .sheet .scaffold-title, .sheet .passage-title, .sheet .try-label, .sheet .day-head,
      .sheet .week-title, .sheet .box-title { break-after: avoid; page-break-after: avoid; }
      .sheet .keep { break-inside: avoid; page-break-inside: avoid; }
      /* Compact sheets (short stems, small pictures): questions two across, a row
         at a time, so a page breaks between rows and never through one. */
      .sheet .q-row { display: flex; gap: 26px; align-items: stretch; break-inside: avoid; page-break-inside: avoid; }
      .sheet .q-row > .question { flex: 0 0 calc(50% - 13px); min-width: 0; border-bottom: 1px dashed var(--t-border); }
      .sheet .q-row .question-visual { margin-left: 0; max-width: 100%; }
      .sheet .q-row .question-visual svg { max-width: 100%; height: auto; }
      .sheet .q-row .answer-line { margin-left: 0; }
      .page.sheet.multi + .page.sheet.multi { margin-top: 18px; }
      @media print {
        .page.sheet.multi { min-height: 0; page-break-after: always; break-after: page; }
        .page.sheet.multi:last-child { page-break-after: auto; break-after: auto; }
        .page.sheet.multi + .page.sheet.multi { margin-top: 0; }
      }
      /* Print */
      @media print {
        body { background: white; }
        body.sheet-body { padding: 0; }
        .page { --pad-y: 0.5in; --pad-x: 0.6in; padding: var(--pad-y) var(--pad-x); margin: 0; box-shadow: none; border-radius: 0; }
        .no-print { display: none; }
        @page { margin: 0; size: letter; }
      }
      /* Card grid */
      .card-grid {
        display: grid;
        gap: 12px;
      }
      .card-grid-6 { grid-template-columns: repeat(2, 1fr); }
      .card-grid-8 { grid-template-columns: repeat(2, 1fr); }
      .card {
        border: 1px solid var(--t-border);
        border-radius: 12px;
        padding: 14px;
        page-break-inside: avoid;
        position: relative;
      }
      .card-number {
        position: absolute;
        top: 8px;
        right: 10px;
        font-size: 10px;
        font-weight: 700;
        color: var(--t-primary);
        background: var(--t-primary-bg);
        border-radius: 50%;
        width: 22px;
        height: 22px;
        display: flex;
        align-items: center;
        justify-content: center;
      }
      .cut-line {
        border-top: 1px dashed #D6D3D1;
        margin: 8px 0;
      }
      /* Bingo */
      .bingo-grid {
        display: grid;
        grid-template-columns: repeat(5, 1fr);
        border: 2px solid var(--t-primary);
        border-radius: 10px;
        overflow: hidden;
      }
      .bingo-cell {
        border: 1px solid var(--t-border);
        padding: 10px 4px;
        text-align: center;
        font-size: 11px;
        min-height: 60px;
        display: flex;
        align-items: center;
        justify-content: center;
      }
      .bingo-header {
        background: var(--t-primary);
        color: white;
        font-family: var(--t-heading-font);
        font-size: 18px;
        font-weight: 700;
        padding: 8px;
      }
      .bingo-free {
        background: var(--t-primary-bg);
        font-weight: 700;
        color: var(--t-primary);
        font-size: 14px;
      }
      /* Passage */
      .passage {
        background: var(--t-bg-tint);
        border: 1px solid var(--t-border);
        border-radius: 10px;
        padding: 16px;
        margin-bottom: 16px;
        font-size: 13px;
        line-height: 1.8;
      }
      .passage .line-number {
        display: inline-block;
        width: 24px;
        text-align: right;
        margin-right: 10px;
        color: var(--t-text-muted);
        font-size: 10px;
        user-select: none;
      }
      .vocab-sidebar {
        background: #FFF7ED;
        border-radius: 10px;
        padding: 12px;
        font-size: 12px;
      }
      .vocab-sidebar .vocab-word { font-weight: 600; color: var(--t-primary-darkest); }
      .vocab-sidebar .vocab-def { color: var(--t-text-secondary); margin-left: 4px; }
      /* Two-column for reading comp */
      .two-col { display: grid; grid-template-columns: 1fr 200px; gap: 16px; }
      /* Half-page */
      .half-page { min-height: 5.25in; max-height: 5.5in; overflow: hidden; }
      .half-divider { border-top: 2px dashed var(--t-border); margin: 8px 0; }
      /* Graphic organizer */
      .go-venn { display: flex; justify-content: center; gap: 0; margin: 20px 0; }
      .go-circle {
        width: 200px;
        height: 200px;
        border-radius: 50%;
        border: 2px solid #F97316;
        display: flex;
        align-items: center;
        justify-content: center;
        padding: 20px;
        font-size: 11px;
        text-align: center;
      }
      .go-circle:nth-child(2) { margin-left: -40px; }
      .go-tchart {
        display: grid;
        grid-template-columns: 1fr 1fr;
        border: 2px solid var(--t-primary);
        border-radius: 10px;
        overflow: hidden;
      }
      .go-tchart-header {
        background: var(--t-primary-bg);
        padding: 8px;
        font-weight: 600;
        text-align: center;
        border-bottom: 2px solid var(--t-primary);
        font-family: var(--t-heading-font);
      }
      .go-tchart-cell {
        padding: 12px;
        min-height: 200px;
        border-right: 1px solid #E7E5E4;
      }
      .go-kwl {
        display: grid;
        grid-template-columns: 1fr 1fr 1fr;
        border: 2px solid var(--t-primary);
        border-radius: 10px;
        overflow: hidden;
      }
      .study-topic {
        background: #FFF7ED;
        border-radius: 10px;
        padding: 12px;
        margin-bottom: 12px;
      }
      .study-vocab { font-weight: 600; color: var(--t-primary); }
      .study-example {
        background: var(--t-bg-tint);
        border-left: 3px solid var(--t-primary-lighter);
        padding: 8px 12px;
        margin: 8px 0;
        font-size: 12px;
        border-radius: 0 8px 8px 0;
      }
      """ + get_visual_css() + """
    </style>
"""


# Print rules for the sheet family only (worksheet, exit ticket, quiz, task
# cards, packet, study guide); the other templates keep `_base_css` as it is.
# Paper gets a margin on every page: with `@page { margin: 0 }` only the first
# page had one (the padding of `.page`), and the first line of page two sat
# 0.07in from the paper's edge. The band sits inside the margins, since no
# printer prints to the edge, and the page is white: the cream is for screens.
_SHEET_PRINT_CSS = """
    <style>
      @media print {
        @page { size: letter; margin: 0.45in 0.5in; }
        html, body.sheet-body { background: #fff; padding: 0; }
        .page.sheet { --pad-x: 18px; --pad-y: 0px; width: auto; min-height: 0; padding: 0;
          background: #fff; border-radius: 0; box-shadow: none; overflow: visible; }
        .page.sheet > .sheet-band { margin: 0; border-radius: 12px 12px 0 0; }
        .page.sheet > .sheet-namebar { margin-left: 0; margin-right: 0; }
      }
    </style>
"""

# Visuals that still read at half the page width (questions two across).
_NARROW_VISUALS = {
    "picture_choice", "counting_objects", "ten_frame", "number_bond", "array", "equation_box",
    "base_ten_blocks", "fraction_circle", "fraction_bar", "bar_model", "number_line", "area_model",
    "hundredths_grid", "letter_box", "polygon", "angle",
}
# Visuals as wide as what they hold (one clock or three, three shapes or six,
# one picture or a row of them):
# two across only when the drawing itself is narrow enough to stay readable in
# a cell about 345 px wide. `visual_renderer.natural_width` measures the
# drawing; a renderer without it cannot draw these, and they keep the full width.
_MEASURED_VISUALS = {"clock", "shapes", "pictures"}
HALF_WIDTH_PX = 430
TWO_COLUMN_MIN_QUESTIONS = 6
TWO_COLUMN_MAX_STEM = 90
# A drawing a teacher asked to be bigger (`visual.size`, Phase 161). It never changes whether a sheet prints two
# across: on such a sheet a drawing wider than a cell holds takes a row of its own, and the rest stay in pairs.
ROW_CELL_PX = 310
# The first question of a sheet sits under the header and whatever prints before the questions (a worked example,
# a word bank). A full-size drawing there is taller than the room left on page one, so the question would start on
# page two and page one would be a header and a box. In print only, that one drawing is held to the height that is
# left (`first_drawing_cap`, an <svg> keeps its shape under a max-height, as in a packet's boxes); on screen, and on
# every other question, it is the size asked for. The room is worked out from the words, never measured: a Letter
# page less the tallest header and name bar, the directions, each box by its lines, and the question's own stem and
# answer line. (A flex column that lets the drawing shrink was tried first: Chromium does not shrink it across a
# page break, and the drawing printed over the next question.)
PAGE_PX = 970                   # a Letter page inside its print margins
HEADER_PX = 170                 # the tallest look's header and name bar, with a title of two lines
LINE_PX, LINE_CHARS = 21, 88    # a line of sheet text, and how many letters it holds
BOX_PX = 120                    # a box's padding, title gap and margins, as the tallest look prints them
QUESTION_PX = 96                # a question's stem, the gaps round its drawing and its answer line
FIRST_DRAWING_MIN_PX = 300      # less room than this and the question starts on page two at its full size
# What a teacher may ask of the page itself (`content.layout`, Phase 161): bigger print and room to work. Both are a
# stylesheet added after the render, as the ink saver is, so every look takes them and no template changes.
PAGE_LAYOUT_TEMPLATES = ("worksheet", "quiz_test")
# A warm-up and an exit ticket are half pages, two to a sheet with a cut line when they fit. A teacher may ask for one
# to a page (`layout.copies` "one", Phase 182); bigger print or room to work on one also prints it one to a page,
# because the estimate that puts two on a sheet (`ticket_fits_twice`) is for the half page as it is. Their drawings
# keep one size: only worksheets and quizzes take a drawing's `size`.
TICKET_TEMPLATES = ("exit_ticket", "warm_up")
LAYOUT_TEMPLATES = PAGE_LAYOUT_TEMPLATES + TICKET_TEMPLATES
TEXT_SIZES = {"large": 1.2, "extra_large": 1.45}
WORK_SPACES = {"medium": "1.1in", "large": "2.4in"}
_LAYOUT_WORDS = {
    "text_size": {"large": "large", "big": "large", "bigger": "large", "larger": "large",
                  "extra_large": "extra_large", "extra large": "extra_large", "xl": "extra_large", "largest": "extra_large"},
    "work_space": {"medium": "medium", "more": "medium", "some": "medium", "large": "large", "most": "large", "lots": "large"},
    "copies": {"one": "one", "1": "one", "single": "one"},
    "columns": {"single": "single"},
}


def page_layout(content, template_id: str = "worksheet") -> dict:
    """The page settings a sheet carries, cleaned: {"text_size": large | extra_large, "work_space": medium | large,
    "columns": single (worksheets only), "copies": one (warm-ups and exit tickets only)}.
    Empty for an unsupported template. Omit unset keys and values outside the allowed lists."""
    layout = content.get("layout") if isinstance(content, dict) else None
    if not isinstance(layout, dict) or template_id not in LAYOUT_TEMPLATES:
        return {}
    out = {}
    for key, words in _LAYOUT_WORDS.items():
        if key == "columns" and template_id != "worksheet":
            continue
        if key == "copies" and template_id not in TICKET_TEMPLATES:
            continue
        value = words.get(str(layout.get(key) or "").strip().lower().replace("-", "_"))
        if value:
            out[key] = value
    return out


def ticket_once(content) -> bool:
    """Whether a warm-up or an exit ticket prints one to a page because of what the teacher asked of it: one copy, or
    bigger print or room to work, which a half page has no room for."""
    return bool(page_layout(content, "exit_ticket"))


# One ticket on a page the teacher asked for: the room the page has left goes under its questions as room to work,
# worked out from the words as `ticket_fits_twice` is, never measured. The same estimate, plus the directions, which
# a single copy prints, against a page held a little short so a slip in the estimate never adds a blank page.
ONCE_PAGE_IN = 9.2
ONCE_DIRECTIONS_IN = 0.5
ONCE_ROOM_MAX_IN = 2.0


def ticket_room(content, questions, figures: bool = False, look: str | None = None) -> float:
    """Inches of room to work over each answer line of a ticket printed one to a page, or 0 (it prints as before).
    0 as well when the teacher set the room themselves, when a reading passage of unknown length shares the page, and
    in the K-2 look, whose large boxes already fill the page it prints one to (printed with more, a page spilled)."""
    layout = page_layout(content, "exit_ticket")
    if (not layout or layout.get("work_space") or content.get("passage") or content.get("sources")
            or content.get("student_intro") or look == "cut_paper"):
        return 0.0
    lines = [q for q in questions or [] if isinstance(q, dict) and not answers_on_picture(q)]
    if not lines:
        return 0.0
    zoom = TEXT_SIZES.get(layout.get("text_size"), 1)
    words = (ONCE_DIRECTIONS_IN if content.get("instructions") else 0) + 0.58 * len(questions)
    est = 1.25 + zoom * words + sum(_visual_inches(q.get("visual") if isinstance(q, dict) else None) for q in questions)
    est += SMALL_PLATES_IN if figures else 0
    room = (ONCE_PAGE_IN - est) / len(lines)
    return round(min(ONCE_ROOM_MAX_IN, room), 2) if room >= 0.3 else 0.0


def ticket_page_room(content, template_id: str, look: str | None = None) -> float:
    """`ticket_room` for a stored warm-up or exit ticket, as `render_exit_ticket` works it out: the questions it prints,
    whether the week's figures are on it, and the look it prints in (`sheet_looks.look_for`)."""
    if template_id not in TICKET_TEMPLATES or not isinstance(content, dict):
        return 0.0
    questions = (content.get("questions") or [])[:int(get_template_config(template_id).get("max_questions") or 5)]
    return ticket_room(content, questions, figures=bool(_figure_plates(content, size="small")), look=look)


def apply_page_layout(html_doc: str, content, template_id: str) -> str:
    """Bigger print and room to work, on top of a rendered sheet. Last in <head>, so it wins in every look. The
    print grows by zoom, which carries the number circle and the line height with the words."""
    layout = page_layout(content, template_id)
    if not (layout.get("text_size") or layout.get("work_space")) or 'id="page-layout"' in html_doc:
        return html_doc
    rules = []
    if layout.get("text_size"):
        zoom = TEXT_SIZES[layout["text_size"]]
        rules.append(
            ".sheet .instructions, .sheet .passage, .sheet .word-bank, .sheet .scaffold, "
            ".sheet .question > div:first-child, .sheet .question > .key-answer, .sheet .answer-key-answer "
            f"{{ zoom: {zoom}; }}"
        )
    if layout.get("work_space"):
        room = WORK_SPACES[layout["work_space"]]
        rules.append(f".sheet .question > .answer-line {{ height: {room} !important; }}")
        rules.append(f".sheet .question > .answer-lines-multi {{ padding-top: {room}; }}")
        rules.append(f".sheet .question > .fraction-work {{ min-height: {room} !important; }}")
    css = '\n<style id="page-layout">\n' + "\n".join(rules) + "\n</style>\n"
    return html_doc.replace("</head>", css + "</head>", 1) if "</head>" in html_doc else css + html_doc


def _accommodation_font_min(content: dict) -> float | None:
    try:
        points = float(content.get("_font_size_min") or 0)
    except (TypeError, ValueError, OverflowError):
        return None
    return points if math.isfinite(points) and points > 0 else None


def _apply_accommodation_layout(html_doc: str, content: dict) -> str:
    rules = []
    points = _accommodation_font_min(content)
    if points:
        rules.append(f":root {{ --accommodation-font-min: {points:g}pt; }}")
    if content.get("_checklist_format") is True:
        rules.extend((
            ".sheet .question-text { white-space: pre-line; }",
            ".sheet .step-box { display:inline-block; width:.84em; height:.84em; "
            "border:1.5px solid currentColor; border-radius:2px; vertical-align:-.05em; }",
        ))
    if content.get("_extra_answer_space"):
        rules.extend((
            ".sheet .answer-line { min-height: .52in; }",
            ".sheet .answer-lines-multi .line { min-height: .46in; }",
            ".sheet .fraction-work { min-height: 1.23in; }",
            ".sheet .rec-box { min-height: .60in; }",
        ))
    if not rules:
        return html_doc
    css = '\n<style id="accommodation-layout">\n' + "\n".join(rules) + "\n</style>\n"
    return html_doc.replace("</head>", css + "</head>", 1)


def _visual_type(q) -> str:
    v = q.get("visual") if isinstance(q, dict) else None
    return str(v.get("type") or "").strip().lower() if isinstance(v, dict) else ""


def _drawn_width(visual) -> float | None:
    """The drawing's own width in CSS px, when the visual renderer can measure it."""
    from src.lms_agents.tools import visual_renderer
    measure = getattr(visual_renderer, "natural_width", None)
    return measure(visual) if callable(measure) else None


def answers_on_picture(q, *, grade=None) -> bool:
    """Whether the drawing has room for the entire student response."""
    from src.lms_agents.tools import visual_renderer
    from src.lms_agents.tools.sheet_text import secondary
    if not isinstance(q, dict):
        return False
    # Numbered callouts accommodate labels, but not evidence or comparisons.
    if (_visual_type(q) in {"labeled_diagram", "diagram"}
            and secondary(grade if grade is not None else looks.meta().get("grade"))
            and re.search(r"\b(?:compare|contrast|explain|justify|describe|evidence|"
                          r"supports? (?:your|the) (?:answer|claim))\b", str(q.get("question_text") or ""), re.I)):
        return False
    return visual_renderer.answered_on_drawing(q.get("visual"))


def two_column(questions, *, secondary_math=False) -> bool:
    """Whether a worksheet prints its questions two across: at least six of
    them, every stem short, every visual one that reads at half the page
    width. Reading questions, tables and diagrams keep the full width."""
    qs = [q for q in (questions or []) if isinstance(q, dict)]
    if len(qs) < TWO_COLUMN_MIN_QUESTIONS:
        return False
    from src.lms_agents.tools.sheet_text import needs_written_work
    for q in qs:
        if secondary_math and (_visual_type(q) == "coordinate_grid" or needs_written_work(q)):
            continue  # graph space fits half a page; written solutions get their own full row below
        if len(str(q.get("question_text") or "")) > looks.stem_limit(TWO_COLUMN_MAX_STEM):
            return False
        vtype = _visual_type(q)
        if vtype in _MEASURED_VISUALS:
            width = _drawn_width({k: v for k, v in q["visual"].items() if k != "size"})
            if width is None or width > HALF_WIDTH_PX:
                return False
        elif vtype and vtype not in _NARROW_VISUALS:
            return False
        if vtype == "picture_choice" and len(q["visual"].get("options") or []) > 4:
            return False
    return True


def own_row(q) -> bool:
    """On a sheet printed two across, a question whose drawing was made bigger than a cell holds: it takes the
    full width, and the questions around it stay in pairs."""
    from src.lms_agents.tools import visual_renderer
    visual = q.get("visual") if isinstance(q, dict) else None
    if not visual_renderer.drawing_size(visual):
        return False
    width = _drawn_width(visual)
    return width is not None and width > ROW_CELL_PX


def _lines(html_text: str) -> int:
    """About how many printed lines a piece of sheet HTML takes: each run of text between tags, wrapped."""
    runs = [run.strip() for run in re.split(r"<[^>]+>", html_text or "")]
    return sum(-(-len(run) // LINE_CHARS) for run in runs if run)


def first_drawing_cap(visual, directions: str, boxes: list[str], layout: dict | None = None, *,
                      extra_px: int = 0) -> int | None:
    """The height in px the first question's drawing may print at so its question shares page one with what prints
    before it, or None to leave it alone: no bigger drawing, nothing before the questions but the directions (it
    fits), room for it as it is, or so little room that the question is better whole on page two."""
    from src.lms_agents.tools import visual_renderer
    boxes = [b for b in boxes if b and b.strip()]
    if not (boxes or extra_px) or not visual_renderer.drawing_size(visual):
        return None
    size = visual_renderer.natural_size(visual)
    if size is None:
        return None
    layout = layout or {}
    zoom = TEXT_SIZES.get(layout.get("text_size"), 1)
    work = {"medium": 76, "large": 200}.get(layout.get("work_space"), 0)     # what the answer line grows by
    taken = HEADER_PX + (_lines(directions) * LINE_PX + 18) * zoom + extra_px
    taken += sum(_lines(box) * LINE_PX * zoom + BOX_PX * (len(re.findall(r'class="scaffold[ "]', box)) or 1)
                 for box in boxes)
    room = int(PAGE_PX - taken - QUESTION_PX * zoom - work - 12)
    if room >= size[1] or room < FIRST_DRAWING_MIN_PX:
        return None
    return room
def organizer_wants_lines(steps) -> bool:
    """A graphic organizer gets a write-on line under each step only when it
    asks questions (a story map: "Who is in the story?"). Most organizers are
    a strategy card (look, add, write) or a reference chart, and a line under
    "Teacher note: ..." is paper with nothing to write on it."""
    steps = [str(s).strip() for s in (steps or []) if s]
    return bool(steps) and sum(s.endswith("?") for s in steps) * 2 >= len(steps)


def _step_text(steps):
    """Drop only a matching list prefix before adding an HTML ordered-list marker."""
    return [re.sub(rf"^\s*(?:step\s+)?{i}[.)]\s+", "", str(s), flags=re.I)
            for i, s in enumerate((s for s in steps if s), 1)]


def _fill_in_text(step):
    """Let a long fill-in frame wrap as words. Keep actual mathematical expressions typeset."""
    from src.lms_agents.tools.math_notation import MATH_SPAN, plain_math

    def wrap(span):
        if "___" not in span[1] or not re.fullmatch(
                r"(?:\\text\{[^{}\\]+\}|\\(?:div|times|lt|gt|le|ge)\b|[\s=+<>-])+", span[1]):
            return span[0]
        return re.sub(r"\s*([÷×=<>≤≥])\s*", r" \1 ", plain_math(span[0])).strip()
    return MATH_SPAN.sub(wrap, step)


def _packet_problem(problem):
    """A worked example sometimes arrives as a heading and pipe-delimited data rows."""
    from html import escape
    lines = problem.strip().splitlines()
    if len(lines) < 3 or not all(" | " in line for line in lines[1:]):
        return escape(problem)
    rows = [[cell.strip() for cell in line.strip().strip("|").split("|")] for line in lines[1:]]
    if not 2 <= len(rows[0]) <= 4 or any(len(row) != len(rows[0]) or not all(row) for row in rows):
        return escape(problem)
    header = "".join(f'<th scope="col">{escape(c)}</th>' for c in rows[0])
    body = "".join("<tr>" + "".join(f"<td>{escape(c)}</td>" for c in row) + "</tr>" for row in rows[1:])
    return (f'{escape(lines[0])}<table class="example-data"><thead><tr>{header}</tr></thead>'
            f'<tbody>{body}</tbody></table>')


def _render_scaffolds(content: dict, answer_key: bool = False, *, packet=False) -> tuple[str, str]:
    """Worksheet-level scaffolds the Pedagogy Brief can require (worked example,
    vocabulary box, graphic organizer before the questions; self-check after).
    Returns (before_questions_html, after_questions_html)."""
    from html import escape as _esc

    sc = printed_support.scaffolds(content.get("scaffolds"), answer_key)
    if not sc:
        return "", ""
    before = []
    we = sc.get("worked_example")
    if isinstance(we, dict) and (we.get("problem") or we.get("steps")):
        steps = "".join(f"<li>{_esc(s)}</li>" for s in _step_text(we.get("steps") or []))
        problem = str(we.get("problem") or "")
        before.append(
            '<div class="scaffold"><div class="scaffold-title">Worked Example</div>'
            f'<div>{_packet_problem(problem) if packet else _esc(problem)}</div>'
            + (f"<ol>{steps}</ol>" if steps else "")
            + (f'<div class="scaffold-answer">Answer: {_esc(str(we["answer"]))}</div>' if we.get("answer") else "")
            + "</div>"
        )
    vb = sc.get("vocabulary_box")
    if isinstance(vb, list) and vb:
        items = []
        for entry in vb:
            if isinstance(entry, dict) and entry.get("term"):
                items.append(f'<li><span class="vocab-term">{_esc(str(entry["term"]))}</span>'
                             + (f": {_esc(str(entry.get('definition')))}" if entry.get("definition") else "") + "</li>")
            elif isinstance(entry, str) and entry:
                items.append(f'<li><span class="vocab-term">{_esc(entry)}</span></li>')
        if items:
            before.append('<div class="scaffold"><div class="scaffold-title">Vocabulary</div><ul>' + "".join(items) + "</ul></div>")
    go = sc.get("graphic_organizer")
    if isinstance(go, dict) and go.get("steps"):
        line = '<div class="answer-line"></div>' if organizer_wants_lines(go["steps"]) else ""
        steps = "".join(f"<li>{_esc(_fill_in_text(s) if packet else s)}{line}</li>" for s in _step_text(go["steps"]))
        before.append(
            f'<div class="scaffold"><div class="scaffold-title">{_esc(str(go.get("title") or "Plan Your Work"))}</div>'
            f"<ol>{steps}</ol></div>"
        )
    after = ""
    sp = sc.get("self_check_prompt")
    if not answer_key and isinstance(sp, (str, list)) and sp:
        text = "<br>".join(_esc(str(s)) for s in sp) if isinstance(sp, list) else _esc(sp)
        after = f'<div class="scaffold"><div class="scaffold-title">Check Yourself</div><div>{text}</div></div>'
    cer = sc.get("cer_frame")
    if isinstance(cer, dict) and (cer.get("question") or cer.get("claim_starter")):
        after += _cer_frame_html(cer, answer_key)
    return "".join(before), after


# ---------------------------------------------------------------------------
# The sheet family (Phase 34): shared pieces so exit tickets, quizzes, task
# cards, homework packets and study guides carry the worksheet's Retro Earth
# look (band, name bar, coral question circles) and render visuals the same way.
# ---------------------------------------------------------------------------
_CODE_PREFIX_RE = re.compile(r"^CCSS\.(Math\.Content\.|ELA-Literacy\.|Math\.|ELA\.)?", re.IGNORECASE)
DAY_LABELS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday Review")
PACKET_WEEK = ("mon", "tue", "wed", "thu", "fri")
PACKET_DAYS = len(PACKET_WEEK)
GLOSSARY_TEMPLATES = ("homework_packet", "study_guide")
SHEET_FAMILY = ("worksheet", "warm_up", "exit_ticket", "quiz_test", "task_cards", "homework_packet", "study_guide",
                "reading_comprehension", "graphic_organizer", "writing_prompts", "key_terms")


def short_code(code) -> str:
    """4.NF.A.2 for CCSS.Math.Content.4.NF.A.2; other codes unchanged."""
    return _CODE_PREFIX_RE.sub("", str(code or "").strip())


def packet_day_plan(n: int, days: int = PACKET_DAYS) -> list[int]:
    """How many questions each night of a weekly packet gets: dealt as evenly
    as possible, extras on the earliest nights, empty nights dropped
    (20 -> [4, 4, 4, 4, 4]; 22 -> [5, 5, 4, 4, 4]; 3 -> [1, 1, 1])."""
    n = max(0, int(n or 0))
    if n == 0:
        return []
    base, extra = divmod(n, days)
    return [s for s in (base + (1 if i < extra else 0) for i in range(days)) if s > 0]


def packet_night_codes(nights) -> tuple[str, ...]:
    """Accept only an ordered subset of school nights. Older packets use the full week."""
    if isinstance(nights, list) and 1 <= len(nights) <= PACKET_DAYS:
        selected = [code for code in PACKET_WEEK if code in nights]
        if selected == nights:
            return tuple(selected)
    return PACKET_WEEK


def packet_days(questions: list, nights: list[str] | None = None) -> list[dict]:
    """Keep consecutive page numbers even when the plan skips weekdays."""
    codes = packet_night_codes(nights)
    out, pos = [], 0
    for i, size in enumerate(packet_day_plan(len(questions), len(codes))):
        out.append({
            "index": i + 1,
            "label": DAY_LABELS[PACKET_WEEK.index(codes[i])],
            "review": codes[i] == "fri",
            "questions": list(questions[pos:pos + size]),
        })
        pos += size
    return out


def packet_schedule_issues(content: dict) -> list[str]:
    """Compare explicit scheduling instructions with the actual printable nights."""
    days = packet_days(content.get("questions") or [], content.get("packet_nights"))
    issues = []
    words = "zero one two three four five six seven eight nine ten".split()
    for match in re.finditer(
        r"\b(?:complete|do|answer|solve|finish)\s+(\d{1,3}|" + "|".join(words) +
        r")\s+(?:questions?|problems?|items?)\s+(?:each|every|per|a)\s+night\b",
        str(content.get("instructions") or ""), re.I,
    ):
        count = match[1].lower()
        expected = words.index(count) if count in words else int(count)
        if any(len(day["questions"]) != expected for day in days):
            issues.append("The number of questions promised each night differs from the printed pages.")
            break
    for day in days:
        for question in day["questions"]:
            if not isinstance(question, dict):
                continue
            # Only a standalone heading is a scheduling claim. A story can mention any day.
            label = re.match(r"\s*(Monday|Tuesday|Wednesday|Thursday|Friday)(?: Review)?\s*[.:·]\s+",
                             str(question.get("question_text") or ""), re.I)
            if label and label[1].lower() != day["label"].split()[0].lower():
                issues.append(f"Question {question.get('question_number', '')} has a weekday heading "
                              f"that conflicts with the {day['label']} page.")
    return issues


def day_plan_text(n: int, packet_nights=None) -> str:
    """'Monday 4, Tuesday 4, Wednesday 4, Thursday 4, Friday Review 4' for prompts."""
    codes = packet_night_codes(packet_nights)
    sizes = packet_day_plan(n, len(codes))
    return ", ".join(f"{DAY_LABELS[PACKET_WEEK.index(code)]} {size}" for code, size in zip(codes, sizes))


def _template_shape(template_id: str, question_count: int, packet_nights=None) -> str:
    """The renderer's own description of what a template needs from the content
    JSON beyond questions. Shared by the Content Agent prompt and the refine
    prompt so a generated packet and a switched-to packet get the same shape."""
    if template_id == "homework_packet":
        schedule = day_plan_text(question_count, packet_nights)
        order = ("Order them so each night stays on one standard where possible and the Friday Review "
                 "(the last group) mixes every standard of the week.")
        if packet_nights and "Friday Review" not in schedule:
            order = "Use only these nights. Align each group to that day's lesson and keep one standard where possible."
        return (
            "HOMEWORK PACKET SHAPE: the questions are dealt in order into nights: "
            f"{schedule}. {order} Title: the "
            "topic followed by 'Homework Packet'. `instructions`: one or two sentences a student reads each "
            "night. The page already gives the weekday and count. Leave day headings off the questions "
            "and avoid promising a fixed number of questions each night. Add a top-level `standards_glossary` object: "
            "for every standard_code used, one plain "
            "sentence a parent can read (at most 20 words, no jargon, no code names)."
        )
    if template_id == "study_guide":
        return (
            "STUDY GUIDE SHAPE: keep the practice questions. Fill `scaffolds.vocabulary_box` with 4-8 "
            "student-friendly terms, each {\"term\", \"definition\", \"standard_code\"}. Fill "
            "`scaffolds.worked_examples` with ONE worked example per standard_code used: "
            "{\"standard_code\", \"problem\", \"steps\": [...], \"answer\"}, written for a student reviewing "
            "alone, with the answer stated. Fill `scaffolds.self_check_prompt`. Add a top-level "
            "`standards_glossary` object: for every standard_code used, one plain sentence a student can read "
            "(at most 20 words). Title: the topic followed by 'Study Guide'. `instructions`: how to use the "
            "guide, in one or two sentences."
        )
    if template_id == "warm_up":
        return (
            "WARM-UP SHAPE: a half page students do alone in the first minutes of class, before any teaching. "
            f"Write {question_count} short questions, easiest first, each about a minute's work, that review the TOPIC "
            "and never introduce a new skill. One or two sentences a question; no passage, no word bank and no scaffold "
            "boxes. Title: the topic in at most 5 words, followed by 'Warm-Up'. `instructions`: one short sentence. "
            "Word each problem so it has one meaning: never 'used 3/8 of a ribbon 7/8 meter long' for 7/8 - 3/8."
        )
    return ""


PASSAGE_WORDS = {"K": "20-40", "1": "50-90", "2": "100-160", "3": "200-350", "4": "300-500",
                 "5": "400-650", "6": "500-800", "7": "600-900", "8": "700-1000"}
_READING_CODE_RE = re.compile(r"(?:^|[.\s])R[LI]\.(?:K|\d)", re.IGNORECASE)


def passage_words(grade, *, short=False) -> str:
    """Default ELA pack range, or a short original selection for a quick assessment."""
    from src.lms_agents.tools.assessment_plan import grade_band
    from src.lms_agents.tools.grade_levels import grade_label
    g = (grade_label(grade) or "").split("-")[0]
    band = grade_band(grade)
    if short:
        # Allow time to use the text. This hint never shortens a teacher-supplied source.
        early = {"K": "20-40", "0": "20-40", "1": "40-70", "2": "70-120", "3": "100-180"}
        return early.get(g, {"k2": "40-70", "g35": "120-220", "g68": "180-300", "g912": "220-375"}[band])
    return PASSAGE_WORDS.get("K" if g == "0" else g, "800-1200" if band == "g912" else "300-500")


def is_reading(codes, template_id: str = "") -> bool:
    """A reading-literature / reading-informational standard (RL / RI), or the
    reading comprehension template: the sheet needs a passage."""
    if template_id == "reading_comprehension":
        return True
    return any(_READING_CODE_RE.search(str(c or "")) for c in (codes or []))


def _reading_shape(grade, codes, template_id: str, subject, assessment=None) -> str:
    from src.lms_agents.tools.assessment_plan import subject_family
    short = assessment and (assessment.get("purpose") == "quiz" or (assessment.get("minutes") or 0) <= 12)
    words = passage_words(grade, short=short)
    if is_reading(codes, template_id):
        if assessment:
            return (
                "READING SHAPE: write a top-level `passage` {title, text, source} of "
                f"{words} words for {grade or 'this grade'}. Use a fresh text suitable for the selected goal. "
                "Separate paragraphs with blank lines. Each text-dependent question names the paragraph or verse "
                "line it needs and requires evidence from the text. Assess other selected skills on their own terms. "
                "The reading does not count as a question. Do not print a question's answer as a hint."
            )
        return (
            "READING SHAPE: write a top-level `passage` {title, text, source}: an original text for grade "
            f"{grade or 'level'} of {words} words, paragraphs separated by blank lines, fiction or "
            "informational to fit the standard. Every question refers to the passage and names the paragraph it "
            "draws on; put the questions in text order; no question is answerable without the text. The passage "
            "is not a question and does not count toward the question count."
        )
    if subject_family(subject) == "ela":
        return (
            "If the standard is about reading a text (RL / RI), write a top-level `passage` {title, text, source} at "
            f"{words} words and make the questions refer to it; for grammar, writing or phonics "
            "standards leave `passage` out."
        )
    return ""


def _inquiry_shape(subject, grade=None, assessment=None) -> str:
    from src.lms_agents.tools.assessment_plan import grade_band, subject_family
    family = subject_family(subject)
    if family in ("science", "social"):
        if assessment:
            direction = ("Supply observations, a data_table or a labeled model with consistent units."
                         if family == "science" else
                         "Supply relevant source details, evidence or a timeline with dates. Identify invented examples.")
            response = ("Ask for a choice and a short spoken, drawn or pointed reason when appropriate."
                        if grade_band(grade) == "k2" else
                        "When explanation is the goal, ask for a claim, evidence and reasoning as a scored question.")
            return (f"EVIDENCE SHAPE: {direction} {response} Include only inputs the task requires. "
                    "Keep model answers in the key. Do not add an unscored response after the planned questions.")
        return (
            "EVIDENCE SHAPE: for questions that analyze data, give a `data_table` visual with real values (3-6 rows) "
            "and ask about the table. When a standard asks students to explain, argue or construct an explanation, "
            "add `scaffolds.cer_frame` {question, claim_starter, evidence_starter, reasoning_starter, exemplar}: it "
            "renders as claim / evidence / reasoning lines after the questions, and the exemplar only on the key. "
            "When a standard is about a cycle, a process, a food chain or web, or events in order, give the "
            "questions that use it a `cycle_diagram`, `flow_chart` or `timeline` visual, with `blanks` on the "
            "part a question asks for."
        )
    return ""


def shape_brief(template_id: str, question_count: int, *, subject=None, grade=None, codes=None, shown: bool = False,
                assessment=None, packet_nights=None) -> str:
    """The renderer's own description of what the content JSON needs beyond
    questions, for the Content Agent prompt and the refine prompt alike: the
    template's shape (packet nights, study guide scaffolds), a reading passage
    for RL / RI standards, data tables and a CER frame for science and social
    studies (chat-first Phases 3a and 4). ``shown``: the teacher showed the sheet
    to build like (Phase 185), which says whether it has a reading or a frame."""
    own = template_id != "warm_up" and not shown    # a warm-up is a few minutes of review: no passage, no frame
    parts = [
        _template_shape(template_id, question_count, packet_nights=packet_nights),
        _reading_shape(grade, codes, template_id, subject, assessment) if own else "",
        _inquiry_shape(subject, grade, assessment) if own else "",
    ]
    return "\n".join(p for p in parts if p)


def passage_paragraphs(passage) -> tuple[str, str, list[str]]:
    """(title, source, paragraphs) from a passage object or a plain string."""
    if isinstance(passage, dict):
        title, source = str(passage.get("title") or ""), str(passage.get("source") or passage.get("attribution") or "")
    else:
        title, source = "", ""
    from src.lms_agents.tools.humanities_sources import read_sources
    sources = read_sources({"passage": passage})
    return title, source, sources[0]["units"] if sources else []


def _passage_html(content: dict) -> str:
    """Optional teaching text followed by any source the questions require."""
    from html import escape
    from src.lms_agents.tools.student_support import intro

    preface = ""
    if introduction := intro(content):
        heading, text = introduction
        preface = (f'<section class="passage reading student-intro"><h2 class="passage-title">{heading}</h2>'
                   f'<p>{escape(text)}</p></section>')
    return preface + _source_html(content)


def _source_html(content: dict) -> str:
    """The reading, as a numbered-paragraph box above the questions."""
    from html import escape as esc
    from src.lms_agents.tools.humanities_export import source_credit, source_heading
    from src.lms_agents.tools.humanities_sources import read_sources
    if content.get("sources"):
        blocks = []
        for source in read_sources(content):
            breaks = source.get("breaks_before", [])
            lines = "".join(f'<p class="{"stanza-break" if n in breaks else "source-unit"}">'
                            f'<span class="pnum">{n}</span>{esc(value)}</p>'
                            for n, value in enumerate(source["units"], 1))
            credit = source_credit(source)
            blocks.append(f'<section class="passage reading evidence-text" data-source-layout="2"><h2>{esc(source_heading(source))}</h2>'
                          f'<p class="passage-source">{esc(credit)}</p><div class="annotation-copy {source["unit"]}">{lines}</div>'
                          '<div class="annotation-margin">Annotations</div></section>')
        return "".join(blocks)
    passage = content.get("passage") if isinstance(content, dict) else None
    if not passage:
        return ""
    title, source, paragraphs = passage_paragraphs(passage)
    if not paragraphs:
        return ""
    doc = read_sources(content)[0]
    def unit_html(number, value):
        stanza = ' class="stanza-break"' if number in doc["breaks_before"] else ""
        return f'<p{stanza}><span class="pnum">{number}</span>{esc(value)}</p>'
    body = "".join(unit_html(i, value) for i, value in enumerate(paragraphs, 1))
    head = f'<div class="passage-title">{esc(title)}</div>' if title else ""
    tail = f'<div class="passage-source">{esc(source)}</div>' if source else ""
    return f'<div class="passage reading" data-unit="{doc["unit"]}" data-source-layout="2">{head}{body}{tail}</div>'


def _writing_support(content: dict, template: str) -> str:
    from html import escape
    from src.lms_agents.tools.humanities_export import planner_prompts, rubric_criteria, rubric_lines, rubric_title

    prompts = planner_prompts(content, template)
    planner = ""
    if prompts:
        rows = "".join(f'<div class="planning-line"><strong>{escape(prompt)}</strong></div>' for prompt in prompts)
        planner = f'<section class="writing-planner"><h2>Essay planner</h2>{rows}</section>'
    criteria = rubric_criteria(content)
    if not criteria:
        return planner
    rows = "".join(f'<section class="rubric-criterion"><h3>{escape(item["label"])}</h3>'
                   + "".join(f'<p>{escape(level)}</p>' for level in rubric_lines(item)) + '</section>'
                   for item in criteria)
    return planner + f'<section class="writing-rubric"><h2>{escape(rubric_title(content))}</h2>{rows}</section>'


_HUMANITIES_STYLE = """<style>\n.passage[data-unit="line"] p { white-space: pre-wrap; } .passage .stanza-break { margin-top: 1.1em; }
.evidence-text { position: relative; break-inside: auto !important; }
.evidence-text h2, .writing-planner h2, .writing-rubric h2 { font-size: 1.25em; break-after: avoid; }
.annotation-copy { padding-right: 25%; }
.annotation-copy p { break-inside: auto; white-space: pre-wrap; }
.annotation-copy.line p { margin: 0; }
.annotation-copy.line p.stanza-break { margin-top: 1em; }
.annotation-margin { position: absolute; top: 4em; bottom: 0; right: 0; width: 22%;
 border-left: 1px solid #777; padding-left: .5em; color: #444; font-size: .8em; }
.planning-line { min-height: .65in; border-bottom: 1px solid #777; padding-top: .12in; break-inside: avoid; }
.rubric-criterion { break-inside: avoid; border-top: 1px solid #777; }
.rubric-criterion h3, .rubric-criterion p { margin: .25em 0; }
</style>"""


def _cer_frame_html(cer: dict, answer_key: bool = False) -> str:
    """Claim / evidence / reasoning writing frame (science and social studies);
    the exemplar shows only on the key."""
    from html import escape as esc
    rows = ""
    for key, label in (("claim_starter", "Claim"), ("evidence_starter", "Evidence"), ("reasoning_starter", "Reasoning")):
        starter = esc(str(cer.get(key) or ""))
        rows += (
            f'<div class="cer-row"><div class="cer-label">{label}</div><div class="cer-body">'
            + (f'<div class="cer-starter">{starter}</div>' if starter else "")
            + ('<div class="answer-lines-multi"><div class="line"></div><div class="line"></div></div>' if not answer_key else "")
            + "</div></div>"
        )
    exemplar = ""
    if answer_key and cer.get("exemplar"):
        exemplar = f'<div class="cer-exemplar"><span class="answer-key-answer">Model answer:</span> {esc(str(cer["exemplar"]))}</div>'
    question = f'<div class="cer-question">{esc(str(cer.get("question") or ""))}</div>' if cer.get("question") else ""
    return f'<div class="scaffold cer"><div class="scaffold-title">Claim · Evidence · Reasoning</div>{question}{rows}{exemplar}</div>'


def _visual_for(q: dict, answer_key: bool):
    """The question's visual; a labeled diagram becomes a labeling task (numbered
    lines + word bank) on the student copy and shows its labels on the key."""
    v = q.get("visual") if isinstance(q, dict) else None
    if isinstance(v, dict) and str(v.get("type") or "").strip().lower() in LABEL_TASK_TYPES and v.get("labels") and not answer_key:
        return {**v, "hide_labels": True}
    # Mermaid diagrams hide their `blanks` by default (student-safe everywhere);
    # the key shows them.
    if isinstance(v, dict) and answer_key and v.get("blanks") and str(v.get("type") or "").lower() in MERMAID_TYPES:
        return {**v, "reveal": True}
    # Clocks and shapes: the key draws the hands the student had to draw, prints
    # the time and names each shape; the student copy never does.
    return for_answer_key(v) if answer_key else v


def standards_glossary(content: dict) -> dict:
    """{code: plain-language sentence} from the content JSON (dict or
    [{code, description}] list); empty when absent."""
    g = content.get("standards_glossary") if isinstance(content, dict) else None
    out: dict = {}
    if isinstance(g, dict):
        for k, v in g.items():
            if k and v:
                out[str(k)] = str(v)
    elif isinstance(g, list):
        for e in g:
            if isinstance(e, dict) and e.get("code") and (e.get("description") or e.get("text")):
                out[str(e["code"])] = str(e.get("description") or e.get("text"))
    return out


def _codes_in(questions) -> list[str]:
    seen: list[str] = []
    for q in questions or []:
        c = q.get("standard_code") if isinstance(q, dict) else None
        if c and str(c) not in seen:
            seen.append(str(c))
    return seen


def _code_chips(codes, extra=()) -> str:
    chips = "".join(f'<span class="chip">{short_code(c)}</span>' for c in codes)
    return chips + "".join(f'<span class="chip">{e}</span>' for e in extra)


def _code_badges(codes) -> str:
    return "".join(f'<span class="standard-badge">{c}</span>' for c in sorted(codes))


def _print_footer(badges: str, *, cut=False) -> str:
    label = "Made with Lulia Lesson Lab"
    if cut:
        label += " · Cut along card borders"
    if badges:
        label += " · " + badges
    return f'<div class="footer">{label}</div>'


def _pts(q) -> float:
    try:
        return float(q.get("points", 1) if q.get("points", 1) is not None else 1)
    except (TypeError, ValueError):
        return 1.0


def _fmt_pts(x) -> str:
    x = float(x)
    return str(int(x)) if x.is_integer() else f"{x:g}"


def _total_points(questions) -> float:
    return sum(_pts(q) for q in questions or [] if isinstance(q, dict))


_NAMEBAR = ('<div class="sheet-namebar"><span>Name</span><span class="fill"></span>'
            '<span>Date</span><span class="fill"></span></div>')
_NAMEBAR_SLIM = ('<div class="sheet-namebar slim"><span>Name</span><span class="fill"></span>'
                 '<span>Date</span><span class="fill"></span></div>')


def _sheet_band(title: str, kicker: str, chips_html: str, *, answer_key: bool = False, slim: bool = False,
                score: str | None = None) -> str:
    if looks.current():      # a grade-band look draws its own header: title, name and date, art
        return looks.head(title, kicker, answer_key=answer_key, slim=slim, score=score)
    ak = " — Answer Key" if answer_key else ""
    cls = "sheet-band slim" if slim else "sheet-band"
    return (f'<div class="{cls}"><div class="kicker">Lulia Lesson Lab · {kicker}{_story_kick()}</div>'
            f'<h1>{title}{ak}</h1><div class="meta">{chips_html}</div></div>')


def _story_kick() -> str:
    """" · Tuesday · Compare" for the classic band's kicker on a day of a science week's story (Phase 176)."""
    line = week_story.step_line(looks.meta().get("story"))
    return f" · {line}" if line else ""


def _with_story(meta: dict | None, content) -> dict | None:
    """The render's meta with the day's story, which the header prints over the title (Phase 176)."""
    story = week_story.of_content(content)
    return {**(meta or {}), "story": story} if story else meta


def _sheet_doc(title: str, body: str, *, answer_key: bool = False) -> str:
    ak = " — Answer Key" if answer_key else ""
    return (f'<!DOCTYPE html><html><head><meta charset="utf-8"><title>{title}{ak}</title>{_base_css()}{_SHEET_PRINT_CSS}{looks.css()}</head>'
            f'<body class="sheet-body{looks.body_class()}">{body}</body></html>')


def _keep(*parts: str) -> str:
    """One block the printer never splits: the last question with the
    self-check and the footer, so no sheet ends on a page of footer alone."""
    return f'<div class="keep">{"".join(p for p in parts if p)}</div>'


def _word_bank_html(items) -> str:
    if not items:
        return ""
    words = "".join(f'<span class="word-bank-word">{w}</span>' for w in items)
    return f'<div class="word-bank"><div class="word-bank-title">Word Bank</div><div class="word-bank-words">{words}</div></div>'


def section_heads(questions) -> list[str]:
    """The heading printed above each question that starts a section of the sheet (its `section`, Phase 185), else
    "". A sheet with no sections gets none, and prints as it did."""
    from html import escape

    heads, last = [], ""
    for q in questions or []:
        name = " ".join(str((q.get("section") if isinstance(q, dict) else "") or "").split())[:80]
        heads.append(f'<div class="q-section-head">{escape(name)}</div>' if name and name != last else "")
        last = name
    return heads


def _with_head(head: str, block: str) -> str:
    """A heading kept on the page with the first question or row under it."""
    return f'<div class="q-section">{head}{block}</div>' if head else block


def _q_block(q: dict, answer_key: bool, *, lines: int = 1, show_points: bool = False, explanation: bool = False,
             quiz_reference: str = "", sketch: bool = False) -> str:
    """One question: coral number circle, stem, optional badges, the visual,
    then answer lines (student) or the answer (key)."""
    num = q.get("question_number", "")
    text = q.get("question_text", "")
    diff = q.get("difficulty", "")
    badges = ""
    if answer_key and diff:
        badges += f'<span class="difficulty-badge diff-{diff}">{diff}</span>'
    if show_points:
        pts = _pts(q)
        badges += f'<span class="pts">{_fmt_pts(pts)} pt{"s" if pts != 1 else ""}</span>'
    visual_html = render_visual(_visual_for(q, answer_key))
    if quiz_reference:
        visual_html = f'<div class="quiz-visuals">{quiz_reference}{visual_html}</div>'
    if answer_key:
        ans = q.get("answer", "")
        exp = q.get("explanation", "") if explanation else ""
        tail = (f'<div class="key-answer"><span class="answer-key-answer">{ans}</span>'
                + (f'<span class="key-why"> — {exp}</span>' if exp else "") + "</div>")
    elif not lines or answers_on_picture(q):
        tail = ""
    elif lines <= 1:
        tail = '<div class="answer-line"></div>'
    else:
        tail = '<div class="answer-lines-multi">' + '<div class="line"></div>' * int(lines) + "</div>"
    if sketch and not answer_key and tail:
        tail = _SKETCH_SPACE + tail
    # In a trace or poem, indentation and line breaks are part of the question.
    preserve = ' style="white-space:pre-wrap"' if show_points and "\n" in str(text) else ""
    return (f'<div class="question"><div><span class="qnum">{num}</span>'
            f'<span class="question-text"{preserve}>{text}</span>{badges}</div>{visual_html}{tail}</div>')


def _focus_items(codes, glossary: dict, *, review: bool = False) -> str:
    """One line per standard: the short code and its plain-language sentence."""
    lead = '<div class="focus-item">Mixed practice from this week.</div>' if review else ""
    return lead + "".join(
        f'<div class="focus-item"><span class="code">{short_code(c)}</span>{glossary.get(c, "")}</div>' for c in codes
    )


def _day_topic(day):
    from html import escape
    names = {" ".join(str(q.get("section") or "").split()) for q in day["questions"]}
    if len(names) != 1:
        return ""
    match = re.fullmatch(re.escape(day["label"]) + r"\s*[:–—-]\s*(.{1,90})", names.pop(), re.I)
    return escape(match[1]) if match else ""


def _day_head(day, codes, glossary: dict) -> str:
    topic = _day_topic(day)
    focus = _focus_items(codes, glossary, review=day["review"] and not topic)
    detail = f'<div class="day-focus">{topic}{focus}</div>' if topic or focus else ""
    return f'<div class="day-head"><div class="day-name">{day["label"]}</div>{detail}</div>'


def _vocab_box(entries, title: str = "Words to Know") -> str:
    items = []
    for entry in entries or []:
        if isinstance(entry, dict) and entry.get("term"):
            items.append(f'<li><span class="vocab-term">{entry["term"]}</span>'
                         + (f": {entry.get('definition')}" if entry.get("definition") else "") + "</li>")
        elif isinstance(entry, str) and entry:
            items.append(f'<li><span class="vocab-term">{entry}</span></li>')
    if not items:
        return ""
    return f'<div class="study-box"><div class="box-title">{title}</div><ul>{"".join(items)}</ul></div>'


def _example_box(example: dict, title: str = "How to") -> str:
    if not isinstance(example, dict) or not (example.get("problem") or example.get("steps")):
        return ""
    steps = "".join(f"<li>{s}</li>" for s in _step_text(example.get("steps") or []))
    return (f'<div class="study-box example"><div class="box-title">{title}</div>'
            f'<div>{example.get("problem") or ""}</div>'
            + (render_visual(example["visual"]) if isinstance(example.get("visual"), dict)
               and example["visual"].get("type") in ("data_table", "rectangle_grid") else "")
            + (f"<ol>{steps}</ol>" if steps else "")
            + (f'<div class="scaffold-answer">Answer: {example["answer"]}</div>' if example.get("answer") else "")
            + "</div>")



_ITEM_LAYOUT_CSS = """
<style id="worksheet-item-layout">
.sheet .question [data-print-labels="strong"] text,
.sheet .question [data-print-labels="strong"] .visual-label,
.sheet .question [data-print-labels="strong"] .diagram-word-bank {
  font-weight: 900 !important;
}
.sheet .question [data-print-labels="strong"] .diagram-word-bank,
.sheet .question [data-print-labels="strong"] .visual-label { font-size: 1.1em; }
.sheet .question img[data-print-art="larger"] { width: 2.8in; max-width: calc(100% - 32px); }
.sheet .question img[data-print-art="compact"] { width: 1.15in; }
.sheet .question [data-extra-space] { clear: both; margin: 8px 0 0 32px; }
.sheet .question [data-extra-space="box"] { min-height: 1.2in; border: 1.5px solid var(--t-border); }
.sheet .question [data-extra-space="lines"] .line { min-height: .34in; border-bottom: 1.5px solid var(--t-border); }
</style>"""


_SKETCH_SPACE = ('<div class="sketch-space" style="min-height:1.6in;flex-grow:1;'
                 'border:1.5px solid var(--t-border);margin:8px 0 0"></div>')


def _paired_response(visual: str, response: str, width: str) -> str:
    """Wrap long tables or wide grids onto their own row without shrinking either."""
    return ('<div style="display:flex;gap:12px;flex-wrap:wrap;align-items:center">'
            + visual + f'<div style="flex:1 1 {width}">' + response + '</div></div>')


def _practice_response(q: dict, *, night_count: int = 0) -> tuple[bool, int]:
    """Keep room for a drawing separate from a short calculation or explanation."""
    if (q.get("question_type") not in (None, "short_answer", "open_response", "performance")
            or q.get("response_mode") == "oral" or answers_on_picture(q)):
        return False, 1
    is_math = re.search(r"\b(?:math\w*|algebra|geometry|calculus|trigonometry|statistics)\b",
                        str(looks.meta().get("subject") or ""), re.I)
    text = str(q.get("question_text") or "")
    sketch = (not q.get("visual") or _visual_type(q) == "data_table") and bool(
        q.get("response_mode") in ("draw", "model") or is_math and re.search(r"\b(?:draw|sketch)\b", text, re.I))
    if (is_math or night_count) and re.search(
            r"\b(?:explain|justify|describe|show your (?:work|thinking)|give (?:a )?reason)\b", text, re.I):
        return sketch, 5 if night_count == 1 or (night_count == 2 and not sketch and not q.get("visual")) else 3
    if is_math and not sketch and re.search(
            r"\b(?:write|show|find)\b[^.!?\n]{0,65}\b(?:sum|product|equation|calculation)s?\b", text, re.I):
        return False, 2
    return sketch, 1


_MEASURED_UNIT_CSS = """
<style id="measured-unit">
/* Keep the response area, lines and diagram scale. Make room in the header. */
body.look-cut_paper .page.sheet::before { height:12px; background-size:18px 12px; margin:0 0 6px; }
body.look-cut_paper .sheet .lk-head { margin-bottom:6px; gap:10px; }
body.look-cut_paper .sheet .lk-art { width:.74in; max-height:.78in; }
body.look-cut_paper .sheet .lk-head .lk-title h1 { font-size:max(24pt,var(--accommodation-font-min,0pt)); line-height:1.03; }
body.look-cut_paper .sheet .instructions { margin-bottom:10px; }
body.look-cut_paper .page.sheet .question { padding:10px 12px 10px 10px; margin-bottom:9px; }
body.look-cut_paper .sheet .question .question-text { font-size:max(15pt,var(--accommodation-font-min,0pt)); line-height:1.23; }
body.look-cut_paper .page.sheet .question-visual { margin:6px 0 4px; }
body.look-cut_paper .page.sheet .question .answer-lines-multi,
body.look-cut_paper .page.sheet .question .answer-line { margin-top:5px; }
</style>"""


def _practice_record(template, config, content):
    record = (config.get("work_order_meta") or {}).get("practice_record")
    if not record:
        return []
    return unit_references.public_table(
        dict(package_mode="unit", output_template_id=template, lesson_collection={"record": record}), content)


def _practice_table(rows):
    return render_visual({"type": "data_table", "headers": rows[0], "rows": rows[1:]}) if rows else ""


def _night_table(record, questions):
    rows = unit_references.night_rows(record, questions)
    return f'<div class="night-record">{_practice_table(rows)}</div>' if rows else ""


_NIGHT_TABLE_CSS = """<style>
  .page.sheet .night-record > .question-visual { margin:0 0 9px; padding:0; }
  .sheet .night-record .visual-table { width:100%; font-size:max(16px,var(--accommodation-font-min,0pt)) !important; }
  .sheet .night-record .visual-table :is(th,td) { padding:3px 8px; line-height:1.25; }
  .sheet .night-record { break-after:avoid; break-inside:avoid; }
  .sheet.packet-key .night-record + .packet-grid .key-answer { margin:10px 0 0; font-size:13pt; }
  .sheet.packet-key .night-key-title { break-after:avoid; margin:0 0 6px; color:var(--t-band);
    font: bold max(15pt,var(--accommodation-font-min,0pt))/1.2 var(--t-heading-font); overflow-wrap:anywhere; }
</style>"""


def render_worksheet(content: dict, config: dict, answer_key: bool = False) -> str:
    """Render a worksheet template."""
    from src.lms_agents.tools import fraction_worksheet as fractions
    from src.lms_agents.tools.slide_artwork import WORKSHEET_FIELD, encoded_art, worksheet_image_request

    title = content.get("title", "Worksheet")
    instructions = content.get("instructions", "")
    questions = content.get("questions", [])
    standards = list({q.get("standard_code", "") for q in questions if q.get("standard_code")})
    word_bank_items = content.get("word_bank", [])
    from src.lms_agents.tools.sheet_text import math_course, needs_written_work, secondary
    secondary_math = math_course(looks.meta())
    fraction_layout = (secondary_math or not secondary(looks.meta().get("grade"))) and fractions.uses_fraction_layout(content)
    image_request = worksheet_image_request(content)
    art = encoded_art(content, WORKSHEET_FIELD) if image_request else ""
    if not answer_key and content.get("scaffolds"):
        content = {**content, "scaffolds": printed_support.scaffolds(content["scaffolds"], False)}
    shown = content
    if not answer_key and looks.current():      # helps that are for the teacher stay on the key
        sc = content.get("scaffolds") if isinstance(content.get("scaffolds"), dict) else {}
        organizer = sc.get("graphic_organizer") if isinstance(sc.get("graphic_organizer"), dict) else {}
        shown = looks.student_view(content, organizer_wants_lines(organizer.get("steps")))
    fraction_example = ""
    if fraction_layout:
        if not content.get("student_support") and (answer_key or looks.current() != "cut_paper"):
            fraction_example = fractions.example_html(shown)
        scaffolds = shown.get("scaffolds")
        if isinstance(scaffolds, dict):
            shown = {**shown, "scaffolds": {k: v for k, v in scaffolds.items() if k != "worked_example"}}
    scaffolds_top, scaffolds_bottom = _render_scaffolds(shown, answer_key)
    passage_html = _passage_html(content)
    record = _practice_record("worksheet", config, content)
    repeat = content["reference_visual"]["repeat_with_questions"] if record else []

    standards_html = "".join(f'<span class="standard-badge">{s}</span>' for s in sorted(standards))

    word_bank_html = ""
    if word_bank_items:
        words = "".join(f'<span class="word-bank-word">{w}</span>' for w in word_bank_items)
        word_bank_html = f'<div class="word-bank"><div class="word-bank-title">Word Bank</div><div class="word-bank-words">{words}</div></div>'

    blocks = []
    for q in questions:
        num = q.get("question_number", "")
        text = q.get("question_text", "")
        written = secondary_math and needs_written_work(q)
        grid = secondary_math and _visual_type(q) == "coordinate_grid"
        if fraction_layout:
            text = fractions.fraction_text(text)
        if not answer_key and content.get("_checklist_format") is True and isinstance(text, str):
            # Preserve the original question and the numbered steps. A vector box
            # prints even when Chromium lacks the ballot-box character in this font.
            box = '<span class="step-box" role="img" aria-label="Check off when done"></span>'
            text, boxes = re.subn(r"(?m)^([ \t]*(?:\d+[.)][ \t]*)?)(?:☐|□|\[ \])(?=[ \t]|$)",
                                  lambda m: m[1] + box, text)
            if not boxes:
                text = box + " " + text
        diff = q.get("difficulty", "")
        pts = q.get("points", 1)
        diff_badge = f'<span class="difficulty-badge diff-{diff}">{diff}</span>' if diff and answer_key else ""
        pts_html = f'<span class="points">{pts} pt{"s" if pts > 1 else ""}</span>' if answer_key else ""

        visual_html = render_visual(_visual_for(q, answer_key))
        item = q.get("print_layout") if isinstance(q.get("print_layout"), dict) else {}
        if visual_html and item.get("labels") is True:
            # Emphasis only. _visual_for and render_visual still own every hidden label.
            visual_html = visual_html.replace('class="question-visual"', 'class="question-visual" data-print-labels="strong"', 1)
        source_grid = num in repeat
        if source_grid:
            visual_html = f'<div class="measured-pair">{_practice_table(record)}{visual_html}</div>'
        if art and str(num) == str(image_request["question_number"]):
            from html import escape
            from src.lms_agents.tools.slide_artwork import QUESTION_ART_LABEL, artwork_caption
            description = image_request["description"]
            caption = artwork_caption(config.get("work_order_meta") or looks.meta(), description)
            size = item.get("art")
            attr = f' data-print-art="{size}"' if size in ("larger", "compact") else ""
            visual_html += f'<img class="worksheet-artwork"{attr} alt="{QUESTION_ART_LABEL}" src="data:image/jpeg;base64,{art}">'
            if caption:
                visual_html += f'<small class="artwork-caption">{escape(caption)}</small>'

        answer_html = ""
        if answer_key:
            ans = q.get("answer", "")
            if fraction_layout:
                ans = fractions.fraction_text(ans)
            answer_html = f'<div style="margin-top:4px;margin-left:20px;"><span class="answer-key-answer">{ans}</span></div>'
        else:
            if num is not None and (content.get("analytic_rubric") or {}).get("question_number") == num:
                answer_html = '<div class="answer-lines-multi">' + '<div class="line"></div>' * 8 + '</div>'
            elif written:
                answer_html = '<div class="math-work-space"></div>'
            elif not answers_on_picture(q) and (not grid or not re.match(r"\s*(?:graph|plot|draw)\b", text, re.I)
                    or re.search(r"\b(?:write|find|state|choose|identify)\b", text, re.I)):
                answer_html = fractions.WORK_SPACE if fraction_layout else '<div class="answer-line"></div>'
                if not fraction_layout and not grid and not item.get("space"):
                    sketch, lines = _practice_response(q)
                    if source_grid and re.search(r"\bsketch\b", str(text), re.I):
                        sketch = True
                    if sketch:
                        # A compact source table can sit beside the sketch. A wider one
                        # wraps to its own row without shrinking the type or losing a column.
                        if visual_html and _visual_type(q) == "data_table" and not art:
                            visual_html = _paired_response(visual_html, _SKETCH_SPACE, "2.2in")
                        else:
                            visual_html += _SKETCH_SPACE
                    if lines > 1:
                        answer_html = '<div class="answer-lines-multi">' + '<div class="line"></div>' * lines + '</div>'
                        if (_visual_type(q) == "rectangle_grid" and not art and not source_grid
                                and not page_layout(content).get("work_space") and not content.get("_extra_answer_space")):
                            # Keep the full-sized grid next to the calculation when both fit.
                            visual_html = _paired_response(visual_html, answer_html, "3in")
                            answer_html = ""
            # Extra writing space is additive. Never remove a grid, a required answer line or an accommodation.
            if item.get("space") == "lines":
                answer_html += '<div data-extra-space="lines">' + '<div class="line"></div>' * 3 + '</div>'
            elif item.get("space") == "box":
                answer_html += '<div data-extra-space="box"></div>'

        graph_class = " graph-item" if grid and not (q.get("visual") or {}).get("size") else ""
        # A graph drawn small to print two across keeps boxes a student can count (Phase 183): `grid_floor`.
        floor = grid_floor(q.get("visual")) if graph_class else None
        graph_style = f' style="--grid-floor:{floor:g}px"' if floor else ""
        blocks.append(f"""
        <div class="question{graph_class}"{graph_style}>
          <div><span class="qnum">{num}</span><span class="question-text">{text}</span>{diff_badge}{pts_html}</div>
          {visual_html}
          {answer_html}
        </div>""")

    heads = section_heads(questions)
    if page_layout(content).get("columns") != "single" and two_column(questions, secondary_math=secondary_math):
        rows, pair, waiting = [], [], ""

        def row(html: str) -> None:
            nonlocal waiting
            rows.append(_with_head(waiting, html))
            waiting = ""

        for q, block, head in zip(questions, blocks, heads):
            if head:                    # a new section starts a row of its own, under its heading
                if pair:
                    row(f'<div class="q-row">{"".join(pair)}</div>')
                    pair = []
                waiting = head
            if own_row(q) or q.get("question_number") in repeat or (secondary_math and not answer_key and needs_written_work(q)):
                if pair:
                    row(f'<div class="q-row">{"".join(pair)}</div>')
                    pair = []
                row(block)
                continue
            pair.append(block)
            if len(pair) == 2:
                row(f'<div class="q-row">{"".join(pair)}</div>')
                pair = []
        if pair:
            row(f'<div class="q-row">{"".join(pair)}</div>')
        blocks = rows
    else:
        blocks = [_with_head(head, block) for head, block in zip(heads, blocks)]
    footer = _print_footer(standards_html)
    if blocks and "cer-row" not in scaffolds_bottom:
        questions_html = "".join(blocks[:-1]) + _keep(blocks[-1], scaffolds_bottom, footer)
    else:   # a writing frame is a page-sized block of its own; it keeps the footer
        questions_html = "".join(blocks) + _keep(scaffolds_bottom, footer)
    ak_label = " — Answer Key" if answer_key else ""
    kicker = "Answer Key" if answer_key else (config.get("name") or "Worksheet")
    chips = "".join(f'<span class="chip">{s}</span>' for s in sorted(standards))
    chips += f'<span class="chip">{len(questions)} questions</span>'
    if looks.current():
        band_html = looks.head(title, kicker, answer_key=answer_key)
    else:
        band_html = (f'<div class="sheet-band">\n    <div class="kicker">Lulia Lesson Lab · {kicker}{_story_kick()}</div>\n'
                     f'    <h1>{title}{ak_label}</h1>\n    <div class="meta">{chips}</div>\n  </div>')
    directions = f'<div class="instructions">{fractions.fraction_text(instructions) if fraction_layout else instructions}</div>'
    plates = _figure_plates(content)
    marker = fractions.LAYOUT_MARKER if fraction_layout else ""
    layout_class = " fraction-sheet" if fraction_layout else ""
    css = fractions.CSS if fraction_layout or art else ""
    if looks.current() == "cut_paper" and looks.meta().get("measured_unit") and (not answer_key or record):
        css += _MEASURED_UNIT_CSS
    if record:
        css += """<style>
        .sheet .measured-pair { display:flex; flex-wrap:wrap; align-items:center; justify-content:center; gap:12px; }
        .page.sheet .measured-pair > .question-visual { margin:8px 0; padding:0; max-width:100%; }
        .sheet .measured-pair :is(th,td) { padding:4px 7px; }
        .sheet .measured-pair .visual-table { font-size:max(15px,var(--accommodation-font-min,0pt)) !important; }
        </style>"""
    if any(q.get("print_layout") for q in questions):
        css += _ITEM_LAYOUT_CSS
    if secondary_math:
        room = WORK_SPACES.get(page_layout(content).get("work_space"), WORK_SPACES["medium"])
        grid_height = 184 if answer_key else 198
        css += f"""<style id="secondary-work">
        .sheet .math-work-space {{ min-height: {room}; margin: 6px 0; border-bottom: 1px solid var(--t-border); }}
        .sheet .q-row > .question.graph-item {{ padding: 4px 0 !important; margin: 2px 0 !important; }}
        .sheet .graph-item > .question-visual {{ padding: 0 !important; margin: 2px 0 !important; }}
        .sheet .graph-item > .question-visual > svg {{ width: auto; max-width: 100%; height: auto; max-height: max({grid_height}px, var(--grid-floor, 0px)); }}
        .sheet .graph-item:has(.math-work-space) {{ display: flow-root; }}
        .sheet .graph-item:has(.math-work-space) > .question-visual {{ float: left; margin: 4px 16px 0 0 !important; }}
        .sheet .graph-item > .math-work-space {{ overflow: hidden; }}
        .sheet .graph-item .answer-key-answer {{ font-weight: 500; line-height: 1.1; }}
        </style>"""
    # A bigger drawing on the first question shares page one with the boxes before it: in print it is held to the
    # height that is left (`first_drawing_cap`). Never under a passage or the fractions example, which take the page.
    first = questions[0] if questions and isinstance(questions[0], dict) else {}
    cap = None if (passage_html or fraction_example or not blocks or 'class="q-row"' in blocks[0]) else first_drawing_cap(
        _visual_for(first, answer_key), directions, [word_bank_html, scaffolds_top], page_layout(content),
        extra_px=(FIGURE_PLATES_PX + (FIGURE_CREDIT_PX if "fig-credit" in plates else 0)) if plates else 0)
    if cap:
        questions_html = questions_html.replace('<div class="question">', '<div class="question first-fit">', 1)
        css += (f'\n    <style id="first-fit">@media print {{ .sheet .question.first-fit > .question-visual > svg '
                f'{{ max-height: {cap}px; width: auto; }} }}</style>\n')
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8">{marker}<title>{title}{ak_label}</title>{_base_css()}{_SHEET_PRINT_CSS}{looks.css()}{css}</head>
<body class="sheet-body{looks.body_class()}"><div class="page sheet{layout_class}">
  {band_html}
  <div class="sheet-namebar"><span>Name</span><span class="fill"></span><span>Date</span><span class="fill"></span></div>
  {directions}
  {plates}
  {passage_html}
  {word_bank_html}
  {fraction_example}
  {scaffolds_top}
  {questions_html}
</div></body></html>"""


def render_task_cards(content: dict, config: dict, answer_key: bool = False) -> str:
    """Task cards, 2 per row with the coral number on each card, plus a
    recording sheet page (student view). The key lists every card's answer."""
    title = content.get("title", "Task Cards")
    instructions = content.get("instructions", "")
    questions = content.get("questions", []) or []
    codes = _codes_in(questions)
    kicker = config.get("name") or "Task Cards"
    chips = _code_chips(codes, [f"{len(questions)} cards"])

    cards = []
    for q in questions:
        num = q.get("question_number", "")
        text = q.get("question_text", "")
        visual_html = render_visual(_visual_for(q, answer_key))
        if answer_key:
            tail = f'<div class="key-answer"><span class="answer-key-answer">{q.get("answer", "")}</span></div>'
        else:
            tail = '<div class="answer-line"></div>'
        cards.append(f'<div class="card task-card"><span class="qnum">{num}</span>'
                     f'<div class="question-text">{text}</div>{visual_html}{tail}</div>')

    note = instructions or "Cut along the borders. Work each card and write your answer on the recording sheet."
    card_style = " cut-six" if len(questions) <= 6 and not any(q.get("visual") for q in questions) else ""

    def grid(items):
        return f'<div class="card-grid card-grid-6{card_style}">{"".join(items)}</div>'

    # Chromium can push the cutting directions onto an empty page when a grid
    # fragments. Keep the final row (a single card for odd counts) with them.
    last = len(cards) % 2 or 2
    body = grid(cards[:-last]) if len(cards) > last else ""
    body += _keep(grid(cards[-last:]), _print_footer(_code_badges(codes), cut=True))
    page1 = (f'<div class="page sheet multi">{_sheet_band(title, kicker, chips, answer_key=answer_key)}'
             f'<div class="instructions">{note}</div>'
             f'{_passage_html(content)}{body}</div>')
    if answer_key:
        return _sheet_doc(title, page1, answer_key=True)

    boxes = "".join(
        f'<div class="rec-box"><span class="qnum">{q.get("question_number", "")}</span><span class="fill"></span></div>'
        for q in questions
    )
    spacing = " roomy" if len(questions) <= 8 else ""
    page2 = (f'<div class="page sheet multi">{_sheet_band(title, f"{kicker} · Recording Sheet", chips)}{_NAMEBAR}'
             f'<div class="instructions">Write the answer to each card next to its number.</div>'
             f'<div class="rec-grid{spacing}">{boxes}</div>'
             f'<div class="footer">Made with Lulia Lesson Lab · Recording sheet</div></div>')
    return _sheet_doc(title, page1 + page2)


def ticket_fits_twice(questions, has_passage: bool = False, figures: bool = False) -> bool:
    """Whether two copies of an exit ticket share one Letter page. A deterministic
    estimate in inches (band + name bar, a line per question, more for a visual,
    the week's figure plates) against the printable height; past it the sheet
    prints one copy per page instead of clipping or spilling. A coordinate grid is
    never drawn at the 60% two copies need (Phase 183): a ticket with one prints once."""
    if has_passage or any(is_grid(q.get("visual")) for q in questions or [] if isinstance(q, dict)):
        return False
    est = 1.25 + sum(0.58 + _visual_inches(q.get("visual") if isinstance(q, dict) else None) for q in questions or [])
    est += SMALL_PLATES_IN if figures else 0
    return est * 2 + 0.35 <= 9.8


# The week's figures (Phase 175) print as lettered plates under a sheet's directions: 1.75in drawings with a caption on a
# page, 1.2in on a half page. Heights for the layout's estimates, in the same units they use.
FIGURE_PLATES_PX = 232
FIGURE_CREDIT_PX = 12          # a real photo's credit line under its caption (Phase 177)
SMALL_PLATES_IN = 1.8


def _figure_plates(content: dict, *, size: str = "sheet") -> str:
    """The week's figures this sheet prints, or "" (a sheet without them prints as before)."""
    from src.lms_agents.tools import week_figures
    return week_figures.content_plates(content, size=size)


# Until Phase 183 a stored page printed its coordinate grids smaller than a student can count on: every drawing of a
# warm-up or exit ticket at 60%, and a grade 6-12 math worksheet's graphs held to 198 px (184 on the key). The page
# carries the rule that did it, so a page drawn before can be told from one drawn since.
_OLD_TICKET_ZOOM = ".sheet .ticket .question-visual { zoom: .6; margin: 2px 0 4px 38px; padding: 0; }"
_OLD_GRAPH_CAP = re.compile(r"\.graph-item > \.question-visual > svg \{[^}]*max-height: \d+px; \}")


def shrank_grids(template_id: str, content, html: str) -> bool:
    """Whether `html`, a stored page of this sheet, prints its coordinate grids smaller than Phase 183 allows. Only a
    page that has a grid and the rule that shrank it: drawn again it changes, and every other page is left alone."""
    if not html or template_id not in ("warm_up", "exit_ticket", "worksheet") or not isinstance(content, dict):
        return False
    questions = content.get("questions")
    if not isinstance(questions, list) or not any(isinstance(q, dict) and is_grid(q.get("visual")) for q in questions):
        return False
    if template_id == "worksheet":
        return bool(_OLD_GRAPH_CAP.search(html))
    return _OLD_TICKET_ZOOM in html


# A drawing printed in the diagram box (a library diagram, a painted science picture, Phase 173) is about 3 inches tall.
_DRAWING_TYPES = ("science_drawing", "labeled_diagram", "diagram")


def _visual_inches(visual) -> float:
    if not visual:
        return 0.0
    kind = str(visual.get("type") or "").strip().lower() if isinstance(visual, dict) else ""
    if kind in _DRAWING_TYPES:
        return 3.3
    if is_grid(visual):            # a ticket prints its grid at its own size (Phase 183), up to 4 inches
        size = natural_size(visual)
        if size:
            return round(size[1] / 96 + 0.1, 2)
    return 0.65


def _ticket_record(content, questions, record):
    """Supply missing public measurements and blank working columns, never free-form scaffold text."""
    if not record or not questions or content.get("reference_visual") or content.get("shared_visual"):
        return "", questions
    if any(q.get("visual") and (not isinstance(q["visual"], dict) or q["visual"].get("type") != "rectangle_grid")
           for q in questions):
        return "", questions
    labels = [row[0] for row in record[1:]]
    if not all(isinstance(name, str) for name in labels):
        return "", questions
    sc = content.get("scaffolds") or {}
    organizer = sc.get("graphic_organizer", {}) if isinstance(sc, dict) else None
    if not isinstance(organizer, dict) or sc.get("teacher_only") or organizer.get("teacher_only"):
        return "", questions
    heads, rows = record[0], record[1:]
    columns, entries = organizer.get("columns"), organizer.get("rows")
    texts = [str(q.get("question_text") or "") for q in questions]
    # A shared typed record can be typeset once only when every question supplies it verbatim.
    prefix = "\n".join(f"{name}: {first}, {second}" for name, first, second in record) + "\n\n"
    comparison = all(t.startswith(prefix) and t[len(prefix):].strip() for t in texts)
    if comparison:
        if not any(re.search(r"\bcomparison chart\b", t, re.I) for t in texts):
            return "", questions
        if (not isinstance(columns, list) or len(columns) != 3 or columns[0] != heads[0]
                or entries != [[name, "", ""] for name in labels]):
            return "", questions
        # Whitelist the two dimension-derived headings rather than rendering a potential worked solution.
        unit = re.fullmatch(r"Length in ([a-z]+)", heads[1], re.I)
        if (not unit or heads[2] != f"Width in {unit[1]}"
                or columns[1:] != [f"Perimeter in {unit[1]}", f"Area in square {unit[1]}"]):
            return "", questions
        heads = [*heads, *columns[1:]]
        rows = [[*row, "", ""] for row in rows]
        questions = [{**q, "question_text": t[len(prefix):]} for q, t in zip(questions, texts)]
    else:
        # A named row is a reference, not a general invitation to add the week's table.
        if (organizer and (columns != heads or entries != rows)) or content.get("sources") or content.get("passage"):
            return "", questions
        if any("\n" in t for t in texts) or not any(
                re.search(rf"\buse {re.escape(name)}['’]s row\b", t, re.I) for name in labels for t in texts):
            return "", questions
    table = render_visual({"type": "data_table", "headers": heads, "rows": rows})
    kind = "ticket-record ticket-comparison" if comparison else "ticket-record"
    return f'<div class="{kind}">{table}</div>', questions


def warm_up_prompt(content: dict) -> str:
    """A short oral extension for the teacher. Never turn a partial prompt into a question."""
    from src.lms_agents.tools.lesson_collection import _field
    sc = content.get("scaffolds")
    prompt = _field(sc.get("teacher_prompt"), 201) if isinstance(sc, dict) else ""
    return prompt if len(prompt) <= 200 else ""


def _grid_responses(content, questions):
    """Use the space beside two compact single grids for ruled responses."""
    if (len(questions) != 2 or looks.current() != "cut_paper" or _accommodation_font_min(content)
            or content.get("_extra_answer_space") or content.get("student_intro")
            or content.get("sources") or content.get("passage")):
        return False
    for q in questions:
        v = q.get("visual")
        if (not isinstance(v, dict) or v.get("type") != "rectangle_grid" or v.get("compare")
                or v.get("size") or v.get("label") or q.get("question_type") != "short_answer"
                or q.get("response_mode") == "oral" or answers_on_picture(q)):
            return False
        size = natural_size(v)
        # Leave at least 340 px of the 720 px printable width for writing.
        if not size or size[0] > 332 or size[1] < 136:
            return False
    return True


def render_exit_ticket(content: dict, config: dict, answer_key: bool = False) -> str:
    """Exit ticket (half-page format): at most `max_questions` items under a
    slim band; two copies on a page with a cut line when they fit
    (`ticket_fits_twice`), otherwise one copy."""
    title = content.get("title") or config.get("name") or "Exit Ticket"
    instructions = content.get("instructions", "")
    max_q = int(config.get("max_questions") or 5)
    questions = (content.get("questions", []) or [])[:max_q]
    codes = _codes_in(questions)
    kicker = config.get("name") or "Exit Ticket"
    chips = _code_chips(codes, [f"{len(questions)} questions"])
    plates = _figure_plates(content, size="small")
    table, questions = _ticket_record(content, questions, (config.get("work_order_meta") or {}).get("ticket_record"))
    # The K-2 look prints large: one ticket to a page there. So does a ticket the teacher asked for one to a page.
    once = ticket_once(content)
    twice = (not answer_key and looks.current() != "cut_paper" and not once and not table
             and not (_accommodation_font_min(content) or content.get("_extra_answer_space"))
             and not content.get("student_intro")
             and ticket_fits_twice(questions, has_passage=bool(content.get("sources") or content.get("passage")),
                                   figures=bool(plates)))
    room = (ticket_room(content, questions, figures=bool(plates), look=looks.current())
            if once and not answer_key and not table else 0.0)

    def ticket(is_key: bool) -> str:
        beside = (config.get("template_id") == "warm_up" and not (is_key or once or twice or table or plates)
                  and _grid_responses(content, questions))
        lines = 4 if beside else 2 if table else 1
        blocks = [_q_block(q, is_key, lines=lines) for q in questions]
        if is_key and blocks:
            oral = ""
            if config.get("template_id") == "warm_up" and (prompt := warm_up_prompt(content)):
                from html import escape
                oral = ('<div style="font-size:10.5pt;line-height:1.2"><strong>Ask aloud · unscored</strong> '
                        f'{escape(prompt)}</div>')
            blocks[-1] = _keep(blocks[-1], oral + _print_footer(_code_badges(codes)))
        qs = "".join(blocks)
        if beside:
            qs = f'<div class="grid-responses">{qs}</div>'
        instr = f'<div class="instructions">{instructions}</div>' if instructions and not twice else ""
        reading = _passage_html(content) if not twice else ""
        if room and not is_key:
            # Its room is a variable the stylesheet reads, on a box of its own round the questions, so the ticket keeps
            # the markup the scan stamp looks for (`sheet_codes._TICKET_OPEN`).
            qs = f'<div class="once" style="--ticket-room: {room:g}in">{qs}</div>'
        return (f'<div class="half-page ticket">{_sheet_band(title, kicker, chips, answer_key=is_key, slim=True)}'
                f'{_NAMEBAR_SLIM}{instr}{plates}{reading}{table}{qs}</div>')

    if answer_key:
        body = ticket(True)
    elif twice:
        body = ticket(False) + '<div class="cut-line sheet-cut"></div>' + ticket(False)
    else:
        body = ticket(False)
    if table:
        body += """<style>
          .sheet .ticket .ticket-record .visual-table { width:100%; }
          .sheet .ticket .ticket-record .question-visual { margin:0 0 10px; }
          .sheet .ticket:has(.ticket-record) .question-text { white-space:pre-line; }
          .sheet .ticket .ticket-record .visual-table :is(th,td) {
            padding:4px 6px; font-size:max(15px,var(--accommodation-font-min,0pt));
          }
          body.look-cut_paper .sheet .ticket:has(.ticket-comparison) .question {
            padding:6px 12px 6px 14px; margin-bottom:7px;
          }
          body.look-cut_paper .sheet .ticket:has(.ticket-comparison) .question-text {
            font-size:max(12pt,var(--accommodation-font-min,0pt)); line-height:1.3;
          }
          body.look-cut_paper .sheet .ticket:has(.ticket-comparison) .question>div:first-child { line-height:1.3; }
          body.look-cut_paper .sheet .ticket:has(.ticket-comparison) .question-visual>svg { max-height:125px; }
          body.look-cut_paper .sheet .ticket:has(.ticket-comparison) .answer-lines-multi .line { height:28px; }
          body.look-cut_paper .sheet .ticket:has(.ticket-comparison) .key-answer { font-size:11.5pt; line-height:1.28; }
        </style>"""
    return _sheet_doc(title, f'<div class="page sheet">{body}</div>', answer_key=answer_key)


def _quiz_table(content: dict, answer_key: bool):
    """Keep a bounded reference table with the directions and requested individual tasks."""
    record, numbers = printed_support.quiz_table(content, answer_key)
    if not record:
        return "", set()
    return render_visual({"type": "data_table", "headers": record[0], "rows": record[1:]}), numbers


def _quiz_grid_rows(text):
    """A model answer can contain a rectangular array. Preserve the supplied rows in both key fields."""
    if not isinstance(text, str) or "□" not in text:
        return text
    return re.sub(r"□(?:[ \t]+□){1,15}(?:\r?\n[ \t]*□(?:[ \t]+□){1,15})+",
                  r'<span style="display:block;white-space:pre">\g<0></span>', text)


def render_quiz_test(content: dict, config: dict, answer_key: bool = False) -> str:
    """Use one assessment layout, with work space and teacher guidance for each task."""
    from src.lms_agents.tools.assessment_flow import LABELS, printed_lines, scoring_guide
    from html import escape
    title = content.get("title", "Quiz")
    instructions = content.get("instructions", "Read each question carefully. Show all work.")
    if duration := printed_support.duration_label(content):
        instructions = f'<strong>{duration}</strong> · {instructions}'
    questions = content.get("questions", []) or []
    codes = _codes_in(questions)
    total = _total_points(questions)
    kicker = LABELS.get(content.get("assessment_purpose"), "Quiz")
    chips = _code_chips(codes, [f"{len(questions)} questions", f"{_fmt_pts(total)} points"])

    body = _sheet_band(title, kicker, chips, answer_key=answer_key, score=_fmt_pts(total))
    if not answer_key:
        body += ('<div class="sheet-namebar"><span>Name</span><span class="fill"></span><span>Date</span>'
                 f'<span class="fill"></span><span class="scorebox">Score <span class="blank"></span> / {_fmt_pts(total)}</span></div>')
    body += f'<div class="instructions">{instructions}</div>'
    table, repeat = _quiz_table(content, answer_key)
    if table:
        body += _keep(table)
    top, bottom = _render_scaffolds(content, answer_key)
    intro = _figure_plates(content) + _passage_html(content) + _word_bank_html(content.get("word_bank")) + top
    body += intro
    sheet = "page sheet"
    blocks = []
    for head, q in zip(section_heads(questions), questions):
        guide = scoring_guide(q) if answer_key else ""
        if guide:
            q = {**q, "explanation": " ".join(filter(None, (q.get("explanation"), escape(guide))))}
        if answer_key:
            q = {**q, "answer": _quiz_grid_rows(q.get("answer", "")),
                 "explanation": _quiz_grid_rows(q.get("explanation", ""))}
        visual = q.get("visual")
        same = (isinstance(visual, dict) and visual.get("type") == "data_table" and table
                and all(visual.get(k) == content["reference_visual"][k] for k in ("headers", "rows")))
        number = q.get("question_number")
        reference = table if type(number) is int and number in repeat and not same else ""
        # Only the first grid can share its own copy of the directions table. Keep a separate
        # reference for readings, organizers, section headings, and the teacher's scoring guide.
        if (not blocks and not (answer_key or head or intro) and len(questions) > 1 and reference
                and isinstance(visual, dict) and visual.get("type") == "rectangle_grid"
                and page_layout(content, "quiz_test") == {"text_size": "large", "work_space": "large"}):
            sheet += " quiz-grid-start"
        block = _q_block(q, answer_key, lines=printed_lines(q), show_points=True, explanation=True,
                         quiz_reference=reference)
        blocks.append(_with_head(head, block))
    closing = f'<div class="section-total grand">Total: {_fmt_pts(total)} points</div>' if answer_key else ""
    closing += _print_footer(_code_badges(codes))
    body += "".join(blocks[:-1]) + _keep(blocks[-1] if blocks else "", closing) + bottom
    doc = _sheet_doc(title, f'<div class="{sheet}">{body}</div>', answer_key=answer_key)
    if repeat:
        css = """<style>
        .sheet .quiz-visuals { display:flex; flex-wrap:wrap; gap:8px; align-items:center; justify-content:center; }
        .sheet .quiz-visuals > .question-visual { min-width:0; max-width:100%; margin:6px 0; flex:1 1 16em; }
        .sheet .quiz-visuals > .question-visual svg { max-width:100%; height:auto; }
        .sheet .quiz-visuals :is(th,td) { padding:4px 6px; }
        /* Keep the reference and comparison organizer together without shrinking print or response space. */
        .sheet > .keep > .question-visual:has(.visual-table) { margin:0 auto 8px; }
        .sheet > .keep > .question-visual .visual-table :is(th,td) { padding:3px 8px; }
        .sheet > .scaffold { padding:6px 10px; margin-bottom:7px; }
        .sheet > .scaffold :is(ol,ul) { margin-top:0; }
        .sheet > .scaffold .scaffold-title { margin-bottom:3px; }
        /* Keep the enlarged number tab inside the card border at a page break. */
        body.look-cut_paper .sheet .question .qnum { top:-2px; left:-2px; }
        /* The answer already inherits the requested enlargement from its key-answer container. */
        .sheet .question > .key-answer .answer-key-answer { zoom:1; }
        .sheet .keep > .section-total.grand { padding-top:3px; margin:0; }
        .sheet .keep > .section-total.grand + .footer { padding-top:2px; margin-top:3px; }
        </style>"""
        doc = doc.replace("</head>", css + "</head>", 1)
    return doc


def render_flashcards(content: dict, config: dict, answer_key: bool = False) -> str:
    """Render flashcards — 8 per page, front then back."""
    title = content.get("title", "Flashcards")
    questions = content.get("questions", [])

    fronts = ""
    backs = ""
    for q in questions:
        num = q.get("question_number", "")
        text = q.get("question_text", "")
        ans = q.get("answer", "")
        fronts += f'<div class="card" style="text-align:center;display:flex;align-items:center;justify-content:center;min-height:100px;"><div><div class="card-number">{num}</div><div style="font-size:14px;font-weight:500;">{text}</div></div></div>'
        backs += f'<div class="card" style="text-align:center;display:flex;align-items:center;justify-content:center;min-height:100px;background:#FFF7ED;"><div><div class="card-number">{num}</div><div class="answer-key-answer" style="font-size:14px;">{ans}</div></div></div>'

    if answer_key:
        body = f'<h2>Answer Side</h2><div class="card-grid card-grid-8">{backs}</div>'
    else:
        body = f'<h2>Front (Terms)</h2><div class="card-grid card-grid-8">{fronts}</div><div style="page-break-before:always;"></div><h2>Back (Definitions)</h2><div class="card-grid card-grid-8">{backs}</div>'

    return f"""<!DOCTYPE html><html><head><meta charset="utf-8">{_base_css()}</head>
<body><div class="page">
  <div class="header"><div class="header-left"><h1>{title}</h1><div class="subtitle">Cut along card borders</div></div></div>
  {body}
  <div class="footer">Generated by Lulia AI</div>
</div></body></html>"""


def render_bingo(content: dict, config: dict, answer_key: bool = False) -> str:
    """Render a BINGO card with 5x5 grid."""
    title = content.get("title", "BINGO")
    questions = content.get("questions", [])
    # Use answers as bingo terms
    terms = [q.get("answer", q.get("question_text", "")) for q in questions]
    while len(terms) < 24:
        terms.append(f"Term {len(terms)+1}")
    terms = terms[:24]  # Need exactly 24 (25 - FREE)

    # Insert FREE in center (position 12)
    cells = terms[:12] + ["FREE"] + terms[12:]

    bingo_letters = "BINGO"
    header = "".join(f'<div class="bingo-header">{l}</div>' for l in bingo_letters)
    grid_cells = ""
    for i, cell in enumerate(cells):
        if cell == "FREE":
            grid_cells += '<div class="bingo-cell bingo-free">FREE</div>'
        else:
            grid_cells += f'<div class="bingo-cell">{cell}</div>'

    return f"""<!DOCTYPE html><html><head><meta charset="utf-8">{_base_css()}</head>
<body><div class="page">
  <div style="text-align:center;margin-bottom:16px;">
    <h1 style="font-size:28px;">{title}</h1>
    <div style="font-size:11px;color:#78716C;">Name: _________________ Date: _____________</div>
  </div>
  <div class="bingo-grid" style="max-width:500px;margin:0 auto;">
    {header}{grid_cells}
  </div>
  <div class="footer">Generated by Lulia AI</div>
</div></body></html>"""


def render_graphic_organizer(content: dict, config: dict, answer_key: bool = False) -> str:
    """Render graphic organizer — T-chart, Venn, or KWL."""
    title = content.get("title", "Graphic Organizer")
    layout = content.get("layout_type", config.get("layout_type", "tchart"))
    questions = content.get("questions", [])

    from html import escape
    from src.lms_agents.tools.humanities_export import source_heading
    from src.lms_agents.tools.humanities_sources import read_sources

    headings = [source_heading(source) for source in read_sources(content)]
    first = headings[0] if headings else "Category A"
    second = headings[1] if len(headings) > 1 else "Interpretation" if headings else "Category B"
    body = ""
    if layout == "venn":
        left = escape(str(content.get("venn_left") or first))
        right = escape(str(content.get("venn_right") or second))
        body = f"""
        <div class="go-venn">
          <div class="go-circle" style="background:rgba(249,115,22,0.05);">{left}</div>
          <div class="go-circle" style="background:rgba(34,197,94,0.05);">{right}</div>
        </div>"""
    elif layout == "kwl":
        body = """
        <div class="go-kwl">
          <div><div class="go-tchart-header">K — What I Know</div><div class="go-tchart-cell"></div></div>
          <div><div class="go-tchart-header">W — What I Want to Know</div><div class="go-tchart-cell" style="border-left:1px solid #E7E5E4;border-right:1px solid #E7E5E4;"></div></div>
          <div><div class="go-tchart-header">L — What I Learned</div><div class="go-tchart-cell"></div></div>
        </div>"""
    else:  # tchart
        left = escape(str(content.get("tchart_left") or first))
        right = escape(str(content.get("tchart_right") or second))
        body = f"""
        <div class="go-tchart">
          <div class="go-tchart-header">{left}</div>
          <div class="go-tchart-header">{right}</div>
          <div class="go-tchart-cell"></div>
          <div class="go-tchart-cell"></div>
        </div>"""

    heading = _sheet_band(escape(str(title)), "Graphic organizer", "", answer_key=answer_key)
    directions = escape(str(content.get("instructions") or ""))
    practice = "".join(_q_block(q, answer_key, lines=3) for q in questions if isinstance(q, dict))
    page = (f'<div class="page sheet">{heading}{_NAMEBAR}<p class="instructions">{directions}</p>'
            f'{_passage_html(content)}{body}{practice}<div class="footer">Made with Lulia Lesson Lab</div></div>')
    return _sheet_doc(escape(str(title)), page, answer_key=answer_key)


def render_morning_work(content: dict, config: dict, answer_key: bool = False) -> str:
    """Render morning work / bell ringer — compact, 3-5 problems + challenge."""
    title = content.get("title", "Morning Work")
    questions = content.get("questions", [])
    regular = questions[:-1] if len(questions) > 3 else questions
    challenge = questions[-1] if len(questions) > 3 else None

    qs_html = ""
    for q in regular:
        num = q.get("question_number", "")
        text = q.get("question_text", "")
        visual_html = render_visual(q.get("visual"))
        if answer_key:
            ans = q.get("answer", "")
            qs_html += f'<div class="question"><span class="question-number">{num}.</span><span class="question-text">{text}</span>{visual_html}<div style="margin-left:20px;margin-top:2px;"><span class="answer-key-answer">{ans}</span></div></div>'
        else:
            qs_html += f'<div class="question"><span class="question-number">{num}.</span><span class="question-text">{text}</span>{visual_html}<div class="answer-line"></div></div>'

    challenge_html = ""
    if challenge:
        ch_text = challenge.get("question_text", "")
        ch_visual = render_visual(challenge.get("visual"))
        if answer_key:
            ch_ans = challenge.get("answer", "")
            challenge_html = f'<div style="background:#FFF7ED;border:2px solid #F97316;border-radius:10px;padding:12px;margin-top:12px;"><h3 style="color:#F97316;margin-bottom:4px;">Challenge</h3><div class="question-text">{ch_text}</div>{ch_visual}<div style="margin-top:4px;"><span class="answer-key-answer">{ch_ans}</span></div></div>'
        else:
            challenge_html = f'<div style="background:#FFF7ED;border:2px solid #F97316;border-radius:10px;padding:12px;margin-top:12px;"><h3 style="color:#F97316;margin-bottom:4px;">Challenge</h3><div class="question-text">{ch_text}</div>{ch_visual}<div class="answer-line"></div></div>'

    ak = " — Answer Key" if answer_key else ""
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8">{_base_css()}</head>
<body><div class="page">
  <div style="display:flex;justify-content:space-between;align-items:center;border-bottom:2px solid #F97316;padding-bottom:8px;margin-bottom:12px;">
    <h1>{title}{ak}</h1>
    <div style="font-size:11px;color:#78716C;">Name: _____________ Date: ___________</div>
  </div>
  {qs_html}
  {challenge_html}
  <div class="footer">Generated by Lulia AI</div>
</div></body></html>"""


def _table_recap(model, recap):
    """Match a table's prose recap only with the same conclusion, units and arithmetic."""
    visual = model.get("visual")
    if (not isinstance(visual, dict) or visual.get("type") != "data_table" or recap.get("visual")
            or model.get("standard_code") or recap.get("standard_code")):
        return False

    def words(item, field):
        return " ".join(str(item.get(field) or "").casefold().split())

    def conclusion(item):
        return re.split(r":|\bbecause\b", words(item, "answer"), maxsplit=1)[0].strip()

    claim = conclusion(model)
    if len(claim.split()) < 4 or claim != conclusion(recap):
        return False
    units = set(re.findall(r"\bper\s+([a-z]{3,})\b", str(visual.get("headers") or "").casefold()))
    units &= set(re.findall(r"\bper\s+([a-z]{3,})\b", words(recap, "answer")))
    if not any(all(re.search(rf"\b{unit}s?\b", words(item, field))
                   for item in (model, recap) for field in ("problem", "answer")) for unit in units):
        return False
    number = r"[$£€]?-?\d+(?:\.\d+)?"
    for field, minimum in (("problem", 4), ("answer", 2)):
        amounts = re.findall(number, words(model, field))
        if len(amounts) < minimum or amounts != re.findall(number, words(recap, field)):
            return False

    def calculations(item):
        steps = " ".join(str(s) for s in item.get("steps") or [])
        return re.findall(rf"({number})\s*([÷×/])\s*({number})\s*=\s*({number})", steps)
    return len(calculations(model)) >= 2 and calculations(model) == calculations(recap)


def render_study_guide(content: dict, config: dict, answer_key: bool = False) -> str:
    """Study guide grouped by standard: each section has the standard's plain
    description, its vocabulary and worked example(s) from `scaffolds`, then
    the practice questions. The key adds answers and explanations."""
    title = content.get("title", "Study Guide")
    instructions = content.get("instructions", "")
    questions = content.get("questions", []) or []
    glossary = standards_glossary(content)
    sc = printed_support.study_scaffolds(content.get("scaffolds"), answer_key)

    vocab = [e for e in (sc.get("vocabulary_box") or []) if (isinstance(e, dict) and e.get("term")) or (isinstance(e, str) and e)]
    examples = [e for e in (sc.get("worked_examples") or []) if isinstance(e, dict) and (e.get("problem") or e.get("steps"))]
    single = sc.get("worked_example")
    if isinstance(single, dict) and (single.get("problem") or single.get("steps")):
        examples = [e for e in examples if not _table_recap(single, e)]
        examples.insert(0, single)

    codes = _codes_in(questions)
    for e in examples + [v for v in vocab if isinstance(v, dict)]:
        c = e.get("standard_code")
        if c and str(c) not in codes:
            codes.append(str(c))
    by_code: dict = {}
    general_qs = []
    for q in questions:
        c = q.get("standard_code") if isinstance(q, dict) else None
        (by_code.setdefault(str(c), []) if c else general_qs).append(q)

    def _for(items, code):
        return [e for e in items if isinstance(e, dict) and str(e.get("standard_code") or "") == code]

    general_vocab = [v for v in vocab if not isinstance(v, dict) or not v.get("standard_code") or str(v["standard_code"]) not in codes]
    general_examples = [e for e in examples if not e.get("standard_code") or str(e["standard_code"]) not in codes]

    kicker = config.get("name") or "Study Guide"
    chips = _code_chips(codes, [f"{len(questions)} practice questions"])
    body = _sheet_band(title, kicker, chips, answer_key=answer_key)
    if not answer_key:
        body += _NAMEBAR
    if instructions:
        body += f'<div class="instructions">{instructions}</div>'
    body += _passage_html(content)
    body += _vocab_box(general_vocab)
    if sc.get("record_table"):
        body += render_visual(sc["record_table"])
    body += "".join(_example_box(e, "Worked Example") for e in general_examples)
    if sc.get("graphic_organizer"):
        notes, _ = _render_scaffolds({"scaffolds": {"graphic_organizer": sc["graphic_organizer"]}}, packet=True)
        body += notes

    closing = ""
    sp = sc.get("self_check_prompt")
    if isinstance(sp, (str, list)) and sp:
        text = "<br>".join(str(s) for s in sp) if isinstance(sp, list) else sp
        closing = f'<div class="study-box"><div class="box-title">Check Yourself</div><div>{text}</div></div>'
    footer = _print_footer(_code_badges(codes))

    def practice(items):
        nonlocal closing, footer
        blocks = [_q_block(q, answer_key, explanation=True) for q in items]
        # A separate page with just the check and footer is easy to miss.
        if closing and items is last_group:
            blocks[-1] = _keep(blocks[-1], closing, footer)
            closing = footer = ""
        return "".join(blocks)

    last_group = general_qs or next((by_code[k] for k in reversed(codes) if by_code.get(k)), None)
    for code in codes:
        body += '<div class="study-section">'
        focus = f'<div class="focus-item">{glossary[code]}</div>' if glossary.get(code) else ""
        body += (f'<div class="day-head"><div class="day-name">{short_code(code)}</div>'
                 f'<div class="day-focus">{focus}</div></div>')
        body += _vocab_box(_for(vocab, code))
        body += "".join(_example_box(e) for e in _for(examples, code))
        qs = by_code.get(code, [])
        if qs:
            body += '<div class="try-label">Try it</div>' + practice(qs)
        body += "</div>"
    if general_qs:
        body += ('<div class="study-section"><div class="day-head"><div class="day-name">More Practice</div></div>'
                 + practice(general_qs) + "</div>")
    if footer:
        body += _keep(closing, footer)
    return _sheet_doc(title, f'<div class="page sheet">{body}</div>', answer_key=answer_key)


_KEY_TERMS_CSS = """<style>
      .sheet .kt-group { margin: 0 0 16px; }
      .sheet .kt-list { width: 100%; border-collapse: collapse; }
      .sheet .kt-list tr { break-inside: avoid; page-break-inside: avoid; }
      .sheet .kt-list td { border-bottom: 1px solid var(--t-border, #d9cfc2); padding: 8px 6px; vertical-align: top; }
      .sheet .kt-n { width: 26px; font-weight: 700; color: var(--t-band, #2F6F78); }
      .sheet .kt-term { width: 30%; font-family: var(--t-heading-font); font-size: 1.08em; font-weight: 700; color: var(--t-text, #2b2622); }
      .sheet .kt-code { display: block; margin-top: 3px; font: 600 9.5px var(--t-body-font, sans-serif); color: var(--t-text-muted, #8a8078); }
      .sheet .kt-def { line-height: 1.45; }
      .sheet .kt-ex { margin-top: 3px; font-style: italic; color: var(--t-text-secondary, #6b625b); }
      .sheet .kt-line { border-bottom: 1px solid #9a918a; height: 26px; }
      .sheet .kt-note { font-size: 11px; color: var(--t-text-secondary, #6b625b); margin: 0 0 10px; }
    </style>"""


def render_key_terms(content: dict, config: dict, answer_key: bool = False) -> str:
    """The key terms of a unit or a lesson (Phase 184): a group a lesson, each term beside what it means and an example.
    With `layout.definitions` "blank" the student copy has lines to write the meaning in, and the teacher's copy (the
    key) keeps them. The teacher's copy shows the standard each term serves."""
    import html as _html

    title = _html.escape(str(content.get("title") or "Key Terms"))
    blank = ((content.get("layout") or {}).get("definitions") == "blank")
    lines = blank and not answer_key
    groups = [g for g in content.get("groups") or [] if isinstance(g, dict) and g.get("terms")]
    codes = sorted({str(t.get("standard_code")) for g in groups for t in g["terms"] if t.get("standard_code")})
    count = sum(len(g["terms"]) for g in groups)
    kicker = config.get("name") or "Key Terms"
    body = _sheet_band(title, kicker, _code_chips(codes, [f"{count} terms"]), answer_key=blank and answer_key)
    if not answer_key and not looks.current():
        body += _NAMEBAR
    if answer_key and not blank:
        body += '<div class="kt-note">Teacher copy · the standard each term serves is under it.</div>'
    elif lines:
        body += '<div class="instructions">Write what each term means in your own words.</div>'
    for group in groups:
        rows = ""
        for term in group["terms"]:
            code = (f'<span class="kt-code">{_html.escape(short_code(term["standard_code"]))}</span>'
                    if answer_key and term.get("standard_code") else "")
            if answer_key and term.get("source_ref"):
                code += f'<span class="kt-code">{_html.escape(str(term["source_ref"]))}</span>'
            if lines:
                meaning = '<div class="kt-line"></div><div class="kt-line"></div>'
            else:
                meaning = _html.escape(str(term.get("definition") or ""))
                if term.get("example"):
                    meaning += f'<div class="kt-ex">Example: {_html.escape(str(term["example"]))}</div>'
            rows += (f'<tr><td class="kt-n">{term.get("n", "")}</td>'
                     f'<td class="kt-term">{_html.escape(str(term.get("term") or ""))}{code}</td>'
                     f'<td class="kt-def">{meaning}</td></tr>')
        head = (f'<div class="day-head"><div class="day-name">{_html.escape(str(group["title"]))}</div></div>'
                if group.get("title") and len(groups) > 1 else "")
        body += f'<div class="kt-group">{head}<table class="kt-list">{rows}</table></div>'
    body += _keep(_print_footer(_code_badges(codes)))
    doc = _sheet_doc(title, f'<div class="page sheet">{body}</div>', answer_key=blank and answer_key)
    return doc.replace("</head>", _KEY_TERMS_CSS + "</head>", 1)


def render_reading_comprehension(content: dict, config: dict, answer_key: bool = False) -> str:
    """Render reading comprehension — passage with line numbers + questions."""
    title = content.get("title", "Reading Comprehension")
    if content.get("sources"):
        return render_worksheet(content, {"name": "Close reading"}, answer_key)
    # Old reading sheets can store their source in instructions. New sheets with an explicit support
    # selection always distinguish directions, supplemental teaching and the source to analyze.
    instructions = content.get("instructions", "")
    raw_passage = content.get("passage", "" if content.get("student_support") else instructions)
    questions = content.get("questions", [])
    vocabulary = content.get("vocabulary", [])
    passage_html = _passage_html({**content, "passage": raw_passage}).replace('class="pnum"', 'class="line-number"')

    vocab_html = ""
    if vocabulary:
        vocab_items = "".join(f'<div style="margin-bottom:6px;"><span class="vocab-word">{v.get("term", v)}</span><span class="vocab-def">— {v.get("definition", "")}</span></div>' for v in vocabulary)
        vocab_html = f'<div class="vocab-sidebar"><h3 style="margin-bottom:8px;">Vocabulary</h3>{vocab_items}</div>'

    qs_html = ""
    for q in questions:
        num = q.get("question_number", "")
        text = q.get("question_text", "")
        if answer_key:
            ans = q.get("answer", "")
            qs_html += f'<div class="question"><span class="question-number">{num}.</span><span class="question-text">{text}</span><div style="margin-left:20px;margin-top:2px;"><span class="answer-key-answer">{ans}</span></div></div>'
        else:
            qs_html += f'<div class="question"><span class="question-number">{num}.</span><span class="question-text">{text}</span><div class="answer-lines-multi"><div class="line"></div><div class="line"></div></div></div>'

    ak = " — Answer Key" if answer_key else ""
    if vocab_html:
        content_area = f'<div class="two-col"><div><div class="passage">{passage_html}</div>{qs_html}</div>{vocab_html}</div>'
    else:
        content_area = f'<div class="passage">{passage_html}</div>{qs_html}'
    if content.get("student_support") and instructions:
        from html import escape
        content_area = f'<div class="instructions">{escape(instructions)}</div>' + content_area

    return f"""<!DOCTYPE html><html><head><meta charset="utf-8">{_base_css()}</head>
<body><div class="page">
  <div class="header"><div class="header-left"><h1>{title}{ak}</h1></div>
    <div class="header-right">
      <div class="field-line"><span class="field-label">Name:</span><span class="field-blank"></span></div>
      <div class="field-line"><span class="field-label">Date:</span><span class="field-blank"></span></div>
    </div>
  </div>
  {content_area}
  <div class="footer">Generated by Lulia AI</div>
</div></body></html>"""


# ---------------------------------------------------------------------------
# Main dispatcher
# ---------------------------------------------------------------------------

def render_word_search(content: dict, config: dict, answer_key: bool = False) -> str:
    """Render a word search puzzle."""
    from src.lms_agents.tools.puzzle_generators import generate_word_search

    title = content.get("title", "Word Search")
    questions = content.get("questions", [])
    words = [q.get("answer", q.get("question_text", "")) for q in questions]
    words = [w for w in words if w and len(w) <= 15]
    grid_size = config.get("grid_size", 15)

    puzzle = generate_word_search(words, grid_size=grid_size)
    grid = puzzle["solution_grid"] if answer_key else puzzle["grid"]

    grid_html = '<table style="border-collapse:collapse;margin:0 auto;">'
    for r, row in enumerate(grid):
        grid_html += "<tr>"
        for c, cell in enumerate(row):
            # In answer key, highlight placed letters
            bg = ""
            if answer_key and puzzle["solution_grid"][r][c] != ".":
                bg = "background:#FFF7ED;font-weight:700;color:#F97316;"
            display = cell if cell != "." else ""
            grid_html += f'<td style="width:28px;height:28px;text-align:center;font-size:14px;font-family:monospace;border:1px solid #E7E5E4;{bg}">{display}</td>'
        grid_html += "</tr>"
    grid_html += "</table>"

    words_html = '<div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:16px;justify-content:center;">'
    for w in puzzle["words"]:
        strike = "text-decoration:line-through;color:#A8A29E;" if answer_key else ""
        words_html += f'<span style="font-size:13px;font-weight:500;padding:2px 10px;border:1px solid #E7E5E4;border-radius:6px;{strike}">{w}</span>'
    words_html += "</div>"

    ak = " — Answer Key" if answer_key else ""
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8">{_base_css()}</head>
<body><div class="page">
  <div style="text-align:center;margin-bottom:16px;">
    <h1>{title}{ak}</h1>
    <div style="font-size:11px;color:#78716C;">Name: _________________ Date: _____________</div>
    <p style="font-size:12px;color:#78350F;margin-top:8px;">Find all {len(puzzle['words'])} hidden words in the grid below!</p>
  </div>
  {grid_html}
  {words_html}
  <div class="footer">Generated by Lulia AI</div>
</div></body></html>"""


def render_crossword(content: dict, config: dict, answer_key: bool = False) -> str:
    """Render a crossword puzzle."""
    from src.lms_agents.tools.puzzle_generators import generate_crossword

    title = content.get("title", "Crossword")
    questions = content.get("questions", [])
    clues = [{"clue": q.get("question_text", ""), "answer": q.get("answer", "")} for q in questions]

    puzzle = generate_crossword(clues, grid_size=config.get("grid_size", 20))
    grid = puzzle["solution_grid"] if answer_key else puzzle["grid"]
    numbers = puzzle["numbers_grid"]

    # Trim grid to used area
    min_r, max_r, min_c, max_c = 999, 0, 999, 0
    for r in range(len(grid)):
        for c in range(len(grid[0])):
            if grid[r][c] is not None:
                min_r, max_r = min(min_r, r), max(max_r, r)
                min_c, max_c = min(min_c, c), max(max_c, c)
    if min_r > max_r:
        min_r, max_r, min_c, max_c = 0, 10, 0, 10

    grid_html = '<table style="border-collapse:collapse;margin:0 auto;">'
    for r in range(min_r, max_r + 1):
        grid_html += "<tr>"
        for c in range(min_c, max_c + 1):
            cell = grid[r][c]
            num = numbers[r][c]
            if cell is None:
                grid_html += '<td style="width:28px;height:28px;background:#1C1917;"></td>'
            else:
                num_html = f'<span style="position:absolute;top:1px;left:2px;font-size:8px;color:#A8A29E;">{num}</span>' if num else ""
                display = cell if answer_key else ""
                grid_html += f'<td style="width:28px;height:28px;border:1px solid #E7E5E4;position:relative;text-align:center;font-size:14px;font-weight:600;">{num_html}{display}</td>'
        grid_html += "</tr>"
    grid_html += "</table>"

    across_html = "<div style='margin-top:16px;'><h3 style='color:#F97316;'>Across</h3>"
    for c in puzzle["across_clues"]:
        across_html += f"<div style='font-size:12px;margin:2px 0;'><strong>{c['number']}.</strong> {c['clue']}</div>"
    across_html += "</div>"

    down_html = "<div style='margin-top:12px;'><h3 style='color:#F97316;'>Down</h3>"
    for c in puzzle["down_clues"]:
        down_html += f"<div style='font-size:12px;margin:2px 0;'><strong>{c['number']}.</strong> {c['clue']}</div>"
    down_html += "</div>"

    ak = " — Answer Key" if answer_key else ""
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8">{_base_css()}</head>
<body><div class="page">
  <div style="text-align:center;margin-bottom:12px;">
    <h1>{title}{ak}</h1>
    <div style="font-size:11px;color:#78716C;">Name: _________________ Date: _____________</div>
  </div>
  {grid_html}
  <div style="display:grid;grid-template-columns:1fr 1fr;gap:16px;">{across_html}{down_html}</div>
  <div class="footer">Generated by Lulia AI</div>
</div></body></html>"""


def render_board_game(content: dict, config: dict, answer_key: bool = False) -> str:
    """Render a board game with a path of spaces."""
    from src.lms_agents.tools.puzzle_generators import generate_board_game

    title = content.get("title", "Board Game")
    questions = content.get("questions", [])
    total = config.get("total_spaces", 36)

    puzzle = generate_board_game(questions, total_spaces=total)

    # Render as a grid of spaces
    cols = 6
    spaces_html = '<div style="display:grid;grid-template-columns:repeat(6,1fr);gap:6px;">'
    for s in puzzle["spaces"]:
        if s["type"] == "start":
            bg = "background:#F97316;color:white;font-weight:700;"
        elif s["type"] == "finish":
            bg = "background:#22C55E;color:white;font-weight:700;"
        elif s["type"] == "question":
            bg = "background:#FFF7ED;border:2px solid #F97316;"
        elif s["type"] == "special":
            bg = "background:#FEF3C7;border:1px solid #D97706;"
        else:
            bg = "background:white;border:1px solid #E7E5E4;"
        label = s["label"][:20]
        spaces_html += f'<div style="border-radius:10px;padding:8px 4px;text-align:center;font-size:10px;min-height:50px;display:flex;align-items:center;justify-content:center;{bg}">{label}</div>'
    spaces_html += "</div>"

    # Question cards
    q_cards = ""
    q_spaces = [s for s in puzzle["spaces"] if s["type"] == "question"]
    for s in q_spaces:
        ans_html = f'<div class="answer-key-answer" style="margin-top:4px;">{s["answer"]}</div>' if answer_key else ""
        q_cards += f'<div class="card"><div class="card-number">{s["label"]}</div><div class="question-text">{s["question"]}</div>{ans_html}</div>'

    ak = " — Answer Key" if answer_key else ""
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8">{_base_css()}</head>
<body><div class="page">
  <div class="header"><div class="header-left"><h1>{title}{ak}</h1><div class="subtitle">{puzzle['instructions']}</div></div></div>
  {spaces_html}
  <div style="margin-top:16px;"><h2>Question Cards</h2></div>
  <div class="card-grid card-grid-6">{q_cards}</div>
  <div class="footer">Generated by Lulia AI &middot; Needs: 1 die, game pieces</div>
</div></body></html>"""


def render_scavenger_hunt(content: dict, config: dict, answer_key: bool = False) -> str:
    """Render scavenger hunt clue cards + teacher guide."""
    from src.lms_agents.tools.puzzle_generators import generate_scavenger_hunt

    title = content.get("title", "Scavenger Hunt")
    questions = content.get("questions", [])

    puzzle = generate_scavenger_hunt(questions)

    if answer_key:
        # Teacher guide
        guide_html = ""
        for s in puzzle["stations"]:
            guide_html += f"""
            <div class="card" style="margin-bottom:8px;">
              <div class="card-number">{s['station_number']}</div>
              <div style="font-size:11px;color:#F97316;font-weight:600;">Location: {s['location']}</div>
              <div class="question-text" style="margin:4px 0;">{s['question']}</div>
              <div class="answer-key-answer">{s['answer']}</div>
            </div>"""
        setup = "<br>".join(puzzle["teacher_setup"])
        return f"""<!DOCTYPE html><html><head><meta charset="utf-8">{_base_css()}</head>
<body><div class="page">
  <div class="header"><div class="header-left"><h1>{title} — Teacher Guide</h1></div></div>
  <div class="instructions">Setup Instructions:<br>{setup}</div>
  {guide_html}
  <div class="footer">Generated by Lulia AI</div>
</div></body></html>"""
    else:
        # Student clue cards
        cards = ""
        for s in puzzle["stations"]:
            cards += f"""
            <div class="card">
              <div class="card-number">{s['station_number']}</div>
              <div style="font-size:11px;color:#F97316;font-weight:600;">Station {s['station_number']}</div>
              <div class="question-text" style="margin:6px 0;">{s['question']}</div>
              <div class="answer-line"></div>
              <div style="margin-top:8px;font-size:11px;color:#78716C;font-style:italic;">{s['next_clue']}</div>
            </div>"""
        return f"""<!DOCTYPE html><html><head><meta charset="utf-8">{_base_css()}</head>
<body><div class="page">
  <div style="text-align:center;margin-bottom:12px;">
    <h1>{title}</h1>
    <p style="font-size:12px;color:#78350F;">{puzzle['instructions']}</p>
    <div style="font-size:11px;color:#78716C;margin-top:4px;">Name: _________________ Date: _____________</div>
  </div>
  <div class="card-grid card-grid-6">{cards}</div>
  <div class="footer">Generated by Lulia AI &middot; Cut cards and place at locations</div>
</div></body></html>"""


def render_escape_room(content: dict, config: dict, answer_key: bool = False) -> str:
    """Render escape room puzzle cards + recording sheet."""
    from src.lms_agents.tools.puzzle_generators import generate_escape_room

    title = content.get("title", "Escape Room")
    questions = content.get("questions", [])
    num_stages = config.get("num_stages", 4)

    puzzle = generate_escape_room(questions, num_stages=num_stages)

    if answer_key:
        guide = ""
        for s in puzzle["stages"]:
            guide += f"""
            <div class="card" style="margin-bottom:8px;">
              <div class="card-number">{s['stage_number']}</div>
              <h3>{s['name']}</h3>
              <div class="question-text" style="margin:4px 0;">{s['question']}</div>
              <div class="answer-key-answer">Answer: {s['answer']}</div>
              <div style="font-size:11px;color:#F97316;font-weight:600;">Code digit: {s['code_digit']}</div>
            </div>"""
        return f"""<!DOCTYPE html><html><head><meta charset="utf-8">{_base_css()}</head>
<body><div class="page">
  <div class="header"><div class="header-left"><h1>{title} — Teacher Guide</h1></div></div>
  <div style="background:#FFF7ED;border:2px solid #F97316;border-radius:14px;padding:12px;text-align:center;margin-bottom:16px;">
    <div style="font-size:12px;color:#78350F;font-weight:600;">FINAL LOCK CODE</div>
    <div style="font-size:28px;font-weight:700;color:#F97316;letter-spacing:8px;">{puzzle['final_code']}</div>
  </div>
  {guide}
  <div class="footer">Generated by Lulia AI</div>
</div></body></html>"""
    else:
        stages = ""
        for s in puzzle["stages"]:
            stages += f"""
            <div class="card" style="margin-bottom:8px;">
              <div class="card-number">{s['stage_number']}</div>
              <h3>{s['name']}</h3>
              <div style="font-size:11px;color:#78716C;margin-bottom:4px;">{s['description']}</div>
              <div class="question-text" style="margin:6px 0;">{s['question']}</div>
              <div class="answer-line"></div>
              <div style="margin-top:6px;font-size:11px;color:#F97316;">Code digit #{s['stage_number']}: ____</div>
            </div>"""

        code_boxes = "".join(f'<div style="width:40px;height:50px;border:2px solid #F97316;border-radius:10px;display:inline-flex;align-items:center;justify-content:center;font-size:24px;margin:0 4px;">&nbsp;</div>' for _ in puzzle["stages"])

        return f"""<!DOCTYPE html><html><head><meta charset="utf-8">{_base_css()}</head>
<body><div class="page">
  <div style="text-align:center;margin-bottom:12px;">
    <h1>{title}</h1>
    <p style="font-size:12px;color:#78350F;">{puzzle['instructions']}</p>
    <div style="font-size:11px;color:#78716C;margin-top:4px;">Name: _________________ Date: _____________</div>
  </div>
  {stages}
  <div style="text-align:center;margin-top:16px;padding:16px;border:2px solid #F97316;border-radius:14px;background:#FFF7ED;">
    <div style="font-size:12px;font-weight:600;color:#78350F;margin-bottom:8px;">ENTER THE LOCK CODE</div>
    {code_boxes}
  </div>
  <div class="footer">Generated by Lulia AI</div>
</div></body></html>"""


def render_vocab_cards(content: dict, config: dict, answer_key: bool = False) -> str:
    """Cut-apart references. Keep each term, meaning and example on the same card."""
    from html import escape
    title = escape(str(content.get("title") or "Vocabulary cards"))
    questions = content.get("questions") or []
    meta = config.get("work_order_meta") or {}
    level = str(meta.get("grade", "")).lower()
    junior = level in {"k", "0", "1", "2"}
    senior = level in {"9", "10", "11", "12"}
    subject = escape(str(meta.get("subject") or "Vocabulary"))
    # Long entries get a wider strip instead of tiny type.
    longest = max((sum(len(str(q.get(k) or "")) for k in ("question_text", "answer", "explanation"))
                   for q in questions), default=0)
    wide = longest > (165 if junior else 240)
    count = (2 if longest > 480 else 3) if wide else (4 if junior else 6)
    # A shared table at the top of the page would be lost when the cards are cut.
    # Reserve one full-width strip per term, with the record beside the example.
    # Give longer text, pictographs and larger tables a page to themselves.
    tables = [q["visual"] for q in questions if isinstance(q.get("visual"), dict)
              and q["visual"].get("type") == "data_table"]
    stacked = longest > (250 if junior else 340)
    for table in tables:
        headers, rows = table.get("headers"), table.get("rows")
        if not isinstance(headers, list) or not headers or not isinstance(rows, list) or not rows:
            raise ValueError("A vocabulary card needs a complete data table.")
        if any(not (isinstance(row, list) and len(row) == len(headers)
                    or isinstance(row, dict) and all(h in row for h in headers)) for row in rows):
            raise ValueError("A vocabulary card row does not match the table headings.")
        stacked |= (len(headers) > 2 or len(rows) > 4 or bool(table.get("picture_counts"))
                    or len(str(table.get("label") or "")) > 100
                    or any(len(str(value)) > 16 for row in [headers, *rows]
                           for value in (row.values() if isinstance(row, dict) else row)))
    if tables:
        wide, count = True, 1 if stacked else 2
    groups = [questions[start:start + count] for start in range(0, len(questions), count)] or [[]]
    css = """
      .page.sheet.lexicon { color:#1e332e; --accent:#174e42; --paper:#f1f5ed; --line:#82958e;
          font: 11.5pt/1.38 Arial,sans-serif; }
      .lexicon header { border-top:4px solid var(--accent); margin-bottom:17px; }
      .lexicon .edition { display:flex; justify-content:space-between; align-items:baseline;
          gap:14px; padding:8px 0; font-size:10pt; color:var(--accent); }
      .lexicon .edition strong { font:700 16pt Georgia,serif; letter-spacing:-.6px; }
      .lexicon h1 { margin:3px 0 5px; font:700 25pt/1.08 Georgia,serif; letter-spacing:-.6px; }
      .lexicon .cut { font-size:10.5pt; margin:0; }
      .lexicon .terms { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:9px; }
      .lexicon.wide .terms { grid-template-columns:minmax(0,1fr); }
      .lexicon article { border:1.3px dashed var(--line); padding:15px; min-height:2.52in;
          break-inside:avoid; display:flex; gap:10px; flex-direction:column; overflow-wrap:anywhere; }
      .lexicon h2 { display:flex; align-items:baseline; gap:10px; color:var(--accent);
          margin:0; font:700 18pt/1.1 Georgia,serif; border-bottom:1px solid var(--line); padding-bottom:10px; }
      .lexicon h2 span { border:1px solid var(--accent); border-radius:50%; flex-shrink:0;
          min-width:26px; text-align:center; font:700 10pt/24px Arial,sans-serif; }
      .lexicon .meaning { margin:0; }
      .lexicon .example { margin-top:auto; background:var(--paper); border-left:3px solid var(--accent);
          padding:8px 11px; font-size:11pt; }
      .lexicon .example b { display:block; font-size:9pt; color:var(--accent);
          letter-spacing:1px; text-transform:uppercase; margin-bottom:3px; }
      .lexicon .draw { flex:1; min-height:62px; color:#455e54; font-size:10pt; border-top:1px dotted var(--line); }
      .page.sheet.lexicon.early { font-size:14pt; --accent:#754323; --paper:#fff6db; }
      .lexicon.early article { min-height:3.65in; }
      .lexicon.early h2 { font:700 20pt/1.15 Arial,sans-serif; }
      .lexicon.early .example { font-size:13pt; }
      .page.sheet.lexicon.advanced { --accent:#203d61; --paper:#f1f4fa; }
      .lexicon.advanced h2 span { border-radius:0; }
      .lexicon header,.lexicon .edition { overflow-wrap:anywhere; }
      .lexicon .entry { display:grid; grid-template-columns:minmax(0,1.45fr) minmax(0,1fr);
          gap:16px; align-items:start; }
      .lexicon .entry.stacked { grid-template-columns:minmax(0,1fr); }
      .lexicon .entry .copy { display:flex; flex-direction:column; gap:10px; }
      .lexicon .entry .question-visual { margin:0; padding:0; min-width:0; }
      .lexicon .entry .visual-table { width:100%; table-layout:fixed; font-size:11pt !important;
          font-variant-numeric:tabular-nums; line-height:1.2; }
      .lexicon.early .entry .visual-table { font-size:13pt !important; }
      .lexicon .entry .visual-table[data-counts] { table-layout:auto; }
      .lexicon .entry .visual-table :is(th,td) { border:1px solid var(--line); padding:6px 8px; }
      .lexicon .entry .visual-table th { background:var(--paper); color:var(--accent); }
      .lexicon .entry .visual-label { color:inherit; font:10.5pt/1.28 Arial,sans-serif; }
      @media screen and (max-width:600px) { .lexicon .entry { grid-template-columns:minmax(0,1fr); } }
    """
    # Match the source lesson’s heading, rule and callout colors across the package.
    if palette := looks.subject_theme(meta, config.get("print_theme"), content.get("title")):
        css += (f".page.sheet.lexicon {{ --accent:{palette.dark}; --paper:{palette.soft}; color:{palette.dark}; }}"
                f".lexicon h1,.lexicon h2 {{ font-family:{palette.display}; }}")
    style = ("early" if junior else "advanced" if senior else "middle") + (" wide" if wide else "")
    pages = []
    for group, items in enumerate(groups, 1):
        cards = []
        for q in items:
            word, definition, example, number = (
                escape(str(q.get(k) or "")) for k in ("question_text", "answer", "explanation", "question_number")
            )
            detail = f'<div class="example"><b>Example</b>{example}</div>' if example else ""
            if not answer_key and (junior or not example):
                detail += '<div class="draw">Draw an example</div>'
            body = f'<p class="meaning">{definition}</p>{detail}'
            if isinstance(q.get("visual"), dict) and q["visual"].get("type") == "data_table":
                table_html = render_visual(_visual_for(q, answer_key))
                if '<table class="visual-table"' not in table_html:
                    raise ValueError("The vocabulary card table could not be printed.")
                layout = "entry stacked" if stacked else "entry"
                body = f'<div class="{layout}"><div class="copy">{body}</div>{table_html}</div>'
            cards.append(f'<article><h2><span>{number}</span>{word}</h2>{body}</article>')
        study = escape(str(content.get("instructions") or "Cover each definition and explain the word in your own words."))
        label = "Teacher reference" if answer_key else f"Cut along the dashed lines. {study}"
        pages.append(f'<div class="page sheet multi lexicon {style}"><header><div class="edition">'
                     f'<strong>Lulia</strong><span>{subject} · Vocabulary cards</span><span>{group} / {len(groups)}</span></div>'
                     f'<h1>{title}</h1><p class="cut">{label}</p></header><div class="terms">{"".join(cards)}</div></div>')
    return _sheet_doc(title, "".join(pages), answer_key=answer_key).replace("</head>", f"<style>{css}</style></head>", 1)


def render_anchor_chart(content: dict, config: dict, answer_key: bool = False) -> str:
    """Render anchor chart — large-format reference poster."""
    title = content.get("title", "Anchor Chart")
    questions = content.get("questions", [])
    instructions = content.get("instructions", "")

    key_points = ""
    for q in questions[:6]:
        text = q.get("question_text", "")
        ans = q.get("answer", "")
        key_points += f'<div style="margin-bottom:10px;padding:8px 12px;background:var(--t-primary-bg);border-radius:10px;"><div style="font-weight:600;color:var(--t-text);font-size:14px;">{text}</div><div style="font-size:12px;color:var(--t-text-secondary);margin-top:2px;">{ans}</div></div>'

    return f"""<!DOCTYPE html><html><head><meta charset="utf-8">{_base_css()}</head>
<body><div class="page" style="border:3px solid var(--t-primary);border-radius:16px;">
  <div style="text-align:center;margin-bottom:16px;padding-bottom:12px;border-bottom:2px solid var(--t-primary);">
    <h1 style="font-size:28px;">{title}</h1>
    <p style="font-size:13px;color:var(--t-text-secondary);">{instructions}</p>
  </div>
  <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;">
    <div>{key_points}</div>
    <div style="border:2px dashed var(--t-border);border-radius:14px;display:flex;align-items:center;justify-content:center;min-height:200px;"><span style="font-size:12px;color:var(--t-text-muted);">Visual / Diagram Area</span></div>
  </div>
  <div style="margin-top:16px;background:var(--t-primary-lightest);border:2px solid var(--t-primary-lighter);border-radius:14px;padding:14px;text-align:center;">
    <h3 style="color:var(--t-primary);margin-bottom:4px;">Remember!</h3>
    <p style="font-size:13px;color:var(--t-primary-darkest);">{questions[-1].get('answer', '') if questions else 'Key takeaway goes here'}</p>
  </div>
  <div class="footer">Generated by Lulia AI</div>
</div></body></html>"""


def render_homework_packet(content: dict, config: dict, answer_key: bool = False) -> str:
    """Print a weekly overview followed by one page per selected homework night.
    Each page names the day and explains its standards. The last night includes
    the parent signature. The key groups answers and point totals by night."""
    title = content.get("title", "Homework Packet")
    instructions = content.get("instructions", "")
    questions = content.get("questions", []) or []
    glossary = standards_glossary(content)
    days = packet_days(questions, content.get("packet_nights"))
    n = len(days)
    record = _practice_record("homework_packet", config, content)
    if record:
        content = {**content, "scaffolds": unit_references.packet_scaffolds(content, answer_key)}
    all_codes = _codes_in(questions)
    kicker = config.get("name") or "Homework Packet"
    scaffolds_top, scaffolds_bottom = _render_scaffolds(content, answer_key, packet=True)
    passage_html = _passage_html(content)
    word_bank_html = _word_bank_html(content.get("word_bank"))
    chips_all = _code_chips(all_codes, [f"{len(questions)} questions", f"{n} night{'s' if n != 1 else ''}"])

    if answer_key:
        # A two-column grid and the reference table can push a full-size banner
        # onto its own page. Keep a compact, identifiable title with every key.
        nightly_titles = record and days and all(len(d["questions"]) <= 2 for d in days)
        body = "" if nightly_titles else _sheet_band(title, kicker, chips_all, answer_key=True)
        if record:
            body += _NIGHT_TABLE_CSS
        grand = 0.0
        for d in days:
            head = _day_head(d, _codes_in(d["questions"]), glossary)
            if nightly_titles:
                head = f'<h1 class="night-key-title">{title} — Answer Key</h1>' + head
            head += _night_table(record, d["questions"])
            blocks = [_q_block(q, True, show_points=True) for q in d["questions"]]
            sub = _total_points(d["questions"])
            grand += sub
            totals = f'<div class="section-total">{d["label"]}: {_fmt_pts(sub)} point{"s" if sub != 1 else ""}</div>'
            if d["index"] == n:
                totals += f'<div class="section-total grand">Total: {_fmt_pts(grand)} point{"s" if grand != 1 else ""}</div>'
                totals += _print_footer(_code_badges(all_codes))
            if record and len(blocks) <= 2:
                grid = "packet-grid one" if len(blocks) == 1 else "packet-grid"
                body += _keep(head, f'<div class="{grid}">{"".join(blocks)}</div>', totals)
            else:
                body += head + "".join(blocks[:-1]) + _keep(blocks[-1], totals)
        if not days:
            body += '<div class="instructions">No questions yet.</div>' + _print_footer("")
        return _sheet_doc(title, f'<div class="page sheet packet-key">{body}</div>', answer_key=True)

    if not days:
        empty = f'<div class="page sheet">{_sheet_band(title, kicker, "")}{_NAMEBAR}<div class="instructions">No questions yet.</div></div>'
        return _sheet_doc(title, empty)

    # Cover: the week at a glance, so every night page is questions only.
    span = ", Monday through Thursday, and a Friday review" if n == PACKET_DAYS else ""
    week_rows = "".join(
        f'<div class="week-row"><div class="week-day">{d["label"]}</div><div class="week-focus">'
        + (_day_topic(d) or ("Mixed practice " if d["review"] else ""))
        + "".join(f'<span class="code">{short_code(c)}</span>' for c in _codes_in(d["questions"]))
        + f'<span class="week-count">{len(d["questions"])} question{"s" if len(d["questions"]) != 1 else ""}</span></div></div>'
        for d in days
    )
    cover = _sheet_band(title, f"{kicker} · This Week", chips_all) + _NAMEBAR
    cover += (f'<div class="packet-note">One page each night{span}. '
              "A grown-up signs the last page when the packet is done.</div>")
    if instructions:
        cover += f'<div class="instructions">{instructions}</div>'
    cover += passage_html
    standards = ('<div class="week standards-list"><div class="week-title">The standards, in plain words</div>'
                 f'{_focus_items(all_codes, glossary)}</div>') if all_codes else ""
    cover += ('<div class="cover-cols">'
              f'<div class="week"><div class="week-title">This week</div>{week_rows}</div>'
              f'{standards}{word_bank_html}{scaffolds_top}</div>')
    cover += f'<div class="footer">Made with Lulia Lesson Lab · {title} · cover</div>'
    pages = f'<div class="page sheet multi packet-page packet-cover">{cover}</div>'
    if record:
        pages += _NIGHT_TABLE_CSS

    for d in days:
        codes = _codes_in(d["questions"])
        chips = _code_chips(codes, [f"{len(d['questions'])} questions", f"Night {d['index']} of {n}"])
        page = _sheet_band(title, f"{kicker} · {d['label']}", chips) + _NAMEBAR
        # This band already names the night. Keep any curriculum details in a separate heading.
        if not record or codes or _day_topic(d) or d["review"] or looks.current() != "cut_paper":
            page += _day_head(d, codes, glossary)
        if instructions:
            page += f'<div class="instructions">{instructions}</div>'
        page += _night_table(record, d["questions"])
        grid_cls = "packet-grid one" if len(d["questions"]) == 1 else "packet-grid"
        # A single row leaves room for a model and its explanation. Preserve the closing
        # writing frame and avoid displacing another row on a busier night.
        single_row = len(d["questions"]) <= 2 and not (d["index"] == n and "cer-row" in scaffolds_bottom)
        blocks = []
        for q in d["questions"]:
            sketch, lines = _practice_response(q, night_count=len(d["questions"])) if single_row else (False, 1)
            blocks.append(_q_block(q, False, lines=lines, sketch=sketch))
        odd = len(blocks) > 1 and len(blocks) % 2 == 1
        closing = ""
        if d["index"] == n:
            closing = (scaffolds_bottom
                       + '<div class="sign-block"><span>Parent/Guardian Signature</span><span class="fill"></span>'
                       '<span>Date</span><span class="fill"></span></div>'
                       '<div class="sign-note"><span>Teacher note</span><span class="fill"></span></div>')
            # An odd night leaves the grid's last cell empty: the self-check and the
            # signature go there instead of onto a page of their own.
            if odd and "cer-row" not in scaffolds_bottom:
                blocks.append(f'<div class="question closing-cell">{closing}</div>')
                closing, odd = "", False
        if odd:   # the last question takes the whole row
            blocks[-1] = blocks[-1].replace('<div class="question">', '<div class="question wide">', 1)
        # The last row, the signature and the footer print as one block.
        k = 1 if (odd or len(blocks) < 2) else 2
        if blocks[:-k]:
            page += f'<div class="{grid_cls}">{"".join(blocks[:-k])}</div>'
        page += _keep(f'<div class="{grid_cls}">{"".join(blocks[-k:])}</div>', closing,
                      f'<div class="footer">Made with Lulia Lesson Lab · {title} · night {d["index"]} of {n}</div>')
        last = " last-night" if d["index"] == n else ""
        pages += f'<div class="page sheet multi packet-page{last}">{page}</div>'
    return _sheet_doc(title, pages)


def render_sub_plans(content: dict, config: dict, answer_key: bool = False) -> str:
    """Render substitute teacher plans."""
    title = content.get("title", "Substitute Teacher Plans")
    instructions = content.get("instructions", "")
    questions = content.get("questions", [])

    activities = ""
    for q in questions:
        activities += f'<div style="margin-bottom:10px;padding:10px;background:var(--t-primary-bg);border-radius:10px;"><div style="font-weight:600;color:var(--t-text);">{q.get("question_text", "")}</div><div style="font-size:12px;color:var(--t-text-secondary);margin-top:2px;">{q.get("answer", "")}</div></div>'

    return f"""<!DOCTYPE html><html><head><meta charset="utf-8">{_base_css()}</head>
<body><div class="page">
  <div class="header"><div class="header-left"><h1>{title}</h1><div class="subtitle">Emergency Lesson Plan</div></div>
    <div class="header-right"><div class="field-line"><span class="field-label">Date:</span><span class="field-blank"></span></div><div class="field-line"><span class="field-label">Sub Name:</span><span class="field-blank"></span></div></div>
  </div>
  <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:16px;">
    <div style="background:var(--t-bg-tint);border-radius:10px;padding:10px;"><h3>Schedule Overview</h3><div style="font-size:12px;color:var(--t-text-secondary);">{instructions or 'See posted schedule'}</div></div>
    <div style="background:var(--t-bg-tint);border-radius:10px;padding:10px;"><h3>Seating Chart</h3><div style="font-size:11px;color:var(--t-text-muted);">See posted seating chart at front of room</div></div>
  </div>
  <h2>Activities</h2>
  {activities}
  <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:16px;">
    <div style="background:var(--t-primary-bg);border:1px solid var(--t-primary-lighter);border-radius:10px;padding:10px;"><h3 style="color:var(--t-primary);">Early Finishers</h3><p style="font-size:12px;color:var(--t-text-secondary);">Silent reading, vocabulary review, or enrichment worksheet in the sub folder.</p></div>
    <div style="background:var(--t-bg-tint);border:1px solid var(--t-border);border-radius:10px;padding:10px;"><h3>Behavior Notes</h3><div style="min-height:60px;"></div></div>
  </div>
  <div class="footer">Generated by Lulia AI</div>
</div></body></html>"""


def render_parent_newsletter(content: dict, config: dict, answer_key: bool = False) -> str:
    """Render parent newsletter — what we learned, upcoming, vocabulary, ways to help."""
    title = content.get("title", "Classroom Newsletter")
    instructions = content.get("instructions", "")
    questions = content.get("questions", [])

    learned = questions[:3] if len(questions) >= 3 else questions
    upcoming = questions[3:6] if len(questions) >= 6 else []
    vocab = questions[6:] if len(questions) > 6 else []

    learned_html = "<ul style='font-size:12px;color:var(--t-text-secondary);padding-left:16px;'>" + "".join(f"<li style='margin-bottom:4px;'>{q.get('question_text', '')}</li>" for q in learned) + "</ul>"
    upcoming_html = "<ul style='font-size:12px;color:var(--t-text-secondary);padding-left:16px;'>" + "".join(f"<li style='margin-bottom:4px;'>{q.get('question_text', '')}</li>" for q in upcoming) + "</ul>" if upcoming else "<p style='font-size:12px;color:var(--t-text-muted);'>Stay tuned!</p>"
    vocab_html = "<div style='display:flex;flex-wrap:wrap;gap:6px;'>" + "".join(f"<span class='word-bank-word'>{q.get('answer', q.get('question_text', ''))}</span>" for q in vocab) + "</div>" if vocab else ""

    return f"""<!DOCTYPE html><html><head><meta charset="utf-8">{_base_css()}</head>
<body><div class="page">
  <div style="text-align:center;border-bottom:3px solid var(--t-primary);padding-bottom:12px;margin-bottom:16px;">
    <h1 style="font-size:26px;">{title}</h1>
    <p style="font-size:12px;color:var(--t-text-secondary);">{instructions}</p>
  </div>
  <div style="display:grid;grid-template-columns:1fr 1fr;gap:16px;">
    <div><h2 style="margin-bottom:6px;">What We Learned</h2>{learned_html}</div>
    <div><h2 style="margin-bottom:6px;">Coming Up Next</h2>{upcoming_html}</div>
  </div>
  {f'<div style="margin-top:16px;"><h2 style="margin-bottom:6px;">Vocabulary to Practice</h2>{vocab_html}</div>' if vocab_html else ''}
  <div style="margin-top:16px;background:var(--t-primary-bg);border-radius:14px;padding:14px;">
    <h3 style="color:var(--t-primary);margin-bottom:6px;">Ways to Help at Home</h3>
    <ul style="font-size:12px;color:var(--t-primary-darkest);padding-left:16px;">
      <li>Practice vocabulary words together</li>
      <li>Ask your child to teach you something they learned</li>
      <li>Read together for 20 minutes each night</li>
    </ul>
  </div>
  <div class="footer">Generated by Lulia AI</div>
</div></body></html>"""


def render_lab_activity(content: dict, config: dict, answer_key: bool = False) -> str:
    """Render science lab activity — objective, hypothesis, materials, procedure, data, analysis."""
    title = content.get("title", "Lab Activity")
    instructions = content.get("instructions", "")
    questions = content.get("questions", [])

    procedure = questions[:5] if len(questions) >= 5 else questions
    analysis = questions[5:] if len(questions) > 5 else []

    steps = "".join(f'<div style="margin-bottom:6px;"><span class="question-number">{i+1}.</span> {q.get("question_text", "")}</div>' for i, q in enumerate(procedure))
    analysis_qs = ""
    for q in analysis:
        if answer_key:
            analysis_qs += f'<div class="question"><span class="question-number">{q.get("question_number", "")}.</span><span class="question-text">{q.get("question_text", "")}</span><div style="margin-left:20px;margin-top:2px;"><span class="answer-key-answer">{q.get("answer", "")}</span></div></div>'
        else:
            analysis_qs += f'<div class="question"><span class="question-number">{q.get("question_number", "")}.</span><span class="question-text">{q.get("question_text", "")}</span><div class="answer-lines-multi"><div class="line"></div><div class="line"></div></div></div>'

    ak = " — Answer Key" if answer_key else ""
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8">{_base_css()}</head>
<body><div class="page">
  <div class="header"><div class="header-left"><h1>{title}{ak}</h1><div class="subtitle">Science Lab</div></div>
    <div class="header-right"><div class="field-line"><span class="field-label">Name:</span><span class="field-blank"></span></div><div class="field-line"><span class="field-label">Date:</span><span class="field-blank"></span></div><div class="field-line"><span class="field-label">Lab Partner:</span><span class="field-blank"></span></div></div>
  </div>
  <div style="background:#FEF2F2;border:1px solid #FECACA;border-radius:10px;padding:8px 12px;margin-bottom:12px;font-size:11px;color:#DC2626;">⚠ Safety: Wear goggles. Follow all lab safety rules. Report spills immediately.</div>
  <div style="margin-bottom:12px;"><h2>Objective</h2><p style="font-size:12px;color:var(--t-text-secondary);">{instructions}</p></div>
  <div style="margin-bottom:12px;"><h2>Hypothesis</h2><div style="border-bottom:1px solid var(--t-border);height:24px;"></div><div style="border-bottom:1px solid var(--t-border);height:24px;"></div></div>
  <div style="margin-bottom:12px;"><h2>Procedure</h2>{steps}</div>
  <div style="margin-bottom:12px;"><h2>Data / Observations</h2><div style="border:1px solid var(--t-border);border-radius:10px;min-height:100px;padding:8px;"></div></div>
  <div><h2>Analysis Questions</h2>{analysis_qs}</div>
  <div style="margin-top:12px;"><h2>Conclusion</h2><div class="answer-lines-multi"><div class="line"></div><div class="line"></div><div class="line"></div></div></div>
  <div class="footer">Generated by Lulia AI</div>
</div></body></html>"""


def render_lab_report(content: dict, config: dict, answer_key: bool = False) -> str:
    """Render formal science lab report template."""
    title = content.get("title", "Lab Report")
    instructions = content.get("instructions", "")
    questions = content.get("questions", [])

    sections = ["Abstract", "Introduction", "Methods", "Results", "Discussion", "Conclusion"]
    section_html = ""
    for sec in sections:
        section_html += f"""
        <div style="margin-bottom:14px;">
          <h2>{sec}</h2>
          <div class="answer-lines-multi">{''.join('<div class="line"></div>' for _ in range(4))}</div>
        </div>"""

    ak = " — Answer Key" if answer_key else ""
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8">{_base_css()}</head>
<body><div class="page">
  <div style="text-align:center;border-bottom:2px solid var(--t-primary);padding-bottom:12px;margin-bottom:16px;">
    <h1 style="font-size:24px;">{title}{ak}</h1>
    <p style="font-size:12px;color:var(--t-text-secondary);">{instructions}</p>
    <div style="margin-top:8px;font-size:11px;color:var(--t-text-muted);">
      Name: _________________ Date: _____________ Period: _____
    </div>
  </div>
  {section_html}
  <div style="margin-top:12px;"><h2>Data Table</h2><div style="border:1px solid var(--t-border);border-radius:10px;min-height:120px;padding:8px;display:flex;align-items:center;justify-content:center;"><span style="font-size:11px;color:var(--t-text-muted);">Record your data here</span></div></div>
  <div class="footer">Generated by Lulia AI</div>
</div></body></html>"""


def render_lesson_plan(plan_data: dict, preset: str = "standard", theme: str = "modern_clean") -> str:
    """Render a lesson plan as HTML. Supports presets: minimal, standard, detailed, full_compliance."""
    rationale = plan_data.get("rationale", "")
    daily_plans = plan_data.get("daily_plans", [])

    days_html = ""
    for dp in daily_plans:
        day = dp.get("day", "").upper()
        title = dp.get("title", "")
        day_date = dp.get("date", "")
        standards = dp.get("standards", [])
        procedures = dp.get("procedures", [])
        work_orders = dp.get("work_orders", [])

        std_badges = "".join(f'<span class="standard-badge">{s}</span>' for s in standards)

        procs_html = ""
        for proc in procedures:
            phase = proc.get("phase", "")
            dur = proc.get("duration_minutes", 0)
            desc = proc.get("description", "")
            proc_stds = proc.get("standards_addressed", [])
            proc_std_html = " ".join(f'<span style="font-size:9px;color:var(--t-primary);font-weight:600;">[{s}]</span>' for s in proc_stds)
            procs_html += f"""
            <div style="display:flex;gap:10px;margin-bottom:8px;padding:6px 0;border-bottom:1px solid var(--t-border-light);">
              <div style="min-width:120px;"><span style="font-weight:600;color:var(--t-primary-darkest);font-size:12px;">{phase}</span><br><span style="font-size:10px;color:var(--t-text-muted);">{dur} min</span></div>
              <div style="flex:1;font-size:12px;color:var(--t-text-secondary);">{desc} {proc_std_html}</div>
            </div>"""

        wo_html = ""
        for wo in work_orders:
            tpl = wo.get("output_template_id", "")
            qc = wo.get("question_count", "")
            wo_html += f'<span style="display:inline-block;background:var(--t-primary-bg);color:var(--t-primary-darkest);font-size:10px;padding:2px 8px;border-radius:4px;margin-right:4px;">{tpl} ({qc}q)</span>'

        days_html += f"""
        <div style="background:white;border-radius:14px;padding:14px;margin-bottom:12px;border:1px solid var(--t-border);">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
            <div><span style="font-family:var(--t-heading-font);font-size:16px;color:var(--t-text);">{day} — {title}</span></div>
            <span style="font-size:11px;color:var(--t-text-muted);">{day_date}</span>
          </div>
          <div style="display:flex;flex-wrap:wrap;gap:4px;margin-bottom:8px;">{std_badges}</div>
          {procs_html}
          <div style="margin-top:6px;">{wo_html}</div>
        </div>"""

    return f"""<!DOCTYPE html><html><head><meta charset="utf-8">{_base_css(theme)}</head>
<body><div class="page">
  <div class="header"><div class="header-left"><h1>Weekly Lesson Plan</h1><div class="subtitle">{rationale}</div></div></div>
  {days_html}
  <div class="footer">Generated by Lulia AI</div>
</div></body></html>"""


def render_slide_deck(content: dict, config: dict, answer_key: bool = False) -> str:
    """Chat-first Phase 3b. Student view: the deck as 16:9 pages (one slide per
    PDF page; on screen the slides scale to the viewer's width). Teacher view
    (answer_key): Letter "notes pages", each slide above its speaker notes, with
    answers on the practice slides and the answer-key slides at the end. The
    slides themselves come from slide_html_builder.deck_slides."""
    from src.lms_agents.tools.slide_html_builder import band_for, deck_slides, look_band_for, slide_css  # lazy: that module imports THEMES from here

    deck = content.get("deck") if isinstance(content.get("deck"), dict) else {}
    meta = deck.get("meta") if isinstance(deck.get("meta"), dict) else {}
    work_order = {
        "grade_level": meta.get("grade") or "",
        "subject": meta.get("subject") or "",
        **{k: meta[k] for k in ("art_subject", "topic", "humanities_activity") if meta.get(k)},
        "standards_ids": meta.get("codes") or _codes_in(content.get("questions") or []),
    }
    # The saved deck does not carry the approved classroom table. Supply that
    # public record from the render context, never from a writer-defined field.
    if record := (config.get("work_order_meta") or {}).get("cover_record"):
        work_order.update(package_mode="unit", output_template_id="slide_deck", lesson_collection={"record": record})
    theme = current_theme()
    band = band_for(work_order["grade_level"])
    slides = deck_slides(content, work_order, theme, teacher=answer_key)
    from html import escape
    title = escape(str(content.get("title") or deck.get("title") or "Slides"))
    css = slide_css(theme, band, standalone=False, look_band=look_band_for(work_order["grade_level"]))
    n = len(slides)

    if not answer_key:
        pages = "".join(
            f'<section class="slide-page" data-kind="{s["kind"]}"><div class="slide"><div class="accent"></div>{s["body"]}</div></section>'
            for s in slides
        )
        doc_css = """
      body { margin: 0; background: #F5EDE0; }
      .deck { display: flex; flex-direction: column; align-items: center; gap: 18px; padding: 18px 0; }
      .slide-page { width: 1920px; height: 1080px; overflow: hidden; border-radius: 14px; box-shadow: 0 6px 26px rgba(58,50,44,.14);
        zoom: .3; }
      @media (min-width: 700px)  { .slide-page { zoom: .36; } }
      @media (min-width: 900px)  { .slide-page { zoom: .45; } }
      @media (min-width: 1200px) { .slide-page { zoom: .6; } }
      @media print {
        @page { size: 13.333in 7.5in; margin: 0; }
        body { background: #fff; }
        .deck { display: block; padding: 0; gap: 0; }
        .slide-page { zoom: .6667; border-radius: 0; box-shadow: none; page-break-after: always; break-after: page; }
        .slide-page:last-child { page-break-after: auto; break-after: auto; }
      }
        """
        return (f'<!DOCTYPE html><html><head><meta charset="utf-8"><title>{title}</title><style>{css}{doc_css}</style></head>'
                f'<body><div class="deck" data-reading-version="2">{pages}</div></body></html>')

    pages = ""
    for i, s in enumerate(slides, 1):
        notes = s.get("notes") or ""
        notes_html = "".join(f"<p>{escape(line)}</p>" for line in str(notes).split("\n") if line.strip()) or '<p class="muted">No notes for this slide.</p>'
        pages += (
            f'<section class="notes-page" data-kind="{s["kind"]}">'
            f'<div class="slide-frame"><div class="slide"><div class="accent"></div>{s["body"]}</div></div>'
            f'<div class="notes"><div class="notes-head"><span class="num">{i} / {n}</span><span class="kind">{escape(str(s.get("title") or s["kind"]))}</span></div>{notes_html}</div>'
            f'<div class="notes-footer">Made with Lulia Lesson Lab · {title} · teacher notes</div>'
            "</section>"
        )
    doc_css = """
      body { margin: 0; background: #F5EDE0; font-family: 'Nunito', system-ui, sans-serif; color: #3A322C; }
      .notes-deck { display: flex; flex-direction: column; align-items: center; gap: 18px; padding: 18px 0; }
      .notes-page { width: 8.5in; min-height: 11in; background: #FFFCF6; border-radius: 14px; box-shadow: 0 6px 26px rgba(58,50,44,.14);
        padding: .5in .5in .45in; display: flex; flex-direction: column; }
      .slide-frame { width: 7.5in; height: 4.219in; overflow: hidden; border-radius: 10px; border: 1px solid #D9CDBA; }
      .slide-frame .slide { zoom: .375; }
      .notes { flex: 1; margin-top: .3in; font-size: 14px; line-height: 1.55; }
      .notes-head { display: flex; align-items: baseline; gap: 12px; margin-bottom: 8px; border-bottom: 2px solid #D9CDBA; padding-bottom: 6px; }
      .notes-head .num { font-weight: 800; color: #D86C52; }
      .notes-head .kind { font-family: 'DM Serif Display', Georgia, serif; font-size: 18px; color: #4E8C96; }
      .notes p { margin: 0 0 8px; }
      .notes .muted { color: #9C8F7C; }
      .notes-footer { font-size: 10px; font-weight: 700; color: #9C8F7C; margin-top: 12px; }
      @media print {
        @page { size: letter; margin: 0; }
        body { background: #fff; }
        .notes-deck { display: block; padding: 0; gap: 0; }
        .notes-page { border-radius: 0; box-shadow: none; min-height: 0; height: 11in; page-break-after: always; break-after: page; }
        .notes-page:last-child { page-break-after: auto; break-after: auto; }
      }
    """
    return (f'<!DOCTYPE html><html><head><meta charset="utf-8"><title>{title} — Teacher Notes</title><style>{css}{doc_css}</style></head>'
            f'<body><div class="notes-deck" data-reading-version="2">{pages}</div></body></html>')


RENDERERS = {
    "worksheet": render_worksheet,
    "writing_prompts": render_worksheet,
    "task_cards": render_task_cards,
    "exit_ticket": render_exit_ticket,
    "warm_up": render_exit_ticket,          # the same half page; its name and length come from its config
    "quiz_test": render_quiz_test,
    "flashcards": render_flashcards,
    "bingo": render_bingo,
    "graphic_organizer": render_graphic_organizer,
    "morning_work": render_morning_work,
    "study_guide": render_study_guide,
    "key_terms": render_key_terms,          # a unit's or a lesson's words and what they mean (Phase 184)
    "reading_comprehension": render_reading_comprehension,
    "word_search": render_word_search,
    "crossword": render_crossword,
    "board_game": render_board_game,
    "scavenger_hunt": render_scavenger_hunt,
    "escape_room": render_escape_room,
    "vocab_cards": render_vocab_cards,
    "anchor_chart": render_anchor_chart,
    "homework_packet": render_homework_packet,
    "slide_deck": render_slide_deck,
    "sub_plans": render_sub_plans,
    "parent_newsletter": render_parent_newsletter,
    "lab_activity": render_lab_activity,
    "lab_report": render_lab_report,
}


def render_template(
    template_id: str,
    content: dict,
    answer_key: bool = False,
    theme: str = "retro_earth",
    meta: dict | None = None,
) -> str:
    """
    Render content through a template.

    Args:
        template_id: one of the RENDERERS keys
        content: structured content dict from Content Agent
        answer_key: if True, render the answer key version
        theme: design theme (retro_earth default; modern_clean, playful_primary,
               bold_bright, nature_earth)

    Returns:
        Complete HTML string
    """
    # Ink saver (the "Change look" chip) is the grade's own page with its fills
    # and colour taken out afterwards. A deck is shown on a screen: no ink saver.
    # Full colour (Phase 86) is the same page with drawings in colour, for a colour printer.
    print_look = theme if template_id != "slide_deck" else None
    theme = looks.base_theme(theme)
    # A grade-band look (tools/sheet_looks.py) is a theme chosen from the sheet's
    # grade: `meta` carries grade, subject and topic from the work order; a deck
    # carries its own. No grade, or a theme picked on purpose: the classic sheet.
    worn = None
    if template_id == "slide_deck":
        deck_meta = ((content.get("deck") or {}).get("meta") or {}) if isinstance(content, dict) and isinstance(content.get("deck"), dict) else {}
        look = looks.look_for({"grade": deck_meta.get("grade")}, theme)
        # A deck wears its subject's theme (Phase 178), from its own meta and title.
        worn = looks.subject_theme({"grade": deck_meta.get("grade"), "subject": deck_meta.get("subject"),
                                    "topic": deck_meta.get("topic"), "codes": deck_meta.get("codes") or ()},
                                   theme, content.get("title"))
    else:
        look = looks.look_for(meta, theme) if template_id in SHEET_FAMILY else None
    requested_theme = theme
    theme = look or theme

    renderer = RENDERERS.get(template_id)
    if not renderer:
        log.warning(f"Unknown template: {template_id}, falling back to worksheet")
        renderer = render_worksheet

    config = {**get_template_config(template_id), "work_order_meta": meta or {}, "print_theme": print_look}
    # Draw every Mermaid diagram of the sheet in one browser session up front
    # (cached afterwards, so a re-render needs no browser).
    from src.lms_agents.tools.mermaid_renderer import warm
    from src.lms_agents.tools.sheet_text import display_content, has_print_lines, secondary
    grade = (meta or {}).get("grade")
    if template_id in SHEET_FAMILY:
        from src.lms_agents.tools.humanities_export import cited_content
        content = cited_content(display_content(content, grade), teacher=answer_key)
    with using_theme(theme):
        warm(content, theme)
        token = looks.activate(_with_story(meta, content) if template_id in SHEET_FAMILY else None,
                               requested_theme)
        try:
            with subject_themes.wearing(worn):
                doc = renderer(content, config, answer_key)
            doc = looks.wear(doc, look, worn) if worn else looks.wear(doc)       # the whole page in its subject theme
        finally:
            looks.deactivate(token)
        if template_id in SHEET_FAMILY and (content.get("passage") or content.get("sources") or content.get("analytic_rubric") or template_id == "writing_prompts"):
            doc = doc.replace("</head>", _HUMANITIES_STYLE + "</head>", 1)
            support = _writing_support(content, template_id)
            if support:
                end = doc.rfind("</div></body>")
                if end < 0:
                    end = doc.rfind("</body>")
                doc = doc[:end] + support + doc[end:]
    if template_id in SHEET_FAMILY:
        if secondary(grade) and has_print_lines(content):
            text_css = "<style>.question-text, .answer-key-answer, .scaffold > div, .scaffold ol li, .study-box.example > div, .study-box ol li, .fraction-example-problem, .fraction-example ol li { white-space: pre-line; }</style>"
            doc = doc.replace("</head>", text_css + "</head>", 1)
        doc = apply_page_layout(doc, content, template_id)
        if not answer_key:
            doc = _apply_accommodation_layout(doc, content)
    from src.lms_agents.tools.math_html import typeset_document
    return typeset_document(looks.apply_print_look(doc, print_look))
