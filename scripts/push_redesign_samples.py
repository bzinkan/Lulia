"""Push the redesigned SAMPLE slide decks into the Lulia Library Shared Drive as
real Google Slides — so the new design can be judged in the actual format, with
NO LLM spend (uses the hand-crafted sample content, not the AI engine).

Secrets must be in env (fetched from Key Vault by the caller, never echoed):
    AZURE_STORAGE_CONNECTION_STRING, GOOGLE_LIBRARY_SA_JSON, GOOGLE_LIBRARY_DRIVE_ID

    python -m scripts.push_redesign_samples
"""
import os
import tempfile

from scripts.render_slide_samples import SAMPLES
from src.lms_agents.tools import storage
from src.lms_agents.tools.gemini_slides import create_google_slides_from_images
from src.lms_agents.tools.slide_html_builder import build_slide_htmls
from src.lms_agents.tools.slide_image_renderer import slides_html_to_pngs

BUCKET = "lulia-generated"


def main():
    drive_id = os.environ.get("GOOGLE_LIBRARY_DRIVE_ID")
    results = []
    for key, s in SAMPLES.items():
        slides = build_slide_htmls(s["content"], s["brief"], s["wo"])
        with tempfile.TemporaryDirectory() as td:
            paths = slides_html_to_pngs(slides, td, prefix="s")
            urls = []
            for i, p in enumerate(paths):
                with open(p, "rb") as f:
                    data = f.read()
                blob_key = f"redesign/{key}/s{i:03d}.png"
                storage.put_bytes(BUCKET, blob_key, data, content_type="image/png")
                urls.append(storage.public_url(BUCKET, blob_key))
        title = "[REDESIGN] " + (s["content"].get("title") or key)
        out = create_google_slides_from_images(urls, title, drive_id=drive_id)
        out["sample"] = key
        results.append(out)
        print(f"OK {key}: {out['url']}", flush=True)

    print("\n=== REDESIGN DECKS IN SHARED DRIVE ===")
    for r in results:
        print(f"{r['sample']:12s} {r['url']}")


if __name__ == "__main__":
    main()
