"""A teacher-only QTI 1.2 ZIP. No publishing, provider credentials or student data."""
from __future__ import annotations

import hashlib
import io
import os
import re
import xml.etree.ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED

from src.lms_agents.tools.answer_rules import grading_key
from src.lms_agents.tools.google_exports import _named_choice, valid_export_points


class QTIUnavailable(ValueError):
    """The stored quiz cannot be represented by the pilot without a loss."""


def enabled(teacher_id):
    return bool(teacher_id) and str(teacher_id) in {
        s.strip() for s in os.environ.get("LULIA_QTI_PILOT_TEACHERS", "").split(",") if s.strip()
    }


def _plain(text):
    # Only literal text, never HTML, rich math, embedded assets or control characters.
    return (isinstance(text, str) and text.strip() and
            not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]|</?[a-zA-Z][^>]*>|\\[([]", text))


def _text(parent, text):
    ET.SubElement(ET.SubElement(parent, "material"), "mattext", texttype="text/plain").text = text


def _item(section, entry, index):
    q = entry["question"]
    stem = q.get("question_text")
    options = q.get("options") or q.get("choices")
    if (q.get("question_type") != "multiple_choice" or not _plain(stem)
            or any(q.get(key) for key in ("visual", "image", "stimulus", "passage", "criteria", "section",
                                          "evidence_refs", "diagram", "figure", "reference_image"))
            or entry.get("acceptable_alternatives") or entry.get("review_criteria")
            or not isinstance(options, list) or not 2 <= len(options) <= 10
            or not all(_plain(option) for option in options)):
        raise QTIUnavailable(f"Question {index} needs a format outside this pilot. Use Word or PDF to keep the complete quiz.")
    labels = [text.strip() for text in options]
    answer = entry["correct_answer"].strip()
    right = _named_choice(labels, answer, str.strip)
    # A single letter may be both an option's text and a different positional key.
    if (not right or len(set(labels)) != len(labels)
            or (re.fullmatch("[A-Ja-j]", answer) and answer in labels
                and labels.index(answer) != ord(answer.upper()) - 65)):
        raise QTIUnavailable(f"Review the choices and correct answer for question {index} before exporting.")
    points = entry["points"]

    item = ET.SubElement(section, "item", ident=f"item_{index}", title=f"Question {index}")
    metadata = ET.SubElement(ET.SubElement(item, "itemmetadata"), "qtimetadata")
    for name, value in (("question_type", "multiple_choice_question"), ("points_possible", str(int(points)))):
        field = ET.SubElement(metadata, "qtimetadatafield")
        ET.SubElement(field, "fieldlabel").text = name
        ET.SubElement(field, "fieldentry").text = value
    prompt = ET.SubElement(item, "presentation")
    _text(prompt, stem)
    selection = ET.SubElement(prompt, "response_lid", ident="response1", rcardinality="Single")
    choices = ET.SubElement(selection, "render_choice", shuffle="No")
    for n, option in enumerate(options):
        _text(ET.SubElement(choices, "response_label", ident=f"choice_{n}"), option)
    scoring = ET.SubElement(item, "resprocessing")
    ET.SubElement(ET.SubElement(scoring, "outcomes"), "decvar", varname="SCORE", vartype="Decimal",
                  minvalue="0", maxvalue="100", defaultval="0")
    condition = ET.SubElement(scoring, "respcondition", {"continue": "No"})
    equals = ET.SubElement(ET.SubElement(condition, "conditionvar"), "varequal", respident="response1")
    equals.text = f"choice_{labels.index(right)}"
    ET.SubElement(condition, "setvar", varname="SCORE", action="Set").text = "100"


def assessment_tree(row):
    content = row.get("content_json") or {}
    questions = content.get("questions") if isinstance(content, dict) else []
    if (row.get("output_template_id") != "quiz_test" or not isinstance(questions, list)
            or not 1 <= len(questions) <= 100 or not all(isinstance(q, dict) for q in questions)):
        raise QTIUnavailable("Choose a quiz with 1 to 100 single-answer multiple-choice questions.")
    if any(content.get(field) for field in ("sources", "passage", "analytic_rubric", "student_intro", "scaffolds",
                                            "instructional_image", "figures", "week_figures", "word_bank", "images")):
        raise QTIUnavailable("This quiz includes supporting material. Use Word or PDF to keep it with the questions.")
    title = content.get("title") or row.get("title") or "Quiz"
    instructions = content.get("instructions")
    if not _plain(title) or (instructions and not _plain(instructions)):
        raise QTIUnavailable("Use plain text for the title and directions before exporting.")
    entries = grading_key({**row, "questions": questions}, source=True)
    if not valid_export_points(row, entries):
        raise QTIUnavailable("Check the key and use positive whole-number points for every question.")
    if [r["question_number"] for r in entries] != list(range(1, len(questions) + 1)):
        raise QTIUnavailable("Review the question numbering before exporting.")
    expected = ((row.get("work_order") or {}).get("assessment_plan") or {}).get("total_points")
    if expected is not None and expected != sum(r["points"] for r in entries):
        raise QTIUnavailable("The key and assessment plan have different point totals. Check the quiz first.")
    identity = "quiz_" + hashlib.sha256(f"{row.get('assignment_id')}/{row.get('version')}".encode()).hexdigest()[:24]
    tree = ET.Element("questestinterop", xmlns="http://www.imsglobal.org/xsd/ims_qtiasiv1p2")
    assessment = ET.SubElement(tree, "assessment", ident=identity, title=title)
    if instructions:
        _text(ET.SubElement(assessment, "presentation_material"), instructions)
    section = ET.SubElement(assessment, "section", ident="main")
    for index, entry in enumerate(entries, 1):
        _item(section, entry, index)
    return identity, tree


def package(row):
    identity, tree = assessment_tree(row)
    manifest = ET.Element("manifest", identifier=f"manifest_{identity}", xmlns="http://www.imsglobal.org/xsd/imscp_v1p1")
    ET.SubElement(manifest, "organizations")
    ref = ET.SubElement(ET.SubElement(manifest, "resources"), "resource",
                        identifier=identity, type="imsqti_xmlv1p2", href="assessment.xml")
    ET.SubElement(ref, "file", href="assessment.xml")
    data = io.BytesIO()
    with ZipFile(data, "w", ZIP_DEFLATED) as archive:
        for name, root in (("imsmanifest.xml", manifest), ("assessment.xml", tree)):
            archive.writestr(name, ET.tostring(root, encoding="utf-8", xml_declaration=True))
    return data.getvalue()
