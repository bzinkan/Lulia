# Assessment export pilot

Lulia offers a teacher-only QTI 1.2 ZIP for a limited Canvas import trial. The pilot is off by default. Set `LULIA_QTI_PILOT_TEACHERS` to a comma-separated list of teacher UUIDs in an approved test environment. Removing the IDs disables further downloads. Existing downloaded packages contain answer keys and belong in private teacher storage.

A participating teacher opens a completed quiz and chooses the QTI download from the export menu. The authenticated endpoint checks ownership and assessment holds. It builds the package locally without connecting to Canvas, creating a class, publishing, reading student responses or transmitting grades.

The pilot handles 1 to 100 plain-text, single-answer multiple-choice questions with 2 to 10 choices, one clear key and positive whole-number points. It preserves teacher corrections. Supporting passages, visual tasks, rich notation, extra scoring criteria and unsupported question types require a different format. Use the existing Word or PDF export for those quizzes.

[Canvas documents QTI import](https://community.instructure.com/en/instructure/kb/articles/660996-unknown). The format follows the [1EdTech QTI 1.2 assessment guidance](https://www.imsglobal.org/question/qtiv1p2/imsqti_asi_bestv1p2.html) and its [multiple-choice example](https://www.imsglobal.org/question/qtiv1p2/imsqti_litev1p2.html). Local ZIP and XML tests verify the manifest, item order, choices, Unicode, corrected keys, points and access controls. They do not establish Canvas acceptance. Before expanding access, import a fictional package into the intended sandbox quiz engine and compare the directions, every choice, point values, key, scoring and student preview. Keep it unpublished during review.

Google Forms is a separate integration. Lulia requests an unpublished draft using the [Forms create API](https://developers.google.com/workspace/forms/api/reference/rest/v1/forms/create). Missing drawings, refused items or unsuccessful publication withhold the student link. Invalid point values stop creation. Review the draft in Forms before sharing. The offline regression suites use mocked Google responses and no external accounts.

```sh
python -m pytest tests/test_qti.py tests/test_export_fidelity.py tests/test_quiz_to_google_form.py
```

Run the complete suite in the local Compose stack for the route tests.

## Moodle question bank

The separate Moodle XML download is disabled by default. In an authorized test environment, set `LULIA_MOODLE_PILOT_TEACHERS` to the comma-separated IDs of participating teachers. The Canvas setting does not grant Moodle access. Removing access stops new downloads. Keep existing files private because they include answers.

The [exporter](../src/lms_agents/tools/moodle_xml.py) uses an ungraded description for instructions and plain-text, single-answer multiple-choice questions. Teachers should check unsupported assets or grading rules before exporting. The export stays local and does not create or publish an assignment. The [tests](../tests/test_moodle_xml.py) exercise the generated XML and access checks.

For the sandbox pilot, use a fictional class, import the XML into a private question bank, then build an unpublished quiz. Include the description, compare order and point values, preview all choices and check a known right and wrong response. Verify the final quiz total separately. Record the Moodle version and differences before expanding access. See the Moodle documentation on [question XML](https://docs.moodle.org/503/en/Moodle_XML_format) and [descriptions](https://docs.moodle.org/503/en/Description_question_type).
