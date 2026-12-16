# Better tests and quizzes in Lulia

**Product review · December 16, 2026 · Baseline before implementation**

The examples and counts below describe the original review. See the [assessment guide](ASSESSMENTS.md) for the implemented workflow and the offline checks.

A teacher should be able to ask for Friday’s unit test and see which lessons it covers, how students will show what they learned, and how each point is earned. Lulia already has much of the information. The biggest design change is to carry the teacher’s assessment plan from Create or Week Plan through printing, Google Forms, grading and follow-up.

**First fix the cases where a teacher can trust the wrong answer.** Then give quizzes and tests different purposes, and evaluate the result across every grade and subject.

## What a teacher should get

| | Quick quiz | Unit test |
|---|---|---|
| Decision | Can I move on, or what should I reteach tomorrow? | What can students do independently across the lessons we completed? |
| Scope | One skill or a closely related pair | The teacher’s selected, taught objectives, weighted by importance |
| Evidence | A few short checks, a likely mistake and a chance to apply the skill | Multiple opportunities for each major skill, plus a new situation that calls for reasoning or performance |
| Key | Answer, brief reason and what a common error might mean | Points by skill, worked answers, acceptable alternatives, partial-credit examples and any items requiring teacher judgment |
| Follow-up | One targeted teaching suggestion and a fresh check | Results by skill, possible flawed questions and a comparable reassessment |

Start from class preferences and allow a one-time change. For a short quiz, suggest 5–8 brief questions where appropriate. A younger class or a demonstration may need fewer. Estimate time from reading, calculations, drawing and writing. Treat that estimate as provisional until teachers have timed examples. Keep class defaults stable when a teacher changes one test.

### A concrete example

The [four-page Grade 5 science example](../output/pdf/Lulia-Grade-5-Science-Assessment-Example.pdf) assumes students studied properties, fair comparisons, dissolving and particle models. It uses invented data. Page 1 is a separate five-point quiz. Pages 2–3 make a 14-point test. Page 4 is for the teacher only.

| Test questions | What the teacher learns | Points |
|---|---|---:|
| 1–3 | Can students narrow the possible materials and use evidence against a claim? | 4 |
| 4–6 | Can they check conflicting observations and change only one variable? | 5 |
| 7–8 | Can they interpret measurements and model what happens to dissolved sugar? | 5 |

A student can earn both points on question 7 by comparing the masses, yet draw an empty jar after mixing in question 8. The teacher now knows to ask where the sugar went. A single percentage hides that distinction.

## What I found in Lulia

### 1. A test can become a quiz

