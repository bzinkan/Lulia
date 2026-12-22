# Optional connections

## Local verification

Apply the repository's Alembic migrations, then run the API and dashboard as usual. For clean-database tests, use `docker-compose.ci.yml`. Frontend tests run with `node --test dashboard/tests/*.test.mjs`.

## Google connections

Use a Drive Google Cloud project and a separate Classroom Google Cloud project. Register a web OAuth client in each and keep both separate from Lulia sign-in. Enable the Drive, Picker, Forms and Docs APIs in the Drive project and the Classroom API in the Classroom project. Two web clients in one project also work: the code needs two different clients, not two projects. Register these callbacks with the respective clients:

- Drive uses `/api/v1/integrations/google/drive/callback` on the API origin.
- Classroom uses `/api/v1/integrations/google/classroom/callback` on the API origin.

Configure the two clients, the encryption key, the Picker project number and restricted key, and the dashboard origins using the entries in `.env.example`. Use the platform's secret store for secrets. Turn on both Google feature flags for the approved pilot. The teacher authorizes each provider under Settings and separately chooses whether to check daily. The Google account can differ from the teacher's Lulia sign-in.

In **Settings → Google**, select the Lulia class under **Choose for class** in the Drive card. Use **Choose from Google Drive** to select files, as many at once as needed. Folders are for opening, not choosing: with the `drive.file` permission Google lets Lulia read only the files a teacher selects, and choosing a folder would give it the folder alone. Google's chooser has a **Shared drives** tab beside the teacher's own Drive and opens as a list, because Google shows Lulia no preview of a file not yet chosen. A folder linked before Phase 72 keeps working: **Select files in this folder** opens it to add its files. Everything chosen is listed under **Chosen for Lulia**, grouped by class, with when it was last checked. A folder includes supported files directly inside it that Lulia already has permission to open. Use **Choose files in this folder** to grant access to additional files. Link subfolders separately. Lulia can read Google Docs, Word files (.docx), the first tab of a Google Sheet or an Excel file (.xlsx), CSVs and PDFs with selectable text. Drive cannot export a Word or Excel file, so Lulia downloads it and reads it itself (`tools/office_reader.py`): a Word file as the text a Google Doc gives, an Excel file as the CSV a Google Sheet gives. Old .doc and .xls files are not offered. Review suggestions in **Next Week** for that class. A compatible pacing spreadsheet also gives you a draft to review in **Curriculum**. Use **Refresh now** after editing a guide or enable **Check daily**.

What Lulia does with a linked file (Phases 74, 77 and 122):

- **A pacing sheet** (a Google Sheet, an Excel file or a CSV) is read with the teacher's own column names (a Unit and a Lesson column are enough; Days, Standards, Objective and Week/Date columns are used when present). Next Week offers **Use my pacing guide**, which makes it the class's pacing map; each week then opens on the lessons the sheet dates for it, or the next untaught ones. When the sheet changes in Drive, Next Week offers **Update from Drive**, keeping lesson progress.
- **A school calendar** (a file named like one, or one listing days off) is read once per version, and a card **Add your school's days off** opens the Calendar's usual review with them. Nothing is saved until the teacher confirms.
- **A lesson-plan Doc, Word file or PDF** is kept, with class-list names hidden, in the class's own knowledge base. When a sheet is made for that class, the passages nearest the Topic shape its vocabulary and examples. The passages go when the file is removed or Drive is disconnected.

Link active Classroom courses to Lulia classes with **Link your courses**: every active course the teacher teaches is listed once, ticked against the Lulia class its name suggests (an existing link first, then a class with the same name, then the grade and subject the name states), or against a **New class** made from the course's name, grade and subject. A course can go to several classes (a homeroom course for every subject) and a class can hold several courses (one per period); one **Save links** sets them all (`PUT /api/v1/integrations/google/classroom/links`). **Linked courses** lists each course with its Lulia class and warns when the grades differ. **Copy class lists** (on the Classroom card, and in each class folder's class list) adds each linked course's students to its Lulia class list: names already there keep their numbers, a retired name comes back on its own number, new names take the next free numbers (99 at most), and nothing is removed. It needs Google's `classroom.rosters.readonly` permission, which Lulia asks for only at that button and keeps beside the draft permission (`roster_requested` on the connection attempt). The names stay in the class list and never reach a model. Coursework due in a linked course shows on the **Calendar** under **Due in Classroom** (Phase 75), and a Create reply names Classroom work already on its topic. When low returned grades come back on a sheet sent from Lulia, the results card names the sheet and its standards and links to the assignment in Classroom. The Classroom draft dialog offers student activity links or a private student PDF where supported. Private PDFs require the same Google account on both connections. Draft publishing stays in Classroom.

Test with pilot coursework and synthetic scores before broadening the Google rollout. Confirm that revoking one connection removes its cached sources and stops future checks while the other connection continues.

## Grading and alerts in Google Classroom

Connect Classroom and Drive with the same Google account, grant class-list access and link your courses. In **Grades → Grade from Classroom**, choose the class and assignment. Lulia can grade Slides assignments shared with **Make a copy for each student**, including copies students started but have not turned in.

### Automatic Slides checks

1. Review **Automatic Slides checks** and select **Agree and continue**. This covers all linked classes on the connected Drive account. Lulia checks every Slides assignment graded through Lulia about once an hour, including assignments graded more than 30 days ago.
2. Choose the students’ copies in Google Drive when prompted. Google grants access to individual files through `drive.file`. If a new copy needs access, open the assignment and choose it. Classroom can still report turn-ins and resubmissions while a copy needs access.
3. Open alerts on **Today** or **Grades**. You can grade just the new work or select **Mark as reviewed** to clear the alert without changing scores. A student may still be editing a copy marked **Answers filled in**.

