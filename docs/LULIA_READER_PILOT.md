# Lulia Reader pilot

Lulia Reader gives teachers the four actions in the 🟧 Lulia bookmark through a Chrome toolbar icon. Create a dedicated Chrome Web Store item and start with unlisted distribution. Hold public distribution and the dashboard install link until a receipt records both release checks below.

## Build and submit the unlisted item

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

For the automated browser check, use Playwright and a Chromium build that supports the DevTools toolbar action. Run the smoke test against the exact unpacked folder from the build above. It opens a fresh profile and intercepts all vendor and dashboard requests with fictional fixtures. Set the test process's temporary directory to the designated staging drive. The second argument saves a 1280 × 800 Store screenshot.

```powershell
$env:TEMP = $releaseRoot
$env:TMP = $releaseRoot
node extension/scripts/smoke-reader.mjs $package (Join-Path $releaseRoot 'Lulia-Reader-screenshot.png')
```

1. In the publisher's Chrome Web Store Developer Dashboard choose **Add new item** and upload the reader ZIP. Record the assigned item ID and version. Leave the existing side-panel extension on its own item. [Publish an item](https://developer.chrome.com/docs/webstore/publish/)
2. Use the listing text and privacy details below. Supply the reader's 128 × 128 icon and a 1280 × 800 or 640 × 400 screenshot with fictional classroom data. Give the reviewer steps and any necessary test access in the Dashboard's private test instructions. Keep credentials out of the repository. [Store listing requirements](https://developer.chrome.com/docs/webstore/cws-dashboard-listing)
3. For the pilot, use a public GitHub permalink to the reader privacy policy on the exact release commit. Open the link in a signed-out window first and verify it shows the policy, including the link to Lulia's service policy and contact. When the live Lulia privacy page includes the reader disclosure, its address can serve as the listing URL. Match the Store fields to the shipping package, including names, education records and website content. [Reader privacy policy](LULIA_READER_PRIVACY.md) · [Store privacy fields](https://developer.chrome.com/docs/webstore/cws-dashboard-privacy)
4. Choose **Unlisted** and submit for review. Once the unlisted listing is available, use its URL for pilot installation. Anyone with that URL can install the item if their Chrome policy allows it. [Store distribution settings](https://developer.chrome.com/docs/webstore/cws-dashboard-distribution)

## Store listing

**Lulia Reader** lets you use your open IXL, HMH Ed or OptionC page with your Lulia Lesson Lab class. Click the icon on the page you want to use. You can add IXL Score Grid results, bring HMH lesson details and student book page numbers into your calendar, or review grades from an OptionC class gradebook. On an OptionC assignment, paste the list of scores you copied from Lulia and press Fill to put matched scores in empty Points boxes. Check the results and press Save Grades yourself. A Lulia teacher account and access to the school page are required.

**Single purpose.** Bring supported classroom records between the teaching page the teacher selects and the teacher's Lulia class.

**Permissions.** `activeTab` grants temporary access to the tab where the teacher clicks. `scripting` runs the bundled reader there. Its executable code ships in the ZIP. The reader does not use a model.

**Data.** The reader can handle names, assignments, scores, practice details, instructional text and lesson links on the selected page. IXL name matching takes place in the Lulia tab. Confirmed scores and their supporting skill data go to the class gradebook. HMH lesson details and page references can be saved for the class. Lulia may use instructional titles and filtered calendar text to suggest calendar matches. OptionC import sends the grade file to signed-in Lulia for review after the teacher chooses a class, and saves the chosen scores on confirmation. OptionC Fill uses the score list the teacher pastes. An optional spelling check sends names to the Lulia tab and allows the teacher to correct their Lulia roster. The extension has no private storage. Lulia keeps class records and uses browser storage for setup and matching preferences. [Reader privacy policy](LULIA_READER_PRIVACY.md)

## Release checks

Use the unlisted **Store-installed** version on supported pages with a signed-in Lulia teacher account. Use a test class or a class the teacher is authorized to use. Compare the visible result with the source page while it is open. Keep names, scores, URLs containing class or student identifiers and page captures out of the receipt.

| Job | Show it finishes |
| --- | --- |
| Add from IXL | Click the icon on a class's Score Grid. Check the chosen skill, class and matched rows in the preview, confirm the import and verify the column in Lulia. |
| Add from HMH | Start on HMH Ed, complete a multi-lesson read and verify lesson details and standards on the expected Lulia class. Open the Student eBook in its own tab, click there and verify a page reference. |
| Import from OptionC | Click on an OptionC class gradebook. Choose the intended Lulia class, review the assignments and matches, confirm, then verify the result in that gradebook. |
| Fill OptionC | Open the intended assignment. Paste the copied Lulia scores and press Fill. Observe matched empty Points boxes fill, a prefilled box keeps its value and Save Grades stays under teacher control. If a spelling check is offered, confirm a known pair and check only the intended row fills. |

Also record whether the Lulia window opened on the icon click or a follow-up click, and whether a failed handoff gave the teacher a way to retry. A successful transfer requires the expected result on the receiving page.

**Managed-school check.** A teacher whose school profile blocks the bookmark opens the unlisted Store URL in that same profile, installs the extension themselves under the school's normal policy and completes the job they needed. Record the outcome separately from the four functional checks. An unpacked build, a personal profile, an IT installation or a policy exception cannot establish this result. If the school blocks installation, record the observed step and stop there.

**Pilot receipt.** Record the test date, source commit, ZIP SHA-256, Store ID and version, Chrome version, installation source, each job's outcome and the managed-school check. For that check record whether the bookmark was blocked, whether self-install worked and which job finished. Mark each pending or failed check explicitly. Use the signed-in teacher's observation for Fill. Copying scores in Lulia does not establish that they reached OptionC.

## If a check fails

Keep the reader unlisted and the public install link off. For a bad package already distributed, stop sharing its link, tell pilot teachers to disable that version and use their existing routes, then submit a corrected package with a higher version on the same reader item. Repeat the failed checks on the corrected Store build and verify all four jobs before public distribution.

IXL's exported Score Grid supports SmartScores. Questions, time and standards-based unit selection require the reader or bookmark. Teachers can type outgoing OptionC scores from the list in school order. The class calendar or Drive pacing guide supports planning when HMH reading is unavailable. An equivalent HMH import and a working OptionC inbound export are unverified.
