"""P1 pilot runner — build a few grade-appropriate slide decks end-to-end in the
container, to validate the generation->render->deck path on REAL AI content before
the full batch.

Run inside the container (sync context, so Playwright is happy):
    python scripts/run_deck_pilot.py [N]      # N = how many of the rows below (default 1)
"""
import json
import sys
import traceback

from src.lms_agents.tools.catalog_deck_pipeline import build_deck_for_row

# Representative P1 rows spanning grade bands + visual-heavy topics.
ROWS = [
    {"catalog_row_id": "pilot_g1_math", "grade_level": "1", "subject": "Math", "course": "1",
     "standards_ids": ["1.OA.A.1"], "domain": "Operations & Algebraic Thinking",
     "standard_description": "Use addition and subtraction within 20 to solve word problems involving adding to and taking from.",
     "topic": "Add and subtract within 20"},
    {"catalog_row_id": "pilot_g4_fractions", "grade_level": "4", "subject": "Math", "course": "Grade 4",
     "standards_ids": ["4.NF.A.1"], "domain": "Number & Operations—Fractions",
     "standard_description": "Explain why a fraction a/b is equivalent to a fraction (n×a)/(n×b) using visual fraction models.",
     "topic": "Equivalent fractions with visual models"},
    {"catalog_row_id": "pilot_g7_rp", "grade_level": "7", "subject": "Mathematics", "course": "7",
     "standards_ids": ["7.RP.A.2"], "domain": "Ratios & Proportional Relationships",
     "standard_description": "Recognize and represent proportional relationships between quantities.",
     "topic": "Proportional relationships"},
    {"catalog_row_id": "pilot_alg1_graph", "grade_level": "9", "subject": "Mathematics", "course": "Algebra 1",
     "standards_ids": ["A-REI.10"], "domain": "Algebra",
     "standard_description": "Understand that the graph of an equation in two variables is the set of all its solutions plotted in the coordinate plane.",
     "topic": "Graph linear equations on the coordinate plane"},
    {"catalog_row_id": "pilot_g1_ela", "grade_level": "1", "subject": "ELA", "course": "1",
     "standards_ids": ["L.1.1.B"], "domain": "Language",
     "standard_description": "Use common, proper, and possessive nouns.",
     "topic": "Common, proper, and possessive nouns"},
]


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    results = []
    for r in ROWS[:n]:
        print(f"=== BUILDING {r['catalog_row_id']} (grade {r['grade_level']} {r['subject']}) ===", flush=True)
        try:
            out = build_deck_for_row(r, make_slides=True, make_pdf=True, make_pptx=False)
            out["catalog_row_id"] = r["catalog_row_id"]
            results.append(out)
            print("OK " + json.dumps(out), flush=True)
        except Exception as e:
            traceback.print_exc()
            results.append({"catalog_row_id": r["catalog_row_id"], "error": repr(e)})
            print("ERR " + repr(e), flush=True)
    print("PILOT_DONE=" + json.dumps(results))


if __name__ == "__main__":
    main()
