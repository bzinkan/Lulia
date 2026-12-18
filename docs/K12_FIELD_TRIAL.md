# Lulia K–12 field trial

December 18, 2026 · Development branch · No production rollout

## What a teacher can try

1. Use the homepage tabs to change grade and switch between the student copy, key, slides, plan, exit ticket, print and supported versions. All four collections are static. No visitor model calls are needed.
2. In Create, open a worksheet and choose **Change look**. Select a new version, inspect it and reopen the menu to remember the displayed look for the active class. Standard restores grade-based selection. Ink saver preserves shading where it carries meaning.
3. Under **Week Plan → Pack setup**, choose **Create a complete lesson** or **Create a complete unit**. Review the selected dates and resources, then the shared terms, examples, visual plans and success criteria. The presets select up to five available days. Teachers still approve the plan. Teaching slides continue to be derived from finished materials. Warm-ups review the preceding lesson.
4. Save instructional supports in **What Lulia learned**. A request to skip a particular support takes priority. Class preferences stay separate from the shared example library.
5. In Grades, review the approved evidence and select **Plan tomorrow from these results**. Inspect the proposed response before passing the editable note to Week Plan. Check the originating assessment and reassessment match before interpreting changes.
6. Review the destination guidance before exporting. A broken essential illustration should identify the affected item or slide. A teacher must resolve it before distribution.

See the [visual audit](TEACHER_VISUAL_AUDIT.md), [usage and example review](OPENAI_USAGE_AND_REVIEW.md), [standards review](STANDARDS_REVIEW.md) and [interchange pilot](ASSESSMENT_EXPORT_PILOT.md).

## What the trial established

Terra served as the comparison baseline. After this trial the owner selected Astra 6.2 for educational content, Astra 6.3 for advanced visual work and Sol for independent review. See the [roadmap status](K12_ROADMAP_STATUS.md) for the subsequent implementation and open gates. The four IDs all completed live Responses requests. The first access attempts for 6.3 were denied during the allowlist change. Retries used the same inputs and a new cost reservation. No model automatically replaced another. No student work, teacher uploads or personal data were used as trial inputs.

| Writer | 32 draft responses | Estimated cost for those drafts | Median response time | First checker set | Explicit checker set |
|---|---:|---:|---:|---:|---:|
| GPT-6.1 Terra | 32 | $0.0864 | 12.4 s | 10/12 | 12/12 |
| GPT-6.2 Sol | 32 | $0.1434 | 6.3 s | 9/12 | 12/12 |
| GPT-6.2 Astra | 32 | $0.5584 | 8.6 s | 8/12 | 12/12 |
| GPT-6.3 Astra | 32 | $0.8520 | 13.1 s | 12/12 | 12/12 |

