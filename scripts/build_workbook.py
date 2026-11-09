"""Workbook-style slide deck: comprehensive, structured (cover, objectives, vocabulary,
academic visual, teach + practice sections, summary, reflection) with designated answer
space. Target ~10 slides, scaled by grade/subject/standard. GPT-5.5 generates the
workbook; we render a styled native Google Slides deck.

    OPENAI_API_KEY, GOOGLE_LIBRARY_SA_JSON, GOOGLE_LIBRARY_DRIVE_ID in env.
    python -m scripts.build_workbook
"""
import json
import os
import re

from src.lms_agents.tools.google_library_auth import get_library_services, library_drive_id

# Reuse the already-generated CLEAN (textless) water-cycle illustration as the academic visual.
VISUAL_URL = "https://stluliadev4936.blob.core.windows.net/lulia-generated/slidegen/clean_water_cycle.png"
VISUAL_LABELS = [("Evaporation", 0.01, 0.52), ("Condensation", 0.34, 0.02),
                 ("Precipitation", 0.40, 0.46), ("Collection", 0.60, 0.74), ("The Sun", 0.00, 0.04)]

TOPIC = {"topic": "The Water Cycle", "grade": "6", "subject": "Science", "standard": "MS-ESS2-4", "target": 10}

ACCENT = {"red": 0.17, "green": 0.48, "blue": 0.61}     # teal-blue
ACCENT_LT = {"red": 0.92, "green": 0.96, "blue": 0.98}  # pale tint
M = 500000


def gpt5_obj(prompt):
    from openai import OpenAI
    t = OpenAI(api_key=os.environ["OPENAI_API_KEY"]).chat.completions.create(
        model="gpt-5.5", messages=[{"role": "user", "content": prompt}]).choices[0].message.content
    t = re.sub(r"^```(?:json)?\s*\n?", "", t.strip())
    t = re.sub(r"\n?```\s*$", "", t).strip()
    return json.loads(t[t.find("{"):t.rfind("}") + 1])


PROMPT = f"""You are an expert {TOPIC['grade']}th-grade {TOPIC['subject']} teacher creating a COMPREHENSIVE student
WORKBOOK in slide-deck form on: {TOPIC['topic']} (standard {TOPIC['standard']}).

This is a full workbook students work through — substantive instructional content AND practice, not just a list
of questions. Be academically accurate at the {TOPIC['grade']}th-grade level.

SIZE THE DECK to about {TOPIC['target']} slides TOTAL. SIX slides are fixed (cover, objectives, vocabulary,
diagram, summary, reflection). The rest come from SECTIONS — each section renders as 1 teaching slide + 1
question slide (2 slides). So produce about {max(2, (TOPIC['target'] - 6) // 2)} sections, each with exactly ONE
question, to land near {TOPIC['target']} slides. (Fewer/simpler sections for early grades; a few more for high
school or complex standards.)

Output ONLY a JSON object:
{{
 "title": "...",
 "essential_question": "...",
 "objectives": ["3-4 measurable 'Students will be able to...' objectives"],
 "vocabulary": [{{"term":"...","definition":"student-friendly one-sentence definition"}} , ... 4-6 terms],
 "sections": [
   {{"heading":"...","teach":"3-5 sentences of clear, accurate instructional content teaching this part of the topic",
     "questions":[{{"question":"a thinking question (explain/analyze/apply)","answer":"a strong model answer"}} , ... 1-2]}}
   , ... (size to hit the target)
 ],
 "summary": "3-4 sentence synthesis of the whole topic",
 "reflection": "one metacognitive or real-world application prompt for students to write about"
}}
Respond with ONLY the JSON object."""


def _chunks(seq, n):
    for i in range(0, len(seq), n):
        yield seq[i:i + n]


def _tb(oid, page, x, y, w, h, text):
    return [{"createShape": {"objectId": oid, "shapeType": "TEXT_BOX", "elementProperties": {
        "pageObjectId": page, "size": {"width": {"magnitude": int(w), "unit": "EMU"}, "height": {"magnitude": int(h), "unit": "EMU"}},
        "transform": {"scaleX": 1, "scaleY": 1, "translateX": int(x), "translateY": int(y), "unit": "EMU"}}}},
        {"insertText": {"objectId": oid, "text": text}}]


def _style(oid, size=None, bold=None, color=None, align=None):
    out = []
    f, st = [], {}
    if size is not None:
        f.append("fontSize"); st["fontSize"] = {"magnitude": size, "unit": "PT"}
    if bold is not None:
        f.append("bold"); st["bold"] = bold
    if color is not None:
        f.append("foregroundColor"); st["foregroundColor"] = {"opaqueColor": {"rgbColor": color}}
    if f:
        out.append({"updateTextStyle": {"objectId": oid, "fields": ",".join(f), "style": st, "textRange": {"type": "ALL"}}})
    if align:
        out.append({"updateParagraphStyle": {"objectId": oid, "fields": "alignment", "style": {"alignment": align}, "textRange": {"type": "ALL"}}})
    return out


