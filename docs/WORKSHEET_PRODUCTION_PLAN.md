# Worksheet Production Plan — Lulia Content Catalog (K-12)

**Source:** `Lulia_Content_Catalog.xlsx` (Master Catalog, 1,755 topic rows)
**Render target:** Claude HTML canvas / artifacts — self-contained, printable HTML worksheets that match Lulia's existing worksheet templates (React via CDN, no build step; architecture decision #13).
**Generated:** 2026-06-01

---

## 1. Scope at a glance

Each catalog row gets a **Lesson, Lesson Review, and Quiz** (one each per standard). **Tests are assembled per unit** — one test per Domain/Strand, spanning all the standards in that unit. Work is organized and batched **per grade + subject**.

| Asset | Grain | Count |
|---|---|--:|
| Lesson worksheets | per standard (row) | 1,755 |
| Lesson Reviews | per standard (row) | 1,755 |
| Quizzes | per standard (row) | 1,755 |
| Tests | per unit (Domain/Strand) | 589 |
| **Total worksheets to produce** | | **5,854** |
| Grade × subject batches | | 108 |

By stage: Elementary 1,931 · Middle 966 · High School 2,427 · Specials 530. (Lessons+Reviews+Quizzes = rows×3; Tests = unique Domain/Strands per stage: Elem 161 · Middle 57 · HS 291 · Specials 80.)

> **Why Domain/Strand and not "Unit/Topic":** the catalog's `Unit/Topic` column is unique per row — each standard already has its own topic string — so a "test per Unit/Topic" would just be a test per standard (1,755, no reduction). The column that actually groups standards into teachable units is **Domain/Strand** (e.g. "Earth & Space Science: Earth's Systems (ESS2)"), which yields 589 multi-standard tests averaging ~5.5 per batch. The plan uses Domain/Strand as the unit. If you meant a different grouping, this is the one knob to turn.

This is a large, multi-session program. The plan below makes it executable: a fixed per-worksheet recipe, a stable batch unit, a priority-ordered sequence, and a tracking system so any future session can pick up exactly where the last one left off.

---

## 2. The four worksheet types

Each row's standard description drives all four. They differ in purpose, length, and item mix — not in styling.

**Lesson worksheet** — *teaches* the standard. Structure: short concept explainer / worked example → guided practice (scaffolded, hints) → independent practice. ~8–12 items. This is the only type that introduces content.

**Lesson Review** — *consolidates* the same standard a day or two later. Mixed independent practice, no re-teaching, light spiral back to the prior related standard in the unit. ~10–15 items. Different items than the Lesson worksheet (see no-repeat rule, §5).

**Quiz** — *formative check* on the single standard. 5–8 items, mostly objective, quick to grade. Includes answer key.

**Test** — *summative, per unit*. One test per Domain/Strand, pulling items across **all the standards in that unit**. Longer, mixed item types (selected-response + constructed-response), with point values and a full answer key + scoring guide. Each standard the test covers is cited in the header so coverage stays traceable. A test is built only after every standard in its unit has its Lesson/Review/Quiz done.

---

## 3. The batch unit: one grade + subject

The batch is the unit of work and the unit of tracking. There are 108 batches. Average batch ≈ 45 worksheets (~16 rows × 3 + ~5 unit tests). Largest is Middle 6–8 Science (183 row-assets + 12 tests).

Within a batch, produce in this order so a teacher could use the output immediately: **all Lesson worksheets first, then Reviews, then Quizzes, then the unit Tests last.** The Lesson is authored first and the Review/Quiz reference it; the Test comes last because it draws items from the whole unit's now-completed standards.

The full 108-batch matrix with per-batch counts and priority splits is in the **Appendix**.

---

## 4. Sequence — three priority waves

Build in waves so the highest-value, most-tested content exists first. The catalog's `Priority` column drives this, applied to the per-standard assets (Lesson/Review/Quiz). For the per-unit assets: a **Test is scheduled in the wave of the highest-priority standard in its unit** (so a unit containing any P1 standard gets its test built in Wave 1).

