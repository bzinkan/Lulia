# Optional connections and Share a Report

## Local verification

Apply the repository's Alembic migrations, then run the API and dashboard as usual. For clean-database tests, use `docker-compose.ci.yml`. Frontend tests run with `node --test dashboard/tests/*.test.mjs`. The dashboard build stages the OCR worker, engine, and English language data on its own origin.

A verified Google Super Admin can try the fictional sample in Dashboard or Next Week on the live site. Set `LULIA_REPORT_SHARE_SYNTHETIC=1` on a local API to open the sample to all local test accounts. This flow works with both Google connections disabled. You can review lesson suggestions, growth plans, and draft grades. Only class-level evidence approved by the teacher can be staged in Next Week.

## Google connections

Use a Drive Google Cloud project and a separate Classroom Google Cloud project. Register a web OAuth client in each and keep both separate from Lulia sign-in. Enable the Drive, Picker and Forms APIs in the Drive project and the Classroom API in the Classroom project. Two web clients in one project also work: the code needs two different clients, not two projects. Register these callbacks with the respective clients:

- Drive uses `/api/v1/integrations/google/drive/callback` on the API origin.
- Classroom uses `/api/v1/integrations/google/classroom/callback` on the API origin.

Configure the two clients, the encryption key, the Picker project number and restricted key, and the dashboard origins using the entries in `.env.example`. Use the platform's secret store for secrets. Turn on both Google feature flags for the approved pilot. The teacher authorizes each provider under Settings and separately chooses whether to check daily. The Google account can differ from the teacher's Lulia sign-in.

In **Settings → Google**, select the Lulia class under **Choose for class** in the Drive card. Use **Choose from Google Drive** to select files, as many at once as needed. Folders are for opening, not choosing: with the `drive.file` permission Google lets Lulia read only the files a teacher selects, and choosing a folder would give it the folder alone. Google's chooser has a **Shared drives** tab beside the teacher's own Drive and opens as a list, because Google shows Lulia no preview of a file not yet chosen. A folder linked before Phase 72 keeps working: **Select files in this folder** opens it to add its files. Everything chosen is listed under **Chosen for Lulia**, grouped by class, with when it was last checked. A folder includes supported files directly inside it that Lulia already has permission to open. Use **Choose files in this folder** to grant access to additional files. Link subfolders separately. Lulia can read Google Docs, Word files (.docx), the first tab of a Google Sheet or an Excel file (.xlsx), CSVs and PDFs with selectable text. Drive cannot export a Word or Excel file, so Lulia downloads it and reads it itself (`tools/office_reader.py`): a Word file as the text a Google Doc gives, an Excel file as the CSV a Google Sheet gives. Old .doc and .xls files are not offered. Review suggestions in **Next Week** for that class. A compatible pacing spreadsheet also gives you a draft to review in **Curriculum**. Use **Refresh now** after editing a guide or enable **Check daily**.

What Lulia does with a linked file (Phases 74, 77 and 120):

- **A pacing sheet** (a Google Sheet, an Excel file or a CSV) is read with the teacher's own column names (a Unit and a Lesson column are enough; Days, Standards, Objective and Week/Date columns are used when present). Next Week offers **Use my pacing guide**, which makes it the class's pacing map; each week then opens on the lessons the sheet dates for it, or the next untaught ones. When the sheet changes in Drive, Next Week offers **Update from Drive**, keeping lesson progress.
- **A school calendar** (a file named like one, or one listing days off) is read once per version, and a card **Add your school's days off** opens the Calendar's usual review with them. Nothing is saved until the teacher confirms.
- **A lesson-plan Doc, Word file or PDF** is kept, with class-list names hidden, in the class's own knowledge base. When a sheet is made for that class, the passages nearest the Topic shape its vocabulary and examples. The passages go when the file is removed or Drive is disconnected.

