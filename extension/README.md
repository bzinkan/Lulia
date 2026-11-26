# Lulia for Chrome

The panel keeps the working site and class in view when you switch tabs. Choose **Return** to go back, or **Work on this tab** to change the target. On a new site, click the toolbar icon or use the Lulia shortcut (initially **Alt+Shift+L**, configurable in your browser’s extension shortcuts). You can enable **Label the working tab** to give an ungrouped, unpinned tab a Lulia group. Lulia leaves your existing groups in place.

Teachers can use the same class conversation in Ask Lulia and in a Chrome side panel. Click the Lulia toolbar icon on a teaching resource to attach that tab. If the side panel shows **Load my classes**, select it to open the Lulia dashboard. Sign in if prompted, then return to the side panel and choose your class. The panel reuses its dashboard tab when you load classes again. Pairing and the attached teaching tab belong to the current Chrome window.

On YouTube, choose the class and ask **Find me a video on food webs**. Lulia opens a checked video in the attached YouTube tab and shows its title and watch link in the panel. Choose **Find another** to see a different candidate for this search, **Make a worksheet**, or **Make slides with questions**. A combined request such as **Find a video and make slides** also pauses for your choice. If you move away while Lulia is searching, you can open the watch link yourself. **View full results in Lulia** returns to this class conversation. Saved teaching slides support PowerPoint and, when Drive is enabled, Google Slides export.

For an activity students type into, choose **Student slides for Chromebooks** on a completed worksheet. Lulia opens its worksheet export menu. Pick PowerPoint or Google Slides to get a student copy with the worksheet’s questions and space to type answers. The answer key stays with the teacher.

To make a worksheet, ask **Find a YouTube video on the water cycle and make a worksheet for it.** The grade saved for that class guides video selection and writing. Lulia searches its transcript-backed catalog first. For a live search, it verifies the public video and uses observations from its audio and visuals, up to its first 12 minutes. If the grade check needs your judgment, Lulia asks you to review that video before offering it. The worksheet uses the video you choose. Allow about 3–5 minutes after your choice. The panel shows when generation finishes or fails. You can retry a failed worksheet with the same video. Open the saved worksheet in Create and select **With key**. Each answer shows its supporting transcript passage or video observation. Timed observations link to the moment in YouTube. Lulia can grade returned work for teacher review.

On the NextGen OptionC teacher dashboard, attach the tab and ask **Put the sixth-grade decimal assignment grades in**. Lulia finds the approved work, navigates toward the assignment and shows the existing and proposed scores. Choose the matching section if the names differ between Lulia and OptionC. With live pilot access, you can approve the batch once. Lulia checks the saved scores and records the result under **Classes → Grades → Teaching site results**.

A teacher can ask Lulia to find instructional material on a permitted site. The extension looks for visible resource links and ordinary same-origin search forms. It opens a single matching resource, or presents choices when several match. Review the suggested passage, select a different passage on the page, or edit it in the panel. Remove private information, check the review box, then choose **Use in this conversation**. The teacher can continue in Lulia to make the material or confirm a Classroom publication.

On a site that permits this use, open its individual assignment form, attach the tab and ask Lulia to assign practice. Choose the student and skill or activity in the side panel. Review both names, the site and the destination Lulia class before confirming. Supported forms use a native same-origin POST, two individually labeled single-choice fields, and one Assign or Suggest button. A new provider page showing the selected student, practice and assignment status can verify the write when the original page included a corresponding assignment table. Lulia labels other outcomes unverified. Check the teaching site if an outcome is uncertain. Lulia can use the verified instructional title for follow-up material in the paired class.

