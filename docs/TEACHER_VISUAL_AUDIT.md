# Teacher visual audit

## Collecting independent reviews

Use [the offline comparison tool](../scripts/visual_feedback.py) with approved, fictional PNG pages. Pass a list of cases to `render(cases)`. Each case has a unique neutral `title`, a `prompt` and two lists of PNG data URLs called `original` and `revised`. The function returns a standalone HTML review and a facilitator key. Save the key as JSON separately. Give teachers only the review page, without labels, previous scores or the key.

Teachers can inspect each page, enlarge it, score both variants out of 100, flag critical defects and explain their preference. They can download their own notes. Keep the source material and returns private. Leave out names, class details and student data. A physical printing or accessibility judgment still requires checking the actual output.

To summarize separate returns locally, run `python -m scripts.visual_feedback key.json notes-a.json notes-b.json`. The [validator](../tests/test_visual_feedback.py) matches page versions, restores the random A/B order, checks the rubric and recomputes results without printing comments. It rejects duplicate ballots, excludes incomplete preferences and keeps critical flags even on incomplete returns. A score label requires every scored return to reach the threshold and no pending score. One critical flag blocks the variant. Counts describe returned forms. Confirm unique, independent reviewers and examine any disagreement before deciding whether to use a resource. Nothing is sent to a model, activated or published.

## Screen audit

December 18, 2026 · Local production build · Chromium

**The clearest improvement is how quickly teachers can judge a lesson.** The previous homepage led with a globe and placed one Grade 5 worksheet below the workflow explanation. A visitor can now see the actual worksheet in the first screen and switch among four grade bands before opening an account. The largest remaining usability issue is the distance between starting a lesson and seeing its preview on a phone.

## What was checked

Compared the archived December 13 homepage with the new working build. Exercised four public examples in seven formats at 320, 390, 760 and 1366 CSS pixels, including slide changes, answer disclosure, enlargement, fit and Escape. The signed-in checks used 390 and 1280 pixels with fictional accounts and local API fixtures. The quiz preview used locally rendered Grade 4 material. A 375-pixel Grades check also exercised changed marks and the Week Plan handoff. The second pass included registration, curriculum, calendar, scan upload, accommodations and its editor, game setup, settings, billing, owner costs and Reader. The Reader check ran the packaged picker against a fictional article and a highlighted passage with network requests intercepted. The financial screens used fictional balances, an unavailable purchase option and a missing usage record. No live account, model or publishing service was used for these visual checks.

These are heuristic design scores for the inspected states. They measure visual and instructional evidence available to a teacher on screen. For a control panel, illustration accuracy means that icons and visual cues represent what the controls do. The last column before the total assesses available interaction, accessibility and, where relevant, print or export controls. A visible export control earns no credit for file fidelity.

| Screen | Professional appearance /20 | Instructional value /20 | Readability /15 | Illustration accuracy /15 | Grade fit /10 | Brand /10 | Access and output /10 | Total /100 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Public lesson samples | 19 | 18 | 13 | 14 | 9 | 10 | 8 | **91** |
| Onboarding, first step | 16 | 15 | 13 | 13 | 9 | 7 | 8 | **81** |
| Today, empty week | 18 | 16 | 14 | 14 | 8 | 10 | 8 | **88** |
| Lulia, no alerts | 16 | 16 | 14 | 13 | 7 | 8 | 8 | **82** |
| Create, new thread | 17 | 17 | 12 | 13 | 9 | 9 | 7 | **84** |
| Create, quiz preview | 16 | 17 | 11 | 14 | 9 | 9 | 7 | **83** |
| Content Library | 17 | 15 | 13 | 13 | 8 | 9 | 7 | **82** |
| Worksheet Library | 18 | 17 | 13 | 14 | 9 | 9 | 8 | **88** |
| Grades and tomorrow’s plan | 17 | 18 | 13 | 14 | 8 | 9 | 8 | **87** |
| Week Plan and pack setup | 16 | 17 | 12 | 13 | 9 | 9 | 7 | **83** |
| Registration | 16 | 16 | 13 | 13 | 8 | 9 | 8 | **83** |
| Curriculum setup | 16 | 16 | 12 | 12 | 8 | 9 | 7 | **80** |
| Calendar, empty week | 16 | 16 | 11 | 13 | 8 | 9 | 7 | **80** |
| Scan upload | 17 | 18 | 14 | 13 | 8 | 9 | 8 | **87** |
| Profiles and editor | 16 | 18 | 13 | 13 | 9 | 9 | 8 | **86** |
| Game selection | 18 | 17 | 13 | 14 | 9 | 9 | 8 | **88** |
| Settings | 15 | 15 | 12 | 12 | 8 | 8 | 7 | **77** |
| Billing with purchases off | 16 | 16 | 13 | 12 | 8 | 9 | 8 | **82** |
| Owner cost summary | 16 | 18 | 12 | 13 | 8 | 8 | 8 | **83** |
| Reader, article and passage | 18 | 18 | 14 | 14 | 9 | 10 | 8 | **91** |

