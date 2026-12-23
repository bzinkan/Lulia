# Lulia Reader pilot

## Reader 1.7.0 rollout

Keep the [existing Store item](https://chromewebstore.google.com/detail/lulia-reader/mbhfognbencdgpilbniopckpbkcjpfeb) **Unlisted** throughout this release. The menu link, access to the Store link in Lulia, and Chrome Web Store distribution are separate settings. [Teacher setup](LULIA_READER_TEACHERS.md) · [School IT setup](LULIA_READER_IT.md)

1. Run the [classroom cards build and regression checks](READER_CLASSROOM_CARDS.md#verify-the-build) and the practice checks below. Test with and without the menu. Verify PR CI and then push CI on the exact merged main commit.
2. When authorized, run [Deploy from main](AWS_DEPLOYMENT_PLAN.md) with `NEXT_PUBLIC_READER_MENU` off (the initial rollout setting). Verify the database snapshot, migration, rollout, smoke tests and deployed commit. Reader needs no migration. Check the signed-in [direct page](https://lulialessonlab.com/chrome-extension) with no extension and with Reader 1.6. Keep the menu hidden. Preserve the existing Gradebook and Settings shortcuts. Store actions require `LULIA_READER_SCORE_TABLE_MODE=public`. Leave the current API settings and Store distribution unchanged.
3. Verify the live [privacy disclosure](https://lulialessonlab.com/privacy) signed out. Follow the package and submission steps below with approval. Record the actual version offered by the Store after review. A submitted ZIP alone cannot establish an installation.
4. In a clean profile and a profile upgrading from 1.6, verify the **Store-installed** 1.7.0 against the direct page. Test school-managed Chrome separately. Run the checks below, including the real toolbar handoffs using authorized test accounts and fictional records. Keep the menu off until the installed version and checks are verified.
5. After approval and verification, the production build uses `NEXT_PUBLIC_READER_MENU=on` in `dashboard/Dockerfile`. Repeat CI, deploy and verify **Chrome Extension** below **Library** and in the account menu on pages without a sidebar. Check mobile navigation and teachers with no class or period. A runtime setting alone cannot change the built menu. The listing stays **Unlisted**.

## Practice and connection checks for reviewers

Run `node dashboard/scripts/smoke-reader-guide.mjs http://127.0.0.1:3001 <unpacked-1.7> <unpacked-1.6>` against the local production dashboard with Playwright and Chromium. Use the local server’s port. Repeat with `NEXT_PUBLIC_READER_MENU=on` at build time and `READER_TEST_MENU=on` for the test. The test intercepts site traffic, uses fictional teacher sessions and substitutes the unpacked IDs only inside the test browser. It checks sign-in, menu visibility, return to class, touch and keyboard practice, school help, late replies and both versions. The published Store ID still needs a separate live check.

Use a signed-in test teacher on the direct page. No school login or real roster is needed for these examples. Try them before installation, using the keyboard and a narrow screen. Go back, change choices and restart. Confirm that the examples use prepared data without reading tabs or the clipboard, uploading files, calling AI or writing grades.

| Example | Try this |
| --- | --- |
| Video quiz | Switch clips. Verify that the questions and key reflect the choice. |
| Article or PDF | Select a different paragraph, then a different sample page. Check the questions. |
| Textbook lesson | Switch from HMH Ed to another book. Compare the exit ticket to the objective. |
| Import scores | Choose Plant systems quiz and Grade 6 Science. Keep the zero and skip blank and unmatched rows. Change class and check the matches again. |
| Reteach a skill | Set the cutoff to 70%. Check that a score of 70 stays out and missing work stays separate. Switch skills and review the practice. |
| OptionC grades | Try importing several assignments. In the other direction simulate copy and paste, confirm different labels, test unequal points, then select one existing grade. Check that the other grade and flagged row stay unchanged and only the teacher can save in OptionC. |

With the Store link available, open it and return without installing. Check that setup and help remain available. Install the tested item and return. Verify the ready message and pinning instructions, then disable Reader, return and retry. Refresh if necessary. Try the link and IT help on a phone. An unpacked build has a different ID and cannot prove the production connection.

Only the top-level production page sends `{type: 'reader-ready'}` to the Store ID. Only a literal `true` reply confirms readiness. Check the wrong origin, path and frame, extra fields, no response, an older version and late replies. None should mark Reader ready, classify a profile as blocked or consume an outstanding handoff. Confirm that the check leaves no stored result.

## Build and submit the unlisted item

Video access follows `LULIA_CREATE_VIDEO`, independently of the score-table pilot. Test a signed-in and signed-out click, an embedded public player, two clips on one page, a NASA SVS captioned source, a teacher-confirmed search and the notes-only path. Verify one-use transfers, scores and school-site workflows.

Build from the reader source revision you intend to test. Use a fresh directory on the verified Toshiba D: drive for each build. Run the following in PowerShell from the repository root. The final ZIP sits outside the package directory and contains `manifest.json` at its root.

```powershell
$releaseRoot = Join-Path 'D:\Codex\Outputs\LuliaReader' ([guid]::NewGuid().ToString())
$package = Join-Path $releaseRoot 'package'
$zip = Join-Path $releaseRoot 'Lulia-Reader.zip'
New-Item -ItemType Directory -Path $package -ErrorAction Stop | Out-Null
node extension/reader/build.mjs $package
if ($LASTEXITCODE -ne 0) { throw 'Reader build failed' }
Add-Type -AssemblyName System.IO.Compression.FileSystem
[IO.Compression.ZipFile]::CreateFromDirectory($package, $zip)
Get-FileHash -Algorithm SHA256 -LiteralPath $zip
```

For the automated browser check, use Playwright and a Chromium build that supports the DevTools toolbar action. Run the smoke test against the exact unpacked folder from the build above. It opens a fresh profile and intercepts all vendor and dashboard requests with fictional fixtures. Set the test process's temporary directory to the designated staging drive. The second argument saves a 1280 × 800 OptionC screenshot. Set `SCORE_TABLE_SCREENSHOT` to save the score-table screenshot. Run `node dashboard/scripts/smoke-score-table.mjs http://127.0.0.1:3987` with a local dashboard running on that address to exercise the review screen with fictional data.

```powershell
$env:TEMP = $releaseRoot
$env:TMP = $releaseRoot
$env:SCORE_TABLE_SCREENSHOT = Join-Path $releaseRoot 'Lulia-Reader-score-table.png'
node extension/scripts/smoke-reader.mjs $package (Join-Path $releaseRoot 'Lulia-Reader-screenshot.png')
```

1. Once the compatible dashboard is verified and submission is authorized, open **Lulia Reader** (item `mbhfognbencdgpilbniopckpbkcjpfeb`) in the publisher’s Developer Dashboard. Upload the tested 1.7.0 ZIP under **Package**. Record the source commit, ZIP SHA-256, item ID and version. Leave the side-panel extension on its own item. [Update an item](https://developer.chrome.com/docs/webstore/update)
2. Use the listing text and privacy details below. Supply the reader's 128 × 128 icon and a 1280 × 800 or 640 × 400 screenshot with fictional classroom data. Give the reviewer steps and any necessary test access in the Dashboard's private test instructions. Keep credentials out of the repository. [Store listing requirements](https://developer.chrome.com/docs/webstore/cws-dashboard-listing)
3. For the pilot, use a public GitHub permalink to the reader privacy policy on the exact release commit. Open the link in a signed-out window first and verify it shows the policy, including the link to Lulia's service policy and contact. When the live Lulia privacy page includes the reader disclosure, its address can serve as the listing URL. Match the Store fields to the shipping package, including names, education records and website content. [Reader privacy policy](LULIA_READER_PRIVACY.md) · [Store privacy fields](https://developer.chrome.com/docs/webstore/cws-dashboard-privacy)
4. Choose **Unlisted** and submit for review. Once the unlisted listing is available, use its URL for pilot installation. Anyone with that URL can install the item if their Chrome policy allows it. [Store distribution settings](https://developer.chrome.com/docs/webstore/cws-dashboard-distribution)

## Store listing

**Getting started.** Sign in to Lulia Lesson Lab and open the Chrome Extension page to try six examples with fictional data. The page checks locally whether Reader is ready in this Chrome profile when you open it, return to it or ask it to check again. The check sends no account details, page contents or school records and saves no result. Pin the three books and click them on a supported page to begin a real activity.

**Classroom activities.** Make a worksheet, teaching slides or a quiz from a supported video. Review an article, a selection, a PDF or lesson details to create activities. Compare text versions, prepare a lesson or build a study guide. Review scores against a cutoff and make new practice from the skill you choose. Instructional sources you approve can be processed by AI and saved with your teaching materials. Review the source and class in Lulia before creating. Some players need a public video search or your own notes. Reader hands off the title, publisher, format and public video ID when available. Lulia can use search and AI services for video materials.

**Lulia Reader** brings scores from a visible report into your Lulia Lesson Lab class. Click the icon and check the recognized assignment. Choose by name when there are several. Review matches and scores before importing. Open IXL, HMH Ed, or OptionC to use a dedicated workflow. You can add IXL Score Grid results, bring HMH lesson details and student book page numbers into your calendar, or review grades from an OptionC class gradebook. On an OptionC assignment, paste the list of scores you copied from Lulia and review the suggested changes. Existing grades require your individual selection. Check the results and press Save Grades yourself. A Lulia teacher account and access to the school page are required.

**Single purpose.** Bring teacher-selected teaching sources and school records into the teacher’s Lulia class for review and use.

**Permissions.** `activeTab` grants temporary access to the tab where the teacher clicks. `scripting` runs the bundled reader there. `storage` keeps optional column and class matches, temporary picker state and one-use instructional selections. Only the designated Lulia review tab can collect a score-table transfer. The connection check uses existing website messaging and needs no new permissions.

**Data.** The reader can handle names, assignments, scores, practice details, instructional text and lesson links on the selected page. IXL name matching takes place in the Lulia tab. Confirmed scores and their supporting skill data go to the class gradebook. HMH lesson details and page references can be saved for the class. Lulia may use instructional titles and filtered calendar text to suggest calendar matches. OptionC import sends the grade file to signed-in Lulia for review after the teacher chooses a class, and saves the chosen scores on confirmation. OptionC Fill uses the score list the teacher pastes. An optional spelling check sends names to the Lulia tab and allows the teacher to correct their Lulia roster. For a score table, selected names and scores are held in memory during transfer and sent to Lulia for preview when the teacher chooses a class and asks for review. Lulia keeps class records and uses browser storage for setup and matching preferences. [Reader privacy policy](LULIA_READER_PRIVACY.md)

## Release checks

Use the unlisted **Store-installed** version on supported pages with a signed-in Lulia teacher account. Use a test class or a class the teacher is authorized to use. Compare the visible result with the source page while it is open. Keep names, scores, URLs containing class or student identifiers and page captures out of the receipt.

| Job | Show it finishes |
| --- | --- |
| Worksheet and slides | Choose a video in Reader, verify the source and class in Create and make a worksheet. Inspect the key, request the teaching slides and confirm both cite the selected source. Repeat with an embedded clip, a NASA SVS English caption track, a teacher-confirmed public match and a notes-only page. Materials from notes should have no video citation. |
| Read a score table | Check automatic detection among unrelated tables. Confirm the assignment, scale, class and matches, then verify the saved scores. Cover at least three reporting sites beyond IXL, HMH, and OptionC. |
| Add from IXL | Click the icon on a class's Score Grid. Check the chosen skill, class and matched rows in the preview, confirm the import and verify the column in Lulia. |
| Add from HMH | Start on HMH Ed, complete a multi-lesson read and verify lesson details and standards on the expected Lulia class. Open the Student eBook in its own tab, click there and verify a page reference. |
| Import from OptionC | Click on an OptionC class gradebook. Choose the intended Lulia class, review the assignments and matches, confirm, then verify the result in that gradebook. |
| Fill OptionC | Open the intended assignment. Paste the copied Lulia scores and preview changes. Apply one replacement and check another existing grade remains unchanged. Save Grades stays under teacher control. If a spelling check is offered, confirm a known pair and check only the intended row fills. |

Also record whether the Lulia window opened on the icon click or a follow-up click, and whether a failed handoff gave the teacher a way to retry. A successful transfer requires the expected result on the receiving page.

**Managed-school check.** A teacher whose school profile blocks the bookmark opens the unlisted Store URL in that same profile, installs the extension themselves under the school's normal policy and completes the job they needed. Record the outcome separately from the functional checks. An unpacked build, a personal profile, an IT installation or a policy exception cannot establish this result. If the school blocks installation, record the observed step and the file-import outcome. Keep Reader unlisted even if a separate district-approved install succeeds.

**Pilot receipt.** Target six teachers across three districts. Record self-install, district IT approval, and a blocked install with successful file import as separate outcomes. Record time to first import and where teachers got stuck. Record the test date, source commit, ZIP SHA-256, Store ID and version, Chrome version, installation source, each job's outcome and the managed-school check. For that check record whether the bookmark was blocked, whether self-install worked and which job finished. Mark each pending or failed check explicitly. Use the signed-in teacher's observation for Fill. Copying scores in Lulia does not establish that they reached OptionC.

## If a check fails

For a menu or setup problem, keep the menu off or restore its build default to off and redeploy. This hides the new link only. The direct page, existing shortcuts and file imports remain. Roll back the dashboard change if the page itself must be withdrawn. Avoid changing score or source settings for a connection issue.

For a score integrity or privacy defect, pause the affected workflow using the [recovery steps](READER_CLASSROOM_CARDS.md#release-and-recovery). Dashboard rollback does not remove an installed extension. For a faulty package, stop sharing the link, notify pilot teachers to disable that version and submit a corrected higher version on the same unlisted item when authorized. Repeat the installation and workflow checks.

IXL's exported Score Grid supports SmartScores. Questions, time and standards-based unit selection require the reader or bookmark. Teachers can import the original OptionC **All Assignments** Excel export through **Gradebook → Import scores** or type outgoing OptionC scores from the list in school order. The class calendar or Drive pacing guide supports planning when HMH reading is unavailable.
