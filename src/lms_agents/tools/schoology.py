"""Schoology Resources pilot. A single Common Cartridge 1.3 test, local and teacher-only.

The CC subset has its own metadata, identifiers and scoring constraints. A Canvas
QTI archive renamed to .imscc would lose that structure.
"""
from __future__ import annotations

import hashlib
import os
import re
from io import BytesIO
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile

from src.lms_agents.tools.quiz_transfer import QuizUnavailable, checked_quiz

PACKAGE = "http://www.imsglobal.org/xsd/imsccv1p3/imscp_v1p1"
LOM = "http://ltsc.ieee.org/xsd/imsccv1p3/LOM/manifest"
QTI = "http://www.imsglobal.org/xsd/ims_qtiasiv1p2"
RESOURCE = "imsqti_xmlv1p2/imscc_xmlv1p3/assessment"
FILE = "quiz/assessment.xml"
_EMOJI = re.compile(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u20E3]")


def enabled(teacher_id):
    return bool(teacher_id) and str(teacher_id) in {
        value.strip() for value in os.getenv("LULIA_SCHOOLOGY_PILOT_TEACHERS", "").split(",")
    }


def _plan(row):
    quiz = checked_quiz(row)
    # PowerSchool warns that question points default to one on import. Do not reweight a quiz.
    if any(item.points != 1 for item in quiz.items):
        raise QuizUnavailable("Schoology can reset imported scores. This pilot requires one point per question.")
    fields = [quiz.title, quiz.instructions, *(s for item in quiz.items for s in (item.stem, *item.options))]
    if len(quiz.title) > 200 or any(len(s) > 4000 or _EMOJI.search(s) for s in fields):
        raise QuizUnavailable("Use a short title and plain text without emoji for the Schoology pilot.")
    return quiz


def review(row):
    quiz = _plan(row)
    return {"questions": len(quiz.items), "points": len(quiz.items), "directions": bool(quiz.instructions)}


def _manifest(ident, title):
    root = ET.Element("manifest", xmlns=PACKAGE, identifier="manifest_" + ident)
    metadata = ET.SubElement(root, "metadata")
    ET.SubElement(metadata, "schema").text = "IMS Common Cartridge"
    ET.SubElement(metadata, "schemaversion").text = "1.3.0"
    general = ET.SubElement(ET.SubElement(metadata, "lom", xmlns=LOM), "general")
    ET.SubElement(ET.SubElement(general, "title"), "string").text = title
    organization = ET.SubElement(ET.SubElement(root, "organizations"), "organization",
                                 identifier="course_" + ident, structure="rooted-hierarchy")
    top = ET.SubElement(organization, "item", identifier="root_" + ident)
    folder = ET.SubElement(top, "item", identifier="folder_" + ident)
    ET.SubElement(folder, "title").text = "Quiz review"
    ref = ET.SubElement(folder, "item", identifier="item_" + ident, identifierref=ident)
    ET.SubElement(ref, "title").text = title
    resource = ET.SubElement(ET.SubElement(root, "resources"), "resource", identifier=ident, type=RESOURCE)
    ET.SubElement(resource, "file", href=FILE)
    return root


def _metadata(node, **values):
    metadata = ET.SubElement(node, "qtimetadata")
    for name, value in values.items():
        field = ET.SubElement(metadata, "qtimetadatafield")
        ET.SubElement(field, "fieldlabel").text = name
        ET.SubElement(field, "fieldentry").text = value


def _text(parent, text):
    ET.SubElement(ET.SubElement(parent, "material"), "mattext", texttype="text/plain", charset="utf-8").text = text


def _assessment(ident, quiz):
    root = ET.Element("questestinterop", xmlns=QTI)
    assessment = ET.SubElement(root, "assessment", ident=ident, title=quiz.title)
    _metadata(assessment, cc_profile="cc.exam.v0p1", qmd_assessmenttype="Examination", qmd_scoretype="Percentage")
    if quiz.instructions:
        _text(ET.SubElement(assessment, "rubric"), quiz.instructions)
    section = ET.SubElement(assessment, "section", ident="section_1")
    for i, entry in enumerate(quiz.items, 1):
        item = ET.SubElement(section, "item", ident=f"question_{i}", title=f"Question {i}")
        _metadata(ET.SubElement(item, "itemmetadata"), cc_profile="cc.multiple_choice.v0p1", cc_weighting="1")
        prompt = ET.SubElement(item, "presentation")
        _text(prompt, entry.stem)
        response = ET.SubElement(prompt, "response_lid", ident="response_1", rcardinality="Single")
        choices = ET.SubElement(response, "render_choice", shuffle="No")
        for pos, option in enumerate(entry.options, 1):
            _text(ET.SubElement(choices, "response_label", ident=f"answer_{pos}"), option)
        rules = ET.SubElement(item, "resprocessing")
        ET.SubElement(ET.SubElement(rules, "outcomes"), "decvar", varname="SCORE", vartype="Decimal",
                      minvalue="0", maxvalue="100")
        rule = ET.SubElement(rules, "respcondition", {"continue": "No"})
        correct = ET.SubElement(ET.SubElement(rule, "conditionvar"), "varequal", respident="response_1")
        correct.text = f"answer_{entry.correct_index + 1}"
        ET.SubElement(rule, "setvar", action="Set", varname="SCORE").text = "100"
    return root


def package(row):
    quiz = _plan(row)
    # Correcting an answer can leave the assignment version intact. Give changed contents a new identity.
    ident = "quiz_" + hashlib.sha256(repr(quiz).encode("utf-8")).hexdigest()[:24]
    out = BytesIO()
    with ZipFile(out, "w", ZIP_DEFLATED) as cartridge:
        for filename, document in (("imsmanifest.xml", _manifest(ident, quiz.title)), (FILE, _assessment(ident, quiz))):
            cartridge.writestr(filename, ET.tostring(document, encoding="utf-8", xml_declaration=True))
    return out.getvalue()
