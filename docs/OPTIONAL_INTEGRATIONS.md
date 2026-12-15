# Optional connections

## Local verification

Apply the repository's Alembic migrations, then run the API and dashboard as usual. For clean-database tests, use `docker-compose.ci.yml`. Frontend tests run with `node --test dashboard/tests/*.test.mjs`.

## Google connections

Use a Drive Google Cloud project and a separate Classroom Google Cloud project. Register a web OAuth client in each and keep both separate from Lulia sign-in. Enable the Drive, Picker and Forms APIs in the Drive project and the Classroom API in the Classroom project. Two web clients in one project also work: the code needs two different clients, not two projects. Register these callbacks with the respective clients:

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

## Grading student slides turned in on Classroom

**Grades → Grade from Classroom** (Phase 126) needs both connections with the same Google account and the class-list permission. It finds assignments whose attachment is a Slides file Lulia made, with a copy for each student. Google lets Lulia open a student's copy only after the teacher selects it, so the page opens Google's chooser on exactly the turned-in copies. Each copy is read and graded on its own request, three at a time, and leaving the page only leaves the rest for later. Approved scores go back as draft grades (`courseWork.studentSubmissions.patch`, `draftGrade` only), which Google allows only for assignments the same Google project created.

Slides the teacher made (Phase 143) are listed too, and set up once: the chooser opens on the file the class was given (the coursework's own attachment, often titled "[Template] ..."), Lulia finds the boxes and drafts a key, and the teacher saves it. Their scores cannot be sent back to Classroom, because Google allows it only for coursework the same Google project created.

Google Forms quizzes (Phase 205) are in the same list. A Form Lulia made is read and graded at once. A Form the teacher made is set up once: they choose it in Google's chooser, and Lulia takes its questions and answer key from the Form for the teacher to check. Responses are read with the Forms API under the same `drive.file` permission, so the consent screen does not change; `forms.googleapis.com` must be on in the Drive OAuth project, as it already is for making Forms. Responses are matched by the name students type on the Form. One that fits nobody, or two students, waits for the teacher.

Check with one real Form on the live site: that the assignment is in the list (Classroom decides what address it gives for a Form), that the responses come in, and that **Open response** opens the right one.

Check these with pilot students before relying on it: that a chosen copy opens, that a copy's `userId` is the one in the course's student list, and that a real exported copy reads the same as the file it came from.

## On the live site

Both clients live in the Google Cloud project `lulia-connections-515800` (school-pilot.net account), next to the sign-in project `lulia-lesson-lab`. Terraform switches on both connections and creates the token encryption key. Provision the OAuth clients in Parameter Store with `python infra/scripts/set_google_connections.py --drive <file> --classroom <file>`.

Drive Picker uses a dedicated browser key in the Drive OAuth project. Enable `picker.googleapis.com` and create the key with ID `lulia-drive-picker-web`. Limit its API access to Google Picker and its website referrers to `https://lulialessonlab.com/*`, `https://preview.lulialessonlab.com/*` and `https://docs.google.com/*`. Google renders the chooser in that last origin. [Google Picker setup](https://developers.google.com/workspace/drive/picker/guides/web-picker)

After Terraform creates the two Picker SecureString parameters, run `python infra/scripts/set_google_picker.py` with the Google Cloud CLI signed into the integration project, the Lulia AWS profile and the project's GitHub CLI login. It checks the key restrictions, matches the project number to the deployed Drive client, stores and verifies both values, and sets the GitHub Actions variable `DRIVE_PICKER_CONFIGURED`. The next production Deploy attaches the parameter references to the API. Use the same command after rotating the key.

## Saving to Google Drive

Save to Google Docs, Slides and Sheets and Make a Google Form use only the Drive connection's `drive.file` permission. Lulia uploads the Word, PowerPoint or Excel file it already makes and Drive converts it; a Form is built through the Forms API. A Form's drawings are fetched by Google from short-lived links, so they only appear where the files address is public HTTPS (production), never from a local MinIO address. A teacher can connect during export and return to the material, or manage the Drive connection and planning sources in Settings.
