# Lulia for Chrome

Teachers can use the same class conversation in Ask Lulia and in a Chrome side panel. Click the Lulia toolbar icon on a teaching resource to attach that tab. In the side panel, choose the signed-in Lulia tab and class for the task. If Lulia is closed, use **Open Lulia**, sign in, select the class, and return to the side panel. Each class choice shows its browser tab number so two windows can run separate tasks.

A teacher can ask Lulia to find instructional material on a permitted site. The extension looks for visible resource links and ordinary same-origin search forms. It opens a single matching resource, or presents choices when several match. Review the suggested passage, select a different passage on the page, or edit it in the panel. Remove private information, check the review box, then choose **Use in this conversation**. The teacher can continue in Lulia to make the material or confirm a Classroom publication.

On IXL or Quill, the panel points to the official teacher export. Import the CSV through **Share a Report** in Lulia. Quill’s CSV export requires Premium. Live DOM reading on those hosts is disabled for the pilot. [IXL terms](https://www.ixl.com/termsofservice) · [Quill terms](https://www.quill.org/tos)

## Browser access and data

The Manifest V3 extension uses `activeTab`, `scripting`, `storage` and `sidePanel`. The toolbar click grants temporary access to the selected page. A sign-in, permission change or cross-origin navigation may require a fresh toolbar click. The extension talks to a registered first-party Lulia dashboard via a Chrome port. The dashboard owns authentication, OpenAI calls and the active task. Browser operations ship with the extension.

Tab attachments and the exact destination (origin, dashboard tab, teacher, class) live in Chrome session storage. The local development report fixture is read directly into its destination when the correct review panel opens. A source-document reference expires after ten minutes and can be claimed once. Student rows, resource passages, and the conversation are never written to extension storage. The only persistent preference is the last trusted Lulia origin.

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
