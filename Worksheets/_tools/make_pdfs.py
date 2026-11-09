#!/usr/bin/env python3
r"""Batch-convert every worksheet HTML -> PDF using your local Chrome (headless).

WHY LOCAL: only a real browser renders the Retro Earth design faithfully (flexbox,
Google Fonts, inline SVG, embedded images). The Claude sandbox has no browser, so this
runs on your machine, exactly like generate_images.py.

RUN (PowerShell):
    cd C:\GitHub\lulia\Worksheets\_tools
    python make_pdfs.py                 # convert all worksheet HTML -> PDF (skips existing)
    python make_pdfs.py --force         # rebuild every PDF
    python make_pdfs.py --only "Grade 5/Science"   # limit to a subfolder substring
    python make_pdfs.py --student       # render derived/student/** (student copies, no answer key)

Each worksheet keeps the same name: K-PS2-1__lesson.html -> K-PS2-1__lesson.pdf, in place.
The .docx (editable) and .pdf (print-ready, matches the HTML) sit side by side so teachers
can pick either.
"""
import argparse, os, subprocess, sys, glob, time

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)  # ...\Worksheets

CHROME_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",       # Edge also works (Chromium)
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]


def find_browser():
    for p in CHROME_CANDIDATES:
        if os.path.exists(p):
            return p
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--only", help="only convert HTML whose path contains this substring")
    ap.add_argument("--student", action="store_true",
                    help="render derived/student/**/*.html (student copies produced by split_student.py)")
    args = ap.parse_args()

    browser = find_browser()
    if not browser:
        sys.exit("Could not find Chrome or Edge. Install Chrome, or edit CHROME_CANDIDATES.")
    print(f"Using: {browser}")

    scan_root = os.path.join(ROOT, "derived", "student") if args.student else ROOT
    htmls = [f for f in glob.glob(os.path.join(scan_root, "**", "*.html"), recursive=True)
             if os.path.basename(f).lower() not in ("index.html",)
             and (args.student or (os.sep + "derived" + os.sep) not in f)]
    if args.only:
        sub = args.only.replace("/", os.sep)
        htmls = [f for f in htmls if sub in f]
    htmls.sort()

    todo = [f for f in htmls if args.force or not os.path.exists(f[:-5] + ".pdf")]
    print(f"{len(htmls)} HTML found; converting {len(todo)} (skipping {len(htmls)-len(todo)} already done)")

    done = failed = 0
    for i, html in enumerate(todo, 1):
        pdf = html[:-5] + ".pdf"
        url = "file:///" + html.replace("\\", "/")
        cmd = [browser, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
               "--run-all-compositor-stages-before-draw",
               "--virtual-time-budget=4000",
               f"--print-to-pdf={pdf}", url]
        name = os.path.relpath(html, ROOT)
        print(f"  [{i}/{len(todo)}] {name} ...", end="", flush=True)
        try:
            r = subprocess.run(cmd, capture_output=True, timeout=60)
            if os.path.exists(pdf) and os.path.getsize(pdf) > 800:
                done += 1; print(f" ok ({os.path.getsize(pdf)//1024} KB)")
            else:
                failed += 1; print(" FAILED (no PDF written)")
        except subprocess.TimeoutExpired:
            failed += 1; print(" FAILED (timeout)")
        except Exception as e:
            failed += 1; print(f" FAILED: {e}")

    print(f"\n{done} PDFs created, {failed} failed, in {ROOT}")
    if failed:
        print("Tip: close other Chrome windows and re-run; --headless print can clash with a running instance.")


if __name__ == "__main__":
    main()
