"""Full validation pass: build 4 sample slide types end-to-end.
  1. CHART  — bar chart rendered FROM DATA (matplotlib) + interpretation questions
  2. DIAGRAM — Layers of the Earth: clean AI art + OUR overlaid labels
  3. PAIRED  — teacher lecture deck + student activity deck + teacher answer key (Newton's Laws)
  4. MATH    — fraction-bar manipulative (visual_renderer) + questions

Env: OPENAI_API_KEY, REPLICATE_API_TOKEN, AZURE_STORAGE_CONNECTION_STRING,
     GOOGLE_LIBRARY_SA_JSON, GOOGLE_LIBRARY_DRIVE_ID
    python -m scripts.build_samples
"""
import io
import os
import re
import urllib.request

from src.lms_agents.tools import storage
from src.lms_agents.tools.google_library_auth import get_library_services, library_drive_id
from src.lms_agents.tools.visual_renderer import get_visual_css, render_visual

BUCKET = "lulia-generated"
M = 500000


# ---------- content helpers ----------
def gpt5(prompt):
    from openai import OpenAI
    return OpenAI(api_key=os.environ["OPENAI_API_KEY"]).chat.completions.create(
        model="gpt-5.5", messages=[{"role": "user", "content": prompt}]).choices[0].message.content


def gpt5_array(prompt):
    t = gpt5(prompt)
    t = re.sub(r"^```(?:json)?\s*\n?", "", t.strip())
    t = re.sub(r"\n?```\s*$", "", t).strip()
    return __import__("json").loads(t[t.find("["):t.rfind("]") + 1])


def upload_png(key, data):
    storage.put_bytes(BUCKET, key, data, content_type="image/png")
    return storage.public_url(BUCKET, key)


def render_bar_chart(labels, values, title, ylabel):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(9, 6), dpi=150)
    ax.bar(labels, values, color="#4F8DD6", edgecolor="#2C5F8A")
    ax.set_title(title, fontsize=16, fontweight="bold")
    ax.set_ylabel(ylabel, fontsize=12)
    ax.grid(axis="y", alpha=0.3)
    plt.xticks(rotation=15, ha="right")
    plt.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    return buf.getvalue()


def svg_to_png(inner_svg, w=1050, h=700):
    # Strip the SVG's fixed pixel size so it scales up to fill (the renderer emits small intrinsic sizes).
    def _fix(m):
        tag = re.sub(r'\s(width|height)="[^"]*"', "", m.group(0))
        return '<svg preserveAspectRatio="xMidYMid meet"' + tag[4:]
    inner_svg = re.sub(r"<svg\b[^>]*>", _fix, inner_svg, count=1)
    html = (f"<html><head><meta charset='utf-8'><style>{get_visual_css()}"
            f"html,body{{margin:0;width:{w}px;height:{h}px;display:flex;align-items:center;"
            f"justify-content:center;background:#fff;}} .question-visual{{width:92%;}}"
            f" .question-visual svg{{width:100%;height:auto;}}"
            f"</style></head><body>{inner_svg}</body></html>")
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": w, "height": h})
        pg.set_content(html, wait_until="networkidle")
        png = pg.screenshot()
        b.close()
    return png


def gen_clean_image(prompt):
    import replicate
    for model, inp in [("ideogram-ai/ideogram-v3-turbo", {"prompt": prompt, "aspect_ratio": "3:2"}),
                       ("google/imagen-3-fast", {"prompt": prompt, "aspect_ratio": "3:2"}),
                       ("black-forest-labs/flux-schnell", {"prompt": prompt, "aspect_ratio": "3:2", "output_format": "png"})]:
        try:
            out = replicate.run(model, input=inp)
            if isinstance(out, list):
                out = out[0]
            return out.read() if hasattr(out, "read") else urllib.request.urlopen(str(out)).read()
        except Exception as e:
            print(f"  {model} failed: {str(e)[:80]}")
    raise RuntimeError("image gen failed")


# ---------- slides helpers ----------
def _chunks(seq, n):
    for i in range(0, len(seq), n):
        yield seq[i:i + n]