A draft is a short text response to a fixed fictional prompt, up to 2,000 output tokens including reasoning. Request counts do not indicate acceptance. Standard service, low reasoning effort, no external tools, no automatic SDK retries. HTTP and model warm-up conditions and concurrency differed. Repeat randomized trials before drawing latency or cost-per-usable-resource conclusions. The project setting was checked against the linked billing organization and the grant was checked separately. See [OpenAI grant rules](https://help.openai.com/en/articles/20001626-api-credits-benefit-for-eligible-chatgpt-subscriptions) and the [price table](https://developers.openai.com/api/docs/pricing/).

| Stage | Maximum | Conservative reservations including failed access | Estimated usage from completed responses |
|---|---:|---:|---:|
| Calibration | $10 | $0.2190 | $0.0009 |
| Writing and planning | $25 | $23.9468 | $2.7770 |
| Visual reasoning | $20 | $1.2115 | $0.1268 |
| Checker tests | $45 | $2.4065 | $0.1089 |
| Total | $100 | $27.7838 | $3.0136 |

The SQLite ledger uses integer microdollars, reserves a maximum before each request and retains reservations for errors. It cannot enforce organization billing or see usage from unrelated applications. Review the current grant and project again before any future trial. The estimate uses the configured token rates. It is not a provider invoice. The first draft series used input, cached and output totals. Subsequent requests also distinguish cache writes and 12-hour writes. No new image generation was purchased. Four fixed visual-reasoning prompts per model tested quantities and placement separately from illustration creation.

The first checker set left some teacher-only boundaries and questions implicit. Several models flagged these as leaks or incomplete tasks. The second set supplied explicit student and private teacher fields. Each set included six defective and six usable examples. All four models recognized the six seeded defects on the clarified set. No winner on this small set. Test longer rubrics, image evidence and false positives on naturally edited drafts before changing routing.

Two automated readers blinded to model labels inspected the same 20 drafts. Both preferred 6.3 Astra for L10 (science chart and Forms guidance) and 6.2 Astra for L22 (parallel unit prices) and L29 (French listening). They split between the two Astra versions for L01 (beginning sounds) and between Sol and 6.2 Astra on the double number line. One response drew only a single line. Another turned a listening check into letter recognition. These observations are preliminary and require independent teacher review. No inference about sales, retention or classroom outcomes follows.

### Repeatable offline checks

- Run `python -m scripts.assessment_benchmark --all-strands --delivery` to regenerate the 216 original and 481 additional catalog cases. The local run checked 5,889 synthetic delivery items including student and key separation, points and grading. The four live planning runs requested a short assessable action per case in 44 batches each. The row counts and numbering matched all 697 cases per model. This is a narrower task than writing 697 complete assessments.
- Run `python -m scripts.ab_model_trial` for the candidate and budget summary. The CLI makes no network requests. Use `--ledger PATH --review NEW_DIRECTORY` to prepare an offline randomized review set. Withhold private-key.json from reviewers. Keep both generated files outside source control. The task fixtures and model responses must never enter the classroom example library.
- Independent teachers should mark Use, Revise or Block, record the correction needed and time to first usable file, and grade the actual rendered work with the seven-part scorecard. Preserve critical failure vetoes even for scores above 90. Include early literacy, elementary science, middle school math, high school languages and specialist review for all remaining subjects.

## Visual comparison and export findings

Publicly accessible product pages informed the following design choices. No paid workspaces were entered, and no competitor assets were reused.

| Reference | Observed pattern | Lulia decision |
|---|---|---|
| [Teachers Pay Teachers](https://www.teacherspayteachers.com/browse/english-language-arts/reading-strategies?search=previewing+text) | Bundled instruction and practice | Lead with a finished page and expose related formats together |
| [Canva](https://www.canva.com/worksheets/templates/) | Browsable worksheet templates | Show the applied look on the teacher’s own resource |
| [MagicSchool](https://www.magicschool.ai/tools/presentation-generator) | Editable generated presentations | Keep an editable Office path and identify flattened graphics |
| [Brisk](https://www.briskteaching.com/ai-tools/presentation-maker) | Grade, standards, imagery and slide count | Reuse class choices while allowing one-time overrides |
| [Diffit](https://web.diffit.me/) | Differentiation controls and multiformat delivery | Preserve shared page identity and review changed answers |
| [Curipod](https://help.curipod.com/en/articles/739580-how-to-teach-a-lesson-in-curipod) | Distinct presentation and response steps | Separate projection, typed responses and private keys |

A fictional Grade 4 number-line exercise was printed to PDF through Chromium and opened in Word and PowerPoint for rendering. All 13 rendered pages and slides were inspected. The marks at 3 and 8, distance of 5 and three total points survived the applicable formats. The student deck preserved response areas and kept the key out. These visual judgments use the weights in the audit and apply only to this fixture.

| Resource | Appearance | Teaching | Readability | Illustration | Grade | Brand | Access and export | Total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| PDF student page | 17 | 18 | 13 | 15 | 9 | 9 | 8 | 89 |
| Editable Word key | 15 | 18 | 13 | 15 | 9 | 7 | 8 | 85 |
| Student PowerPoint, first pass | 15 | 16 | 11 | 13 | 8 | 8 | 8 | 79 |
| Student PowerPoint, revised | 15 | 18 | 13 | 14 | 9 | 8 | 8 | 85 |

In the original student deck the scale was small and the directions were generic. The revised practice slides give the diagram more than half the width and ask students to check the scale, read marks or describe the gap. The two revised PowerPoint practice slides were opened and rendered again. Labels stayed visible and answers stayed on the teacher copy. The scores are a design review, pending teacher feedback. Keep the deck out of marketing. Test actual projection distance, paper copies, keyboard access, high zoom and Google round trips before broad use.

For a reproducible print check, run `python -m scripts.check_classroom_layouts --render` with Playwright Chromium installed, or add `--chromium PATH` to select a local browser. The 480 checks covered 12 subjects × four grade bands × five looks including the default × student and teacher copies. They checked layout selection, key separation, ink-saving mode, loaded images and horizontal overflow on simple fixtures. They do not certify pagination, mathematical correctness or contrast on a physical photocopy.

## Remaining release gates

- **Content and visuals.** The shared lesson snapshot is versioned within work orders and includes day-level objectives, terms, evidence, source and illustration references. The full 14-format package, asset-level replacement across all destinations, selective rebuild of every dependency, comprehensive rendered-page validation and classroom visual acceptance remain open.
- **Example library.** Forty-eight original packets and nine further drafts await subject specialists. The 384 reviewed resources, separate visual reference collection and review-based search across all courses and standards remain open. No fine-tuning was performed.
- **Standards and platforms.** The [source index](STANDARDS_REVIEW.md) compares selected Ohio and Florida publication codes. The clean test database has no verified coverage receipts. A 2,652-cell inventory there cannot establish production coverage. Confirm public sources and editions on a staging copy before any activation. QTI remains a disabled-by-default pilot. Test with fictional classes on Canvas, Schoology, Moodle and Teams. Real Google, HMH, IXL, OptionC and Reader workflows still require destination checks.
- **Product and delivery.** Complete the remaining screens in the audit, run the balanced teacher pilot and run a powered homepage comparison. No conversion lift is established. Require passing PR checks and main CI, independent authorization and the AWS deployment runbook before rollout.