To clear old reminders, select **×** beside one assignment or **Dismiss all** for the current class. This includes assignments under **more assignments**. If new work arrives during dismissal, Lulia keeps the changed alert visible. Dismissing leaves grades and scheduled checks unchanged.

You can dismiss Google Drive access reminders without granting access. The assignment page still lists the copies you can choose. Lulia can alert you again for a new file or turn-in. When a previously blocked copy first opens, Lulia skips old answers if Google confirms the file was last edited before dismissal. If Google supplies no edit time, Lulia reports a complete copy so you can review it.

For teacher-made Slides, first choose the template the class received, check the proposed answer boxes and save the key. For both kinds of Slides, Lulia checks for typed answers in every graded final answer box. A blank, an untouched prompt, work shown only in the steps, a drawing or typing outside the answer box cannot complete that question. Lulia can flag a new or changed set of answers even when a student skips **Turn in**. Formatting changes alone do not trigger a new answer alert.

The gradebook shows **Answers found** for a matched student with a complete, unsubmitted copy and **Turned in** for a Classroom submission. Both count as work to grade. A teacher’s mark or an existing paper takes precedence. Neither status creates a score.

Automatic Slides checks continue while connected and linked. Unlink a course or disconnect Google in **Settings → Google** to stop direct checks. **Check daily** and quiz alerts have separate controls. Any existing Classroom turn-in alerts can continue while you decide whether to allow direct Slides checks.

### Optional Google Forms quiz alerts

A Form Lulia made is ready to grade. For your own Form, select it in Google Drive and check its key first. The Drive project must have the Forms API enabled. The same `drive.file` permission covers the Form.

Select **Turn on quiz alerts** for the class to check Classroom hourly for 30 days after grading a quiz. This includes the remaining time for quizzes graded in the past 30 days. You can stop or extend checks for a quiz, or turn off quiz alerts for the class.

Select **Check Google Forms directly for this class** to detect new or edited responses even if students skip **Mark as done**. Scheduled Forms checks read only response IDs and submission times. A shared quiz may have responses from several classes. Open the quiz to match names and review responses that Lulia cannot place. Turning off direct Forms checks restores Classroom turn-in alerts for the quiz.

### Feedback on student writing in Google Docs

While `LULIA_WRITING_FEEDBACK` is `pilot`, a Super Admin turns this on for one teacher at a time on the teacher's page in the console. An assignment that gives each student a copy of a Google Doc then shows **Writing** in the list. The Drive project needs the Docs API. `drive.file` covers the Docs a teacher chooses, so nobody is asked for a new permission. Lulia adds comments to a student's Doc and deletes only its own. Nothing is checked on a schedule. Grades K to 8 stay closed until `OPENAI_STUDENT_WORK_KEY` and `OPENAI_STUDENT_WORK_ZDR` are set. See [the plan](WRITING_FEEDBACK_PLAN.md).

### Review and verification

Scheduled checks use no AI and never grade work or send scores. The Slides check keeps one-way comparison keys and status, without storing the copies or answer text. When you choose to grade, Lulia creates drafts for review. You can send approved scores back as draft grades (`courseWork.studentSubmissions.patch`, `draftGrade` only) for assignments created by the same Google project.

For a pilot, use synthetic student work. Verify that a chosen copy opens, the Classroom submission matches the correct roster entry and a real exported copy reads like its template. Fill the last answer without turning in the copy, then confirm the alert and gradebook status after the next check. Confirm that a formatting change alone leaves a reviewed copy quiet. For a quiz, verify the assignment appears, responses arrive and **Open response** opens the right one.

## On the live site

Both clients live in the Google Cloud project `lulia-connections-515800` (school-pilot.net account), next to the sign-in project `lulia-lesson-lab`. Terraform switches on both connections and creates the token encryption key. Provision the OAuth clients in Parameter Store with `python infra/scripts/set_google_connections.py --drive <file> --classroom <file>`.

Feedback on student writing also needs `docs.googleapis.com` in the same project: `gcloud services enable docs.googleapis.com --project lulia-connections-515800`.

Drive Picker uses a dedicated browser key in the Drive OAuth project. Enable `picker.googleapis.com` and create the key with ID `lulia-drive-picker-web`. Limit its API access to Google Picker and its website referrers to `https://lulialessonlab.com/*`, `https://preview.lulialessonlab.com/*` and `https://docs.google.com/*`. Google renders the chooser in that last origin. [Google Picker setup](https://developers.google.com/workspace/drive/picker/guides/web-picker)

After Terraform creates the two Picker SecureString parameters, run `python infra/scripts/set_google_picker.py` with the Google Cloud CLI signed into the integration project, the Lulia AWS profile and the project's GitHub CLI login. It checks the key restrictions, matches the project number to the deployed Drive client, stores and verifies both values, and sets the GitHub Actions variable `DRIVE_PICKER_CONFIGURED`. The next production Deploy attaches the parameter references to the API. Use the same command after rotating the key.

## Saving to Google Drive

Save to Google Docs, Slides and Sheets and Make a Google Form use only the Drive connection's `drive.file` permission. Lulia uploads the Word, PowerPoint or Excel file it already makes and Drive converts it; a Form is built through the Forms API. A Form's drawings are fetched by Google from short-lived links, so they only appear where the files address is public HTTPS (production), never from a local MinIO address. A teacher can connect during export and return to the material, or manage the Drive connection and planning sources in Settings.
