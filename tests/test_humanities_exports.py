"""A late source reference must be usable in every student and teacher export."""
import io
import json

from src.lms_agents.tools import assignment_docx, assignment_pptx, deck_check, google_exports, student_slides
from src.lms_agents.tools.slide_html_builder import deck_slides
from src.lms_agents.tools.template_renderer import render_template


def material():
    text = "\n\n".join([("People discussed the proposal. " * 28).strip()] * 6 + ["Final committee decision was delayed."])
    sources = [
        {"id": "a", "label": "Document A", "title": "Notice", "text": "Hear the proposal.",
         "attribution": "Town clerk", "origin": "teacher", "unit": "paragraph"},
        {"id": "b", "label": "Document B", "title": "Minutes", "text": text,
         "attribution": "Council secretary", "origin": "teacher", "unit": "paragraph"},
    ]
    content = {"title": "Council debate", "humanities_activity": "classroom_dbq", "sources": sources,
               "questions": [{"question_number": 1, "question_text": "Explain the decision in Document B, paragraph 7.",
                              "answer": "The council delayed it.", "points": 4}],
               "analytic_rubric": {"title": "Writing rubric", "total_points": 4, "question_number": 1, "criteria": [
                   {"id": "claim", "label": "Defensible claim", "max_points": 4,
                    "levels": ["Absent", "Unclear", "Developing", "Clear", "Precise and nuanced"]}]},
               "deck": {"title": "Council debate", "objective": "Use evidence", "teach": []}}
    return {"content_json": content, "output_template_id": "worksheet", "work_order": {"grade_level": "10",
            "subject": "History", "humanities_activity": "classroom_dbq"}, "version": 1}


def assert_evidence(text):
    for expected in ("Document A", "Document B", "Council secretary", "Final committee decision was delayed."):
        assert expected in text


def test_readings_on_print_and_forms():
    row = material()
    for template in ("worksheet", "reading_comprehension", "graphic_organizer", "writing_prompts"):
        html = render_template(template, row["content_json"], meta={"grade": "10", "subject": "History"})
        assert_evidence(html)
        assert "Explain the decision" in html and "Precise and nuanced" in html
    forms = google_exports.form_plan(row)["items"]
    assert_evidence(json.dumps(forms))
    assert all(len(item.get("description", "")) <= google_exports.TEXT_LIMIT for item in forms)
    essay = forms[-1]["questionItem"]["question"]
    assert essay["textQuestion"]["paragraph"] and essay["grading"] == {"pointValue": 4}


def test_form_keeps_long_questions_and_directions():
    row = material()
    stem = ("A witness remembered the vote. " * 165) + "Compare that recollection with Document B, paragraph 7."
    directions = ("Read both documents. " * 250) + "Cite both authors."
    row["content_json"]["questions"][0]["question_text"] = stem
    row["content_json"]["instructions"] = directions
    plan = google_exports.form_plan(row)
    parts = plan["items"]
    assert "".join(item["description"] for item in parts if item["title"] == "Question 1") == stem
    assert plan["description"] + "".join(item["description"] for item in parts if item["title"] == "Directions (continued)") == directions
    assert any(item["title"] == "Question 1 — response" and item.get("questionItem") for item in parts)


def test_readings_on_both_slide_paths():
    row = material()
    content, order = row["content_json"], row["work_order"]
    for teacher in (False, True):
        slides = deck_slides(content, order, teacher=teacher)
        assert_evidence(" ".join(s["body"] for s in slides))
        assert any("Precise and nuanced" in s["body"] for s in slides)
        outline = assignment_pptx.deck_outline(content, order, teacher=teacher)
        assert_evidence(json.dumps(outline))
        assert [s["kind"] for s in slides] == [s["kind"] for s in outline]
    assert_evidence(json.dumps(deck_check.plain(content, order)))
    assert_evidence(student_slides.student_slides_html(row)[0])


