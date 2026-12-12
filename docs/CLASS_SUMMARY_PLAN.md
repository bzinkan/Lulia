# How the class did: build plan

Written 2026-12-11 for a handoff. The builder was not in the conversation that produced this, so everything needed is here or in a named file.

## 1. What is being built

On Grades → Review, each sheet's card gets a part called **How the class did**. It reads the papers the teacher has approved for that sheet in that class and shows:

1. One sentence that says which questions cost the class the most points.
2. The class average and the students under 70%.
3. **What to go over**: mistakes several students made, each with an example and a count of students.
4. **Questions that need a look**, hardest first: the question, the key, a bar of right / part credit / wrong / blank, and what students wrote, with counts.
5. The other questions as short rows.

Brian asked for it on 2026-12-11 after looking at GradeThis.ai's class patterns ("Yes, mock it up", then "create a plan to build this"). He has seen the mockup and has not asked for changes to it.

**The mockup is the reference for the screen.** It is at `C:\GitHub\lulia\docs\mockups\class-summary.html` (untracked in the main folder). Open it in a browser and use the three buttons at the top to see a finished stack, a stack with papers still waiting, and a sheet the class got. Copy it and this plan into the branch so both are committed.

### What it works on

Any sheet whose papers Lulia graded question by question, whoever made the sheet. The summary reads only `grades` rows, and these all write them the same way:

| Work | Where it comes from |
|---|---|
| A Lulia sheet printed with codes | Phase 52 |
| A Lulia sheet printed without codes | Phase 181, decision 93 |
| A teacher's own worksheet, uploaded | Phase 103, decision 37 |
| A worksheet made from the stack itself | Phase 189, decision 97 |
| Student slides turned in on Classroom, Lulia's or the teacher's own | Phases 126 and 143, decision 62 |

It has nothing to show where Lulia holds only a total: a typed gradebook score, an IXL column, a score file from another site. Those cards and columns simply do not offer it.

### Out of scope

- Marking a question in rows with part credit per step, and follow-through marking. That is Build 8 of `docs/HIGH_SCHOOL_PLAN.md`.
- Patterns across several sheets or over time.
- Printing or sharing the summary, or showing any of it to a student.
- An item on Lulia's Waiting for you list.
- Anything called Reteach. Brian retired it (commit `235b4f8`, 2026-12-04). Never offer "Make a reteach".

## 2. Before you start