def _rect(oid, page, x, y, w, h, fill):
    return [{"createShape": {"objectId": oid, "shapeType": "RECTANGLE", "elementProperties": {
        "pageObjectId": page, "size": {"width": {"magnitude": int(w), "unit": "EMU"}, "height": {"magnitude": int(h), "unit": "EMU"}},
        "transform": {"scaleX": 1, "scaleY": 1, "translateX": int(x), "translateY": int(y), "unit": "EMU"}}}},
        {"updateShapeProperties": {"objectId": oid, "fields": "shapeBackgroundFill,outline",
         "shapeProperties": {"shapeBackgroundFill": {"solidFill": {"color": {"rgbColor": fill}}},
                             "outline": {"propertyState": "NOT_RENDERED"}}}}]


def _hdr(sid, W, kicker, title):
    r = _rect(f"{sid}bd", sid, 0, 0, W, 980000, ACCENT)
    r += _tb(f"{sid}kk", sid, M, 150000, W - 2 * M, 280000, kicker.upper())
    r += _style(f"{sid}kk", size=11, bold=True, color={"red": 0.85, "green": 0.93, "blue": 0.97})
    r += _tb(f"{sid}tt", sid, M, 440000, W - 2 * M, 470000, title)
    r += _style(f"{sid}tt", size=23, bold=True, color={"red": 1, "green": 1, "blue": 1})
    return r


def _answerbox(sid, page, x, y, w, h):
    r = _tb(f"{sid}al", page, x, y - 330000, w, 300000, "✍  Your answer:")
    r += _style(f"{sid}al", size=11, bold=True, color=ACCENT)
    r += [{"createShape": {"objectId": f"{sid}ab", "shapeType": "TEXT_BOX", "elementProperties": {
        "pageObjectId": page, "size": {"width": {"magnitude": int(w), "unit": "EMU"}, "height": {"magnitude": int(h), "unit": "EMU"}},
        "transform": {"scaleX": 1, "scaleY": 1, "translateX": int(x), "translateY": int(y), "unit": "EMU"}}}},
        {"updateShapeProperties": {"objectId": f"{sid}ab", "fields": "shapeBackgroundFill,outline",
         "shapeProperties": {"shapeBackgroundFill": {"solidFill": {"color": {"rgbColor": ACCENT_LT}}},
            "outline": {"weight": {"magnitude": 1.25, "unit": "PT"}, "outlineFill": {"solidFill": {"color": {"rgbColor": ACCENT}}}}}}}]
    return r


