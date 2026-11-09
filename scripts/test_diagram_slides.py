"""Harder-stimulus demo: a generated LABELED DIAGRAM (image AI) as the slide stimulus,
then questions. Grade 5 Science, the water cycle. Uses OpenAI gpt-image-1 (best label
fidelity) with a DALL-E 3 fallback; image -> blob (public) -> createImage into the deck.

    OPENAI_API_KEY, AZURE_STORAGE_CONNECTION_STRING, GOOGLE_LIBRARY_SA_JSON, GOOGLE_LIBRARY_DRIVE_ID
    python -m scripts.test_diagram_slides
"""
import base64
import json
import os
import re
import urllib.request

from src.lms_agents.tools import storage
from src.lms_agents.tools.google_library_auth import get_library_services, library_drive_id

OUT = "C:/Users/zinka/plansample"
BUCKET = "lulia-generated"

IMAGE_PROMPT = (
    "A clear, labeled educational diagram of THE WATER CYCLE for a grade 5 science class. "
    "Show a landscape with a lake/ocean, sun, clouds, mountains, and rain. Clearly LABEL these stages "
    "with clean readable text and arrows showing the cyclical flow: EVAPORATION (water vapor rising from "
    "the water), CONDENSATION (clouds forming), PRECIPITATION (rain/snow falling), COLLECTION (water "
    "gathering in lakes and rivers). Bright, friendly textbook-illustration style. White background. "
    "Accurate, legible labels. No watermark."
)

Q_PROMPT = (
    "Write 3 grade-5 science questions about the water cycle that students answer using a labeled water-cycle "
    "diagram (stages: evaporation, condensation, precipitation, collection). Output ONLY a JSON array of "
    '{"question": str, "answer": str (1-2 sentences)}.'
)


def gen_image(prompt: str):
    """Best available image gen. OpenAI image models are blocked on this project, so use
    Replicate. Try Ideogram first (best at accurate TEXT/labels in images), then Imagen, then Flux."""
    import replicate
    candidates = [
        ("ideogram-ai/ideogram-v3-turbo", {"prompt": prompt, "aspect_ratio": "3:2"}),
        ("ideogram-ai/ideogram-v2-turbo", {"prompt": prompt, "aspect_ratio": "3:2"}),
        ("google/imagen-3-fast", {"prompt": prompt, "aspect_ratio": "3:2"}),
        ("black-forest-labs/flux-schnell", {"prompt": prompt, "aspect_ratio": "3:2", "output_format": "png"}),
    ]
    last = None
    for model, inp in candidates:
        try:
            out = replicate.run(model, input=inp)
            if isinstance(out, list):
                out = out[0]
            data = out.read() if hasattr(out, "read") else urllib.request.urlopen(str(out)).read()
            print("image model:", model)
            return data, model
        except Exception as e:
            print(f"  {model} failed: {str(e)[:90]}")
            last = e
    raise last


def gen_questions():
    from openai import OpenAI
    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
    txt = client.chat.completions.create(
        model="gpt-5.5", messages=[{"role": "user", "content": Q_PROMPT}]).choices[0].message.content
    txt = re.sub(r"^```(?:json)?\s*\n?", "", txt.strip())
    txt = re.sub(r"\n?```\s*$", "", txt).strip()
    return json.loads(txt[txt.find("["):txt.rfind("]") + 1])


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


def build(img_url, questions, title):
    drive, slides = get_library_services()
    drive_id = os.environ.get("GOOGLE_LIBRARY_DRIVE_ID") or library_drive_id()
    pid = drive.files().create(
        body={"name": title, "mimeType": "application/vnd.google-apps.presentation", "parents": [drive_id]},
        supportsAllDrives=True, fields="id").execute()["id"]
    pres = slides.presentations().get(presentationId=pid).execute()
    W, H = pres["pageSize"]["width"]["magnitude"], pres["pageSize"]["height"]["magnitude"]
    default_id = pres["slides"][0]["objectId"]
    M = 500000

    # Stimulus slide: title + the generated diagram (3:2, centered under the title)
    iw = 5400000
    ih = 3600000
    reqs = [{"createSlide": {"objectId": "slide_diag", "insertionIndex": 1, "slideLayoutReference": {"predefinedLayout": "BLANK"}}}]
    reqs += _textbox("diagttl_01", "slide_diag", M, 250000, W - 2 * M, 650000, "The Water Cycle — Study the diagram")
    reqs.append({"updateTextStyle": {"objectId": "diagttl_01", "fields": "fontSize,bold",
                 "style": {"fontSize": {"magnitude": 20, "unit": "PT"}, "bold": True}, "textRange": {"type": "ALL"}}})
    reqs.append({"createImage": {"objectId": "diagimg_01", "url": img_url, "elementProperties": {
        "pageObjectId": "slide_diag",
        "size": {"width": {"magnitude": iw, "unit": "EMU"}, "height": {"magnitude": ih, "unit": "EMU"}},
        "transform": {"scaleX": 1, "scaleY": 1, "translateX": (W - iw) // 2, "translateY": 1050000, "unit": "EMU"}}}})

    for i, q in enumerate(questions):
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
    for i, q in enumerate(questions):
        nid = notes_of.get(f"slide_q{i:02d}")
        if nid:
            nreqs.append({"insertText": {"objectId": nid, "text": f"ANSWER KEY — Q{i + 1}: {q['answer']}"}})
    for ch in _chunks(nreqs, 60):
        slides.presentations().batchUpdate(presentationId=pid, body={"requests": ch}).execute()
    drive.permissions().create(fileId=pid, supportsAllDrives=True, body={"type": "anyone", "role": "reader"}).execute()
    return pid, f"https://docs.google.com/presentation/d/{pid}/edit"


def main():
    os.makedirs(OUT, exist_ok=True)
    img_bytes, model = gen_image(IMAGE_PROMPT)
    with open(f"{OUT}/diagram_water_cycle.png", "wb") as f:
        f.write(img_bytes)
    print(f"image: {model}, {len(img_bytes)} bytes")
    key = "slidegen/water_cycle_diagram.png"
    storage.put_bytes(BUCKET, key, img_bytes, content_type="image/png")
    img_url = storage.public_url(BUCKET, key)
    questions = gen_questions()
    print(f"questions: {len(questions)}")
    pid, url = build(img_url, questions, "Water Cycle — Diagram Study (Grade 5, Student)")
    print("PID:", pid)
    print("DECK_URL:", url)


if __name__ == "__main__":
    main()
