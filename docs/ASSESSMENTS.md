# Tests and quizzes

## Plan a new assessment

Choose an assessment in Create or enable assessments in Week Plan. Pick a quiz, unit test or cumulative exam. The file or delivery choice is separate. Open **Edit plan** to adjust time, questions, points, level, formats and skills. Blank allocations divide the remaining questions and points. Each question is worth at least one point. A one-time choice leaves the class defaults unchanged.

| Grade band | Quiz | Unit test | Cumulative exam |
| --- | ---: | ---: | ---: |
| K–2 | 5 | 10 | 15 |
| 3–5 | 6 | 12 | 20 |
| 6–8 | 7 | 16 | 25 |
| 9–12 | 8 | 20 | 30 |

These are starting question counts. Teachers can request 1–50 questions, up to 500 points and 1–240 minutes. Time estimates depend on task type and points. Check them against the class's actual reading, writing and performance time. A longer assessment may need multiple sessions.

Add a skill, choose an objective from a completed lesson, or choose a standard marked taught. Review the suggested coverage when the class has no confirmed targets. Create also accepts requests such as “Grade 7 math unit test on ratios, 30 minutes, 8 multiple choice and 2 explanations.” For “this unit” with a class selected, Create looks for lessons marked completed. The teacher can name the goals directly.

Week Plan uses existing assessment days. In an unpaced week with no assessment, an explicit plan uses the last teaching day. A paced week without an assessment day needs a date on the pacing calendar. Uploaded originals and activities based on a particular reading, video or example keep their own source and structure rules.

## Review the draft

- Compare planned and actual skills, points, formats and question numbers. Check the teacher copy for acceptable answers, worked explanations and partial-credit criteria. Collect drawings or performances separately when using a Form.
- A failed review pauses student distribution. Edit the affected questions, answers or criteria, then choose **Recheck key**. A changed accommodated version needs its own review. A layout-only copy can retain the original review. If a new key still cannot be matched to the questions after an automatic retry, generation can fail before a draft is saved.
- Teaching notes flag possible problems such as an answer pattern or repeated practice. A teacher can keep intentional practice. **Make another version** sends the same plan with the original prompts as exclusions and leaves the original in Week Plan. Check both versions for comparable difficulty.
- A correction removes the previous answer's accepted alternatives and scoring guidance. Reconfirm any criteria that still apply. Corrections preserve teacher overrides and previously approved grades. Review draft grades before approving them.
- Results by skill use approved papers from the selected class. Check the number of papers and items behind each percentage. If students cluster around one wrong choice, first inspect the key and wording. Use the linked practice or exit ticket to check the skill again.

## Verify changes locally

Run these commands from the repository root in the project Python environment.

```sh
python -m scripts.assessment_benchmark
python -m scripts.assessment_benchmark --delivery
python -m pytest tests/test_assessment_flow.py tests/test_assessment_week.py tests/test_assessment_planning.py tests/test_assessment_results.py tests/test_quiz_scoring.py tests/test_quiz_edits.py
```

The benchmark builds quiz and unit-test plans and writer instructions for 108 catalog combinations. The delivery check uses synthetic short answers and reverses the key order to exercise question matching. It compares the teacher and student HTML, Word document data, Forms requests, grading decisions and gradebook category without sending anything to Google or a model. The integration tests need the local test database.

For a comparison of generated questions, `--prompts` emits the cases as JSON Lines. Use `--review <file>` on a complete synthetic run with one `id`, `content` and `rubric` per row. Review flagged results by grade and subject. The [original review](ASSESSMENT_QUALITY_REVIEW.md) describes a blind teacher comparison and checks for time, accuracy and classroom usefulness. Those outcomes require actual generated drafts and teacher feedback.
