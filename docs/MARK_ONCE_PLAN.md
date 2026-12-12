# Mark an answer once: build plan

Original design handoff from December 12, 2026. The [mockup](mockups/mark-once.html) illustrates both teacher workflows. See the [changelog](../CHANGELOG.md) and [project guide](../CLAUDE.md) for the delivered behavior and implementation details.

## 1. What is being built

Today a mark the teacher gives changes one paper. When six students wrote the same answer to question 9, the teacher marks it six times. Brian looked at a mockup on 2026-12-12 and asked for both sizes of the fix ("Both").

**Part 1, on one paper.** The page a teacher reviews on today gets one bar under a question.

1. Before a mark, on a flagged question: "5 other papers still waiting say 14/24 on question 9."
2. After the teacher's mark: "You gave 2 of 2. Give the same to the 5 other papers that say 14/24?" with **Yes, all 6 papers** and **Only this paper**.
3. After Yes: "Question 9 is 2 of 2 on 6 papers. 3 of the others now have nothing left to check." with **Undo**.

**Part 2, question by question.** A second way through a sheet's waiting papers, beside paper by paper. The teacher takes one question at a time; each different answer that needs a mark shows once, with how many papers have it, and one press marks them all. When every mark is given the page offers Approve the N ready.

**The mockup is the reference for both screens.** It is at `C:\GitHub\lulia\docs\mockups\mark-once.html` (untracked in the main folder). Open it in a browser, use the two buttons at the top, and press Full on question 9. Copy it and this plan into the branch so both are committed.

No model is called anywhere in this feature. It moves marks the teacher gives; it never marks anything by itself.

### Out of scope

- Showing a cut-out of each student's answer from the scan. Lulia stores whole pages, not where each question is on them. "Open the paper" covers it.
- Comments for students in the question-by-question view. They stay on the paper page.
- Marking writing rubrics this way.
- Treating different answers as the same (14/24 and 7/12). See rule 1.
- Changing what `grade_review.change_grade` does to its own paper.

## 2. Before you start

