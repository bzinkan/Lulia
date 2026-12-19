"""An exit response belongs in teacher notes only, including editable exports."""
from io import BytesIO
from zipfile import ZipFile

from src.lms_agents.tools import assignment_pptx, deck_generator, slide_html_builder


def test_closing_answer_reaches_only_the_private_notes():
    answer = "Response for teacher only. The increase is 3 dollars per hour."
    raw = {"title": "Compare rates", "closing": {"title": "Make a case",
           "prompt": "How much does the price increase per hour?", "notes": " " + answer},
           "teach": [{"title": "Start", "notes": "Ask for a unit rate.",
                      "bullets": ["Identify the units.", "The price rises by $6 in 2 hours."]}]}
    deck, errors = deck_generator.normalize_deck(raw, {}, teach_range=(1, 1),
                                                 need_objective=False, need_worked=False)
    assert not errors
    assert deck["closing"]["notes"] == answer
    content = {"deck": deck, "title": raw["title"], "questions": []}
    order = {"grade_level": "8", "subject": "Math"}
    row = {"output_template_id": "slide_deck", "content_json": content,
           "work_order": order, "design_theme": "retro_earth"}
    for teacher in (False, True):
        slide = slide_html_builder.deck_slides(content, order, teacher=teacher)[-1]
        assert slide["notes"] == (answer if teacher else "")
        assert answer not in slide["body"]
        payload, _ = assignment_pptx.build_editable_pptx_bytes(row, "teacher" if teacher else "student")
        with ZipFile(BytesIO(payload)) as office:
            hits = [n for n in office.namelist() if answer.encode() in office.read(n)]
        if teacher:
            assert len(hits) == 1 and hits[0].startswith("ppt/notesSlides/")
        else:
            assert not hits