- **Work from `origin/main`.** `C:\GitHub\lulia` is on `main`, was 161 commits behind on 2026-12-11, and holds other sessions' uncommitted files. Do not switch its branch, pull, commit or clean there. Run `git fetch origin`, then make a new worktree and branch from `origin/main` (for example `claude/class-summary`).
- **The repo is public.** Open a pull request; never push to `main`. Brian starts releases himself.
- **Read `CLAUDE.md` on `origin/main` first.** The copy in the main folder is old. Decisions that bind this work: 10 (no student name to a model), 38 and 69 (how marks are made), 40 (a grade is a draft until approved), 41 and 64 (a class is its own environment; papers are filtered by `COALESCE(s.class_id, a.class_id)`), 47 (routes that call a model are plain `def`), 52 (the gradebook's rules), 70 (comments), 72 (a failed load says so), 43 (schema changes go in Alembic and `scripts/init.sql`).
- **Numbers to take when you build, not now:** the newest phase named on `origin/main` was 197, the newest decision 99, the newest Alembic revision `0072`. Parallel branches take numbers, so check again before you write yours.
- **Do not write to the local database `lulia-db-1`.** Tests run on a clean stack. CI runs `docker compose -p lulia-ci -f docker-compose.ci.yml exec -T api python -m pytest tests -q` and, in `dashboard/`, `node --test tests/*.test.mjs`.

## 3. What exists already

Checked on `origin/main` at `388f62f`.

**Tables** (`scripts/init.sql`):

- `submissions`: `assignment_id`, `student_id`, `student_name`, `submission_method`, `status`, `class_id`, `approved_at`, `created_at`.
- `grades`: `submission_id`, `question_number`, `student_response`, `correct_answer`, `points_earned`, `points_possible`, `decided_by`, `needs_review`, `teacher_override`, `criterion_scores` (JSONB, writing rubrics), `reason` (for the teacher only).

**Code to reuse, not copy:**

| Need | Use |
|---|---|
| The question's words, key and points for any kind of sheet, with the teacher's key fixes | `answer_rules.grading_key(assignment)` |
| The 70% line | `grade_review.CREDIT_LINE` (0.7) and `gradebook.UNDER` (70.0) |
| Whether a typed score, a missing mark or an excuse covers a paper | `gradebook.marks_on_papers(cur, submission_ids)`; `status` is set when one does |
| Two answers that say the same thing | `answer_rules.parse_number` for numbers (2/4 and 1/2 are one answer), else `answer_matcher._same` |
| A blank answer | `answer_rules._BLANK_WORDS` and `answer_rules.has_key`; read how `score_answer` tells a blank and use the same test |
| The sheet's kind in words | `class_materials.kind_of` on the server, `lib/materialKinds.mjs` on the page |
| Hiding student names before a model call | `roster_privacy.load_roster(cur, teacher_id)`, then `.hide(text)`; `TOKEN_RE` finds a token left in a reply |
| One fast model call with usage recorded | `paper_comments._ask` is the pattern: `get_client(api_key=llm_api_key())` inside `usage_context(agent=..., teacher_id=..., assignment_id=...)` |
| A daily limit for a teacher | `chat_pictures._reads_today` and `CHAT_PICTURE_DAILY_READS` are the pattern |
| Plain error text on a page | `dashboard/src/lib/plainError.mjs` |

**The retired code that did part of this.** `git show 235b4f8^:src/lms_agents/tools/lulia_watchers.py` has `shared_mistakes` and `_answer_group`: questions where enough of a class gave the same wrong answer, counted on approved papers. Its limits were `MIN_PAPERS = 5`, `MIN_SAME = 3`, `MIN_SHARE = 0.25`. Take the grouping from it. Do not bring back anything else from that commit.

**The page.** `dashboard/src/app/grades/page.jsx` has `SheetCard` (one card a sheet and class), fed by `sheetsOf` in `lib/reviewQueue.mjs`. A card already knows `needs`, `ready`, `approved`, `waiting`, `firstId` and `readyIds`, and has Approve the N ready and Review N. The tabs are Waiting, Approved and All. The paper page `grades/[id]/page.jsx` gives each question `id="q-<n>"`.

## 4. The rules

These are the rules the mockup follows. The thresholds were chosen by the planner, not by Brian; keep each as one named constant.

**Which papers count**

1. Only approved papers (`approved_at IS NOT NULL`) with a student. A draft never counts (decision 40).
2. Papers of this sheet in this class: `s.assignment_id = X` and `COALESCE(s.class_id, a.class_id) = class`, and the sheet is the teacher's (`a.teacher_id`). One sheet can be printed for two classes; each class has its own summary.
3. One paper a student. Approval refuses a second approved paper for the same student and sheet only for scanned and Classroom papers (`grade_review.blockers`, `PAPER_METHODS`); online and typed-in papers can have two. When two are found, take the newest.
4. A paper the gradebook has set aside is left out, and the page says how many were. That is a typed score, a missing mark or an excuse over the paper (`marks_on_papers` gives a `status`).
5. While papers are still waiting, the summary says so and says what it counted: "This counts the 13 papers you approved. 7 are still waiting." The card's own Approve the N ready and Review N buttons sit beside that sentence. The card's facts line averages every paper, drafts included, so the summary labels its own average: "Average of the 13 approved".
6. With no approved paper the card says "Approve papers to see how the class did" and loads nothing.

**The numbers**

7. A paper's percent is its points earned over points possible, as Review shows it. The class average is the mean of those percents. Students under 70% are listed by name; this is the teacher's own screen.
8. For a question: right = full points; part = some points; wrong = no points with something written; blank = nothing written. The bar shows the four counts.
9. A question **needs a look** when the class earned under 70% of its points. Those are sorted by points lost, most first, then by number.
10. **What students wrote**: answers that lost points and are not blank, grouped as in the table above. Show the most common spelling of each group and how many students wrote it. Show at most four groups, then "N other answers". Show a group only when two or more students share it or it is 40 characters or fewer; long explanations are not chips.
11. A **shared wrong answer** is a group that 3 or more students and at least a quarter of the counted papers gave. With fewer than 5 counted papers nothing is called shared; the question table still shows.
12. A question marked on a writing rubric has no wrong answers to count. Part 1 shows its bar and points only. Part 3 adds a row for each rubric criterion.
13. The key shown is the current one from `grading_key`, so a teacher's key fix shows. A key fix marks drafts again and leaves approved papers until they are reopened (`grade_review.fix_key`, which returns `approved_waiting`). So when a counted paper's `grades.correct_answer` differs from the current key, say so under that question in one line: "3 approved papers were marked with the old key. Reopen them to mark them again."

**The words**

14. Every sentence on the page is written by code from the counts. No model writes a sentence about a student or about the class.
15. Never say "reteach", "environment" or "AI". Say "class", "Lulia's reading", "warm-up".
16. Never show a grade's `reason` here. It is written about one paper.
17. Do not add running totals such as "42 answers read". Brian asked for what needs him, where the class is and how it did (Phase 156).

## 5. Part 1: the numbers, with no model

Shippable alone. No migration.

**Server**

- `src/lms_agents/tools/class_summary.py`: `build(cur, teacher_id, assignment_id, class_id) -> dict`. All counting lives here and nowhere else.
- `src/lms_agents/routers/class_summary.py`: `GET /api/v1/class-summaries/{assignment_id}?class_id=<uuid>`, behind `require_teacher`. Another teacher's sheet or class reads as 404. Register it in `main.py` beside `paper_comments`.
- The answer, in outline:

```json
{
  "assignment_id": "…", "class_id": "…", "title": "…", "kind": "worksheet",
  "counted": 13,
  "waiting": {"needs": 3, "ready": 4},
  "left_out": 1,
  "average": 74.2,
  "under": [{"student_id": "…", "name": "…", "percent": 55.0, "submission_id": "…"}],
  "questions": [{
    "n": 6, "text": "…", "has_drawing": false, "key": "5/8", "points": 2,
    "right": 7, "part": 3, "wrong": 8, "blank": 2,
    "earned": 17.0, "possible": 40.0, "needs_look": true, "rubric": false,
    "answers": [{"id": "…", "wrote": "2/8", "students": 7, "shared": true, "label": null,
                 "papers": [{"submission_id": "…", "name": "…"}]}],
    "others": 3
  }],
  "patterns": [{"label": null, "questions": [6], "students": 7,
                "example": {"n": 6, "wrote": "2/8", "key": "5/8"}}],
  "to_name": 0
}
```

In Part 1 `patterns` holds one entry for each shared wrong answer, with `label` null, and the page words it from the counts: "7 students wrote 2/8 on question 6."

**Page**

- `dashboard/src/components/grading/ClassSummary.jsx`: draws the answer above, following the mockup. It loads only when opened.
- `dashboard/src/lib/classSummary.mjs`: the words and the display order only (the lead sentence, "7 of 20 right", plurals). No counting.
- `SheetCard` gets a row, **How the class did**, above the papers row. Opening it keeps `?summary=<assignment_id>` in the address with `window.history.replaceState(null, '', url)`, as `writeView` does (decision 64).
- **See the N papers** unfolds the students' names, each a link to `/grades/<submission_id>#q-<n>`. On the paper page, scroll to the question named in the address once the paper has loaded.
- A load that failed says so with Try again (decision 72). It never shows "Nothing here needs going over" for a failure.
- The Gradebook's `ColumnMenu` gets a **How the class did** link on a sheet column that has papers: `/grades?view=review&filter=all&summary=<assignment_id>`. Review opens that card's summary and scrolls to it. When the sheet is not among the papers Review loaded (it loads the newest 500), draw the summary alone above the list.
- A click on another class leaves the summary: `classAddress` already drops every `/grades` parameter but `view`.

**Tests**

- `tests/test_class_summary.py`, on a clean database with made-up students: drafts are not counted; a set-aside paper is left out and counted in `left_out`; two classes with the same sheet get separate summaries; another teacher gets 404; 2/4 and 1/2 are one group; a blank is a blank and not a wrong answer; a key fix shows as the key; a rubric question does not break it; fewer than 5 papers gives no shared answers.
- `dashboard/tests/classSummary.test.mjs`: the lead sentence for none, one and several hard questions; the waiting sentence; the order.

## 6. Part 2: Lulia names the mistake

One fast call turns "7 students wrote 2/8" into "Added the denominators", and code merges the same mistake across questions.

**Rules**

1. The model only names. For each shared wrong answer it gets the question's words, the key and the wrong answer, and returns a label of eight words or fewer, or null when it cannot tell. It is told to give the same mistake the same label. It never gets a count it could change, a student's name or a grade's `reason`.
2. Code does the rest: groups with the same label become one pattern; "9 students did it at least once" is the number of different students across those groups.
3. The wrong answer passes `roster.hide` before the call, because a child can write a classmate's name. A label that holds a token, "[name]", "AI" or "Lulia", or is longer than eight words, is not used; that group stays as its count. `paper_comments.clean_comment` is the pattern.
4. A question that depends on a drawing is still sent; the model does not see the drawing and is told to answer null when the words are not enough.
5. A label is asked for once and kept, so the page says the same thing each time it is opened. A group that has a label is never asked about again. A changed key makes a new group.
6. Every named pattern carries the words "Lulia's reading", as the mockup shows.
7. No GET calls a model. The page shows the numbers at once, then asks for the names with a POST when `to_name` is above zero. A failed call leaves the page as Part 1 drew it and says nothing alarming.

**Server**

- Table `class_summary_readings` (next Alembic revision, and `scripts/init.sql`): `assignment_id`, `class_id` (primary key together), `labels` JSONB (`{group id: {"label": text or null}}`), `updated_at`. No student data is stored in it. The group id is a hash of the question number, the answer group and the key.
- `class_summary.name_mistakes(conn, teacher_id, assignment_id, class_id, client=None)`: asks only about groups with no stored label, with no row locked while the model works (see `paper_comments.draft_for_stack`). `client` lets a test pass a stand-in.
- `POST /api/v1/class-summaries/{assignment_id}/names?class_id=<uuid>`, a plain `def` route (decision 47). It returns the summary again.
- Model: the fast tier, as `paper_comments._ask` picks it (`ANTHROPIC_SUMMARY_MODEL`, default the same as `ANTHROPIC_COMMENT_MODEL`'s). Gate on `llm_api_key()`. Record it with `usage_context(agent="class_summary", …)`.
- A daily limit a teacher, `CLASS_SUMMARY_DAILY_READS`, default 60, checked the way `chat_pictures` checks its own.

**Measure before it ships.** Add `scripts/class_summary_try.py`: read-only, prints the summary for one sheet and class, and with `--name` runs the naming call and prints each wrong answer beside its label. Run it on stored real papers in the local dev database (reading only) and put the labels in the pull request for Brian to read. For comparison, drafting 63 student comments on his 20 real papers took 13 seconds and $0.002 (Phase 137). State how many labels a person would call right, and never ship on a stand-in model alone.

**Tests**: a stand-in client; a label with a token is dropped; a second POST asks about nothing; a new paper adds only its new groups; the limit refuses with a plain sentence.

## 7. Part 3: a warm-up from a mistake, and rubric rows

**Make a warm-up on this.** The button on a pattern card opens Create, which makes the warm-up (decision 71: every make is a link to Create, never a second way of making).

1. The address carries ids only, never a student's words: `/create?class=<id>&summary=<assignment_id>&q=6,8&make=warm_up`. Add this target to `makeHref` and `makeTurn` in `lib/makeChoices.mjs`.
2. `makeTurn` sends a new Create action, `from_mistake`, with the sheet, the class and the question numbers. Add it to `FROM_ACTIONS` in `create_orchestrator.py`.
3. The server builds what the writer gets, from stored facts: the Topic is the sheet's own topic (`work_order.topic`, else its title); the questions' standards go along as matched (`standards_origin = "matched"`, decision 29); the mistake's label and one example go in the bracketed note to the writer, the way `class_games.writer_note` does it. The example's wrong answer passes `roster_privacy` first, and an example that still holds a token is left out.
4. The server checks the sheet is this teacher's and has a summary for this class before it makes anything.
5. The warm-up takes the class's own warm-up count and is a fresh draft for the daily limit, like any Create make.
6. On a teacher's own worksheet the sheet has no standard. The warm-up then goes by the sheet's topic and the mistake alone. It is written fresh and never copies the page (decisions 56, 63 and 73).
7. A pattern Lulia could not name has no Make button.

**Rubric rows.** For a question marked on `content_json.analytic_rubric`, show a row for each criterion: its name and the class's average score out of its top score, from `grades.criterion_scores`. Read `tools/humanities_rubrics.py` and `tests/test_humanities_grade_review.py` for the shapes.

**Tests**: `from_mistake` refuses another teacher's sheet; the note holds no name; a sheet with no standard still makes a warm-up; `dashboard/tests/makeChoices.test.mjs` covers the new address.

## 8. What done looks like

- The three scenes of the mockup can be reached on a local stack with made-up students, and the screen matches the mockup closely enough that Brian would know it.
- One summary each has been looked at in a browser for: a Lulia sheet, a teacher's own worksheet, and student slides from Classroom.
- All tests pass, the dashboard builds, and the pull request says plainly what was tried with a real model and what was not.
- `CHANGELOG.md` has an entry under Unreleased. `CLAUDE.md` has a new decision, a phase row and the new tool in the tools list. This plan and the mockup are committed under `docs/`.

One pull request for all three parts is fine. If time runs short, Part 1 ships alone and Parts 2 and 3 follow.

## 9. Not checked while planning

Check these before relying on them.

1. How papers from online activities (`digital`) and typed-in papers (`manual`) store their `grades` rows (`grading_crew.grade_digital_submission`, `grade_manual_submission`). The summary does not filter by method; make sure those rows do not break it.
2. How Create treats a warm-up made with no day behind it (decision 60 describes a warm-up for a planned day).
3. That no open branch already builds this. `git branch -r` showed none on 2026-12-11.
4. The summary has not been tried on any real paper. The mockup's numbers are made up.
