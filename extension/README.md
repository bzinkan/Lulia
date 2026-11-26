# Lulia for Chrome

Teachers can use the same class conversation in Ask Lulia and in a Chrome side panel. Click the Lulia toolbar icon on a teaching resource to attach that tab. In the side panel, choose the signed-in Lulia tab and class for the task. If Lulia is closed, use **Open Lulia**, sign in, select the class, and return to the side panel. Each class choice shows its browser tab number so two windows can run separate tasks.

A teacher can ask Lulia to find instructional material on a permitted site. The extension looks for visible resource links and ordinary same-origin search forms. It opens a single matching resource, or presents choices when several match. Review the suggested passage, select a different passage on the page, or edit it in the panel. Remove private information, check the review box, then choose **Use in this conversation**. The teacher can continue in Lulia to make the material or confirm a Classroom publication.

On a site that permits this use, open its individual assignment form, attach the tab and ask Lulia to assign practice. Choose the student and skill or activity in the side panel. Review both names, the site and the destination Lulia class before confirming. Supported forms use a native same-origin POST, two individually labeled single-choice fields, and one Assign or Suggest button. A new provider page showing the selected student, practice and assignment status can verify the write when the original page included a corresponding assignment table. Lulia labels other outcomes unverified. Check the teaching site if an outcome is uncertain. Lulia can use the verified instructional title for follow-up material in the paired class.

On IXL or Quill, bring an official export or a diagnostic you reviewed into Lulia to prepare an individual plan. Quill’s CSV export requires Premium. Attach the matching provider tab and select the same Lulia class. Choose **Show steps in Chrome** in the saved plan to bring the reviewed skill ID or pack title and the teacher instructions into that tab’s Lulia side panel. The teacher makes the skill suggestion or practice assignment in the provider and can record it in Lulia. [IXL terms](https://www.ixl.com/tos) · [Quill terms](https://www.quill.org/tos)

## Browser access and data

On ordinary teaching sites, choose **Work on this tab** and give Lulia a command. It can move between pages on the attached origin, use available instructional controls and prepare a change. Confirm the preview to submit. You can stop the task while it runs. The side panel reports whether the site confirmed the change. Open **Practice history** in the paired Lulia class to revisit results and recommendations.

The extension checks visible site notices and discoverable public same-origin policy links. An explicit restriction can limit the task to reading or stop automated access. Hosted IXL and Quill open their export and practice-review workflows. Sites using unsupported controls can require a manual step.

The Manifest V3 extension uses `activeTab`, `scripting`, `storage` and `sidePanel`. The toolbar click grants temporary access to the selected page. A sign-in, permission change or cross-origin navigation may require a fresh toolbar click. The extension talks to a registered first-party Lulia dashboard via a Chrome port. The dashboard owns authentication, OpenAI calls and the active task. Browser operations ship with the extension.

Tab attachments and the exact destination (origin, dashboard tab, teacher, class) live in Chrome session storage. An anonymous per-task submission marker prevents duplicate practice writes during the browser session. The local development report fixture is read directly into its destination when the correct review panel opens. A source-document reference expires after ten minutes and can be claimed once. Student rows, resource passages, and the conversation are never written to extension storage. The only persistent preference is the last trusted Lulia origin.

## Local development

1. Set `LULIA_REPORT_SHARE_EXTENSION_IDS=amkphjjhladbnifgbibnckafibhohaln` and `LULIA_BROWSER_ASSISTANT_ENABLED=1` for the local API. Restart the API.
2. In Chrome open **Extensions**, enable **Developer mode**, and load this folder as an unpacked extension. Pin Lulia to the toolbar.
3. Sign in to the local dashboard on localhost and select a class. For first-time local pairing, open the dashboard before using **Open Lulia** in the extension. The store package connects only to the production web app.
4. Click Lulia on a teaching resource to open the side panel. A development copy also accepts a locally served fictional report such as `extension/fixtures/ixl-score-grid.html`. Open its report review by choosing **Open fictional report for review**.

## Verification and packaging

Run the Node suites from the repository root:

```
node --test extension/tests/*.test.mjs dashboard/tests/extensionReading.test.mjs
```

With Playwright installed and a Chrome build supporting `Extensions.triggerAction`, run `node extension/scripts/smoke-browser.mjs`. Set `CHROME_BINARY` if Playwright should use an existing Chrome executable. The test uses a fresh profile, a local dashboard harness, a local teaching site, and two class tabs. It exercises the native toolbar action and the packaged side-panel document. Set the process's temporary folder to the designated development output directory.

To exercise the same workflow on genuine Moodle, use a disposable, installed local Moodle site with its own database named `moodle`, hosted at `127.0.0.1`. Set `MOODLE_TEST_ROOT` to the installed site directory and `MOODLE_TEST_PASSWORD` to a temporary test password. Run `php extension/scripts/seed-moodle-course.php` once. It creates an editing teacher and a course with one fictional teaching passage and prints the course URL. Set `MOODLE_COURSE_URL` to that URL and rerun the Chrome smoke with the same test password. The extension uses its ordinary resource controls on this course.

`node extension/scripts/build-store.mjs` builds a store package in `extension/dist`, excluding the development key, localhost access, fixtures, and tests. Set `LULIA_EXTENSION_DIST` to a new or empty absolute directory to build outside the source tree. Zip the directory's contents for the store and configure the assigned extension ID in the Lulia rollout settings.