def _tb(oid, page, x, y, w, h, text):
    return [{"createShape": {"objectId": oid, "shapeType": "TEXT_BOX", "elementProperties": {
        "pageObjectId": page, "size": {"width": {"magnitude": int(w), "unit": "EMU"}, "height": {"magnitude": int(h), "unit": "EMU"}},
        "transform": {"scaleX": 1, "scaleY": 1, "translateX": int(x), "translateY": int(y), "unit": "EMU"}}}},
        {"insertText": {"objectId": oid, "text": text}}]


def _new(drive, title):
    return drive.files().create(body={"name": title, "mimeType": "application/vnd.google-apps.presentation",
                                "parents": [os.environ.get("GOOGLE_LIBRARY_DRIVE_ID") or library_drive_id()]},
                                supportsAllDrives=True, fields="id").execute()["id"]


def _run(slides, pid, reqs):
    for ch in _chunks(reqs, 60):
        slides.presentations().batchUpdate(presentationId=pid, body={"requests": ch}).execute()


def _notes_key(slides, pid, qmap):
    pres = slides.presentations().get(presentationId=pid).execute()
    nof = {s["objectId"]: s.get("slideProperties", {}).get("notesPage", {}).get("notesProperties", {}).get("speakerNotesObjectId")
           for s in pres["slides"]}
    nreqs = []
    for sid, txt in qmap.items():
        if nof.get(sid):
            nreqs.append({"insertText": {"objectId": nof[sid], "text": txt}})
    _run(slides, pid, nreqs)


def _share(drive, pid):
    drive.permissions().create(fileId=pid, supportsAllDrives=True, body={"type": "anyone", "role": "reader"}).execute()
    return f"https://docs.google.com/presentation/d/{pid}/edit"


def build_qdeck(title, questions, stimulus_url=None, instruction="Study the image, then answer.", labels=None):
    drive, slides = get_library_services()
    pid = _new(drive, title)
    pres = slides.presentations().get(presentationId=pid).execute()
    W, H = pres["pageSize"]["width"]["magnitude"], pres["pageSize"]["height"]["magnitude"]
    default_id = pres["slides"][0]["objectId"]
    reqs, idx = [], 1
    if stimulus_url:
        iw, ih = 5850000, 3900000
        ix, iy = (W - iw) // 2, 1050000
        reqs.append({"createSlide": {"objectId": "slide_stim", "insertionIndex": idx, "slideLayoutReference": {"predefinedLayout": "BLANK"}}})
        reqs += _tb("stimttl_01", "slide_stim", M, 250000, W - 2 * M, 650000, instruction)
        reqs.append({"updateTextStyle": {"objectId": "stimttl_01", "fields": "fontSize,bold",
                     "style": {"fontSize": {"magnitude": 20, "unit": "PT"}, "bold": True}, "textRange": {"type": "ALL"}}})
        reqs.append({"createImage": {"objectId": "stimimg_01", "url": stimulus_url, "elementProperties": {
            "pageObjectId": "slide_stim", "size": {"width": {"magnitude": iw, "unit": "EMU"}, "height": {"magnitude": ih, "unit": "EMU"}},
            "transform": {"scaleX": 1, "scaleY": 1, "translateX": ix, "translateY": iy, "unit": "EMU"}}}})
        for i, (text, fx, fy) in enumerate(labels or []):
            oid = f"lbl_{i:02d}"
            reqs += _tb(oid, "slide_stim", ix + fx * iw, iy + fy * ih, 1750000, 360000, text)
            reqs.append({"updateShapeProperties": {"objectId": oid, "fields": "shapeBackgroundFill,outline,contentAlignment",
                         "shapeProperties": {"contentAlignment": "MIDDLE",
                            "shapeBackgroundFill": {"solidFill": {"color": {"rgbColor": {"red": 1, "green": 1, "blue": 1}}, "alpha": 0.88}},
                            "outline": {"weight": {"magnitude": 1, "unit": "PT"}, "outlineFill": {"solidFill": {"color": {"rgbColor": {"red": 0.1, "green": 0.35, "blue": 0.6}}}}}}}})
            reqs.append({"updateTextStyle": {"objectId": oid, "fields": "fontSize,bold", "style": {"fontSize": {"magnitude": 12, "unit": "PT"}, "bold": True}, "textRange": {"type": "ALL"}}})
            reqs.append({"updateParagraphStyle": {"objectId": oid, "fields": "alignment", "style": {"alignment": "CENTER"}, "textRange": {"type": "ALL"}}})
        idx += 1
    qmap = {}
    for i, q in enumerate(questions):
        sid = f"slide_q{i:02d}"
        reqs.append({"createSlide": {"objectId": sid, "insertionIndex": idx, "slideLayoutReference": {"predefinedLayout": "BLANK"}}})
        reqs += _tb(f"qbox_{i:02d}", sid, M, 350000, W - 2 * M, 1200000, f"Q{i + 1}.  {q['question']}")
        reqs += _tb(f"abox_{i:02d}", sid, M, 1800000, W - 2 * M, H - 2200000, "Type your answer here…")
        reqs.append({"updateShapeProperties": {"objectId": f"abox_{i:02d}", "fields": "outline",
                     "shapeProperties": {"outline": {"weight": {"magnitude": 1.5, "unit": "PT"}, "outlineFill": {"solidFill": {"color": {"rgbColor": {"red": 0.25, "green": 0.5, "blue": 0.75}}}}}}}})
        qmap[sid] = f"ANSWER KEY — Q{i + 1}: {q['answer']}"
        idx += 1
    reqs.append({"deleteObject": {"objectId": default_id}})
    _run(slides, pid, reqs)
    _notes_key(slides, pid, qmap)
    return _share(drive, pid)


