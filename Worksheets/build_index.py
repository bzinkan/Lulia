#!/usr/bin/env python3
"""Rebuild Worksheets/INDEX.html by scanning the canonical worksheet tree.

Canonical layout:  <stage>/<Grade>/<Subject>/<CODE>__<type>.html
Unit tests:        <stage>/<Grade>/<Subject>/_unit-tests/<slug>__test.html
Staging/draft/docx folders are ignored. Run from the Worksheets/ directory:
    python3 build_index.py
"""
import os
import re
from collections import defaultdict

ROOT = os.path.dirname(os.path.abspath(__file__))
TYPES = ["lesson", "review", "quiz"]
GRADE_ORDER = {g: i for i, g in enumerate(
    ["K", "Grade 1", "Grade 2", "Grade 3", "Grade 4", "Grade 5", "Grade 6",
     "Grade 7", "Grade 8", "Grade 9", "Grade 10", "Grade 11", "Grade 12"])}


def collect():
    lib = defaultdict(lambda: defaultdict(lambda: defaultdict(dict)))  # grade -> subject -> code -> {type: relpath}
    tests = defaultdict(lambda: defaultdict(list))                     # grade -> subject -> [(name, relpath)]
    for dirpath, dirnames, filenames in os.walk(ROOT):
        rel = os.path.relpath(dirpath, ROOT)
        parts = [] if rel == "." else rel.split(os.sep)
        # canonical = stage/Grade/Subject[/ _unit-tests]; skip anything deeper or stranger
        if len(parts) == 3 and parts[2] != "_unit-tests":
            stage, grade, subject = parts
            for f in filenames:
                m = re.match(r"(.+)__(lesson|review|quiz)\.html$", f)
                if m:
                    lib[grade][subject][m.group(1)][m.group(2)] = os.path.join(rel, f).replace(os.sep, "/")
        elif len(parts) == 4 and parts[3] == "_unit-tests":
            stage, grade, subject = parts[0], parts[1], parts[2]
            for f in filenames:
                if f.endswith(".html"):
                    name = f.replace("__test.html", "").replace(".html", "").replace("-", " ")
                    tests[grade][subject].append((name, os.path.join(rel, f).replace(os.sep, "/")))
    return lib, tests


def build(lib, tests):
    total = sum(len(t) for g in lib.values() for s in g.values() for c in s.values() for t in [c]) and \
            sum(len(c) for g in lib.values() for s in g.values() for codes in s.values() for c in [codes])
    n_files = sum(len(c) for g in lib.values() for s in g.values() for c in s.values())
    n_tests = sum(len(v) for g in tests.values() for v in g.values())
    n_codes = sum(len(s) for g in lib.values() for s in g.values())
    out = ["""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Lulia Worksheet Library</title><link href="https://fonts.googleapis.com/css2?family=DM+Serif+Display&family=Nunito:wght@400;700;800&display=swap" rel="stylesheet"><style>
:root{--coral:#D86C52;--sage:#6BA08A;--teal:#4E8C96;--mustard:#DAB04E;--bg:#F5EDE0;--ink:#3A322C;--paper:#FFFCF6;--line:#D9CDBA}
body{background:var(--bg);color:var(--ink);font-family:'Nunito',sans-serif;margin:0;padding:26px}
.wrap{max-width:1000px;margin:0 auto}
h1{font-family:'DM Serif Display',serif;font-weight:400;font-size:34px;margin:0 0 4px}
.sub{color:#9c8f7c;font-weight:700;font-size:14px;margin:0 0 22px}
h2{font-family:'DM Serif Display',serif;font-weight:400;font-size:23px;border-bottom:3px solid var(--sage);padding-bottom:5px;margin:30px 0 12px}
h3{font-size:15px;letter-spacing:.06em;text-transform:uppercase;color:var(--teal);margin:18px 0 8px}
table{width:100%;border-collapse:collapse;background:var(--paper);font-size:14px}
td,th{border:1px solid var(--line);padding:6px 10px;text-align:left}
th{background:var(--teal);color:#fff;font-size:12px;letter-spacing:.05em}
a{color:var(--teal);font-weight:700;text-decoration:none}a:hover{text-decoration:underline}
.code{font-weight:800}
.tests td{background:#FFF6E8}
</style></head><body><div class="wrap">
<h1>Lulia Worksheet Library</h1>"""]
    out.append(f'<p class="sub">{n_files} worksheets &middot; {n_tests} unit tests &middot; {n_codes} standards</p>')
    for grade in sorted(lib, key=lambda g: GRADE_ORDER.get(g, 99)):
        out.append(f"<h2>{grade}</h2>")
        for subject in sorted(lib[grade]):
            out.append(f"<h3>{subject}</h3><table><tr><th>Standard</th><th>Lesson</th><th>Review</th><th>Quiz</th></tr>")
            for code in sorted(lib[grade][subject]):
                row = lib[grade][subject][code]
                cells = "".join(
                    f'<td><a href="{row[t]}">{t}</a></td>' if t in row else "<td>&mdash;</td>" for t in TYPES)
                out.append(f'<tr><td class="code">{code}</td>{cells}</tr>')
            out.append("</table>")
            if tests[grade].get(subject):
                out.append('<table class="tests" style="margin-top:6px"><tr><th>Unit test</th><th>Open</th></tr>')
                for name, path in sorted(tests[grade][subject]):
                    out.append(f'<tr><td>{name}</td><td><a href="{path}">test</a></td></tr>')
                out.append("</table>")
    out.append("</div></body></html>")
    return "\n".join(out)


if __name__ == "__main__":
    lib, tests = collect()
    html = build(lib, tests)
    with open(os.path.join(ROOT, "INDEX.html"), "w", encoding="utf-8") as f:
        f.write(html)
    n = sum(len(c) for g in lib.values() for s in g.values() for c in s.values())
    print(f"INDEX.html rebuilt: {n} worksheets, "
          f"{sum(len(v) for g in tests.values() for v in g.values())} unit tests, "
          f"{sum(len(s) for g in lib.values() for s in g.values())} standards")
