"""Demonstrate ADAPTIVE student-slide composition: a reading-passage activity (vs the
question-only Gatsby deck). GPT-5.5 writes a grade-level passage + text-dependent
questions; the deck leads with the PASSAGE slide, then question + answer-box slides.

    OPENAI_API_KEY, GOOGLE_LIBRARY_SA_JSON, GOOGLE_LIBRARY_DRIVE_ID in env.
    python -m scripts.test_passage_slides
"""
import json
import os
import re

from src.lms_agents.tools.google_library_auth import get_library_services, library_drive_id

OUT = "C:/Users/zinka/plansample"

PROMPT = """Create a Grade 6 informational READING-COMPREHENSION activity (CCSS RI.6.1 cite textual
evidence, RI.6.2 central idea). Pick an engaging, grade-appropriate informational topic.
Output ONLY a JSON object:
{"passage_title": str,
 "passage": str (a 150-190 word informational passage at a grade-6 reading level),
 "questions": [4 objects {"question": str (text-dependent — must require citing/using the passage),
                          "answer": str (model answer, 1-2 sentences)}]}
Respond with ONLY the JSON object."""


def _gen():
    from openai import OpenAI
    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
    txt = client.chat.completions.create(
        model="gpt-5.5", messages=[{"role": "user", "content": PROMPT}]).choices[0].message.content
    txt = re.sub(r"^```(?:json)?\s*\n?", "", txt.strip())
    txt = re.sub(r"\n?```\s*$", "", txt).strip()
    i = txt.find("{")
    return json.loads(txt[i:txt.rfind("}") + 1])


def _chunks(seq, n):
    for i in range(0, len(seq), n):
        yield seq[i:i + n]


def _textbox(oid, page, x, y, w, h, text):
    return [
        {"createShape": {"objectId": oid, "shapeType": "TEXT_BOX", "elementProperties": {
            "pageObjectId": page, "size": {"width": {"magnitude": w, "unit": "EMU"}, "height": {"magnitude": h, "unit": "EMU"}},
            "transform": {"scaleX": 1, "scaleY": 1, "translateX": x, "translateY": y, "unit": "EMU"}}}},
        {"insertText": {"objectId": oid, "text": text}},
    ]


def build(data, title):
    drive, slides = get_library_services()
    drive_id = os.environ.get("GOOGLE_LIBRARY_DRIVE_ID") or library_drive_id()
    pid = drive.files().create(
        body={"name": title, "mimeType": "application/vnd.google-apps.presentation", "parents": [drive_id]},
        supportsAllDrives=True, fields="id").execute()["id"]
    pres = slides.presentations().get(presentationId=pid).execute()
    W, H = pres["pageSize"]["width"]["magnitude"], pres["pageSize"]["height"]["magnitude"]
    default_id = pres["slides"][0]["objectId"]
    M = 500000
    qs = data["questions"]

    reqs = [{"createSlide": {"objectId": "slide_pass", "insertionIndex": 1, "slideLayoutReference": {"predefinedLayout": "BLANK"}}}]
    reqs += _textbox("passttl_01", "slide_pass", M, 300000, W - 2 * M, 700000, data["passage_title"])
    reqs += _textbox("passbody_01", "slide_pass", M, 1100000, W - 2 * M, H - 1500000, data["passage"])
    # Shrink the passage so ~180 words fit comfortably.
    reqs.append({"updateTextStyle": {"objectId": "passbody_01", "fields": "fontSize",
                 "style": {"fontSize": {"magnitude": 13, "unit": "PT"}}, "textRange": {"type": "ALL"}}})
    reqs.append({"updateTextStyle": {"objectId": "passttl_01", "fields": "fontSize,bold",
                 "style": {"fontSize": {"magnitude": 22, "unit": "PT"}, "bold": True}, "textRange": {"type": "ALL"}}})

    for i, q in enumerate(qs):
        sid = f"slide_q{i:02d}"
        reqs.append({"createSlide": {"objectId": sid, "insertionIndex": 2 + i, "slideLayoutReference": {"predefinedLayout": "BLANK"}}})
        reqs += _textbox(f"qbox_{i:02d}", sid, M, 350000, W - 2 * M, 1200000, f"Q{i + 1}.  {q['question']}")
        reqs += _textbox(f"abox_{i:02d}", sid, M, 1800000, W - 2 * M, H - 2200000, "Type your answer here…")
        reqs.append({"updateShapeProperties": {"objectId": f"abox_{i:02d}", "fields": "outline",
                     "shapeProperties": {"outline": {"weight": {"magnitude": 1.5, "unit": "PT"},
                        "outlineFill": {"solidFill": {"color": {"rgbColor": {"red": 0.25, "green": 0.5, "blue": 0.75}}}}}}}})
    reqs.append({"deleteObject": {"objectId": default_id}})
    for ch in _chunks(reqs, 60):
        slides.presentations().batchUpdate(presentationId=pid, body={"requests": ch}).execute()

    pres2 = slides.presentations().get(presentationId=pid).execute()
    notes_of = {s["objectId"]: s.get("slideProperties", {}).get("notesPage", {})
                .get("notesProperties", {}).get("speakerNotesObjectId") for s in pres2["slides"]}
    nreqs = []
    for i, q in enumerate(qs):
        nid = notes_of.get(f"slide_q{i:02d}")
        if nid:
            nreqs.append({"insertText": {"objectId": nid, "text": f"ANSWER KEY — Q{i + 1}: {q['answer']}"}})
    for ch in _chunks(nreqs, 60):
        slides.presentations().batchUpdate(presentationId=pid, body={"requests": ch}).execute()

    drive.permissions().create(fileId=pid, supportsAllDrives=True, body={"type": "anyone", "role": "reader"}).execute()
    return pid, f"https://docs.google.com/presentation/d/{pid}/edit"


def main():
    data = _gen()
    os.makedirs(OUT, exist_ok=True)
    json.dump(data, open(f"{OUT}/passage_activity.json", "w", encoding="utf-8"), indent=2)
    print("Passage:", data["passage_title"], f"({len(data['passage'].split())} words)")
    print("Questions:", len(data["questions"]))
    pid, url = build(data, f"Reading: {data['passage_title']} (Grade 6 — Student)")
    print("PID:", pid)
    print("DECK_URL:", url)


if __name__ == "__main__":
    main()
