"""Step 1 of the labeled-diagram fix: generate a CLEAN, TEXTLESS illustration (so the
model can't garble labels). We overlay the correct labels ourselves in step 2.

    REPLICATE_API_TOKEN, AZURE_STORAGE_CONNECTION_STRING in env.
    python -m scripts.gen_clean_diagram
"""
import os
import urllib.request

from src.lms_agents.tools import storage

OUT = "C:/Users/zinka/plansample"
BUCKET = "lulia-generated"

PROMPT = (
    "A clean, bright textbook-style ILLUSTRATION of the water cycle for elementary kids. "
    "Composition (keep it simple and canonical): a large blue body of water (ocean/lake) across the bottom; "
    "a bright yellow sun in the TOP-LEFT; fluffy white clouds in the TOP-CENTER; rain falling from a cloud in "
    "the CENTER; green hills and a mountain on the RIGHT with a small river flowing back down to the water; "
    "soft curved arrows suggesting the cyclical flow from water up to clouds and back down. "
    "ABSOLUTELY NO text, NO letters, NO numbers, NO words, NO labels anywhere in the image — illustration only. "
    "Flat, friendly, colorful vector style. Light sky background."
)


def gen_image(prompt):
    import replicate
    for model, inp in [
        ("ideogram-ai/ideogram-v3-turbo", {"prompt": prompt, "aspect_ratio": "3:2"}),
        ("google/imagen-3-fast", {"prompt": prompt, "aspect_ratio": "3:2"}),
        ("black-forest-labs/flux-schnell", {"prompt": prompt, "aspect_ratio": "3:2", "output_format": "png"}),
    ]:
        try:
            out = replicate.run(model, input=inp)
            if isinstance(out, list):
                out = out[0]
            data = out.read() if hasattr(out, "read") else urllib.request.urlopen(str(out)).read()
            return data, model
        except Exception as e:
            print(f"  {model} failed: {str(e)[:90]}")
    raise RuntimeError("all image models failed")


def main():
    os.makedirs(OUT, exist_ok=True)
    data, model = gen_image(PROMPT)
    with open(f"{OUT}/clean_water_cycle.png", "wb") as f:
        f.write(data)
    key = "slidegen/clean_water_cycle.png"
    storage.put_bytes(BUCKET, key, data, content_type="image/png")
    print("model:", model, "| bytes:", len(data))
    print("local:", f"{OUT}/clean_water_cycle.png")
    print("blob_url:", storage.public_url(BUCKET, key))


if __name__ == "__main__":
    main()