- **The class summary is being built on `origin/codex/class-summary`** (3 commits ahead of `origin/main` on 2026-12-12, no pull request yet). It changes the same files this plan does: `dashboard/src/app/grades/page.jsx` (`SheetCard`), `dashboard/src/app/grades/[id]/page.jsx`, `dashboard/src/lib/reviewQueue.mjs`, `src/lms_agents/routers/grading.py`, `src/lms_agents/main.py`, `scripts/init.sql`, `CLAUDE.md`, `CHANGELOG.md`. It takes Alembic `0073`, decision 100 and Phase 198. **Start from `origin/main` once that branch has merged. If it has not merged, branch from it and say so in the pull request.** Do not build this beside it from the same base.
- Two things this plan relies on are already on that branch: the paper page scrolls to `#q-<n>` once the paper has loaded, and each row of `GET /submissions` carries `effective_class_id`.
- **Work in your own worktree.** `C:\GitHub\lulia` is on a stale `main` and holds other sessions' uncommitted files. Do not switch its branch, pull, commit or clean there.
- **The repo is public.** Open a pull request; never push to `main`. Brian starts releases himself.
- **Read `CLAUDE.md` on `origin/main` first.** Decisions that bind this work: 38 and 69 (how marks are made, and that the same answer gets the same mark), 40 (a grade is a draft until approved; "Approve the N" only takes papers with nothing flagged), 39 and 64 (a paper's class is `COALESCE(s.class_id, a.class_id)`), 70 (a comment belongs to its mark), 72 (a failed load says so), 43 (schema changes go in Alembic and `scripts/init.sql`).
- **Numbers:** take the next free phase, decision and Alembic revision when you build. After the class summary they are Phase 199, decision 101 and `0074`; check again.
- **Do not write to the local database `lulia-db-1`.** Tests run on a clean stack: `docker compose -p lulia-ci -f docker-compose.ci.yml exec -T api python -m pytest tests -q`, and in `dashboard/`, `node --test tests/*.test.mjs`.

## 3. What exists already

Checked on `origin/main` at `388f62f`.

| Thing | Where | What it does |
|---|---|---|
| The teacher's mark | `grade_review.change_grade`, `PATCH /api/v1/grades/{grade_id}` | Changes one `grades` row: points, `decided_by = 'teacher'`, `teacher_override = true`, `needs_review = false`. Lulia's first score stays in `ai_points`. It does not touch another paper and does not change the paper's `status`. |
| The same written answer | `answer_matcher._same(text)` | Same words whatever the case, spaces and end marks. The judge already groups a class's answers this way. |
| An unsure reading | `grades.read_confidence` under `answer_rules.READ_SURE` (0.7) | Typed copies have no `read_confidence`. |
| A blank | `answer_rules._BLANK_WORDS`, `answer_rules.has_key` | Use the test `score_answer` uses. |
| A typed copy | `submissions.submission_method = grading_crew.TYPED_METHOD` (`classroom_slides`) | Steps a student typed are in `submissions.ocr_responses["work"][str(n)]`. |
| A writing rubric question | `answer_rules.rubric_applies(content_json["analytic_rubric"], n)` | Scored by criteria, never by points. |
| What still needs the teacher on a paper | `GET /submissions`: `open_questions` (`decided_by = 'none'`, not teacher-marked) and `check_questions` (`needs_review`, not teacher-marked) | The same two tests decide what "needs your mark" here. |
| Ready or not | `submissions.status`: `graded` is ready, anything else needs the teacher. `grade_review.named` (last lines) holds the rule: `needs_review` when any grade has `needs_review` or `grade_review.forced` says so. | `judge_stack` uses the same rule. |
| Approve several | `POST /api/v1/submissions/approve` with up to 200 ids | Only papers with `status = 'graded'` are offered as ready (`readyIds` in `lib/reviewQueue.mjs`). |
| The question card | `Question` in `dashboard/src/app/grades/[id]/page.jsx`; `markToSave` in `lib/reviewMarks.mjs` | Points box, None and Full; pressing a mark already shown still counts as the teacher's mark. |
| A sheet's card | `SheetCard` in `dashboard/src/app/grades/page.jsx`, fed by `sheetsOf` in `lib/reviewQueue.mjs` | Has `firstId`, `waiting`, `readyIds`. |
| After a change | `lulia_watchers.touch(cur, teacher_id)` | Call it, as the PATCH route does. |

## 4. The rules

Brian has seen these in the mockup. Keep each number as one named constant.

**What counts as the same answer**

1. The same question of the same sheet in the same class, and the same written answer by `answer_matcher._same`. 14/24 and 7/12 are not the same answer: the teacher may mark them differently.
2. On typed copies with steps for that question, the steps must be the same too, line for line by the same test. If that proves awkward, leave such papers out and count them in "left for you".
3. A blank is never "the same answer" on a scanned paper, because the teacher has to look at the page. On typed copies, blanks to one question are one group.

**Which papers a mark may reach**

4. Only papers still waiting (`approved_at IS NULL`). An approved paper is never changed this way.
5. Never a row the teacher already marked (`teacher_override`). Count those and say so: "1 paper you already marked is left as it is."
6. Never a row whose reading Lulia was not sure of (`read_confidence` under `READ_SURE`). Those stay for the teacher on the page, and the bar says how many.
7. Never a writing rubric question. The route refuses it with a plain sentence.
8. Only this teacher's sheet, and only the class of the paper the mark came from. One sheet can be printed for two classes; the other class's papers are never touched.
9. A paper with no student yet is included. It is named "No name yet" in lists.

**What the mark does**

10. Each row reached gets the teacher's points, `decided_by = 'teacher'`, `teacher_override = true`, `needs_review = false`, and the reason "You gave this answer the same mark on another paper." The reason holds no student's name. `ai_points` is left as it is.
11. Then each changed paper's `status` is settled by the rule in `grade_review.named`: ready when nothing on it is flagged and nothing forces it to the teacher. Move that rule into one helper and call it from both places.
12. Nothing is approved. The teacher still approves each paper or presses Approve the N ready.
13. It always asks before it changes other papers on the paper page. In question by question, pressing a mark on a group is the answer.

**Undo**

14. Every use is recorded with what each changed row held before. Undo puts back only rows that are still as the mark left them and whose paper is still waiting. A row changed since is left alone, and the reply says how many were.
15. Undo settles each paper's `status` again.
16. On the paper page Undo puts back the other papers only; the paper the teacher marked keeps their mark. In question by question, Undo puts back the whole group. Both follow from one rule: Undo restores the rows that this press changed.

**The words**

17. Never say "reteach", "environment" or "AI". The question-by-question toggle says "Paper by paper" and "Question by question".
18. A load or a save that failed says so in a plain sentence (`lib/plainError.mjs`). It never shows "Nothing needs you" for a failure.

## 5. Part 1: the bar on the paper page

Shippable alone.

**Server**

- Table `grade_spreads` (next Alembic revision, and `scripts/init.sql`): `spread_id` UUID primary key, `teacher_id`, `assignment_id`, `class_id`, `question_number`, `anchor_grade_id`, `points`, `before` JSONB (a list of `{grade_id, points_earned, decided_by, needs_review, reason, feedback, teacher_override}`), `created_at`, `undone_at`. It holds ids and marks only.
- `src/lms_agents/tools/same_answer.py`, with no model:
  - `others(cur, grade)`: the rows rules 1 to 9 allow, and the counts of what was left out and why.
  - `give(cur, teacher_id, grade_id, points)`: sets the anchor row and every row from `others` to `points` in one transaction, with the rows locked (`FOR UPDATE OF g`) and `approved_at IS NULL` checked inside it. It records only the rows it changed, settles each changed paper, and returns `{spread_id, changed, papers, ready_now, kept_yours, unsure}`.
  - `undo(cur, teacher_id, spread_id)`: rules 14 to 16.
  - `settle_status(cur, submission_id)`: the rule from `grade_review.named`.
- `src/lms_agents/routers/same_answer.py`, behind `require_teacher`, registered in `main.py`:
  - `POST /api/v1/grades/{grade_id}/same` with `{points}`.
  - `POST /api/v1/grade-spreads/{spread_id}/undo`.
  - Another teacher's grade or spread reads as 404.
- `GET /api/v1/submissions/{id}/review` gives each question a `same` object: `{waiting, would_change, unsure, kept_yours, papers: [{submission_id, name}], spread: {spread_id, changed} or null}`. `would_change` counts the rows whose points differ from this row's or that are still flagged. One query for the whole paper, grouped in Python.

**Page**

- `dashboard/src/components/grading/SameAnswer.jsx` and `dashboard/src/lib/sameAnswer.mjs` (the words and which state to show; no counting).
- States, as the mockup shows them:
  - **Hint**: the question is flagged, not yet marked by the teacher, and `waiting` is above zero.
  - **Ask**: the teacher marked it on this visit and `would_change` is above zero. On any question, flagged or not.
  - **Only this paper**: the teacher said no, or marked it on an earlier visit, and `would_change` is above zero. One quiet line with "Give them 2 of 2 too".
  - **Done**: a live `spread` with this question as its anchor. Shows Undo.
- When the teacher kept Lulia's own mark, the ask reads "You kept Lulia's 1 of 2. Give the same to the 5 other papers…".
- "See whose" unfolds the names, each a link to `/grades/<submission_id>#q-<n>`.
- No bar on a writing rubric question, and none when nothing would change.

**Tests**

- `tests/test_same_answer.py`, on a clean database with made-up students: capitals and spaces are the same answer and 14/24 is not 7/12; an approved paper is untouched; a row the teacher marked is untouched and counted; an unsure reading is left out and counted; a scanned blank is left out and typed blanks are one group; a rubric question is refused; the same sheet in a second class is untouched; another teacher gets 404; a paper whose only flag was that question becomes ready and a forced paper does not; Undo puts rows back and settles the papers; Undo leaves a row changed since; a comment Lulia drafted for the old mark is no longer shown (`paper_comments.view`); no mastery row is written.
- `dashboard/tests/sameAnswer.test.mjs`: the four states and their sentences, singular and plural.

## 6. Part 2: question by question

**Server**

- `GET /api/v1/review-questions/{assignment_id}?class_id=<uuid>`, in the same router, with no model. It reads the waiting papers of that sheet and class and answers:

```json
{
  "assignment_id": "…", "class_id": "…", "title": "…", "kind": "worksheet", "waiting": 12,
  "marks_left": 7, "answers_left": 13, "ready": ["<submission_id>"],
  "first_id": "<submission_id>",
  "questions": [{
    "n": 9, "text": "…", "key": "7/12", "points": 2,
    "groups": [{
      "anchor": "<grade_id>", "wrote": "14/24", "draft": 1.0, "why": "…",
      "papers": [{"submission_id": "…", "name": "…"}],
      "spread": null
    }],
    "settled": [{"anchor": "<grade_id>", "wrote": "7/12", "papers": 3, "points": 2.0}],
    "on_paper": [{"submission_id": "…", "name": "…", "why": "unsure"}]
  }]
}
```

- A question is listed when it has a group that needs a mark, a group marked by a live spread, or something in `on_paper`.
- `groups`: answers that need the teacher (the `open_questions` and `check_questions` tests), grouped by rules 1 to 3. `draft` is the points those rows hold now, or null when they differ. `why` is the most common `reason` in the group. A group whose rows were marked by a spread that is not undone stays in the list with `spread` set, so the page can show it done with Undo.
- `settled`: answers Lulia marked by rule or by the judge with no flag, grouped the same way, for "See them". The teacher can change one with the same route.
- `on_paper`: what cannot be marked here: an unsure reading, a scanned blank, a writing rubric question. Each is a link to its paper.
- Marking a group is `POST /grades/{anchor}/same` from Part 1. A group of one paper uses it too, so every mark has an Undo.

**Page**

- `dashboard/src/app/grades/questions/[assignmentId]/page.jsx`, opened with `?class=<id>`. It calls `useItemClass` with that class, as the paper page does. A click on another class already leaves it: `classAddress` sends every `/grades/…` address to `/grades`.
- `SheetCard` gets a second button, **Question by question**, when the sheet has two or more papers waiting. On the new page, **Paper by paper** opens `/grades/<first_id>`.
- The screen follows the mockup: the progress line ("6 of 7 marks given. Those 7 marks settle 13 answers on 12 papers."), a chip for each question with what is left, the question with its key, then a row for each group.
- The mark buttons on a row are None, Half and Full, and a small box for another number. Half shows only when half the points is a whole number or ends in .5. Lulia's draft is the dashed button; when the draft is some other number, it gets its own dashed button ("Keep 0.67"). Pressing the dashed button counts as the teacher's mark.
- A marked row turns green with "2 of 2 on 6 papers" and Undo.
- When nothing is left to mark: "Everything that needed your mark has one. 11 papers have nothing left to check." with **Approve the 11 ready** (`POST /submissions/approve` with `ready`), and a line and a link for each thing in `on_paper`.
- `dashboard/src/lib/reviewQuestions.mjs` holds the words and the order only.

**Tests**

- In `tests/test_same_answer.py`: the groups and counts for a made-up stack; a second class's papers are not in it; a marked group stays in the list with its spread; after every mark the `ready` list matches what `GET /submissions` calls ready; an approved paper has left the list.
- `dashboard/tests/reviewQuestions.test.mjs`: the progress line, the chips, which buttons a row shows for 1, 2 and 3 points and for a draft of 0.67.

## 7. What done looks like

- Both scenes of the mockup can be reached on a local stack with made-up students, and each button does what the mockup says.
- It was tried in a browser on a scanned sheet and on student slides from Classroom, with at least one answer shared by three papers.
- All tests pass and the dashboard builds.
- `CHANGELOG.md` has an entry under Unreleased. `CLAUDE.md` has a new decision, a phase row and the new tool in the tools list. This plan and the mockup are committed under `docs/`.
- The pull request says what was tried and what was not. It has not been tried on a real stack until Brian uses it.

One pull request for both parts is fine. If time runs short, Part 1 ships alone.

## 8. Not checked while planning

1. `submissions.flagged_questions` is written by `judge_stack` and read in `grading_crew.py` and `classroom_work.py`. The Review list works out its own lists from `grades`. Check whether anything shown to the teacher still reads the stored column, and keep it in step if so.
2. The exact shape of typed steps in `ocr_responses["work"]`, for rule 2.
3. Today a paper whose flags the teacher settled one by one stays "needs you" until it is approved, because `change_grade` does not settle `status`. This plan leaves that alone. If it looks wrong beside the new flow, raise it with Brian; do not change it unasked.
4. Whether old rows in `grade_spreads` should be cleared after a time. They are small; leaving them is fine for now.
5. Nothing here has been tried on a real stack. The mockup's students and answers are made up.
