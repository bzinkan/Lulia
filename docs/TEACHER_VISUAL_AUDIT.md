# Teacher visual audit

December 18, 2026 · Local production build · Chromium

**The clearest improvement is how quickly teachers can judge a lesson.** The previous homepage led with a globe and placed one Grade 5 worksheet below the workflow explanation. A visitor can now see the actual worksheet in the first screen and switch among four grade bands before opening an account. The largest remaining usability issue is the distance between starting a lesson and seeing its preview on a phone.

## What was checked

Compared the archived December 13 homepage with the new working build. Exercised four public examples in seven formats at 320, 390, 760 and 1366 CSS pixels, including slide changes, answer disclosure, enlargement, fit and Escape. The signed-in checks used 390 and 1280 pixels with fictional accounts and local API fixtures. The quiz preview used locally rendered Grade 4 material. A 375-pixel Grades check also exercised changed marks and the Week Plan handoff. No live account, model or publishing service was used.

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

## What changed and what to improve next

- **Public samples.** The grade tabs lead to short-vowel practice, a water-cycle diagram, unit prices and plant cells. Student work, keys, teaching slides, exit checks, lesson overviews, ink-saving pages and supported versions remained inside the page frame. On narrow phones the paper is still a thumbnail. Make enlargement more obvious and offer a text reading view.
- **Onboarding and Today.** The workspace choice explains classes versus periods. Show a first lesson example for each route before requesting more setup. The empty week now uses the class subject illustration and leads to Create, Week Plan or curriculum without repeating the first two shortcuts below. Uploads and worksheets now use distinct icons.
- **Lulia.** The panel clearly states that printing, filing and grade changes require a teacher action. The empty list used to suggest asking about the last stack of papers. It now starts with planning a lesson from one topic and only offers the stack question for a current stack or missing-paper alert. On a phone the open panel covers the class view, so restore focus to the launcher on close and test a user moving between pages.
- **Create.** The class, level and material choice are visible together. Saving the look sent the selected style and current class only after an explicit click. A quiz initially said “Export worksheet” and the floating assistant could cover the report link. The revised controls distinguish assessments and reserve space beside the report button. On phones, provide a jump from a conversation directly to its preview.
- **Libraries.** Created material and uploads have separate sections. Explain what changes after analyzing class examples in plain language. The ready-made shelf now distinguishes subjects by name, illustration and color. A Mathematics class opened on Math. Collapsing the filter rail at 390 pixels brought the first card and Preview button into view. A delayed answer key could no longer overwrite a student preview. Keep grade and subject visible after every filter change.
- **Grades.** A skill summary now offers a short review, guided practice or reassessment. A stale snapshot stopped the handoff. Fresh approval opened Week Plan. When scores are low and no plan is available, the summary explains what counts as sufficient evidence. Keep the original and follow-up groups separate when interpreting results.
- **Week Plan.** Selecting a lesson or unit set one or five days in an available week without overwriting class preferences. The setup panel sits below the initial coverage text. Link to it beside Build preview, use larger helper text and show what can fit in a shortened week before selection.

## Remaining checks

Check phone screen readers, keyboard focus across all dialogs, 200% zoom and grayscale printouts with teachers. Exercise actual course uploads, provider sign-in, live agent replies, a holiday week and end-to-end export delivery separately. Scan review, student experiences, games, calendar, curriculum, high school course setup, integrations, settings and administration were not scored. Prioritize student and teacher copy separation, readable diagrams and recovery from failed exports on those routes.