The [catalog plan](WORKSHEET_PRODUCTION_PLAN.md#2-the-four-worksheet-types) already distinguishes the two. Ordinary [Create](../src/lms_agents/tools/create_orchestrator.py#L68) and [Week Plan](../src/lms_agents/tools/day_shape.py#L196) use the same `quiz_test` template. Its [print heading](../src/lms_agents/tools/template_renderer.py#L1810) says Quiz by default. The [gradebook](../src/lms_agents/tools/gradebook.py#L33) supports separate categories and teacher overrides, but assigns this template to Quizzes by default. That choice can affect a weighted grade. A [library copy](../src/lms_agents/tools/worksheet_library.py#L375) is stored as a worksheet, which defaults to Classwork.

An ordinary fresh request starts with [15 questions](../src/lms_agents/templates/quiz_test/config.json#L5) when no other count is supplied. [Week Plan](../src/lms_agents/tools/sheet_counts.py#L17) defaults to eight in K–2 and ten later. A [per-page density setting](../src/lms_agents/tools/pedagogy_director.py#L236) also limits the [total generated count](../src/lms_agents/crews/assignment_crew.py#L941). In 143 offline checks across 13 grades and 11 subjects, the same 20-question request became 8 in K–2, 16 in grades 3–5 and 20 in grades 6–12. These are ordinary work orders. Some source-based paths have separate limits.

**Change.** Carry Quiz or Unit test independently of paper, Forms or slides. Respect teacher category overrides. Separate page density from total length. Offer multiple pages or sessions if needed, and tell the teacher before reducing scope.

### 2. A correct question can still be a weak assessment

A [stored Grade 5 science quiz](../tests/test_quiz_to_google_form.py#L40) illustrates the gap. A is correct on all three standalone multiple-choice questions. One asks why a student repeats a scratch test. The wrong choices involve changing the sample’s color or making it bigger. Another question repeats the rock formation clue already printed in a word bank. The bank may be intentional, but that item gives little evidence of independent explanation.

**Stronger version of the scratch-test question**

> One group reports that a mineral scratches a penny. Another says it leaves only a mark that rubs off. What should they do next to check the result? Explain why.
>
> A. Repeat the test on a softer object and compare the marks.<br>
> B. Repeat the same steps and check for a groove after wiping.<br>
> C. Use more pressure on the penny and compare the marks.

Give one point for B and one for explaining how controlling the procedure or checking for a lasting groove resolves the disagreement. Choosing A suggests the student may have changed the question being investigated. Choosing C suggests the student may have overlooked the effect of pressure. Treat those as teaching hypotheses.

The [writer](../src/lms_agents/crews/assignment_crew.py#L2050) receives a difficulty split and a request for variety. The [correctness checker](../src/lms_agents/crews/assignment_crew.py#L2566) deliberately leaves out weak wrong choices, repeated formats, difficulty and mix. The separate [artifact quality score](../src/lms_agents/tools/content_quality_gate.py#L17) checks that standards are attached. Two synthetic quizzes with identical settings both scored **94/100**. One covered addition and explanation, while the other contained four sums and skipped explanation.

**Change.** Plan the required evidence before writing questions. Check the finished set against that plan and the teacher’s requested mix. Review equivalent options, implausible choices, near-duplicate tasks, cross-question clues and answer patterns. Treat patterns as prompts to inspect. A short run of A answers can happen by chance. Keep deliberate fluency practice and teacher-supplied items intact.

### 3. The key, the student copy and the grader can disagree

I reproduced the following with synthetic inputs in a local container. These are specific failure cases. Their frequency in classrooms is unknown.

| Check | Observed result | Proposed rule |
|---|---|---|
| Two conflicting key entries for the same arithmetic question | The [printed key](../src/lms_agents/crews/assignment_crew.py#L3296) and QA used the last entry, 2 worth 3 points. [Grading](../src/lms_agents/tools/answer_rules.py#L714) and the Forms plan used the first, 3 worth 2 points. | Require exactly one effective key or teacher-scored rubric per scored item. Reject conflicting entries before export. |
| Ten copies of the first key entry for ten questions without inline answers | The [artifact score](../src/lms_agents/tools/content_quality_gate.py#L114) passed at 91/100 despite nine blank effective answers. | Match IDs and check actual answers and totals. A high average cannot compensate for an incomplete key. |
| Teacher corrects 2 ÷ 5 from 1/2 to 2/5 | A [stale alternative](../src/lms_agents/tools/answer_rules.py#L732) of 0.5 still earned full draft credit. [Forms](../src/lms_agents/tools/google_exports.py#L577) already excludes old alternatives on this path. | Revalidate alternatives and scoring notes when the key changes. Preserve teacher overrides and approved papers. |
| The punctuation or letter case is the target | [Answer rules](../src/lms_agents/tools/answer_rules.py#L564) gave full credit without a flag for *its* in place of *it’s*, *canada* on a capitalization item, and *CO* for the cobalt symbol *Co*. | Declare which features matter per item. Accept equivalent phrasing elsewhere. Send uncertain handwriting to review. |
| A science question says “Use the frame below” | The [QA view](../src/lms_agents/crews/assignment_crew.py#L663) included the supplied claim, evidence and reasoning frame. The [quiz renderer](../src/lms_agents/tools/template_renderer.py#L1802) and local Forms plan omitted it. The printed quiz key also omitted the supplied explanation. | Check the actual student and teacher outputs. Include required supports in each format or revise the instruction. Size writing space to the task. |
| QA failed with one blocking wrong answer | A synthetic 75-point report returned “key checked” and zero issues in the [trust summary](../src/lms_agents/tools/trust.py#L23). [Create](../dashboard/src/components/create/ArtifactPane.jsx#L445) uses a green check for that combination. | Separate “checked” from “passed.” Show the question number, reason and a targeted repair action. Retain the draft for editing. |

Lulia already checks factual correctness and tries to repair named questions. The [ordinary generation path](../src/lms_agents/inngest/functions/assignment_generation.py#L209) can keep the best draft after retries. Preserve that work. A known blocking error should remain visible until resolved, including on the way to printing or sharing.

### 4. Grade and subject coverage needs a wider test set

The [planning catalog](../data/prebuilt_worksheets/standards_catalog.csv) lists **1,755 rows across 108 grade/course and subject combinations**. The [prebuilt catalog](../data/prebuilt_worksheets/catalog.json) lists **353 quizzes and 125 unit tests** in 20 elementary grade/subject combinations. These are metadata counts. They do not limit what teachers can generate on demand or establish what is available in a live account.

| Subject family | Planned combinations | Prebuilt quizzes / tests | Example of evidence worth asking for |
|---|---:|---:|---|
| Math | 15 | 110 / 26 | Choose the better unit price, show the calculation and label the units. |
| English language arts | 15 | 121 / 45 | Cite a detail and explain how it changes an inference. For phonics, distinguish hearing a sound from reading a word. |
| Science | 17 | 77 / 44 | Interpret results, improve a comparison or draw a model that accounts for the evidence. |
| Social studies | 22 | 45 / 10 | Compare two dated sources. Explain a disagreement using authorship or context. |
| Computer science | 3 | 0 / 0 | Trace a loop, predict output and identify an input that reveals a logic error. |
| World languages | 4 | 0 / 0 | Respond to a real-world message at the course proficiency level. Score communication and target language features separately. |
| Visual and performing arts, music | 15 | 0 / 0 | Perform a rhythm or revise a composition. Give the teacher observable criteria for timing or use of contrast. |
| PE and health | 12 | 0 / 0 | Observe a movement sequence or evaluate a fictional health message. Avoid personal disclosures. |
| Career, business and technical education | 5 | 0 / 0 | Reconcile a mock invoice or justify a decision under a budget. Grade accuracy and explanation separately. |

The [four grade bands](../src/lms_agents/tools/pedagogy_director.py#L52) have math, ELA, science, social studies and [generalist guidance](../src/lms_agents/config/pedagogy_packs/subjects/g68_generalist.yaml). The generalist guidance already encourages demonstrations and projects. Give it concrete scoring and response formats for the 39 combinations outside the four core families.

Two routing risks deserve regression tests. The band selector mapped raw “Grade 1,” “Grade 6,” “9th Grade” and “Grade 12” to grades 3–5. Normalize individual grades with [grade_label](../src/lms_agents/tools/grade_levels.py#L33) and resolve ranges from the actual class. With no class selected, the [text parser](../src/lms_agents/tools/create_orchestrator.py#L172) read “Grade 8 computer science” as Science and left music and Spanish unset. Preserve the actual course subject, including its proficiency level. Existing class selections use a separate path.

## How the questions should change with age

Use the exact grade, course, teacher’s materials and lesson goals to set expectations within a band. These examples all ask students to support a conclusion, with different demands.

| Grade | Example task | What earns credit |
|---|---|---|
| K–2 | Show a picture graph of classroom votes. Ask, “Which snack got more votes? Point to the marks that show you.” | Correct choice and a matching count or comparison. Allow pointing or speaking when writing is incidental. |
| 3–5 | “Which block disproves Rae’s idea? Use both test results.” | Identify the counterexample and connect the two observations to the claim. |
| 6–8 | “A student says 3 notebooks for $5 costs less per notebook than 5 for $8. Check the claim.” | Compare exact rates or equal quantities. Fifteen notebooks cost $25 versus $24. Explain why the second offer is cheaper per notebook. |
| 9–12 | “Use two supplied accounts of the same event. Which is stronger evidence for the specific claim, and what would you still need to know?” | Cite both sources, weigh perspective and give a defensible limitation. Credit different conclusions supported by the sources. |

For access, distinguish the skill being assessed from the way a student answers. Read directions aloud when appropriate, keep vocabulary needed for the skill and allow more workspace. A word bank that supplies the target vocabulary changes a recall task. If an authorized modification changes the learning goal, show that fact to the teacher privately. Preserve the shared student template. [NCEO’s universal design guidance](https://nceo.info/Assessments/universal_design) explains the importance of checking accessibility decisions against the skill measured.

## What to build, in order

1. **Make every point traceable.** Validate or reconcile the effective key before rendering. Use it for QA, print, export, scans and Forms. Test near misses as well as accepted answers. Support item-specific criteria so a three-point explanation can earn one or two points. Keep teacher approval before grades count.
2. **Give Create and Week Plan one editable assessment plan.** Infer purpose from the request. Show a compact summary the teacher can change without another required screen. For example, “Unit test · 25 minutes · 8 questions · 14 points · 3 skills.” Show covered lessons, questions and points per skill, intended supports, and what needs teacher scoring. Respect explicit teacher choices. Suggest scope from [recent lesson targets](../src/lms_agents/tools/lesson_standards.py#L99) and teacher-confirmed coverage. Flag uncertain coverage and missing standards honestly. Preserve uploaded originals unless the teacher explicitly asks for new material.
3. **Write and review against that plan.** Keep purpose, objective, task, response format, points, accepted answers, partial-credit criteria and source references in Lulia’s existing versioned content. Verify every selected objective has an appropriate task. A code on a definition question cannot establish that students can conduct an investigation. Flag any promised table, passage, graph or response space missing from the actual output. Rework only the affected items, keeping valid questions and teacher edits intact. For a drawing or performance a Form cannot capture, offer an explicit paper or teacher-scored component.
4. **Show the teacher what to do next.** Extend the [approved class summary](../src/lms_agents/tools/class_summary.py#L139) with skill results, how many items support each result and which wrong choices attracted students. When many students miss one question, check the key and wording before recommending reteaching. Offer a new question that asks for the same thinking in a different context. Keep all data within the teacher’s class and student identifiers out of model calls.

The assessment plan borrows the use of targets, emphasis and cognitive demand from the [Smarter Balanced guide, appendix A](https://portal.smarterbalanced.org/library/en/reporting-system-interpretive-guide.pdf#page=39). The checks for clues and plausible alternatives follow [Waterloo’s item-writing guidance](https://uwaterloo.ca/centre-for-teaching-excellence/sites/default/files/uploads/files/multiple_choice_guidelines_for_constructing_questions_august_2015.pdf#page=1). The [K–12 science task examples](https://www.nextgenscience.org/task-annotation-project-science) offer a model for reviewing what student work actually demonstrates.

## How to tell whether it improved

- **Run a repeatable comparison.** Start with one quiz and one unit test for each of the 108 catalog combinations, giving 216 matched prompts per version. Add explicit grade cases where the catalog groups grades, plus separate checks for uploaded, adapted, accommodated and revised versions. Include paper and Forms wherever supported. Count teacher-scored performances separately.
- **Require exact agreement on objective checks.** For the evaluation set, aim for zero conflicting keys, silent wrong scores on known answers, missing required sources, unexplained count changes or student-visible answers. Every requested skill should be represented or explicitly flagged. Extend the [existing Grade 5–6 grading kit](../scripts/grader_testkit.py#L33) with capitalization, symbols, alternate strategies, plausible misconceptions and partial-credit examples.
- **Have teachers compare drafts without seeing the version.** Ask whether the assessment measures the intended skill, fits the class, has a defensible key and can be given in the available time. Track the percentage usable without edits, minutes of teacher editing, questions replaced, actual student completion time and draft scores teachers correct. Compare within each grade band and subject so improvements in one area cannot hide regressions elsewhere.

**Scope of evidence.** I read the current working tree, counted local catalog entries, reviewed a saved quiz and ran offline code checks with synthetic content. All 198 selected existing tests passed in a disposable local CI stack, including checks for grading, question counts, weekly planning, QA and Google Forms. The new probes above are separate from that suite. The artifact score, the generation judge and the teacher-facing review label are different checks. Results above describe the specific check named. No live generation, production data, student papers or live Google account were used. The proposed classroom evaluation has yet to run.