On IXL or Quill, bring an official export or a diagnostic you reviewed into Lulia to prepare an individual plan. Quill’s CSV export requires Premium. Attach the matching provider tab and select the same Lulia class. Choose **Show steps in Chrome** in the saved plan to bring the reviewed skill ID or pack title and the teacher instructions into that tab’s Lulia side panel. On Quill, say **Open My Diagnostics** or **Open Assign Activities**, or select either page in the panel. Lulia opens that page in the attached tab without reading student records. The teacher reviews the recipients, assigns the pack in Quill and can record it in Lulia. On IXL, the teacher suggests the skill and confirms it in Lulia. [IXL terms](https://www.ixl.com/tos) · [Quill terms](https://www.quill.org/tos)

## Browser access and data

Choose the class whose students will use the material. Lulia checks the attached address locally before reading its contents. Known blocked domains and routes stop immediately. On an unfamiliar page, a local check uses limited visible text, publisher labels and media indicators to assess the page for that grade. Clearly inappropriate content stops the task. When the evidence is ambiguous, the teacher can review the page and choose whether to continue. Approval applies to that page and class. Navigating to another page or changing class requires a fresh check.

Health, anatomy, prevention and history are eligible classroom topics. The presentation and the students’ grade matter. A middle-school health lesson can proceed when its context is clear. A page containing an image the checker cannot assess can require a teacher preview. YouTube worksheets use a separate review of the specific public video, including its later scenes. A borderline video needs a teacher preview before Lulia creates a worksheet. Skipping it leaves no worksheet or Create thread.

On ordinary teaching sites, choose **Work on this tab** and give Lulia a command. It can move between pages on the attached origin, use available instructional controls and prepare a change. Confirm the preview to submit. You can stop the task while it runs. The side panel reports whether the site confirmed the change. Open **Practice history** in the paired Lulia class to revisit results and recommendations.

The extension checks visible site notices and discoverable public same-origin policy links. An explicit restriction can limit the task to reading or stop automated access. Hosted IXL and Quill open their export and practice-review workflows. The agent can recognize menu, search, grid and arrow icons from common vector shapes. It sends only the matching standard icon to the model. Custom drawings, unlabeled canvases and other controls it cannot identify can require a teacher to take over a step and resume.

The Manifest V3 extension uses `activeTab`, `scripting`, `storage` and `sidePanel`. The toolbar click grants temporary access to the selected page. A sign-in, permission change or cross-origin navigation may require a fresh toolbar click. The extension talks to a registered first-party Lulia dashboard via a Chrome port. The dashboard owns authentication, OpenAI calls and the active task. Browser operations ship with the extension.

Chrome session storage holds the paired Lulia destination (dashboard origin and tab, teacher and class). An ordinary source tab uses a random attachment ID and an origin digest. Page-review decisions and page text stay in memory. A per-task submission marker prevents duplicate practice writes during the browser session. The local development report fixture is read directly into its destination when the correct review panel opens. A source-document reference expires after ten minutes and can be claimed once. The only persistent preference is the last trusted Lulia origin.

## Local development

For a production account pilot, set `LULIA_EXTENSION_DIST` to a new absolute directory and run `node extension/scripts/build-store.mjs --pilot`. Load that directory with **Load unpacked** on Chrome’s Extensions page. The pilot keeps its registered extension ID and connects only to the production dashboard. Sign in to Lulia with the enrolled teaching account, select a class, and click the pinned Lulia icon on the teaching tab. **Work with a site → My browser task costs and credits** opens the teacher’s usage report.

Choose **Work on this tab**, select a class and type a command. The panel shows the attached site, the current step and any decision Lulia needs. **Show activity** reveals completed steps. **Pause** lets you inspect or use the site yourself. **Resume** checks the current page before continuing. Switching tabs pauses the attached-site agent.

On a supported assignment form, review the class and material before Lulia enters them. Lulia checks the site's saved assignment list. If it cannot confirm the change, open the assignment list and choose **Check saved assignment**. For OptionC, review the old and proposed grades together. Resuming a batch reloads the gradebook and calls out scores changed since Lulia's last verification. **View full results in Lulia** opens the receipt for the class.

To check a growth plan, select the class and review a later export for the learner and the same scored item. For an IXL class report, Lulia can also compare the previous class goals with the newly matched scores. For a proposed video, **Find another video** keeps the same class and topic. Open the saved worksheet’s teacher key to see the evidence for each question.

1. Set `LULIA_REPORT_SHARE_EXTENSION_IDS=amkphjjhladbnifgbibnckafibhohaln` and `LULIA_BROWSER_ASSISTANT_ENABLED=1` for the local API. Restart the API.
2. In Chrome open **Extensions**, enable **Developer mode**, and load this folder as an unpacked extension. Pin Lulia to the toolbar.
3. Sign in to the local dashboard on localhost and select a class. For first-time local pairing, open the localhost dashboard before choosing **Load my classes** in the extension. The store package connects only to the production web app.
4. Click Lulia on a teaching resource to open the side panel. A development copy also accepts a locally served fictional report such as `extension/fixtures/ixl-score-grid.html`. Open its report review by choosing **Open fictional report for review**.

## Verification and packaging

Run the Node suites from the repository root:

```
node --test extension/tests/*.test.mjs dashboard/tests/extensionReading.test.mjs
```

With Playwright installed and a Chrome build supporting `Extensions.triggerAction`, run `node extension/scripts/smoke-browser.mjs`. Set `CHROME_BINARY` if Playwright should use an existing Chrome executable. The test uses a fresh profile, a local dashboard harness, a local teaching site, and two class tabs. It exercises the native toolbar action and the packaged side-panel document. Set the process's temporary folder to the designated development output directory.

To exercise the same workflow on genuine Moodle, use a disposable, installed local Moodle site with its own database named `moodle`, hosted at `127.0.0.1`. Set `MOODLE_TEST_ROOT` to the installed site directory and `MOODLE_TEST_PASSWORD` to a temporary test password. Run `php extension/scripts/seed-moodle-course.php` once. It creates an editing teacher and a course with one fictional teaching passage and prints the course URL. Set `MOODLE_COURSE_URL` to that URL and rerun the Chrome smoke with the same test password. The extension uses its ordinary resource controls on this course.

`node extension/scripts/build-store.mjs` builds a store package in `extension/dist`, excluding the development key, localhost access, fixtures, and tests. Set `LULIA_EXTENSION_DIST` to a new or empty absolute directory to build outside the source tree. Zip the directory's contents for the store and configure the assigned extension ID in the Lulia rollout settings.