Link active Classroom courses to Lulia classes with **Link your courses**: every active course the teacher teaches is listed once, ticked against the Lulia class its name suggests (an existing link first, then a class with the same name, then the grade and subject the name states), or against a **New class** made from the course's name, grade and subject. A course can go to several classes (a homeroom course for every subject) and a class can hold several courses (one per period); one **Save links** sets them all (`PUT /api/v1/integrations/google/classroom/links`). **Linked courses** lists each course with its Lulia class and warns when the grades differ. **Copy class lists** (on the Classroom card, and in each class folder's class list) adds each linked course's students to its Lulia class list: names already there keep their numbers, a retired name comes back on its own number, new names take the next free numbers (99 at most), and nothing is removed. It needs Google's `classroom.rosters.readonly` permission, which Lulia asks for only at that button and keeps beside the draft permission (`roster_requested` on the connection attempt). The names stay in the class list and never reach a model. Coursework due in a linked course shows on the **Calendar** under **Due in Classroom** (Phase 75), and a Create reply names Classroom work already on its topic. When low returned grades come back on a sheet sent from Lulia, the results card names the sheet and its standards and offers **Make a reteach** (Phase 76). The Classroom draft dialog offers student activity links or a private student PDF where supported. Private PDFs require the same Google account on both connections. Draft publishing stays in Classroom.

Test with pilot coursework and synthetic scores before broadening the Google rollout. Confirm that revoking one connection removes its cached sources and stops future checks while the other connection continues.

## Try a live report

The production evaluation covers all signed-in teachers with a selected class. It offers IXL, Quill and BrainPOP in Windows desktop Chrome and Edge using a report tab. The three review modes are **Suggest lessons**, **Draft growth plans** and **Draft grades**.

1. Open the provider report in its own tab. In Lulia, select the matching class and open **Share a Report** from Dashboard or Next Week.
2. Select the provider, start sharing, and choose the report tab in the browser picker. Select **Read visible report**, check the class and dates, then **Confirm report**.
3. To read more students, scroll the report while keeping two previously read rows visible. Select **Stop sharing** before verifying results.
4. Choose a review mode and compare the results with the original report. For a lesson, confirm the instructional skill and class size, then review the counts before adding the suggestion to Next Week. For a growth plan or draft grade, verify the individual entries you want to copy or print.

Use Score Grid where IXL student headers are readable, or use IXL's Skill Score Chart for a selected skill and Student Score Chart for one student's skill results. In Quill, use Diagnostic Class Summary or Student Results for proficiency, and Activity Analysis for numeric scores. In BrainPOP, use the Assignment Report for grades and an explicit skill or question view for instructional suggestions.

To report a problem, record the provider, report title, browser and mode, what you expected, and what Lulia showed. Omit student names and identifiable screenshots. The pilot worksheet also covers optional provider outreach for fictional test accounts and retained fixtures. [Pilot worksheet](REPORT_SHARE_PILOT.md) · [Repair plan and regression evidence](superpowers/plans/2026-11-24-report-evidence-repair.md)

## On the live site

Both clients live in the Google Cloud project `lulia-connections-515800` (school-pilot.net account), next to the sign-in project `lulia-lesson-lab`. Terraform switches on both connections and creates the token encryption key. Provision the OAuth clients in Parameter Store with `python infra/scripts/set_google_connections.py --drive <file> --classroom <file>`.

Drive Picker uses a dedicated browser key in the Drive OAuth project. Enable `picker.googleapis.com` and create the key with ID `lulia-drive-picker-web`. Limit its API access to Google Picker and its website referrers to `https://lulialessonlab.com/*`, `https://preview.lulialessonlab.com/*` and `https://docs.google.com/*`. Google renders the chooser in that last origin. [Google Picker setup](https://developers.google.com/workspace/drive/picker/guides/web-picker)

After Terraform creates the two Picker SecureString parameters, run `python infra/scripts/set_google_picker.py` with the Google Cloud CLI signed into the integration project, the Lulia AWS profile and the project's GitHub CLI login. It checks the key restrictions, matches the project number to the deployed Drive client, stores and verifies both values, and sets the GitHub Actions variable `DRIVE_PICKER_CONFIGURED`. The next production Deploy attaches the parameter references to the API. Use the same command after rotating the key.

## Saving to Google Drive

Save to Google Docs, Slides and Sheets and Make a Google Form use only the Drive connection's `drive.file` permission. Lulia uploads the Word, PowerPoint or Excel file it already makes and Drive converts it; a Form is built through the Forms API. A Form's drawings are fetched by Google from short-lived links, so they only appear where the files address is public HTTPS (production), never from a local MinIO address. A teacher can connect during export and return to the material, or manage the Drive connection and planning sources in Settings.