def test_question_and_teacher_answer_carry_their_own_numbered_references():
    from copy import deepcopy
    from docx import Document
    from pptx import Presentation
    from src.lms_agents.tools.humanities_export import cited_content

    row = material()
    content, order = row["content_json"], row["work_order"]
    content["sources"][0].update(unit="line", text="The doors opened.\nA neighbor arrived.\nA second neighbor followed.")
    question = content["questions"][0]
    question.update(question_text="What does the second account clarify?", answer="The first notice leaves the result open.",
                    evidence_refs=[{"source_id": "a", "start": 2, "end": 3}, {"source_id": "b", "start": 7}])
    original = deepcopy(content)
    citation = "Document A, lines 2–3 · Document B, paragraph 7"
    answer = f"{question['answer']} ({citation})"
    shown = cited_content(content, teacher=True)
    assert shown["questions"][0]["answer"] == answer
    assert cited_content(shown, teacher=True) == shown
    assert content == original
    already_cited = {**question, "question_text": "Read Document A, lines 2-3. Does Document B, paragraph 70, agree?"}
    shown_stem = cited_content({**content, "questions": [already_cited]})["questions"][0]["question_text"]
    assert shown_stem == f"(Document B, paragraph 7) {already_cited['question_text']}"

    for teacher in (False, True):
        html = render_template("worksheet", content, answer_key=teacher)
        assert citation in html and (answer in html) == teacher
        if teacher:
            import fitz
            from src.lms_agents.tools.assignment_pdf import html_to_pdf_bytes
            with fitz.open(stream=html_to_pdf_bytes(html), filetype="pdf") as pdf:
                printed = " ".join(" ".join(page.get_text() for page in pdf).split())
            assert answer in printed
        slides = deck_slides(content, order, teacher=teacher)
        practice = next(s["body"] for s in slides if s["kind"] == "practice")
        assert citation in practice and (answer in practice) == teacher
        variant = "teacher" if teacher else "student"
        pptx, _ = assignment_pptx.build_editable_pptx_bytes({**row, "output_template_id": "slide_deck"}, variant)
        shapes = [shape.text for s in Presentation(io.BytesIO(pptx)).slides for shape in s.shapes if shape.has_text_frame]
        assert any(citation in text for text in shapes) and any(answer in text for text in shapes) == teacher
    assert citation in student_slides.student_slides_html(row)[0]
    items = google_exports.form_plan(row)["items"]
    item = next(item for item in items if question["question_text"] in item.get("title", ""))
    assert citation in item["title"] and answer not in item["title"]
    row["key_corrections"] = {"1": "The minutes record the delay."}
    teacher_doc = Document(io.BytesIO(assignment_docx.build_docx_bytes(row, "teacher", pictures=False)))
    assert any(f"The minutes record the delay. ({citation})" in p.text for p in teacher_doc.paragraphs)
    assert content == original


def crowded_source_row():
    row = material()
    source = row["content_json"]["sources"][1]
    source.update(title=" ".join(["A long committee title"] * 12) + " TITLE END",
                  attribution="Credit line\n" * 28 + "ARCHIVE END",
                  text="Opening paragraph.\n\n" + "\n".join(["Source row"] * 50 + ["FINAL CLUE"]))
    row["work_order"]["grade_level"] = "8"
    return row