def build_lecture_deck(title, slides_content):
    drive, slides = get_library_services()
    pid = _new(drive, title)
    reqs = []
    for i in range(1, len(slides_content)):
        reqs.append({"createSlide": {"objectId": f"lec_{i:02d}", "insertionIndex": i, "slideLayoutReference": {"predefinedLayout": "TITLE_AND_BODY"}}})
    _run(slides, pid, reqs)
    pres = slides.presentations().get(presentationId=pid).execute()
    treqs = []
    for i, sc in enumerate(slides_content):
        if i >= len(pres.get("slides", [])):
            break
        for el in pres["slides"][i].get("pageElements", []):
            ph = el.get("shape", {}).get("placeholder", {}).get("type", "")
            if ph in ("TITLE", "CENTERED_TITLE"):
                treqs.append({"insertText": {"objectId": el["objectId"], "text": sc.get("title", "")}})
            elif ph in ("BODY", "SUBTITLE"):
                treqs.append({"insertText": {"objectId": el["objectId"], "text": "\n".join(f"• {b}" for b in sc.get("bullets", []))}})
    _run(slides, pid, treqs)
    return _share(drive, pid)


def build_answerkey_deck(title, questions):
    drive, slides = get_library_services()
    pid = _new(drive, title)
    pres = slides.presentations().get(presentationId=pid).execute()
    W = pres["pageSize"]["width"]["magnitude"]
    default_id = pres["slides"][0]["objectId"]
    reqs = []
    for i, q in enumerate(questions):
        sid = f"slide_k{i:02d}"
        reqs.append({"createSlide": {"objectId": sid, "insertionIndex": 1 + i, "slideLayoutReference": {"predefinedLayout": "BLANK"}}})
        reqs += _tb(f"akey_{i:02d}", sid, M, 400000, W - 2 * M, 4000000,
                    f"Q{i + 1}.  {q['question']}\n\nANSWER: {q['answer']}")
    reqs.append({"deleteObject": {"objectId": default_id}})
    _run(slides, pid, reqs)
    return _share(drive, pid)


# ---------- the four samples ----------
def sample_chart():
    labels = ["New York", "Los Angeles", "Chicago", "Houston", "Phoenix"]
    vals = [8.80, 3.90, 2.75, 2.30, 1.61]
    png = render_bar_chart(labels, vals, "Population of the 5 Largest U.S. Cities (millions, 2020)", "Population (millions)")
    url = upload_png("slidegen/chart_cities.png", png)
    qs = [
        {"question": "Which city has the largest population, and about how many people live there?", "answer": "New York, about 8.8 million."},
        {"question": "About how many more people live in New York than in Chicago?", "answer": "About 6 million more (8.8M vs 2.75M)."},
        {"question": "List the cities in order from least to most populated using the chart.", "answer": "Phoenix, Houston, Chicago, Los Angeles, New York."},
    ]
    return build_qdeck("SAMPLE Chart — U.S. City Populations (Grade 6 SS, Student)", qs, stimulus_url=url,
                       instruction="Study the bar chart, then answer.")


