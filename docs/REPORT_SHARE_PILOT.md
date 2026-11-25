# Share a Report pilot

Live capture is off. The fictional samples exercise the review interface. Evidence from a supported provider report, written permission and a teacher trial are still needed for a launch decision.

## Permission requests for Brian to send

### IXL

Send to info@ixl.com or use the [IXL contact form](https://www.ixl.com/contact). Subject line — Permission to evaluate teacher-selected IXL Score Grid reports.

Hello IXL team,

I’m Brian Zinkan, building Lulia Lesson Lab for individual teachers. May we run a small evaluation in which a teacher shares a tab showing an IXL Score Grid, starts an on-device text reader, and reviews a class-level lesson suggestion? The reader sees visible pixels as the teacher scrolls. Lulia would not sign into IXL, crawl reports or receive the student rows. Only the teacher’s chosen class-level recommendation could enter their Lulia planning note.

Could you confirm in writing whether you permit this workflow and whether you can provide a test account with fictional learners? May we retain access-restricted screenshots of that fictional report with expected results for regression testing? If you prefer supervised replay, we can use that instead. Separately, would local copying or printing of reviewed growth plans or draft grades be permitted? Please specify permitted reports and outputs, school approvals, retention limits, and any license or integration process. We will wait for your decision before enabling IXL capture.

Thank you,

Brian Zinkan, Lulia Lesson Lab

### Quill

Send to support@quill.org for routing to the team responsible for permissions. [Quill support contact](https://support.quill.org/en/articles/1588988-how-do-i-navigate-the-premium-hub). Subject line — Permission to evaluate a teacher-directed Quill Diagnostic Class Summary.

Hello Quill team,

I’m Brian Zinkan from Lulia Lesson Lab. We would like to test whether an individual teacher can use their Diagnostic Class Summary to plan one lesson. The teacher selects the report tab, starts a text reader running in their own browser and reviews its interpretation of the proficiency counts. Lulia would receive only a class-level recommendation if the teacher chooses to use it in their planning note. We would not access Quill credentials or send student rows to our service.

Would Quill authorize a small evaluation with a fictional class, and could we obtain a test account? May we retain restricted screenshots of those fictional results for regression testing, or arrange a supervised replay? Please tell us which report, fields and outputs we may use, whether subsequent on-device copying or printing of individual growth plans or draft grades would be permitted, and any school approvals, retention limits or licensing requirements. We will wait for written approval before enabling Quill capture.

Thank you,

Brian Zinkan, Lulia Lesson Lab

### BrainPOP

Send to legal@brainpop.com. [BrainPOP contact information](https://www.brainpop.com/discover/privacy-policy). Subject line — Permission to evaluate teacher-selected BrainPOP Assignment Reports.

Hello BrainPOP legal team,

I’m Brian Zinkan from Lulia Lesson Lab. May we test a teacher-directed workflow using a BrainPOP Assignment Report in a fictional class? A teacher selects a report tab or window and starts on-device reading of the visible results. Where an explicit skill is shown, the teacher could review a lesson suggestion and add a class-level recommendation to their planning note. The report images and individual rows would stay on the device during use. Lulia would not sign in to BrainPOP or retrieve reports in the background.

Could you identify an approved report view and test-account route? We would like permission to retain restricted screenshots of fictional results for testing, or use a supervised replay if preferred. Please address permission for the planning note, and separately for teacher-controlled local copying or printing of reviewed growth plans or draft grades. What licenses, school approvals and retention limits apply? We will wait for written permission before enabling BrainPOP capture.

Thank you,

Brian Zinkan, Lulia Lesson Lab

## Decision record

| Provider | Request | Written scope / decision date | Fixture or replay access | Enabled outputs |
| --- | --- | --- | --- | --- |
| IXL | Prepared for Brian | Pending | Pending | None |
| Quill | Prepared for Brian | Pending | Pending | None |
| BrainPOP | Prepared for Brian | Pending | Pending | None |

When a response arrives, record its date, approving party, permitted report versions, outputs, retention terms and a private reference to the correspondence. Keep credentials, private correspondence and identifiable screenshots outside Git. A refusal or silence keeps that provider off. Ask about a supported integration or use teacher-entered class counts. Obtain school authorization before any identifiable data is used.

## Validate one permitted combination

1. Pick one permitted report, one output (start with lessons), one desktop browser and OS, and one capture surface. Record version, zoom, report date/filter and fictional roster size. Use an isolated environment for the pilot because the current live flags apply to the deployment.
2. Have a second person label the visible fictional rows, identities, skills, score scales, expected counts, denominator and ambiguous cells. Allocate screenshots or supervised replay cases to development and held-out sets **before tuning**. Keep manifest IDs, expected labels and permitted retention dates with the restricted fixtures.
3. Include an initial view, scrolled overlap, a filter/class change, a toolbar beside the title, missing metadata, duplicates, blanks, low-confidence text and negated or conflicting counts. Exercise the native picker, cancellation, an unrelated tab, refused whole screen, closing mid-read and switching classes. Record expected and actual outcome per case.
4. Inspect network requests (including worker traffic), browser storage and application logs for a fictional canary name and score. Exercise reading, stopping, editing, lookup, staging and submitting a planning note. Expect only local engine asset reads during OCR, reviewed instructional search fields on a lookup, and teacher-selected class-level text with a submitted note. Check the clipboard and print preview only on the explicit export actions.
5. Report held-out supported cases, cases producing the correct expected result, pending cases, and every silently wrong learner, skill, score or count. Report correct-result coverage over the predeclared supported cases, including rejected cases in the denominator. Score deliberately ambiguous negative controls separately. Require zero silent errors or leaks and at least 90% coverage before a teacher trial. Revalidate if the report layout or permission changes.

## Five-teacher value trial

Recruit five individual teachers. Each turns the same fictional report into a usable Next Week action with their usual approach and with Lulia. Alternate which approach comes first. Agree on the intended price and thresholds before sessions.

| Teacher code | Usual time | Lulia time | Wrong or withheld results | Corrections | Would choose Lulia at the stated price? |
| --- | --- | --- | --- | --- | --- |
| 1 | | | | | |
| 2 | | | | | |
| 3 | | | | | |
| 4 | | | | | |
| 5 | | | | | |

For each participant, divide time saved by their usual time. Record the median of the five percentages, failed tasks and reasons for declining. The proposed threshold is at least 30% median time saved with at least three of five choosing Lulia at the stated price, alongside the reliability and privacy gates above. Decide separately for each provider, report, surface and output. Record the owner, date and evidence for each decision.
