"""A teacher-only QTI 1.2 ZIP. No publishing, provider credentials or student data."""
from __future__ import annotations

import hashlib
import io
import os
import xml.etree.ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED

from src.lms_agents.tools.quiz_transfer import Choice, checked_quiz, QuizUnavailable as QTIUnavailable  # noqa: F401


def enabled(teacher_id):
    return bool(teacher_id) and str(teacher_id) in {
        s.strip() for s in os.environ.get("LULIA_QTI_PILOT_TEACHERS", "").split(",") if s.strip()
    }


def _text(parent, text):
    ET.SubElement(ET.SubElement(parent, "material"), "mattext", texttype="text/plain").text = text


def _item(section, question: Choice, index):
    item = ET.SubElement(section, "item", ident=f"item_{index}", title=f"Question {index}")
    metadata = ET.SubElement(ET.SubElement(item, "itemmetadata"), "qtimetadata")
    for name, value in (("question_type", "multiple_choice_question"), ("points_possible", str(question.points))):
        field = ET.SubElement(metadata, "qtimetadatafield")
        ET.SubElement(field, "fieldlabel").text = name
        ET.SubElement(field, "fieldentry").text = value
    prompt = ET.SubElement(item, "presentation")
    _text(prompt, question.stem)
    selection = ET.SubElement(prompt, "response_lid", ident="response1", rcardinality="Single")
    choices = ET.SubElement(selection, "render_choice", shuffle="No")
    for n, option in enumerate(question.options):
        _text(ET.SubElement(choices, "response_label", ident=f"choice_{n}"), option)
    scoring = ET.SubElement(item, "resprocessing")
    ET.SubElement(ET.SubElement(scoring, "outcomes"), "decvar", varname="SCORE", vartype="Decimal",
                  minvalue="0", maxvalue="100", defaultval="0")
    condition = ET.SubElement(scoring, "respcondition", {"continue": "No"})
    equals = ET.SubElement(ET.SubElement(condition, "conditionvar"), "varequal", respident="response1")
    equals.text = f"choice_{question.correct_index}"
    ET.SubElement(condition, "setvar", varname="SCORE", action="Set").text = "100"


def assessment_tree(row):
    quiz = checked_quiz(row)
    identity = "quiz_" + hashlib.sha256(f"{row.get('assignment_id')}/{row.get('version')}".encode()).hexdigest()[:24]
    tree = ET.Element("questestinterop", xmlns="http://www.imsglobal.org/xsd/ims_qtiasiv1p2")
    assessment = ET.SubElement(tree, "assessment", ident=identity, title=quiz.title)
    if quiz.instructions:
        # QTI 1.2.1 requires flow_mat around assessment-level material.
        directions = ET.SubElement(assessment, "presentation_material")
        _text(ET.SubElement(directions, "flow_mat"), quiz.instructions)
    section = ET.SubElement(assessment, "section", ident="main")
    for index, entry in enumerate(quiz.items, 1):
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