def sample_diagram():
    prompt = ("A clean textbook-style ILLUSTRATION: a cross-section of planet Earth showing FOUR concentric "
              "circular layers, centered in the frame — a thin outer layer, a thick orange middle layer, a "
              "yellow layer, and a small bright center. Cutaway/wedge style. Flat friendly vector art. "
              "ABSOLUTELY NO text, letters, numbers, or labels anywhere — illustration only. Light background.")
    png = gen_clean_image(prompt)
    url = upload_png("slidegen/earth_layers.png", png)
    labels = [("Inner Core", 0.46, 0.46), ("Outer Core", 0.46, 0.60), ("Mantle", 0.46, 0.74), ("Crust", 0.46, 0.88)]
    qs = [
        {"question": "Name the four layers of the Earth from the outside in, using the diagram.", "answer": "Crust, mantle, outer core, inner core."},
        {"question": "Which layer is the thickest, and which is at the very center?", "answer": "The mantle is the thickest; the inner core is at the center."},
        {"question": "The outer core is liquid and the inner core is solid. Where are they in the diagram?", "answer": "Both are in the middle; the outer core surrounds the solid inner core at the center."},
    ]
    return build_qdeck("SAMPLE Diagram — Layers of the Earth (Grade 6 Science, Student)", qs, stimulus_url=url,
                       instruction="Study the diagram of Earth's layers, then answer.", labels=labels)


def sample_paired():
    lec = gpt5_array(
        "You are a Grade 8 science teacher making a LECTURE slide deck on Newton's Three Laws of Motion. "
        'Create 7 slides as a JSON array: {"title": str (<=6 words), "bullets": [3-4 strings each <=12 words], '
        '"speaker_notes": str}. Bullets terse (term/example -> point); depth in speaker_notes. Sequence: title, '
        "force & motion basics, 1st law (inertia) + example, 2nd law (F=ma) + example, 3rd law (action-reaction) "
        "+ example, real-world application, summary. Respond ONLY with the JSON array.")
    qs = gpt5_array(
        "Create 5 Grade 8 science questions that APPLY Newton's Three Laws of Motion (not just definitions). "
        'Output ONLY a JSON array of {"question": str, "answer": str (1-2 sentences)}.')
    t = build_lecture_deck("SAMPLE Paired — Newton's Laws (Grade 8, TEACHER lecture)", lec)
    s = build_qdeck("SAMPLE Paired — Newton's Laws (Grade 8, STUDENT activity)", qs)
    k = build_answerkey_deck("SAMPLE Paired — Newton's Laws (Grade 8, TEACHER answer key)", qs)
    return {"teacher": t, "student": s, "answer_key": k}


def sample_math():
    svg = render_visual({"type": "fraction_bar", "numerator": 3, "denominator": 4})
    png = svg_to_png(svg)
    url = upload_png("slidegen/fraction_bar_34.png", png)
    qs = [
        {"question": "What fraction of the bar is shaded? Write it as a fraction.", "answer": "3/4 (three-fourths)."},
        {"question": "Write a fraction that is equivalent to the shaded amount.", "answer": "6/8 (or 9/12, etc.)."},
    ]
    return build_qdeck("SAMPLE Math — Fractions (Grade 4, Student)", qs, stimulus_url=url,
                       instruction="Look at the fraction bar, then answer.")


def main():
    import sys
    pick = set(a.upper() for a in sys.argv[1:])
    all_s = [("CHART", sample_chart), ("DIAGRAM", sample_diagram), ("PAIRED", sample_paired), ("MATH", sample_math)]
    for name, fn in all_s:
        if pick and name not in pick:
            continue
        try:
            print(f"=== {name} ===", flush=True)
            print(name, fn(), flush=True)
        except Exception as e:
            import traceback
            traceback.print_exc()
            print(f"{name} FAILED: {e!r}", flush=True)


if __name__ == "__main__":
    main()
