"""Step 2 of the labeled-diagram fix: take the CLEAN textless illustration and overlay
the CORRECT labels ourselves (positioned over the right elements), then add questions.
Proves: AI art + our labels = accurate AND nice.

    GOOGLE_LIBRARY_SA_JSON, GOOGLE_LIBRARY_DRIVE_ID in env.
    python -m scripts.build_labeled_deck
"""
import os

from src.lms_agents.tools.google_library_auth import get_library_services, library_drive_id

IMG_URL = "https://stluliadev4936.blob.core.windows.net/lulia-generated/slidegen/clean_water_cycle.png"

# Labels positioned as (fraction-x, fraction-y) of the image box — placed by eye from the
# clean illustration (sun TL, clouds top-center, rain center, evaporation arrows bottom-left,
# river/collection bottom-right). In production a vision model returns these coordinates.
LABELS = [
    ("Evaporation", 0.01, 0.52),
    ("Condensation", 0.34, 0.02),
    ("Precipitation", 0.40, 0.46),
    ("Collection", 0.60, 0.74),
    ("The Sun", 0.00, 0.04),
]

QUESTIONS = [
    {"question": "Use the diagram to explain what happens during evaporation. Where does the water go?",
     "answer": "The sun heats water in the lake/ocean, and it changes into water vapor that rises into the air."},
    {"question": "What is the difference between condensation and precipitation? Use the diagram.",
     "answer": "Condensation is water vapor cooling to form clouds; precipitation is water falling from clouds as rain or snow."},
    {"question": "Trace the path of one water droplet through the whole cycle using the diagram's labels.",
     "answer": "It evaporates from the water, condenses into a cloud, falls as precipitation, and collects in rivers/lakes — then repeats."},
]


def _chunks(seq, n):
    for i in range(0, len(seq), n):
        yield seq[i:i + n]


def _textbox(oid, page, x, y, w, h, text):
    return [
        {"createShape": {"objectId": oid, "shapeType": "TEXT_BOX", "elementProperties": {
            "pageObjectId": page, "size": {"width": {"magnitude": w, "unit": "EMU"}, "height": {"magnitude": h, "unit": "EMU"}},
            "transform": {"scaleX": 1, "scaleY": 1, "translateX": int(x), "translateY": int(y), "unit": "EMU"}}}},
        {"insertText": {"objectId": oid, "text": text}},
    ]


def main():
    drive, slides = get_library_services()
    drive_id = os.environ.get("GOOGLE_LIBRARY_DRIVE_ID") or library_drive_id()
    pid = drive.files().create(
        body={"name": "Water Cycle — Labeled Diagram (Grade 5, Student) v2", "mimeType": "application/vnd.google-apps.presentation", "parents": [drive_id]},
        supportsAllDrives=True, fields="id").execute()["id"]
    pres = slides.presentations().get(presentationId=pid).execute()
    W, H = pres["pageSize"]["width"]["magnitude"], pres["pageSize"]["height"]["magnitude"]
    default_id = pres["slides"][0]["objectId"]
    M = 500000

    # Image box (3:2), centered under a title.
    iw, ih = 5850000, 3900000
    ix, iy = (W - iw) // 2, 1050000

    reqs = [{"createSlide": {"objectId": "slide_diag", "insertionIndex": 1, "slideLayoutReference": {"predefinedLayout": "BLANK"}}}]
    reqs += _textbox("diagttl_01", "slide_diag", M, 250000, W - 2 * M, 650000, "The Water Cycle — Study the diagram")
    reqs.append({"updateTextStyle": {"objectId": "diagttl_01", "fields": "fontSize,bold",
                 "style": {"fontSize": {"magnitude": 20, "unit": "PT"}, "bold": True}, "textRange": {"type": "ALL"}}})
    reqs.append({"createImage": {"objectId": "diagimg_01", "url": IMG_URL, "elementProperties": {
        "pageObjectId": "slide_diag",
        "size": {"width": {"magnitude": iw, "unit": "EMU"}, "height": {"magnitude": ih, "unit": "EMU"}},
        "transform": {"scaleX": 1, "scaleY": 1, "translateX": ix, "translateY": iy, "unit": "EMU"}}}})

    # Overlay correct labels (white pill + bold dark text), centered.
    lw, lh = 1750000, 360000
    for i, (text, fx, fy) in enumerate(LABELS):
        oid = f"lbl_{i:02d}"
        lx, ly = ix + fx * iw, iy + fy * ih
        reqs += _textbox(oid, "slide_diag", lx, ly, lw, lh, text)
        reqs.append({"updateShapeProperties": {"objectId": oid, "fields": "shapeBackgroundFill,outline,contentAlignment",
                     "shapeProperties": {"contentAlignment": "MIDDLE",
                        "shapeBackgroundFill": {"solidFill": {"color": {"rgbColor": {"red": 1, "green": 1, "blue": 1}}, "alpha": 0.88}},
                        "outline": {"weight": {"magnitude": 1, "unit": "PT"}, "outlineFill": {"solidFill": {"color": {"rgbColor": {"red": 0.1, "green": 0.35, "blue": 0.6}}}}}}}})
        reqs.append({"updateTextStyle": {"objectId": oid, "fields": "fontSize,bold,foregroundColor",
                     "style": {"fontSize": {"magnitude": 12, "unit": "PT"}, "bold": True,
                        "foregroundColor": {"opaqueColor": {"rgbColor": {"red": 0.08, "green": 0.18, "blue": 0.32}}}}, "textRange": {"type": "ALL"}}})
        reqs.append({"updateParagraphStyle": {"objectId": oid, "fields": "alignment",
                     "style": {"alignment": "CENTER"}, "textRange": {"type": "ALL"}}})

    for i, q in enumerate(QUESTIONS):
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
    for i, q in enumerate(QUESTIONS):
        nid = notes_of.get(f"slide_q{i:02d}")
        if nid:
            nreqs.append({"insertText": {"objectId": nid, "text": f"ANSWER KEY — Q{i + 1}: {q['answer']}"}})
    for ch in _chunks(nreqs, 60):
        slides.presentations().batchUpdate(presentationId=pid, body={"requests": ch}).execute()
    drive.permissions().create(fileId=pid, supportsAllDrives=True, body={"type": "anyone", "role": "reader"}).execute()
    print("PID:", pid)
    print("DECK_URL:", f"https://docs.google.com/presentation/d/{pid}/edit")


if __name__ == "__main__":
    main()
