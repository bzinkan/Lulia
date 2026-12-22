# Brian’s solo launch checklist

Run these checks on **your own account on the live site** after each authorized release. Keep a separate copy for each release. Record the release, deployed commit, date and result. If a check fails, note the screen and expected result before continuing with the next release.

For the first release, confirm the deployed API and dashboard are both on `64758d257a5208de3bfe7c964d1cec98205e5405` and that the nationwide load was checked. For the second, record the deployed main commit. See the [two release steps](AWS_DEPLOYMENT_PLAN.md#two-releases-for-the-nationwide-launch).

Use private test classes and fictional papers for new work. Leave real students, grades, assignments and class posts untouched. Use an unused week for plan changes. Keep the example library and four deferred exports off.

## After PR 230 and again after PR 229

- [ ] **Sign in** with your usual account and refresh Today. Your name and classes still appear.
- [ ] **Existing data** — open an older Library item, a saved plan and Grades. The files, dates and recorded grades match your previous work.
- [ ] **Ohio** — open Curriculum → Ohio Standards for an existing class and an older assignment. The list opens, a familiar taught mark remains and the assignment retains its saved code.
- [ ] **K–5** — in a grade 2 math test class, open Curriculum → Ohio Standards and select Louisiana from **State**. Search for `2.OA.B.2`. Its description and the Louisiana source status appear.
- [ ] **Grades 6–8** — in a grade 6 science test class, select Tennessee in the Standards tab. Search for `6.LS4.1`. The science objective and Tennessee source status appear.
- [ ] **High school** — in a grade 10 ELA test class, select New York in the Standards tab. The ELA list shows readable codes and descriptions for the class, including any applicable grade band.
- [ ] **Reference pages** — in a grade 10 science test class, switch to Connecticut, pin two references across searches and copy them. The page links stay together and no code becomes selected or taught. In a Connecticut home-state test class, **Open My Standards** opens uploads for that same class.
- [ ] **National fallback** — switch the grade 10 ELA test class to Kentucky. The national label stays visible and state guidance points to the grades 9–10 section on PDF page 291.
- [ ] **Return to Ohio** — choose **Back to Ohio** in each test class and refresh. The lists return to Ohio and your original selections and taught marks remain intact.
- [ ] **Create** — make a short practice sheet in a test class and reopen it from Library. The student copy has writing space and the private key matches the questions.
- [ ] **Next Week** — open **Week Plan**, choose an unused week and preview a plan. The dates and class are correct and nothing replaces an existing plan without your approval.
- [ ] **Scan** — use Grades → **Scan & Grade** to upload a fictional completed copy. You can check the match and suggested score before approval. Nothing goes to a gradebook automatically.
- [ ] **Google** — use **Save to Google Docs** on the student sheet with your connected Drive. The private copy opens with the same questions and no key. Nothing posts to Classroom.
- [ ] **Session** — sign out and sign back in. The test sheet is still available and the original Ohio class is unchanged.

Use the State selector in Curriculum to compare lists without changing your account’s home state. The initial imports should say **Not yet checked**. A genuinely reviewed replacement can show its edition. You do not need to do any spot checks to finish this checklist.

## Also after PR 229

- [ ] **Homepage** — open a sample lesson while signed out, enlarge a page and switch between student and teacher copies. The preview opens without creating work in your account.
- [ ] **Appearance** — open the test worksheet on a narrow screen, try full screen, zoom, grayscale and print preview. Text, figures and writing space remain readable.
- [ ] **Visual edit** — on a sheet with multiple visuals, step through editable questions with the arrow buttons. The preview follows the number and the outline disappears in print. Preview one change. Use **Change selection**, browse a different question and choose **Return to preview**. The original proposal and reviewed copies return. In Compare, try **Actual size**, **Find question** and **Grayscale**. Both panes show the same question. Save a copy and check that colors, other questions and the key stay intact.
- [ ] **Preferences** — remember a setting in a test class, override it once and reopen Create. The remembered value returns for that class alone.
- [ ] **Complete lesson** — in grade 2 math, ask Create for “A complete one-day lesson on making ten with a ten-frame worksheet, teaching slides and an exit ticket.” Choose **Preview lesson**. The editable outline fits grade 2 and generation waits for approval.
- [ ] **Build** — check the dates and selected materials, choose a support copy and click **Approve & build** once. The lesson finishes with the requested materials, consistent quantities and no classroom post.
- [ ] **Student and teacher files** — open **Class files · ZIP** and **Private teacher kit · ZIP**. The student files contain no key, the teacher kit includes answers and the support copy retains the layout.
- [ ] **Review and usage** — check the generated sheet’s review result and the owner usage view. The sheet shows its check status. In **Admin → Costs**, the monthly view distinguishes estimated usage from unmeasured calls.
- [ ] **Follow-up** — use **Plan tomorrow from these results** on an eligible assessment in Grades. Approved paper counts and a 12-minute review appear. Close the preview and verify Week Plan is unchanged.
- [ ] **Deferred features** — open the export menu of a completed quiz. Canvas, Schoology, Moodle and Teams are absent. Your saved Library still opens and Create works with the shared example library disabled.

## Record the result

| Release | Live commit | CI result | Brian’s live check date | Passed or issue to reproduce |
| --- | --- | --- | --- | --- |
| PR 230 · standards | | | | |
| PR 229 · Lesson Lab | | | | |