## What changed and what to improve next

- **Public samples.** The grade tabs lead to short-vowel practice, a water-cycle diagram, unit prices and plant cells. Student work, keys, teaching slides, exit checks, lesson overviews, ink-saving pages and supported versions remained inside the page frame. On narrow phones the paper is still a thumbnail. Make enlargement more obvious and offer a text reading view.
- **Mobile sample controls, December 20.** The original format selector clipped the adapted worksheet label by 30 pixels at a 320-pixel viewport. Slide numbers squeezed the enlarged selector at 390 and 430 pixels. The revised dialog stacks these controls through 540 pixels and uses **Adapted copy** in the format menu. The [local preview check](../scripts/check_lesson_preview.py) passed 126 format and viewport combinations in Chromium. A private review collection holds 50 unedited captures across all four public samples, including 16 revised phone dialogs. Educator review and print proofing remain open.
- **Onboarding and Today.** The workspace choice explains classes versus periods. Show a first lesson example for each route before requesting more setup. The empty week now uses the class subject illustration and leads to Create, Week Plan or curriculum without repeating the first two shortcuts below. Uploads and worksheets now use distinct icons.
- **Lulia.** The panel clearly states that printing, filing and grade changes require a teacher action. The empty list used to suggest asking about the last stack of papers. It now starts with planning a lesson from one topic and only offers the stack question for a current stack or missing-paper alert. On a phone the open panel covers the class view, so restore focus to the launcher on close and test a user moving between pages.
- **Create.** The class, level and material choice are visible together. Saving the look sent the selected style and current class only after an explicit click. A quiz initially said “Export worksheet” and the floating assistant could cover the report link. The revised controls distinguish assessments and reserve space beside the report button. On phones, provide a jump from a conversation directly to its preview.
- **Libraries.** Created material and uploads have separate sections. Explain what changes after analyzing class examples in plain language. The ready-made shelf now distinguishes subjects by name, illustration and color. A Mathematics class opened on Math. Collapsing the filter rail at 390 pixels brought the first card and Preview button into view. A delayed answer key could no longer overwrite a student preview. Keep grade and subject visible after every filter change.
- **Grades.** A skill summary now offers a short review, guided practice or reassessment. A stale snapshot stopped the handoff. Fresh approval opened Week Plan. When scores are low and no plan is available, the summary explains what counts as sufficient evidence. Keep the original and follow-up groups separate when interpreting results.
- **Week Plan.** Selecting a lesson or unit set one or five days in an available week without overwriting class preferences. The setup panel sits below the initial coverage text. Link to it beside Build preview, use larger helper text and show what can fit in a shortened week before selection.

- **Registration and settings.** The file-tab treatment, logo and form labels give a clear entry point. Explain how state affects standards selection beside that field. Move the active classroom connections above the archived classes list, especially on a phone.
- **Curriculum and Calendar.** Curriculum offers two sets of setup actions in the same empty state. Test one three-way choice between manual setup, a pacing upload and available standards. Calendar marks today clearly but the classroom week repeats the same empty lesson and material text five times. Test a single empty-week prompt with short actions on each day.
- **Scan and profiles.** On a phone the prompt to print used to push the upload target down to the bottom edge. The revised order puts scanning first and makes the teacher’s review explicit. A support profile lists the exact changes it requests. Larger checkboxes and label targets make multiple selections easier. Test a partial scan and the profile correction path with a teacher.
- **Games and Reader.** The six games show equipment and duration without opening a second screen. The example topic fits a narrower input. The Reader picker switches from reading checks to passage actions when text is selected. Escape dismissed both. Confirm the source excerpt and destination are clear before any transfer in a real test account.
- **Billing and costs.** With purchasing unavailable, the page now leads with the balance and explains the restriction. The owner view omits an allowance estimate when usage is incomplete. It distinguishes missing attribution from no activity. Check a real statement against usage before relying on totals.

## Remaining checks

Check phone screen readers, keyboard focus across all dialogs, 200% zoom and grayscale printouts with teachers. Exercise actual course uploads, provider sign-in, live agent replies, a holiday week and end-to-end export delivery separately. The upload screen does not establish scan accuracy. Student experiences, projected games, high school course setup, external handoffs, paid checkout and administration beyond owner costs remain unscored. Prioritize student and teacher copy separation, readable diagrams and recovery from failed exports on those routes.