def build(wb):
    drive, slides = get_library_services()
    pid = drive.files().create(body={"name": f"WORKBOOK — {wb['title']} (Grade {TOPIC['grade']} {TOPIC['subject']})",
                               "mimeType": "application/vnd.google-apps.presentation",
                               "parents": [os.environ.get("GOOGLE_LIBRARY_DRIVE_ID") or library_drive_id()]},
                               supportsAllDrives=True, fields="id").execute()["id"]
    pres = slides.presentations().get(presentationId=pid).execute()
    W, H = pres["pageSize"]["width"]["magnitude"], pres["pageSize"]["height"]["magnitude"]
    default_id = pres["slides"][0]["objectId"]
    reqs, idx, qmap = [], 1, {}

    def slide(sid):
        nonlocal idx
        reqs.append({"createSlide": {"objectId": sid, "insertionIndex": idx, "slideLayoutReference": {"predefinedLayout": "BLANK"}}})
        idx += 1

    # cover
    slide("cover0")
    reqs += _rect("cover0bd", "cover0", 0, 0, W, H, ACCENT)
    reqs += _tb("cover0tt", "cover0", M, 1500000, W - 2 * M, 1200000, wb["title"])
    reqs += _style("cover0tt", size=40, bold=True, color={"red": 1, "green": 1, "blue": 1})
    reqs += _tb("cover0sb", "cover0", M, 2800000, W - 2 * M, 500000, f"Grade {TOPIC['grade']} · {TOPIC['subject']} · {TOPIC['standard']}")
    reqs += _style("cover0sb", size=16, color={"red": 0.85, "green": 0.93, "blue": 0.97})
    reqs += _tb("cover0eq", "cover0", M, 3400000, W - 2 * M, 700000, "Essential Question:\n" + wb.get("essential_question", ""))
    reqs += _style("cover0eq", size=15, color={"red": 0.95, "green": 0.98, "blue": 1})
    reqs += _tb("cover0nm", "cover0", M, H - 700000, W - 2 * M, 400000, "Name: ______________________     Date: __________")
    reqs += _style("cover0nm", size=13, color={"red": 1, "green": 1, "blue": 1})

    # objectives
    slide("objs00")
    reqs += _hdr("objs00", W, "Learning Goals", "What you'll be able to do")
    body = "\n".join(f"✓  {o}" for o in wb.get("objectives", []))
    reqs += _tb("objs00c1", "objs00", M, 1250000, W - 2 * M, 2600000, body)
    reqs += _style("objs00c1", size=18)

    # vocabulary
    slide("vocab0")
    reqs += _hdr("vocab0", W, "Key Vocabulary", "Words to know")
    vb = "\n".join(f"• {v['term']} — {v['definition']}" for v in wb.get("vocabulary", []))
    reqs += _tb("vocab0c1", "vocab0", M, 1250000, W - 2 * M, H - 1600000, vb)
    reqs += _style("vocab0c1", size=15)

    # academic visual (labeled diagram)
    slide("visul0")
    reqs += _hdr("visul0", W, "Diagram", "Study the water cycle")
    iw, ih = 5400000, 3600000
    ix, iy = (W - iw) // 2, 1180000
    reqs.append({"createImage": {"objectId": "visul0im", "url": VISUAL_URL, "elementProperties": {
        "pageObjectId": "visul0", "size": {"width": {"magnitude": iw, "unit": "EMU"}, "height": {"magnitude": ih, "unit": "EMU"}},
        "transform": {"scaleX": 1, "scaleY": 1, "translateX": ix, "translateY": iy, "unit": "EMU"}}}})
    for i, (text, fx, fy) in enumerate(VISUAL_LABELS):
        oid = f"vlbl{i:02d}"
        reqs += _tb(oid, "visul0", ix + fx * iw, iy + fy * ih, 1650000, 340000, text)
        reqs += [{"updateShapeProperties": {"objectId": oid, "fields": "shapeBackgroundFill,outline,contentAlignment",
                  "shapeProperties": {"contentAlignment": "MIDDLE",
                     "shapeBackgroundFill": {"solidFill": {"color": {"rgbColor": {"red": 1, "green": 1, "blue": 1}}, "alpha": 0.9}},
                     "outline": {"weight": {"magnitude": 1, "unit": "PT"}, "outlineFill": {"solidFill": {"color": {"rgbColor": ACCENT}}}}}}}]
        reqs += _style(oid, size=11, bold=True, color={"red": 0.08, "green": 0.2, "blue": 0.3}, align="CENTER")

    # sections: teach slide + question slides
    for s, sec in enumerate(wb.get("sections", [])):
        tsid = f"teach{s:02d}"
        slide(tsid)
        reqs += _hdr(tsid, W, f"Learn · Part {s + 1}", sec.get("heading", ""))
        reqs += _tb(f"{tsid}c1", tsid, M, 1300000, W - 2 * M, H - 1700000, sec.get("teach", ""))
        reqs += _style(f"{tsid}c1", size=18)
        for j, q in enumerate(sec.get("questions", [])):
            qsid = f"prac{s:02d}{j}"
            slide(qsid)
            reqs += _hdr(qsid, W, f"Practice · Part {s + 1}", "Show what you know")
            reqs += _tb(f"{qsid}q1", qsid, M, 1250000, W - 2 * M, 1100000, q["question"])
            reqs += _style(f"{qsid}q1", size=18, bold=True)
            reqs += _answerbox(qsid, qsid, M, 2900000, W - 2 * M, H - 3300000)
            qmap[qsid] = f"ANSWER KEY: {q['answer']}"

    # summary
    slide("summ00")
    reqs += _hdr("summ00", W, "Summary", "Putting it together")
    reqs += _tb("summ00c1", "summ00", M, 1300000, W - 2 * M, 2600000, wb.get("summary", ""))
    reqs += _style("summ00c1", size=18)

    # reflection
    slide("refl00")
    reqs += _hdr("refl00", W, "Reflect", "Think & apply")
    reqs += _tb("refl00q1", "refl00", M, 1250000, W - 2 * M, 1100000, wb.get("reflection", ""))
    reqs += _style("refl00q1", size=18, bold=True)
    reqs += _answerbox("refl00", "refl00", M, 2900000, W - 2 * M, H - 3300000)

    reqs.append({"deleteObject": {"objectId": default_id}})
    for ch in _chunks(reqs, 60):
        slides.presentations().batchUpdate(presentationId=pid, body={"requests": ch}).execute()

    # answer key -> teacher speaker notes
    pres2 = slides.presentations().get(presentationId=pid).execute()
    nof = {s["objectId"]: s.get("slideProperties", {}).get("notesPage", {}).get("notesProperties", {}).get("speakerNotesObjectId") for s in pres2["slides"]}
    nreqs = [{"insertText": {"objectId": nof[k], "text": v}} for k, v in qmap.items() if nof.get(k)]
    for ch in _chunks(nreqs, 60):
        slides.presentations().batchUpdate(presentationId=pid, body={"requests": ch}).execute()
    drive.permissions().create(fileId=pid, supportsAllDrives=True, body={"type": "anyone", "role": "reader"}).execute()
    n_slides = len(pres2["slides"])
    return pid, f"https://docs.google.com/presentation/d/{pid}/edit", n_slides


def main():
    wb = gpt5_obj(PROMPT)
    print("sections:", len(wb.get("sections", [])), "| vocab:", len(wb.get("vocabulary", [])))
    pid, url, n = build(wb)
    print("slides:", n)
    print("PID:", pid)
    print("DECK_URL:", url)


if __name__ == "__main__":
    main()
