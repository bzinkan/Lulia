"""Test the Gemini slide path: Gemini-2.5-flash writes the slide content, then we
build a NATIVE (editable) Google Slides deck in the Lulia Library Shared Drive — to
compare against the image-card decks. HS English / The Great Gatsby.

    GOOGLE_GEMINI_API_KEY, GOOGLE_LIBRARY_SA_JSON, GOOGLE_LIBRARY_DRIVE_ID in env.
    python -m scripts.test_gemini_slides
"""
import argparse
import json
import os
import re

from src.lms_agents.tools.google_library_auth import get_library_services, library_drive_id

OUT = "C:/Users/zinka/plansample"

PROMPT = """You are an expert 11th-grade English teacher building a SLIDE DECK (not an essay) for a lesson
on Fitzgerald's craft in The Great Gatsby (CCSS RL.11-12.3 — analyze the impact of an author's choices).

Create exactly 9 slides as a JSON array. Each element:
{"title": str (<= 6 words), "bullets": [3-4 strings, EACH <= 12 words], "speaker_notes": str}.

CRITICAL — these must read like a real classroom deck, NOT prose:
- Bullets are terse phrases: a short quote or detail + the effect (e.g., "'reserve all judgments' -> unreliable filter").
- NEVER write full sentences or paragraphs in bullets. Max ~12 words each.
- Put ALL the analysis, explanation, and depth in speaker_notes (3-4 sentences), where it belongs.
- Titles <= 6 words so they fit one line.

Sequence:
1. Title slide (short title + essential question)
2. Hook / essential question
3-7. ONE craft element each, with a concrete quote/detail -> effect:
   Nick's unreliable narration; nonlinear structure / delayed reveal; indirect characterization
   (mansion, parties, rumor); the green light symbol; the Valley of Ashes imagery.
8. Guided group task (concrete, terse)
9. Synthesis + exit ticket (one short prompt)

Grade-11 rigor lives in the speaker_notes (analyze/evaluate effects, cite specific moments).
Respond with ONLY the JSON array, no prose."""


def _generate(provider: str, model: str, prompt: str) -> str:
    if provider == "openai":
        from openai import OpenAI
        client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
        resp = client.chat.completions.create(
            model=model, messages=[{"role": "user", "content": prompt}])
        return resp.choices[0].message.content
    from src.lms_agents.tools.gemini_client import generate_with_gemini
    return generate_with_gemini(prompt, model)


def _parse_array(text: str) -> list:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*\n?", "", text)
    text = re.sub(r"\n?```\s*$", "", text)
    i = text.find("[")
    if i < 0:
        raise ValueError("no JSON array in Gemini response")
    depth = 0
    for j in range(i, len(text)):
        if text[j] == "[":
            depth += 1
        elif text[j] == "]":
            depth -= 1
            if depth == 0:
                return json.loads(text[i:j + 1])
    return json.loads(text[i:])


def create_native_slides(slides_content, title):
    drive, slides = get_library_services()
    drive_id = os.environ.get("GOOGLE_LIBRARY_DRIVE_ID") or library_drive_id()
    f = drive.files().create(
        body={"name": title, "mimeType": "application/vnd.google-apps.presentation", "parents": [drive_id]},
        supportsAllDrives=True, fields="id").execute()
    pid = f["id"]
    reqs = []
    for i in range(1, len(slides_content)):
        reqs.append({"createSlide": {"objectId": f"slide_{i}", "insertionIndex": i,
                                     "slideLayoutReference": {"predefinedLayout": "TITLE_AND_BODY"}}})
    if reqs:
        slides.presentations().batchUpdate(presentationId=pid, body={"requests": reqs}).execute()
    pres = slides.presentations().get(presentationId=pid).execute()
    treqs = []
    for i, sc in enumerate(slides_content):
        if i >= len(pres.get("slides", [])):
            break
        for elem in pres["slides"][i].get("pageElements", []):
            ph = elem.get("shape", {}).get("placeholder", {}).get("type", "")
            if ph in ("TITLE", "CENTERED_TITLE"):
                treqs.append({"insertText": {"objectId": elem["objectId"], "text": sc.get("title", "")}})
            elif ph in ("BODY", "SUBTITLE"):
                bullets = sc.get("bullets", [])
                treqs.append({"insertText": {"objectId": elem["objectId"],
                                             "text": "\n".join(f"• {b}" for b in bullets)}})
    if treqs:
        slides.presentations().batchUpdate(presentationId=pid, body={"requests": treqs}).execute()
    drive.permissions().create(fileId=pid, supportsAllDrives=True,
                               body={"type": "anyone", "role": "reader"}).execute()
    return f"https://docs.google.com/presentation/d/{pid}/edit"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", default="openai", choices=["openai", "gemini"])
    ap.add_argument("--model", default="gpt-5.5")
    a = ap.parse_args()

    raw = _generate(a.provider, a.model, PROMPT)
    slides_content = _parse_array(raw)
    os.makedirs(OUT, exist_ok=True)
    tag = a.provider
    json.dump(slides_content, open(f"{OUT}/slides_content_{tag}.json", "w", encoding="utf-8"), indent=2)
    print(f"{a.provider}/{a.model} generated {len(slides_content)} slides:")
    for s in slides_content:
        bl = s.get("bullets", [])
        longest = max((len(b.split()) for b in bl), default=0)
        print(f"  - {s.get('title','')[:40]:40}  {len(bl)} bullets, longest={longest}w")

    url = create_native_slides(slides_content, f"[{a.provider.upper()} TEST] Gatsby — Fitzgerald's Craft")
    print("\nDECK_URL:", url)


if __name__ == "__main__":
    main()
