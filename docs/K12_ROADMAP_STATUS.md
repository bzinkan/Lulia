# Lulia K–12 implementation status

Development branch · December 18, 2026 · [Draft PR 229](https://github.com/bzinkan/Lulia/pull/229)

**The 14-phase plan is incomplete.** The branch contains working features, verification tools and pilots. A successful build cannot establish classroom quality, production coverage or customer outcomes. No production release is recorded here.

## What teachers can try in this branch

1. In **Week Plan**, choose a lesson or a unit, then open a day in the preview. Edit the objective, terms, example, fact, source, illustration directions and scoring evidence. Add a study guide, task cards, vocabulary cards or homework. Save the outline and approve the resulting revision. Artwork and final pages come after approval.
2. In **Create**, try a different worksheet appearance or edit an eligible question's layout. Compare the proposed revision and save it separately. Reopen the original to check the corrected key and unchanged questions. Materials tied to approved plans have separate revision rules.
3. In **Grades**, use approved results to open **Plan tomorrow from these results**. Review the evidence and the proposed focus before adding a note to Week Plan.
4. In a new interactive diagram, select parts by mouse, touch, or keyboard. Students can retry for practice. The result records the first selected part for each question. A teacher reviews scores before any grade transfer.
5. On the public homepage, switch grade bands, inspect the student and teacher copies and try the print versions. These are fixed demonstrations without per-visitor generation.

## Delivery ledger

| Phase | Working in development | What still blocks completion |
| --- | --- | --- |
| 1. Reliability | Safer early-grade targets, checked adaptations, scoped standards and essential graphic checks. [Worksheet tests](../tests/test_create_layout.py) verify saved layout changes and separation of teacher and student work. | Exercise every accommodation type, real printer and destination. Extend rendered checks to all passages, mathematical notation, answers and page breaks. |
| 2. OpenAI | [Central routing](OPENAI_USAGE_AND_REVIEW.md), owner estimates, an isolated trial ledger and [four-model development results](K12_FIELD_TRIAL.md). Astra 6.2 writes, Astra 6.3 handles advanced visual reasoning, Sol checks and Sunburst paints. | Validate these roles on complete resources with blinded teachers. Reconcile metering and funding before any further funded trials. Verify the release environment separately. |
| 3. Visual audit | [Screen review and weighted scorecard](TEACHER_VISUAL_AUDIT.md), public competitive references and sample comparisons. | Finish the student, projection, assistive technology, authentication, administration and error-state reviews. Obtain independent ratings against the 85 and 90 targets. |
| 4. Visual generation | Worksheet appearances, reusable figures, diagram geometry tests, individual drawing and answer-space edits, saved revisions, reviewed private illustrations and masked edits. | Full asset replacement and real-photo selection in the editor, remaining grade and subject styles, slide variants, propagation across a lesson and end-to-end output checks. |
| 5. Teaching guidance | [Instructional guidance](../tests/test_learning_design.py) spans 12 subject families and four bands. Individual grade and course context affect planning. | Validate the actual course catalog with teachers. Review each discipline's prerequisites, misconceptions, scaffolds and assessments. |
| 6. Examples | [Review library](../src/lms_agents/tools/teaching_examples.py) has 48 original packets and nine additional drafts, including two visuals. Separate content digests guard human approval. | **0 of 384** unique exemplars and annotated failures approved. Expand all cells to five exemplars and three failures each. Build the separate reviewed visual collection. |
| 7. Preferences | Class-specific supports and appearance settings, request overrides and one-time changes. | Extend the correction prompt to all requested counts, difficulty, layout, activity and slide controls. Verify opt-out and reset across destinations. |
| 8. Complete lessons and units | [Lesson snapshots and tests](../tests/test_week_collection.py), editable outlines, extra materials, revision-aware approval, selective rebuild and presets up to five days. | A full 14-format package in one operation remains open. Teaching slides start from a finished sheet. Accommodations require their own review. Verify multi-week continuity and all dependencies. |
| 9. Next instruction | [Evidence and reassessment tests](../tests/test_tomorrow_plan.py) and teacher-controlled handoff to Week Plan. | Validate the complete reteach and reassessment sequence with real classes, including changed keys, overrides, thin evidence and growth displays. |
| 10. Standards | Inventory covers 2,652 core cells. [Source checks](STANDARDS_REVIEW.md) index 44 Ohio and Florida cells, plus a separate Ohio transition publication. Pickers distinguish coverage and withhold conflicting codes. | **2,608 cells lack a publication index.** Check wording, loaded editions and teacher scope separately. High school courses and electives need additional review. No activations or production audit in this pass. |
| 11. Destinations | Destination warnings, essential illustration checks and [Google quiz draft validation](../tests/test_google_forms_draft.py). Generated slides have a notes and saved-text check. | Inspect real Google and Microsoft products, PDF prints, classroom submissions and approved transfers. Test pacing, HMH, IXL, OptionC and Reader with authorized accounts. Failed remote verification can leave a private draft to inspect. |
| 12. Additional LMS | [Teacher-only QTI pilot](ASSESSMENT_EXPORT_PILOT.md) is off by default. | Test Canvas import with a fictional class. Schoology, Moodle and Teams workflows still need implementation and live pilots. |
| 13. Product experience | Four public lesson collections, Library discovery and dashboard improvements, and separated interaction measurements. | Finish real thumbnails across resource types and the marketing asset collection. Run a powered homepage comparison through retention and purchase before reporting conversion effects. |
| 14. Release | Reproducible automated checks and fictional pilot materials. | Blinded teacher review across the four pilot groups, specialist review, operational monitoring, PR and exact main-commit CI, authorized AWS release and verified production smoke tests. |

## How to verify the next increment

- Run the [development checks](DEVELOPMENT.md) and the repository's [CI workflow](../.github/workflows/ci.yml) against a clean database. Keep generated reports outside source control.
- Run `python -m scripts.assessment_benchmark --all-strands --delivery` for the 697 planning cases and 5,889 synthetic delivery items. These checks exercise plans and delivery rules. See [trial scope](K12_FIELD_TRIAL.md) for the smaller live comparison.
- Run `python -B -m src.lms_agents.tools.teaching_examples --coverage` for approved counts and missing examples by subject and band. Keep student data, private work and held-out examples out of this collection.
- Follow the [public source checks](STANDARDS_REVIEW.md) before staging a standards batch. Review an actual catalog and its edition before any activation.
- Collect the same teacher ratings on early literacy, elementary science, middle-school math and high-school world languages. Record defects and time to a usable file. A factual, accessibility or key defect blocks distribution regardless of the visual score.

Release status belongs to the exact tested commit. Follow the [AWS runbook](AWS_DEPLOYMENT_PLAN.md) after authorization. Keep grading decisions and publishing under teacher control.