**Wave 1 — P1 (core/tested essentials): 3,174 row-assets** (1,058 standards × 3) plus the tests for every unit containing a P1 standard. Within Wave 1, order batches by stage to front-load broadest-use content: Elementary → Middle → High School core academics (ELA, Math, Science, Social Studies) → AP/electives → Specials.

**Wave 2 — P2 (important): 1,881 row-assets** (627 × 3) plus remaining unit tests. Same batch order.

**Wave 3 — P3 (enrichment): 210 row-assets** (70 × 3) plus any still-remaining tests. Same batch order.

Inside any batch, a single session does the P1 rows first, then P2, then P3 — so even a partially-completed batch leaves the most important worksheets done — and builds each unit's test once that unit's standards are covered.

---

## 5. Per-worksheet generation recipe

This is the fixed procedure for producing one worksheet. Every worksheet, regardless of type, follows it.

**Inputs pulled from the catalog row:** Stage, Grade/Course, Subject, Domain/Strand, Unit/Topic, Standard Code, Standard Description.

**Build steps:**

1. **Header block** — Grade/Course · Subject · Unit/Topic · Standard Code (per-standard citation on every asset, decision #3). Tests list **every standard code in the unit** they cover. Name, Date, and a points line for Quiz/Test.
2. **Body** — author items to the type spec in §2, at the developmental level of the grade band. Use concrete, grade-appropriate contexts; vary item formats (fill-in, short answer, multiple choice, matching, constructed response).
3. **Visuals — grade-banded.** Where the standard implies a visual, render it as inline SVG rather than a bracketed `[Image: …]` placeholder (decision #21); never ship bracketed image references. **The visual must match the grade band, not just the topic** — pick from that band's appropriate types:
   - **K-2:** counting_objects, ten_frame, base_ten_blocks, number_bond, picture_choice, letter_box, word_box, handwriting_lines, small number_line.
   - **3-5:** array, area_model, fraction_bar, bar_model, number_line, data_table, intro coordinate_grid.
   - **6-8:** coordinate_grid, function_table, equation_box, bar_model, data_table, labeled_diagram.
   - **9-12 / AP:** equation_box, function_table, coordinate_grid, data_table, labeled_diagram — **plus custom SVG the 19 canonical types don't cover** (geometry figures, free-body/force diagrams, circuit schematics, chemical structures, music notation, statistical plots). For these, author bespoke inline SVG; do **not** drop to a placeholder.

   Manuscript vs. cursive, counting manipulatives vs. abstract symbols, and concrete vs. variable representations all follow the band. A visual that's too juvenile or too advanced for the grade fails QA (§8).
4. **Answer key** — every type includes one. Tests also include point values and a brief scoring guide.
5. **Accommodation note** — a one-line footer marking which variant this is (default = on-level). Accommodation versions (IEP-Reduced, 504-Extended, ELL, Gifted) use the *same* visual design (dignity principle, decision #6) — generate them only on request, off by default.
6. **Styling** — Retro Earth design system: coral `#D86C52` / sage `#6BA08A` / teal `#4E8C96` / mustard `#DAB04E`, DM Serif Display headings, Nunito body, warm background `#F5EDE0`. Single self-contained HTML file, print-friendly (`@media print`), no external build.
7. **No-repeat check** — for a Lesson/Review/Quiz, items must not duplicate the other two siblings for that standard; for a unit Test, items must not duplicate the quizzes of the standards it covers. Before finalizing, compare stems against the already-generated related assets; if one matches, regenerate it. This mirrors Lulia's SHA-256 generation-history rule (decision #4) at authoring time.

**Reusable prompt skeletons** (one call per worksheet):

> *Lesson / Review / Quiz:* Create a print-ready HTML **{TYPE}** worksheet for **{GRADE} {SUBJECT}**, unit "{UNIT_TOPIC}", standard **{STANDARD_CODE}**: "{STANDARD_DESCRIPTION}". Follow the {TYPE} spec (items, length, answer key). Retro Earth styling, inline SVG for any visuals, no bracketed image placeholders, self-contained single file. Items must not repeat the other worksheet types for this standard.

> *Test:* Create a print-ready HTML **unit Test** for **{GRADE} {SUBJECT}**, unit/domain "{DOMAIN_STRAND}", covering these standards: {LIST of STANDARD_CODE: DESCRIPTION}. Mixed item types with point values, full answer key + scoring guide, header citing all covered standards. Retro Earth styling, inline SVG visuals, no bracketed placeholders, self-contained single file. Items must not repeat the unit's quizzes.

---

## 6. How a working session runs

A reliable session produces **one batch's worth in slices of ~10–15 worksheets per pass** (quality holds better in small passes than in one giant generation).

1. Open the catalog, filter to the next batch (grade + subject) and the current wave's priority.
2. Generate Lessons for the rows in that slice → Reviews → Quizzes → Tests.
3. Save each as its own HTML file using the naming convention below.
4. Mark those rows done in the tracker (§7), note where you stopped.
5. Repeat until the batch is complete, then advance to the next batch.

**File naming / organization:**

```
worksheets/
  {stage}/
    {grade}_{subject}/
      {STANDARDCODE}__lesson.html
      {STANDARDCODE}__review.html
      {STANDARDCODE}__quiz.html
      _unit-tests/
        {domain-slug}__test.html
```

Examples: `worksheets/elementary/G1_ELA/L.1.1.A__lesson.html` and `worksheets/middle/G6-8_Science/earth-systems-ess2__test.html`. Lesson/Review/Quiz are keyed by the standard code (unique per row context); the per-unit Test is keyed by a slug of its Domain/Strand and lives in the batch's `_unit-tests/` folder.

---

## 7. Tracking & resumability

Add a working tracker so any session knows exactly what remains. Two low-effort options:

- **In-catalog:** use the existing `Status` column, but add three per-standard columns (`lesson_status`, `review_status`, `quiz_status`) for true per-asset tracking. Track unit Tests separately (a test maps to a Domain/Strand, not a single row).
- **Side ledger:** a `worksheet_tracker.csv` keyed by `(row ID, type)` for Lesson/Review/Quiz plus a `unit_tests.csv` keyed by `(stage, grade, subject, domain)`. Cleaner for automation and avoids editing the source catalog.

A standard counts as **complete** when its Lesson, Review, and Quiz exist and pass QA; a unit counts as complete when its Test exists, passes QA, and all of its standards are complete.

---

## 8. QA checklist (run per worksheet before marking done)

- Header shows correct grade, subject, unit, and standard code.
- Item count and type match the §2 spec for that worksheet type.
- Answer key present and correct; Test has point values + scoring guide and cites every covered standard.
- No bracketed `[Image: …]` placeholders anywhere — visuals are real inline SVG.
- Each visual is **grade-band appropriate** per §5 step 3 (no ten-frames on a high-school sheet, no abstract function tables in K-2); HS/AP topics that need figures the 19 canonical types don't cover use bespoke SVG, not a fallback.
- No items duplicated across a standard's Lesson/Review/Quiz, nor between a unit Test and its standards' quizzes.
- Reading level fits the grade band.
- Renders and prints cleanly (Retro Earth styling, fits standard page).

For high-stakes batches (P1 core academics, AP courses), spot-check one full row's four worksheets per slice end-to-end.

---

## 9. Effort & phasing

At ~10–15 worksheets per focused pass, the program is naturally phased by wave:

| Phase | Tier | Row-assets (L/R/Q) | + Unit tests | Notes |
|---|---|--:|---|---|
| 1 | P1 | 3,174 | tests for units with any P1 standard | Core/tested essentials — the usable MVP library |
| 2 | P2 | 1,881 | remaining unit tests | Rounds out each batch |
| 3 | P3 | 210 | any still-remaining tests | Enrichment, last |

Across all phases: 5,854 worksheets total (5,265 lessons/reviews/quizzes + 589 unit tests). Finishing Wave 1 yields a complete, standards-aligned, tested-essentials library across all 108 batches — the right milestone to aim for before P2/P3.

---

## Appendix — full batch matrix (108 batches)

Columns: standards (rows) · L/R/Q assets (rows×3) · unit Tests (Domain/Strands) · P1 / P2 / P3 standard counts.

### Elementary (K-5) — 24 batches · 590 standards · 1770 L/R/Q · 161 tests

| Grade | Subject | Standards | L/R/Q | Tests | P1 | P2 | P3 |
|---|---|--:|--:|--:|--:|--:|--:|
| K | ELA | 41 | 123 | 9 | 25 | 13 | 3 |
| K | Mathematics | 24 | 72 | 5 | 15 | 7 | 2 |
| K | Science | 11 | 33 | 6 | 6 | 5 | 0 |
| K | Social Studies | 16 | 48 | 6 | 9 | 6 | 1 |
| 1 | ELA | 47 | 141 | 9 | 29 | 17 | 1 |
| 1 | Mathematics | 22 | 66 | 4 | 17 | 5 | 0 |
| 1 | Science | 10 | 30 | 7 | 9 | 1 | 0 |
| 1 | Social Studies | 19 | 57 | 6 | 9 | 10 | 0 |
| 2 | ELA | 46 | 138 | 7 | 23 | 21 | 2 |
| 2 | Mathematics | 26 | 78 | 4 | 19 | 7 | 0 |
| 2 | Science | 12 | 36 | 8 | 8 | 4 | 0 |
| 2 | Social Studies | 21 | 63 | 5 | 10 | 9 | 2 |
| 3 | ELA | 34 | 102 | 8 | 14 | 18 | 2 |
| 3 | Mathematics | 24 | 72 | 5 | 18 | 6 | 0 |
| 3 | Science | 15 | 45 | 9 | 10 | 5 | 0 |
| 3 | Social Studies | 22 | 66 | 5 | 11 | 9 | 2 |
| 4 | ELA | 33 | 99 | 8 | 16 | 16 | 1 |
| 4 | Mathematics | 28 | 84 | 5 | 23 | 5 | 0 |
| 4 | Science | 15 | 45 | 11 | 11 | 4 | 0 |
| 4 | Social Studies | 24 | 72 | 5 | 13 | 11 | 0 |
| 5 | ELA | 34 | 102 | 8 | 14 | 18 | 2 |
| 5 | Mathematics | 25 | 75 | 5 | 20 | 5 | 0 |
| 5 | Science | 14 | 42 | 11 | 14 | 0 | 0 |
| 5 | Social Studies | 27 | 81 | 5 | 16 | 9 | 2 |

### Middle (6-8) — 10 batches · 303 standards · 909 L/R/Q · 57 tests

| Grade | Subject | Standards | L/R/Q | Tests | P1 | P2 | P3 |
|---|---|--:|--:|--:|--:|--:|--:|
| 6 | ELA | 27 | 81 | 5 | 14 | 12 | 1 |
| 6 | Mathematics | 32 | 96 | 5 | 20 | 12 | 0 |
| 6 | Social Studies | 25 | 75 | 5 | 16 | 9 | 0 |
| 6-8 | Science | 61 | 183 | 12 | 34 | 25 | 2 |
| 7 | ELA | 27 | 81 | 5 | 14 | 12 | 1 |
| 7 | Mathematics | 25 | 75 | 5 | 18 | 6 | 1 |
| 7 | Social Studies | 20 | 60 | 4 | 11 | 9 | 0 |
| 8 | ELA | 27 | 81 | 5 | 14 | 12 | 1 |
| 8 | Mathematics | 28 | 84 | 5 | 22 | 6 | 0 |
| 8 | Social Studies | 31 | 93 | 6 | 20 | 11 | 0 |

### High School (9-12) — 58 batches · 712 standards · 2136 L/R/Q · 291 tests

| Grade / Course | Subject | Standards | L/R/Q | Tests | P1 | P2 | P3 |
|---|---|--:|--:|--:|--:|--:|--:|
| Accounting (HS) | CTE / Business | 7 | 21 | 5 | 4 | 3 | 0 |
| Intro to Business (HS) | CTE / Business | 7 | 21 | 6 | 4 | 2 | 1 |
| Marketing (HS) | CTE / Business | 7 | 21 | 7 | 3 | 3 | 1 |
| Personal Finance (HS) | CTE / Business | 8 | 24 | 8 | 6 | 2 | 0 |
| Career Readiness (HS) | CTE / Career Development | 7 | 21 | 5 | 4 | 3 | 0 |
| AP Computer Science A (Java) | Computer Science | 25 | 75 | 11 | 19 | 5 | 1 |
| AP Computer Science Principles | Computer Science | 23 | 69 | 7 | 18 | 5 | 0 |
| Intro to Computer Science / Coding | Computer Science | 17 | 51 | 6 | 9 | 7 | 1 |
| AP English Language and Composition | ELA | 9 | 27 | 9 | 8 | 1 | 0 |
| AP English Literature and Composition | ELA | 10 | 30 | 10 | 8 | 2 | 0 |
| English 10 | ELA | 14 | 42 | 5 | 7 | 7 | 0 |
| English 11 (American Literature) | ELA | 15 | 45 | 5 | 9 | 6 | 0 |
| English 12 (British/World Literature & Composition) | ELA | 15 | 45 | 5 | 7 | 8 | 0 |
| English 9 | ELA | 19 | 57 | 5 | 10 | 8 | 1 |
| Health (HS) | Health | 14 | 42 | 8 | 8 | 6 | 0 |
| Algebra 1 | Mathematics | 31 | 93 | 10 | 17 | 12 | 2 |
| Algebra 2 | Mathematics | 20 | 60 | 10 | 11 | 9 | 0 |
| Calculus (AB/BC) | Mathematics | 17 | 51 | 10 | 14 | 3 | 0 |
| Geometry | Mathematics | 21 | 63 | 7 | 10 | 10 | 1 |
| Pre-Calculus | Mathematics | 14 | 42 | 9 | 4 | 8 | 2 |
| Statistics (incl. AP Statistics) | Mathematics | 12 | 36 | 10 | 9 | 3 | 0 |
| Physical Education (HS) | Physical Education | 17 | 51 | 5 | 6 | 8 | 3 |
| AP Biology | Science | 5 | 15 | 5 | 5 | 0 | 0 |
| AP Chemistry | Science | 5 | 15 | 5 | 4 | 1 | 0 |
| AP Physics | Science | 5 | 15 | 3 | 3 | 2 | 0 |
| Anatomy & Physiology | Science | 9 | 27 | 4 | 7 | 2 | 0 |
| Biology | Science | 23 | 69 | 4 | 18 | 4 | 1 |
| Chemistry | Science | 15 | 45 | 3 | 12 | 3 | 0 |
| Earth & Space Science | Science | 14 | 42 | 3 | 11 | 3 | 0 |
| Environmental Science | Science | 8 | 24 | 4 | 5 | 3 | 0 |
| HS Science (cross-course) | Science | 2 | 6 | 1 | 0 | 2 | 0 |
| Physics | Science | 16 | 48 | 4 | 10 | 6 | 0 |
| AP Macroeconomics | Social Studies | 4 | 12 | 1 | 3 | 1 | 0 |
| AP Microeconomics | Social Studies | 4 | 12 | 1 | 2 | 2 | 0 |
| AP Psychology | Social Studies | 4 | 12 | 2 | 3 | 1 | 0 |
| AP US Government & Politics | Social Studies | 4 | 12 | 1 | 4 | 0 | 0 |
| AP US History | Social Studies | 4 | 12 | 1 | 4 | 0 | 0 |
| AP World History | Social Studies | 4 | 12 | 1 | 4 | 0 | 0 |
| Economics | Social Studies | 10 | 30 | 1 | 8 | 2 | 0 |
| Geography (Human/World) | Social Studies | 10 | 30 | 1 | 7 | 3 | 0 |
| Psychology | Social Studies | 9 | 27 | 2 | 7 | 2 | 0 |
| Sociology | Social Studies | 7 | 21 | 4 | 5 | 2 | 0 |
| US Government & Civics | Social Studies | 12 | 36 | 1 | 9 | 3 | 0 |
| US History | Social Studies | 14 | 42 | 4 | 12 | 2 | 0 |
| World History | Social Studies | 14 | 42 | 4 | 12 | 2 | 0 |
| AP Art & Design | Visual & Performing Arts | 10 | 30 | 4 | 5 | 4 | 1 |
| AP Music Theory | Visual & Performing Arts | 10 | 30 | 4 | 6 | 3 | 1 |
| Choir | Visual & Performing Arts | 12 | 36 | 4 | 4 | 5 | 3 |
| Concert/Marching Band | Visual & Performing Arts | 13 | 39 | 4 | 4 | 7 | 2 |
| Music Theory | Visual & Performing Arts | 11 | 33 | 4 | 5 | 4 | 2 |
| Theatre/Drama | Visual & Performing Arts | 12 | 36 | 4 | 5 | 5 | 2 |
| Visual Art 1 | Visual & Performing Arts | 14 | 42 | 4 | 5 | 8 | 1 |
| Visual Art 2 | Visual & Performing Arts | 13 | 39 | 4 | 4 | 8 | 1 |
| Visual Art 3/4 | Visual & Performing Arts | 11 | 33 | 4 | 4 | 6 | 1 |
| Level 1 (Novice Low–Mid) | World Languages | 20 | 60 | 8 | 14 | 4 | 2 |
| Level 2 (Novice High–Intermediate Low) | World Languages | 18 | 54 | 8 | 13 | 4 | 1 |
| Level 3 (Intermediate Low–Mid) | World Languages | 19 | 57 | 8 | 11 | 6 | 2 |
| Level 4 (Intermediate Mid–High) | World Languages | 18 | 54 | 8 | 9 | 7 | 2 |

### Specials (K-8) — 16 batches · 150 standards · 450 L/R/Q · 80 tests

| Grade | Subject | Standards | L/R/Q | Tests | P1 | P2 | P3 |
|---|---|--:|--:|--:|--:|--:|--:|
| K | Health | 4 | 12 | 4 | 3 | 1 | 0 |
| K | Physical Education | 10 | 30 | 5 | 6 | 3 | 1 |
| K-2 | Music | 10 | 30 | 5 | 7 | 2 | 1 |
| K-2 | Visual Arts | 12 | 36 | 4 | 5 | 5 | 2 |
| 2 | Health | 5 | 15 | 5 | 2 | 3 | 0 |
| 2 | Physical Education | 10 | 30 | 5 | 5 | 4 | 1 |
| 3-5 | Music | 11 | 33 | 5 | 7 | 4 | 0 |
| 3-5 | Visual Arts | 13 | 39 | 4 | 5 | 7 | 1 |
| 4 | Health | 6 | 18 | 6 | 3 | 3 | 0 |
| 4 | Physical Education | 11 | 33 | 5 | 5 | 6 | 0 |
| 6 | Health | 6 | 18 | 6 | 4 | 2 | 0 |
| 6 | Physical Education | 11 | 33 | 5 | 5 | 5 | 1 |
| 6-8 | Music | 12 | 36 | 5 | 7 | 4 | 1 |
| 6-8 | Visual Arts | 13 | 39 | 4 | 6 | 6 | 1 |
| 8 | Health | 7 | 21 | 7 | 4 | 3 | 0 |
| 8 | Physical Education | 9 | 27 | 5 | 3 | 6 | 0 |

