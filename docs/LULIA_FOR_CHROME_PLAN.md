# Lulia for Chrome pilot

## The real page on public teaching sites in 0.10.0

On a public teaching site (Khan Academy, PBS LearningMedia, PhET and the like) Lulia now reads the page as a person sees it and uses it as a person would. Choose **Work on this tab**, give a command such as *Find a food web activity for my class*, and Lulia searches the site, opens the best match and tells you what it found. It follows links, presses any visible control, types topic words into a search box, chooses from a list, scrolls and goes back. It does not stop for a review of each page while it is looking.

What it will not do there: sign in, buy, save, submit, assign, download or message anyone. Those controls are never offered to it. A change to a site still goes through the reviewed form and your confirmation, and a passage is still reviewed before it goes into class material.

Where it does not apply: sites that hold student records (Google, Canvas, Schoology, PowerSchool, Clever and others listed in `extension/openView.mjs`), the sites with their own Lulia workflow (IXL, Quill, ClassDojo, OptionC, YouTube), and any page that looks like student records or names one of your students. Those keep the earlier, caption-only behaviour.

A result that opens on another address of the same site (CK-12's lessons live on `flexbooks.ck12.org`) is left open for you with a note to click the Lulia icon there: Chrome gives the extension one site at a time.

For a site's terms Lulia does what the Claude and Codex extensions do (Brian, 2026-11-27): it looks and navigates for you in the one tab you chose, at a person's pace. A site that objects is added to the stay-off list. See CLAUDE.md decision 53 and CHANGELOG Phase 90 for the measurements.

## Working in an attached tab in 0.9.0

Choose a class, attach the teaching tab and give Lulia a command. The panel keeps the class, site and current step in view. On a permitted teaching site the agent can follow visible links, use a site search, choose a filter or scroll for a matching resource. Review the selected passage to use it in a native Lulia worksheet. On YouTube the chosen video opens in the attached tab. **Find another** rules out that video for this search. **Make a worksheet** and **Make slides with questions** use the selected source.

Use **Pause** to do a step yourself and **Resume** to have Lulia inspect the page again. An unfamiliar control can also prompt a handoff. The proposed changes to a teaching site appear before the first write. After an interruption Lulia checks what saved before proceeding. A class assignment needs a matching entry for the intended material and recipients. Open the exact result from the panel to review saved work or unresolved rows.

**My browser task costs and credits** separates time spent working from time waiting for the teacher. For video materials, generation time starts when the teacher picks the material type. The pilot target is three to five minutes. The report distinguishes metered usage, charges reconciled against provider billing, and credits.

## Administrative tasks in 0.8.0

Choose a class and attach its teaching site. **Alt+Shift+L** invokes the toolbar action when the shortcut is available. The panel shows the attached site and class even when the teacher looks at a different tab. Select **Return** to continue there or **Work on this tab** to change the target.

On IXL, choose **Import IXL Score Grid** and select the downloaded CSV. Roster matching and file review take place in Lulia. Reopen a saved report in the class folder or in **Library → Imported reports**.

On the NextGen OptionC teacher site, “Put sixth-grade decimal assignment grades in” looks for approved scores, then finds the section, grading period and assignment. Check proposed overwrites and skips before approving the batch. If the assignment is missing, review its settings and creation together with the scores. Verified entries and unresolved rows appear in **Classes → Grades → Teaching site results**.

The school teacher enrolled in the OptionC pilot can approve live assignment entries. The store reviewer can preview grades. The agent can follow visible links such as **Teacher Tools** or **Academic Workspace**, then look again for the class and assignment. It receives navigation choices and public menu captions. Student names, scores and page text stay out of the navigation prompt. If the agent runs out of routes it can identify, the panel lets the teacher open the gradebook and continue the same task.

On ClassDojo, ask for points for completed work. The extension prepares a checklist from the selected assignment's approved grades. Award the skill in ClassDojo, then choose **I awarded these points** in Lulia. Previously confirmed recipients are marked when the same assignment is reopened.

The teacher starts a task in **Lulia → Work with a site** or in the Chrome side panel. The dashboard and side panel share the conversation for one signed-in teacher, class and browser tab. A teacher can keep two class dashboards open and choose which one receives a resource.

## What a teacher can do

For an ordinary teaching website, click the extension on the tab, pair the Lulia class and choose **Work on this tab**. The teacher can ask, for example, “Open the fraction unit and create a practice activity called Fraction Models.” Lulia plans against the visible controls, navigates on the same site, stages supported form fields and shows the proposed submission. It records the site’s confirmation or an uncertain outcome. The teacher can revisit the result in **Practice history**. Explicit site restrictions limit the applicable controls and hosted providers can use a different workflow. A site’s published rules and its support for browser controls can change.

| Teacher request | What happens |
| --- | --- |
| “Find a YouTube video on the water cycle and make a worksheet for it.” | Choose the Lulia class in the dashboard or the side panel. The saved class grade drives the search and the worksheet. Create saves the native worksheet, source video and grading key. The teacher can reopen it and grade completed work. |
| “Use my IXL results to make a ten-minute fraction warm-up for Friday and prepare it for Classroom.” | The teacher imports an official CSV or enters totals. Lulia previews the skill, covered learners, target and dates. On confirmation, Lulia creates the worksheet and prepares a private Classroom draft. The teacher checks the recipients, student copy and due date before publishing. |
| “Find the fraction comparison passage in my Moodle course, make an exit ticket and add it to Next Week.” | The teacher attaches the course tab. The extension searches visible resource links or a supported site search form and offers choices when needed. The teacher reviews the passage. Lulia passes it to Create and stages a class planning note in Next Week. |
| “What should I do with these Quill results?” | Lulia can suggest practice based on the recorded class coverage, link to relevant provider guidance and offer a warm-up or extension. The teacher can dismiss the suggestion, use it now, or save the reviewed fact to Today. |
| “What practice should I give this student in IXL or Quill?” | Choose the student in the Lulia roster and match their export entry, or review the provider diagnostic. For an export, Lulia compares scored items with the teacher’s target and explains its first choice. Save the selected skill and its IXL permanent ID or Quill pack title. The saved plan offers provider instructions beside the teaching tab and a follow-up material in Create. The teacher applies it in the hosted provider and can mark it as applied in Lulia. |
| “Assign this activity on the attached teaching site, then make an exit ticket.” | On a supported individual assignment form, choose the learner and activity in Chrome. Confirm the preview. The extension submits the form and checks the new assignment list. Lulia can continue with the verified activity. An uncertain result leaves the task waiting for evidence. |
| “How could I use my teaching tools more effectively?” | Turn on practice history for the class. After Lulia-assisted work on two separate days in the past month, Lulia can suggest a concrete next step, such as reviewing Quill diagnostic recommendations after repeated class-report reviews. |

An attached site must permit the requested operation. The extension supports visible instructional links, same-origin GET search forms and their recognized teaching filters. For assignments it recognizes a native same-origin POST form with one labeled student selector, one activity selector and one Assign or Suggest button. Verification requires a matching assignment table before submission and on the resulting page. The teacher can review the provider directly if Lulia cannot verify the result. Classroom publication uses the authenticated Google connector.

## Build a class growth report from exports

1. On the attached IXL tab, choose the Lulia class and click **Import IXL Score Grid**. The paired Lulia tab opens **Choose IXL CSV** for that class. A teacher can also open **Classes → their class → Reports → IXL → Import IXL Score Grid**, or ask “Use my IXL Score Grid and MAP scores to make a growth plan for each student.” The import button works without a model call.
2. In IXL Analytics, open **Scores → Score Grid**, choose the class, subject, skill grade and reporting period, then export the CSV beside the report title. Select it once in Lulia. If the file lacks a grade or date column, the teacher identifies the scope used to export it. [IXL export guide](https://www.ixl.com/userguides/us/IXLUserGuide.pdf)
3. Optionally select a MAP Growth CSV with an overall RIT score. For an NWEA ZIP, extract `ComboStudentAssessment.csv` or `AssessmentResults.csv` first. Choose the relevant subject, test and term. A file with only student IDs can require manual matching. [NWEA data exports](https://teach.mapnwea.org/assist/help_map/Content/Data/AboutExportingTestResultData.htm)
4. Review the roster matches, adjust individual goals and save once. Lulia shows which learners have scores, class skill counts, suggested practice groups and who needs more evidence. Each matched RIT is displayed as a separate benchmark. Individual targets start from recorded IXL skill performance. The teacher can reopen or print the saved report and request a follow-up worksheet from class counts for skills with at least five scored learners.
5. After saving, use **Open report** in the extension, **Reports → IXL** in the class folder, or **Library → Imported reports**. All three open the same reviewed report.
6. When reviewing a later Score Grid, choose an earlier report for the same class, subject and skill grade. Lulia checks each learner’s original skill against its new score, even if a different skill now needs practice. The comparison shows the earlier target, dates, coverage and suggested next practice. Learners with missing or ambiguous scores stay visible.

For an individual IXL or Quill goal, save a reviewed scored item in **Review student practice**. A Quill activity uses its scored date. For an undated IXL grid, enter the export period to establish a baseline. In **Practice history**, choose **Compare a later export**, match the learner, and confirm the follow-up. Identical period ends and partially overlapping windows cannot establish a later result. Cumulative exports can share the same start. An older plan or diagnostic without a starting score needs a dated export before it can show change.

## Data and site access

School suitability is checked at two stages. The extension checks the address against bundled blocked domains, domain suffixes and routes before inspecting the attached document. An unfamiliar ordinary page gets a bounded local check using its visible instructional text, media indicators, publisher labels and the selected class grade. Inappropriate material stops the task. Ambiguous material opens a teacher review. The decision belongs to the current source and class. A teacher cannot approve a hard block.

The YouTube worksheet flow assesses each public candidate’s full video for age suitability, including videos found in the public catalog. Teacher- and class-private catalog entries use a teacher preview to keep private footage out of external media analysis. A clear public match can go straight to worksheet creation. When suitability is uncertain and there is enough teaching evidence, Lulia shows the specific video, class grade and a preview link. Only the teacher’s approval for that request can start generation. The preview expires after ten minutes. Rejecting or leaving it creates no worksheet or Create thread.

YouTube worksheet discovery first looks for a grade-matched video with actual captions in the class-accessible Video Library. Live discovery uses OpenAI web search citations, verifies video titles through YouTube’s public oEmbed endpoint, then sends the public video as media input to Gemini. The worksheet writer receives time-stamped observations from up to the first 12 minutes. Discovery sends the instructional topic and grade. The extension does not need the teacher’s YouTube account or viewing history. An unavailable video, missing grade or insufficient teaching evidence leaves the teacher free to retry without saving a generic worksheet. Live search uses the existing OpenAI and Gemini service keys. [Google video understanding](https://ai.google.dev/gemini-api/docs/video-understanding)

IXL and Quill use a teacher-generated export or entered totals. Quill CSV export requires an eligible Premium account. The review parses the file locally. A class aggregate with at least five learners can reach the model after review. The aggregate identifies the source, skill, target, date range and learners below target among those with a recorded score. Missing results are excluded. A limited export alone cannot establish whether a teacher uses a provider feature. [IXL terms](https://www.ixl.com/termsofservice) · [IXL export help](https://www.ixl.com/help-center/article/2441328/how_do_i_export_my_students__scores) · [Quill terms](https://www.quill.org/tos) · [Quill export help](https://support.quill.org/en/articles/1049942-how-do-i-use-the-data-export-feature-quill-premium)

The teacher matches a report item to a skill in the pilot catalog before sharing class counts. For an individual plan the teacher can also enter a public instructional goal, such as “Solve quadratic equations by factoring.” The exact IXL skill ID or Quill activity title stays available to the teacher when they apply that plan.

IXL’s standard terms expressly restrict agents acting on a user’s instructions. Quill restricts extensions that scrape or copy service data. On Quill, a teacher can ask Lulia to open My Diagnostics or Assign Activities in the attached tab. The extension uses fixed Quill page addresses for these commands. The teacher reviews the report and submits the assignment in Quill. On either provider, the panel shows the saved practice reference and the teacher can record applying it. [IXL terms §1](https://www.ixl.com/tos) · [Quill terms §9](https://www.quill.org/tos)

Individual plans are saved to the authenticated class with the roster recipient and instructional reference. Raw export rows stay on the device. Model context for a named student uses a roster token, provider, instructional goal, evidence source and plan status. Optional usage history records the days and kinds of work the teacher does through Lulia. A verified assignment on another teaching site contributes its hostname. Turning this preference off clears these observations and preserves plans the teacher expressly saved.

The dashboard owns the session and uses the shared server-side OpenAI client. The extension requires a toolbar gesture to attach the tab. It keeps tab and class bindings in Chrome session storage. The conversation, page candidates and unshared preview are transient. The local report fixture uses an expiring, single-use document reference. Sign-in returns to a recognized Lulia destination. Switching accounts or classes closes the previous bridge. A material receipt allows the teacher to return to Create or resume a Classroom handoff after Google authorization.

On ordinary sites Lulia inspects visible notices and up to two discoverable public same-origin policy links. It recognizes explicit automated-access and submission restrictions. Unlinked policies, contract-specific terms and complex wording can escape this check. Navigation stays on the attached origin. Chrome revokes its temporary access on a change of origin. [Chrome activeTab permission](https://developer.chrome.com/docs/extensions/develop/concepts/activeTab)

While Lulia works, the page shows **Lulia is working here** with a Stop control. Navigation and searches can proceed between pages. A submission shows a local preview with its selected fields. A new matching success notice can verify the change. A missing receipt leaves the outcome uncertain. If saving the receipt fails, the paired dashboard can retry after a reload without submitting the form again.

## Run locally

1. Apply the API migrations through `0036_browser_pilot_accounts` and configure the existing OpenAI integration. Set `LULIA_BROWSER_ASSISTANT_ENABLED=1` and `LULIA_REPORT_SHARE_EXTENSION_IDS=amkphjjhladbnifgbibnckafibhohaln` on the local API. For class reports and individual practice, set `LULIA_REPORT_SHARE_PROVIDERS=ixl,quill` and `LULIA_REPORT_SHARE_MODES=ixl:lessons,ixl:growth,quill:lessons,quill:growth`. Restart the API.
2. Load `extension/` unpacked in Chrome and pin Lulia. Open a signed-in localhost dashboard and select a class. On an authorized teaching site, click the toolbar icon, select the matching class in the panel and give Lulia a command.
3. To exercise Classroom, enable the existing Google Classroom integration and link a teacher-owned course containing only test recipients. The teacher can inspect or edit the private Google draft and refresh its preview. A stale or uncertain publication is reconciled against Google before another attempt.

Run `node --test dashboard/tests/*.test.mjs extension/tests/*.test.mjs` and the API suite against a migrated test database. The [extension README](../extension/README.md) covers the Chrome toolbar smoke and store packaging. The dashboard pilot smoke is `dashboard/scripts/smoke-browser-task.mjs`. It drives a running Next dashboard, intercepts Lulia API requests with fictional responses and supports an isolated Moodle course for the resource workflow. Set `SMOKE_SCENARIO=practice` to submit to a local assignment form and continue to Create from its verified result. Run `dashboard/scripts/smoke-student-practice.mjs` for the individual IXL and Quill workflows.

## Teacher workflow in 0.7.0

Open the extension on the teaching tab and choose a Lulia class. The panel describes that site's supported workflow. On an ordinary site, **Work on this tab** checks available controls. The current action, a pending review and Stop appear before earlier messages. Lulia distinguishes a site-confirmed change, a completed read and a change whose outcome is uncertain.

For an individual IXL or Quill goal, save the scored baseline and target. With a later export, choose the same learner and item to review the score change and suggested practice. A class IXL comparison uses the learners’ prior goals even when the new report recommends a different skill. Missing scores stay visible. Older plans without a scored baseline need a new baseline before Lulia can calculate growth.

If a video needs review, skipping it opens **Find another video** for the same topic and selected class. Open the resulting native worksheet’s teacher answer key to see the evidence for each question. A timed observation links to that moment. An untimed transcript shows the supporting passage. The teacher can review the worksheet and use the existing scan-and-grade workflow.

## Measure the credit allowance

The signed-in pilot teacher can open **Work with a site → My browser task costs and credits**, or visit **Billing & Credits**. Choose the command's start month and refresh after a worksheet finishes. Each task shows its metered provider cost, any matched billed amount, net credits used and the credits its completed materials would use at current rates. The monthly summary shows average material credits per active testing day.

Open **Admin → Costs → Browser task pilot** and select the month when the commands started (UTC). One teacher command has one task ID across planning, page actions, video changes, retries and background worksheet generation. A queued worksheet counts as generating until the saved artifact is ready. An unanswered clarification appears as needing input. Failed, stopped and uncertain attempts keep their recorded spend.

| Report field | How to use it |
| --- | --- |
| Metered USD | Automatically prices recorded input, cached input, output and supported tool usage at configured provider rates. Missing usage or an unknown rate leaves the task’s total blank. The CSV also shows the known portion. [OpenAI rates](https://developers.openai.com/api/docs/pricing/) · [Gemini rates](https://ai.google.dev/gemini-api/docs/pricing) |
| Billed USD | Download provider calls, enter amounts attributable to those calls from billing records in `billed_usd` with a `billing_reference`, and upload the JSON. A task shows a billed total when every recorded call has a matched charge. If a provider gives only an aggregate invoice, leave the individual charges unmatched. |
| Metered spend across all attempts per completion | Total metered provider spend for the monthly cohort divided by the number of completed commands. This includes the cost of unsuccessful attempts. The average billed figure uses completed commands only. |
| Credits | Net wallet credits include assignment charges and their refunds. Projected credits apply Lulia’s current material and accommodation rates to completed materials, including when wallet enforcement is off. Enter a trial allowance to see how many pilot teachers would exceed it using these browser workflows. |

The per-task CSV includes workflow, outcome, usage and costs. The provider-call export adds model, token counts and billing identifiers. Both reports omit commands, page text, student identities and worksheet content. Subscription prices, credit grants and wallet enforcement are configured separately.

Original worksheet receipts retain status, template and accommodation count so a later edit or deletion preserves the historical totals. An analysis-only command can incur provider costs while consuming zero material-generation credits. A quota rejection that occurred before contacting the provider has zero model cost.

## Version 0.7.0 verification (November 26, 2026)

Chrome and Edge exercised the ordinary-site workflow through a confirmed native submission and matched its saved receipt to the command ID. They also exercised the page warning and blocking flows. Chrome exercised two-export IXL and Quill comparisons and the grade-specific video replacement flow through a timed answer-key reference. The admin workflow exercised allowance simulation, CSV download and reconciliation of fictional provider charges. These browser checks used a locally compiled dashboard and synthetic classes and responses.

## Verified locally on November 25, 2026

- Live searches for fictional grade 3 and grade 7 classes selected different water-cycle videos. The third-grade worksheet had ten questions and ten keyed answers. A test submission earned 20/20 and stayed pending teacher review. Independent Chrome and Edge checks used fixture responses to exercise the class picker, single command, saved worksheet, video link and grading link.
The class-report browser check is `dashboard/scripts/smoke-class-growth.mjs`. It uses a disposable loopback API with the IXL growth and lessons pilot modes, a synthetic Math Pilot class and seven fictional roster entries. The script verifies the fixture identity before any writes. Set `SMOKE_DASHBOARD_URL`, `SMOKE_API_URL` and a local fixture teacher token in `SMOKE_TOKEN`. Report persistence uses the running API. The command and material endpoints use deterministic responses in this browser check.

- Chrome imported an IXL Score Grid and a MAP assessment for seven fictional students. Six had IXL scores and two had matched RITs. A changed starting skill kept its actual SmartScore. One save persisted the reviewed report, including the edited goal. Chrome reopened and printed the report, started a follow-up worksheet and opened an empty import for a second command. The unpacked extension also opened the importer from a simulated IXL tab.
- With live OpenAI planning, one command in the unpacked Chrome side panel opened a fictional teaching site’s activity library, staged an activity titled *Fraction strips*, submitted the native form once after teacher confirmation, and read the site’s success notice after the redirect. The local API persisted the outcome in PostgreSQL. Separate Chrome runs checked Stop during a pending decision, reattachment, and a published automation restriction that blocked access before any model page step.

- Chrome ran the individual IXL and Quill review workflows with fictional exports and diagnostics on the production dashboard build. The teacher could save a roster-linked plan, reopen it, confirm applying it and make follow-up material. The hosted provider side-panel steps were tested against local content. These checks did not access a live teacher account.
- Chrome submitted one assignment to a local HTTP teaching site, followed its redirect, read the newly assigned student and activity, and passed the verified instructional target to the paired dashboard. Create opened the matching follow-up worksheet using deterministic generation responses. A missing receipt left the assignment uncertain. Attempts to confirm an outdated preview or repeat the same submission produced no second write.
- Three live OpenAI planning checks with fictional inputs opened a student review for IXL, used a saved Quill sentence-combining goal for a worksheet, and proposed the site assignment followed by an exit ticket.

- Chrome 157 ran the dashboard report workflows with fictional IXL and Quill CSVs. It confirmed 4 of 5 scored learners below target for IXL and 3 of 5 for Quill. The IXL review excluded two ambiguous entries. The browser requests contained neither the fictional learners’ names nor the local filenames.
- The production dashboard and extension ran against a genuine Moodle 4.5.16+ course with a fictional teacher. The teacher attached the course, issued the command, reviewed the Page passage, opened the exit ticket in Create and checked the source note in Next Week. The dashboard smoke supplied deterministic planner, generation and Google responses. The Classroom flow created one private draft and published through the simulated service only after confirmation.
- Two separate live OpenAI calls used fictional inputs. One planned a worksheet and Classroom handoff from class totals. The other used a reviewed passage and preserved the requested exit ticket, Next Week note, Classroom course, due date and time. Backend tests checked the assignment writer’s actual input and the handling of repeated and interrupted requests.
- The migrated API suite passed 1,023 tests with 29 skipped, and all 167 dashboard and extension tests passed. The compiled Linux standalone dashboard served the browser workflows. The class growth report and teaching-site result migrations passed a downgrade and upgrade on disposable databases.

## Before a public release

For the account pilot, the release sets `LULIA_BROWSER_ASSISTANT_ENABLED=pilot` and registers the unpacked pilot ID and the assigned Chrome Web Store ID in `infra/terraform/report_share.json`. The operator checks the running IDs against the list shipped with the release. The default-off database flag admits an individual teacher through an explicit override. After the Deploy workflow passes, use the deployed commit and the teacher’s exact existing sign-in email:

```powershell
python scripts/browser_pilot_account.py enable --email <teacher-email> --ecs --release <full-main-commit>
python scripts/browser_pilot_account.py status --email <teacher-email> --ecs --release <full-main-commit>
```

The operator needs the `lulia` AWS profile and boto3. The receipt confirms effective access for the account, a matching extension ID, closed public discovery and the number of other enrolled accounts. The same command with `disable` revokes the grant. If a task started but returned no receipt, use `status` to verify the outcome.

For a designated Store reviewer with a separate synthetic class, use the same enable command with the reviewer as the target and `--with-enrolled-account-sha256 <teacher-email-digest>`. The digest is the SHA-256 of the trimmed, lowercased sign-in email. The teacher must be active and already enrolled, and the operator rejects a third enrollment. To restore a revoked teacher grant while the reviewer is enrolled, reverse the two accounts. Use `disable` on the reviewer when its access should end.

Use real teacher exports from the supported IXL and Quill report views with identifying data removed. Check headings, sparse cells, denominators and review wording. Use a teacher-controlled test Classroom to verify the OAuth return, private draft, destination, preview, explicit publication, remote receipt and retry.

Have five teachers try both workflows independently. Record which task finished, where help was needed, whether the teaching material matched the source, whether the Classroom recipient preview was clear and which recommendations teachers used or dismissed. Collect timings and outcomes with fictional or de-identified evidence. A store listing and managed Chrome installations also need the assigned extension ID and any district allowlisting.

The Google connector checks the draft immediately before publication and reads it back afterward. An edit made in Classroom during the publish request can still change the item. Lulia reports a mismatch so the teacher can inspect the published work in Classroom.
