#!/usr/bin/env python3
r"""Generate worksheet illustrations via Replicate from image_manifest.json.

RUN ON YOUR MACHINE (the Claude sandbox has no network):

    cd C:\GitHub\lulia\Worksheets\_tools
    python generate_images.py                  # fill missing images (flux-schnell, ~$0.003/img)
    python generate_images.py --model flux2    # FLUX.2 Pro quality
    python generate_images.py --model recraft-svg   # native SVG vectors
    python generate_images.py --bakeoff        # 6 sample prompts x (flux2 + recraft-svg)
                                               #   -> assets/img/_bakeoff/<model>/
    python generate_images.py --styletest      # 4 subjects x (ms + hs styles) via flux2
                                               #   -> assets/img/_styletest/<band>/

Other flags: --only name1,name2   --force
Token: REPLICATE_API_TOKEN or REPLICATE in env or C:\GitHub\lulia\.env
"""
import argparse
import json
import os
import sys
import time

TOOLS = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.normpath(os.path.join(TOOLS, "..", "assets", "img"))
REPO_ENV = os.path.normpath(os.path.join(TOOLS, "..", "..", ".env"))

MODELS = {
    "schnell": ("black-forest-labs/flux-schnell", "png", 0.003),
    "pro": ("black-forest-labs/flux-1.1-pro", "png", 0.04),
    "flux2": ("black-forest-labs/flux-2-pro", "png", 0.05),
    "recraft-svg": ("recraft-ai/recraft-v4-svg", "svg", 0.08),
}

BAKEOFF_NAMES = ["bee_pollinating", "plant_wilted_pot", "kid_pushing_box",
                 "habitat_pond", "volcano_erupting", "hillside_eroding"]

GAP = 11
RETRIES = 4


def load_token():
    for var in ("REPLICATE_API_TOKEN", "REPLICATE"):
        tok = os.environ.get(var)
        if tok:
            return tok
    if os.path.exists(REPO_ENV):
        for line in open(REPO_ENV, encoding="utf-8"):
            line = line.strip()
            for var in ("REPLICATE_API_TOKEN=", "REPLICATE="):
                if line.startswith(var):
                    return line.split("=", 1)[1].strip().strip('"')
    return None


def build_inputs(model_key, prompt):
    if model_key == "schnell":
        return {"prompt": prompt, "output_format": "png", "aspect_ratio": "1:1"}
    if model_key == "pro":
        return {"prompt": prompt, "output_format": "png", "width": 768, "height": 768,
                "prompt_upsampling": False, "safety_tolerance": 2}
    if model_key == "flux2":
        return {"prompt": prompt, "output_format": "png", "aspect_ratio": "1:1"}
    if model_key == "recraft-svg":
        return {"prompt": prompt, "size": "1024x1024"}
    return {"prompt": prompt}


def fetch_bytes(output):
    item = output[0] if isinstance(output, list) else output
    if hasattr(item, "read"):
        return item.read()
    import urllib.request
    return urllib.request.urlopen(str(item)).read()


def generate(replicate, model_key, entries, style, outdir, force):
    model_id, ext, est = MODELS[model_key]
    os.makedirs(outdir, exist_ok=True)
    todo = [e for e in entries
            if force or not os.path.exists(os.path.join(outdir, f"{e['name']}.{ext}"))]
    print(f"[{model_key}] {model_id}: {len(todo)} to generate (~${len(todo)*est:.2f})")
    done = failed = 0
    for i, e in enumerate(todo):
        name = e["name"]
        prompt = f"{e['prompt']}. {style}"
        out_path = os.path.join(outdir, f"{name}.{ext}")
        print(f"  [{i+1}/{len(todo)}] {name} ...", end="", flush=True)
        for attempt in range(1, RETRIES + 1):
            try:
                inputs = build_inputs(model_key, prompt)
                try:
                    output = replicate.run(model_id, input=inputs)
                except Exception as ex:
                    # schema mismatch -> retry once with bare prompt
                    if "input" in str(ex).lower() and attempt == 1:
                        output = replicate.run(model_id, input={"prompt": prompt})
                    else:
                        raise
                data = fetch_bytes(output)
                with open(out_path, "wb") as f:
                    f.write(data)
                done += 1
                print(f" ok ({len(data)//1024} KB)")
                break
            except Exception as ex:
                if "429" in str(ex) or "throttle" in str(ex).lower():
                    if attempt < RETRIES:
                        wait = 15 * attempt
                        print(f" throttled, waiting {wait}s ...", end="", flush=True)
                        time.sleep(wait)
                        continue
                failed += 1
                print(f" FAILED: {ex}")
                break
        if i < len(todo) - 1:
            time.sleep(GAP)
    print(f"[{model_key}] {done} generated, {failed} failed -> {outdir}")
    return done, failed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", choices=list(MODELS), default="schnell")
    ap.add_argument("--only", help="comma-separated image names")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--bakeoff", action="store_true",
                    help="6 sample prompts through flux2 + recraft-svg into _bakeoff/")
    ap.add_argument("--styletest", action="store_true",
                    help="4 subjects through ms + hs style blocks via flux2 into _styletest/")
    args = ap.parse_args()

    tok = load_token()
    if not tok:
        sys.exit("No Replicate token found (env REPLICATE_API_TOKEN / REPLICATE, or .env line).")
    os.environ["REPLICATE_API_TOKEN"] = tok
    try:
        import replicate
    except ImportError:
        sys.exit("Run: pip install replicate")

    man = json.load(open(os.path.join(TOOLS, "image_manifest.json"), encoding="utf-8"))
    style = man["style"]
    entries = man["images"]

    if args.styletest:
        subjects = man.get("styletest_subjects", [])
        styles = man.get("styles", {})
        total_d = total_f = 0
        for band in ("ms", "hs"):
            d, f = generate(replicate, "flux2", subjects, styles[band],
                            os.path.join(ASSETS, "_styletest", band), args.force)
            total_d += d
            total_f += f
        print(f"\nSTYLE TEST done: {total_d} generated, {total_f} failed.")
        print("Next: tell Claude — the band-style comparison page gets built from these.")
        return

    if args.bakeoff:
        sel = [e for e in entries if e["name"] in BAKEOFF_NAMES]
        total_d = total_f = 0
        for mk in ("flux2", "recraft-svg"):
            d, f = generate(replicate, mk, sel, style,
                            os.path.join(ASSETS, "_bakeoff", mk), args.force)
            total_d += d
            total_f += f
        print(f"\nBAKE-OFF done: {total_d} generated, {total_f} failed.")
        print("Next: tell Claude — a 3-way comparison page gets built from these.")
        return

    if args.only:
        wanted = set(args.only.split(","))
        entries = [e for e in entries if e["name"] in wanted]
    generate(replicate, args.model, entries, style, ASSETS, args.force)
    print("\nNext: tell Claude the images are ready.")


if __name__ == "__main__":
    main()