def test_long_source_details_and_hard_breaks_stay_inside_the_visible_slide():
    from playwright.sync_api import sync_playwright
    from src.lms_agents.tools.humanities_export import deck_readings
    from src.lms_agents.tools.slide_html_builder import deck_documents

    row = crowded_source_row()
    pages = deck_readings(row["content_json"], "g68")   # grade 8
    numbered = [(n, text) for page in pages for n, text in page["paragraphs"] if "Source row" in text or "FINAL CLUE" in text]
    assert len(numbered) > 1 and all(number == 2 for number, _ in numbered)
    student_html, _ = student_slides.student_slides_html(row)
    teaching = [item["html"] for item in deck_documents(row["content_json"], row["work_order"], teacher=True)
                if item["kind"] == "passage"]
    check = """selector => {
        const visible = [];
        for (const block of document.querySelectorAll(selector)) {
            const text = block.innerText;
            if (!/Document [AB]|Source row|FINAL CLUE|Credit line|ARCHIVE END|TITLE END|Opening paragraph/.test(text)) continue;
            const clip = block.closest('.ss-box, .slide').getBoundingClientRect();
            const nodes = document.createTreeWalker(block, NodeFilter.SHOW_TEXT);
            for (let node; (node = nodes.nextNode()); ) {
                if (!node.nodeValue.trim()) continue;
                const range = document.createRange();
                range.selectNodeContents(node);
                for (const rect of range.getClientRects()) {
                    if (!rect.width || !rect.height) continue;
                    if (rect.top < clip.top - 1 || rect.left < clip.left - 1 ||
                        rect.bottom > clip.bottom + 1 || rect.right > clip.right + 1)
                        throw Error('Clipped text: ' + node.nodeValue.slice(-70));
                }
            }
            visible.push(text);
        }
        return visible.join('\\n');
    }"""
    with sync_playwright() as runtime:
        browser = runtime.chromium.launch(args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        page.route("https://**/*", lambda route: route.abort())
        try:
            for documents, selector in ((teaching, ".passage-title,.passage-text"), ([student_html], ".ss-box")):
                text = []
                for document in documents:
                    page.set_content(document)
                    text.append(page.evaluate(check, selector))
                rendered = " ".join(text)
                assert all(marker in rendered for marker in ("TITLE END", "ARCHIVE END", "FINAL CLUE"))
                assert rendered.count("Source row") == 50
        finally:
            browser.close()


def test_a_reading_slide_holds_what_its_grades_type_holds():
    """A reading is paged by the type size of the class's grade, so a 320-word story is a few slides in grade 4,
    not one every 40 words; and the editable PowerPoint sets the type a page needs."""
    from src.lms_agents.tools.assignment_pptx import _reading_size
    from src.lms_agents.tools.humanities_export import slide_reading_pages
    units = [" ".join(f"word{j}" for j in range(i * 40, i * 40 + 40)) for i in range(8)]
    story = {"id": "s", "label": "Story", "title": "Story", "origin": "legacy", "unit": "paragraph", "units": units}
    pages = {band: slide_reading_pages([story], band) for band in ("k2", "g35", "g68", "g912", "student")}
    count = {band: len(got) for band, got in pages.items()}
    assert count["k2"] > count["g35"] > count["g68"] >= count["g912"] and count["g35"] <= 4 and count["student"] <= 3
    for got in pages.values():
        rebuilt = {}
        for page in got:
            for n, text in page["paragraphs"]:
                rebuilt[n] = rebuilt.get(n, "") + text
        assert [rebuilt[n] for n in range(1, 9)] == units

    def size(page):
        return _reading_size({**page, "attribution": page["credit"]}, 12.13, 6.05)
    assert size({"heading": "Story", "credit": "", "paragraphs": [(1, "A short line.")], "breaks_before": []}) == 24
    assert 18 <= size(pages["g912"][0]) < 24
    # PowerPoint draws the empty line between stanzas at the poem's own size.
    poem = {"heading": "Poem", "credit": "", "paragraphs": [(n, "And all I ask is a tall ship and a star to steer her by;")
                                                           for n in range(1, 13)], "breaks_before": []}
    assert size({**poem, "breaks_before": [4, 7, 10]}) < size(poem)


def test_a_full_reading_slide_stays_inside_the_slide_at_every_grade():
    from playwright.sync_api import sync_playwright
    from src.lms_agents.tools.slide_html_builder import deck_documents
    inside = """() => {
        const body = document.querySelector('.slide .body').getBoundingClientRect();
        let words = 0;
        for (const block of document.querySelectorAll('.passage-title,.passage-text')) {
            const nodes = document.createTreeWalker(block, NodeFilter.SHOW_TEXT);
            for (let node; (node = nodes.nextNode()); ) {
                for (const m of node.nodeValue.matchAll(/[^\\s]+/g)) {
                    const range = document.createRange();
                    range.setStart(node, m.index);
                    range.setEnd(node, m.index + m[0].length);
                    for (const r of range.getClientRects())
                        if (r.top < body.top - 1 || r.bottom > body.bottom + 1 || r.left < body.left - 1 || r.right > body.right + 1)
                            throw Error('Outside the slide: ' + m[0]);
                    words += 1;
                }
            }
        }
        return words;
    }"""
    with sync_playwright() as runtime:
        browser = runtime.chromium.launch(args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        page.route("https://**/*", lambda route: route.abort())
        try:
            for grade in ("K", "4", "7", "11"):
                row = material()
                row["work_order"]["grade_level"] = grade
                shown = 0
                for document in deck_documents(row["content_json"], row["work_order"]):
                    if document["kind"] == "passage":
                        page.set_content(document["html"])
                        shown += page.evaluate(inside)
                assert shown > sum(len(s["text"].split()) for s in row["content_json"]["sources"])
        finally:
            browser.close()


def test_old_deck_pdf_previews_refresh_both_versions_without_losing_source_text():
    from src.lms_agents.tools.assignment_pdf import html_for
    row = {**material(), "output_template_id": "slide_deck",
           "file_paths": {"student_html": "<p>Earlier student version</p>", "answer_key_html": "<p>Earlier teacher version</p>"}}
    for variant in ("student", "teacher"):
        document = html_for(row, variant)
        assert_evidence(document)
        assert ("teacher notes" in document) == (variant == "teacher")


def test_poem_lines_keep_the_stanza_break_and_indentation():
    row = material()
    row["content_json"]["sources"][1].update(unit="line", text="First line\n\n    One indented line")
    html = render_template("worksheet", row["content_json"])
    assert 'class="stanza-break"><span class="pnum">2</span>    One indented line' in html
    outline = assignment_pptx.deck_outline(row["content_json"], row["work_order"])
    poetry = [s for s in outline if s.get("breaks_before")]
    assert poetry and poetry[0]["breaks_before"] == [2]
    assert (2, "    One indented line") in poetry[0]["paragraphs"]
    forms = google_exports.form_plan(row)["items"]
    assert any("First line\n\n2.     One indented line" in item.get("description", "") for item in forms)


def test_generated_images_are_captioned_as_illustrations():
    import base64
    from PIL import Image

    picture = io.BytesIO()
    Image.new("RGB", (8, 8), "gray").save(picture, "JPEG")
    encoded = base64.b64encode(picture.getvalue()).decode()
    scene = "A reconstructed scene inside the town council chamber."
    caption = "Lulia generated historical reconstruction"
    row = material()
    content = row["content_json"]
    content.update(slide_artwork=encoded, question_artwork=encoded, worksheet_artwork=encoded,
                   instructional_image={"question_number": 1, "description": scene})
    content["deck"]["teach"] = [{"title": "Read the minutes", "bullets": ["Trace the vote."], "image_description": scene}]
    content["teaching_artwork"] = {"description": scene, "image": encoded}
    assert caption in render_template("worksheet", content, meta={"subject": "History", "grade": "10"})
    slides = deck_slides(content, row["work_order"])
    assert all(caption in s["body"] for s in slides if s["kind"] in ("title", "teach", "practice"))
    assert caption in student_slides.student_slides_html(row)[0]
    from docx import Document
    from pptx import Presentation
    word = Document(io.BytesIO(assignment_docx.build_docx_bytes(row)))
    assert caption in [p.text for p in word.paragraphs]
    for data in (
        student_slides.build_student_slides_bytes(row, pictures=False)[0],
        assignment_pptx.build_editable_pptx_bytes({**row, "output_template_id": "slide_deck"}, pictures=False)[0],
    ):
        deck = Presentation(io.BytesIO(data))
        assert any(caption in s.text for slide in deck.slides for s in slide.shapes if s.has_text_frame)
    plan = google_exports.form_plan(row)
    assert any(visual.get("caption") == caption for _, visual in plan["pictures"])


def test_readings_in_office_binaries():
    from docx import Document
    from pptx import Presentation
    row = material()
    document = Document(io.BytesIO(assignment_docx.build_docx_bytes(row, pictures=False)))
    paragraphs = [p.text for p in document.paragraphs]
    paragraphs.extend(c.text for table in document.tables for r in table.rows for c in r.cells)
    assert_evidence("\n".join(paragraphs))
    assert "Precise and nuanced" in "\n".join(paragraphs)
    data, _ = student_slides.build_student_slides_bytes(row, pictures=False)
    deck = Presentation(io.BytesIO(data))
    assert_evidence("\n".join(shape.text for s in deck.slides for shape in s.shapes if shape.has_text_frame))
