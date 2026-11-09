"""Build a STUDENT ACTIVITY slide deck (vs a teacher presentation deck): GPT-5.5
writes standard-aligned questions + model answers; we build a deck where each slide
has the question + a type-able answer box, and the ANSWER KEY goes in the teacher's
speaker notes. Demonstrates: answers exist, students can type in, teacher gets a key.

    OPENAI_API_KEY, GOOGLE_LIBRARY_SA_JSON, GOOGLE_LIBRARY_DRIVE_ID in env.
    python -m scripts.test_activity_slides
"""
import json
import os
import re

from src.lms_agents.tools.google_library_auth import get_library_services, library_drive_id

OUT = "C:/Users/zinka/plansample"

PROMPT = """Create a Grade 11 student PRACTICE ACTIVITY on The Great Gatsby aligned to CCSS RL.11-12.3
(analyze the impact of an author's craft choices). Output ONLY a JSON array of 6 objects:
{"question": str, "answer": str}.
- question: a short-constructed-response prompt requiring textual analysis of a craft choice and its effect
  (vary across narration, structure, symbolism, imagery, indirect characterization). One or two sentences.
- answer: a strong model answer (2-3 sentences) that names the craft choice, cites a specific moment, and
  explains the effect — what a top student would write.
Grade-11 rigor. Respond with ONLY the JSON array."""


def _gen_questions():
    from openai import OpenAI
    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
    txt = client.chat.completions.create(
        model="gpt-5.5", messages=[{"role": "user", "content": PROMPT}]).choices[0].message.content
    txt = re.sub(r"^```(?:json)?\s*\n?", "", txt.strip())
    txt = re.sub(r"\n?```\s*$", "", txt).strip()
    i = txt.find("[")
    return json.loads(txt[i:txt.rfind("]") + 1])


def _chunks(seq, n):
    for i in range(0, len(seq), n):
        yield seq[i:i + n]


def build_activity_deck(questions, title):
    drive, slides = get_library_services()
    drive_id = os.environ.get("GOOGLE_LIBRARY_DRIVE_ID") or library_drive_id()
    pid = drive.files().create(
        body={"name": title, "mimeType": "application/vnd.google-apps.presentation", "parents": [drive_id]},
        supportsAllDrives=True, fields="id").execute()["id"]
    pres = slides.presentations().get(presentationId=pid).execute()
    W = pres["pageSize"]["width"]["magnitude"]
    H = pres["pageSize"]["height"]["magnitude"]
    default_id = pres["slides"][0]["objectId"]
    M = 600000  # margin EMU

    reqs = [{"createSlide": {"objectId": "slide_title", "insertionIndex": 1,
                             "slideLayoutReference": {"predefinedLayout": "BLANK"}}},
            {"createShape": {"objectId": "titlebox01", "shapeType": "TEXT_BOX",
                             "elementProperties": {"pageObjectId": "slide_title",
                                "size": {"width": {"magnitude": W - 2 * M, "unit": "EMU"}, "height": {"magnitude": 1800000, "unit": "EMU"}},
                                "transform": {"scaleX": 1, "scaleY": 1, "translateX": M, "translateY": 1500000, "unit": "EMU"}}}},
            {"insertText": {"objectId": "titlebox01", "text": f"{title}\n\nName: ________________     Date: __________"}}]

    for i, q in enumerate(questions):
        sid = f"slide_q{i:02d}"
        qtb, atb = f"qbox_{i:02d}", f"abox_{i:02d}"
        reqs.append({"createSlide": {"objectId": sid, "insertionIndex": 2 + i,
                                     "slideLayoutReference": {"predefinedLayout": "BLANK"}}})
        reqs.append({"createShape": {"objectId": qtb, "shapeType": "TEXT_BOX",
                     "elementProperties": {"pageObjectId": sid,
                        "size": {"width": {"magnitude": W - 2 * M, "unit": "EMU"}, "height": {"magnitude": 1300000, "unit": "EMU"}},
                        "transform": {"scaleX": 1, "scaleY": 1, "translateX": M, "translateY": 400000, "unit": "EMU"}}}})
        reqs.append({"insertText": {"objectId": qtb, "text": f"Q{i + 1}.  {q['question']}"}})
        reqs.append({"createShape": {"objectId": atb, "shapeType": "TEXT_BOX",
                     "elementProperties": {"pageObjectId": sid,
                        "size": {"width": {"magnitude": W - 2 * M, "unit": "EMU"}, "height": {"magnitude": H - 2300000, "unit": "EMU"}},
                        "transform": {"scaleX": 1, "scaleY": 1, "translateX": M, "translateY": 1900000, "unit": "EMU"}}}})
        reqs.append({"insertText": {"objectId": atb, "text": "Type your answer here…"}})
        reqs.append({"updateShapeProperties": {"objectId": atb, "fields": "outline",
                     "shapeProperties": {"outline": {"weight": {"magnitude": 1.5, "unit": "PT"},
                        "outlineFill": {"solidFill": {"color": {"rgbColor": {"red": 0.85, "green": 0.43, "blue": 0.32}}}}}}}})
    reqs.append({"deleteObject": {"objectId": default_id}})
    for ch in _chunks(reqs, 60):
        slides.presentations().batchUpdate(presentationId=pid, body={"requests": ch}).execute()

    # Answer key -> speaker notes (teacher only)
    pres2 = slides.presentations().get(presentationId=pid).execute()
    notes_of = {s["objectId"]: s.get("slideProperties", {}).get("notesPage", {})
                .get("notesProperties", {}).get("speakerNotesObjectId") for s in pres2["slides"]}
    nreqs = []
    for i, q in enumerate(questions):
        nid = notes_of.get(f"slide_q{i:02d}")
        if nid:
            nreqs.append({"insertText": {"objectId": nid, "text": f"ANSWER KEY — Q{i + 1}: {q['answer']}"}})
    for ch in _chunks(nreqs, 60):
        slides.presentations().batchUpdate(presentationId=pid, body={"requests": ch}).execute()

    drive.permissions().create(fileId=pid, supportsAllDrives=True, body={"type": "anyone", "role": "reader"}).execute()
    return pid, f"https://docs.google.com/presentation/d/{pid}/edit"


def main():
    questions = _gen_questions()
    os.makedirs(OUT, exist_ok=True)
    json.dump(questions, open(f"{OUT}/activity_questions.json", "w", encoding="utf-8"), indent=2)
    print(f"GPT-5.5 generated {len(questions)} questions (with answers):")
    for i, q in enumerate(questions, 1):
        print(f"  Q{i}: {q['question'][:70]}")
    pid, url = build_activity_deck(questions, "The Great Gatsby — Craft Analysis (Student Practice)")
    print("\nPID:", pid)
    print("DECK_URL:", url)


if __name__ == "__main__":
    main()
