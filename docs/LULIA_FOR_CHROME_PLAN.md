# Lulia for Chrome — plan (2026-11-25)

Share a Report reads IXL, Quill and BrainPOP results today by having the teacher share a tab: Lulia reads the picture with OCR, and the teacher scrolls to read more rows. Brian asked why Lulia can't read the tab the way the Claude or Codex browser extensions do. A website cannot read another site's tab. An installed extension can, when the teacher clicks it. This plan adds that as a second way in. Screen sharing stays as the path that needs nothing installed.

Brian read this plan on 2026-11-25 and chose to build the IXL Score Grid path, in this repo (`extension/`). It is built as Phase 71; the last section records what is done and what is not.

## What the teacher does

1. Installs **Lulia for Chrome** once, from the Chrome Web Store.
2. Opens the report in its own tab (IXL Score Grid first) and clicks the Lulia icon in Chrome's toolbar.
3. The Lulia tab comes forward with Share a Report open at **Confirm report**: the report, class, dates and how many student rows were read. From there the review screens work as they do now. Nothing is saved until the teacher confirms, and student names never leave the browser.

No scrolling, no OCR, and IXL's rotated student names (the reason the panel tells teachers to use the Skill Score Chart instead) are plain text to an extension.

## How it works

- **Manifest V3, three permissions: `activeTab`, `scripting`, `storage`.** No host permissions. `activeTab` lets the extension read only the tab the teacher clicked it on, at that moment. No background reading, no provider passwords, and the extension makes no network calls of its own.
- **One read, on a known address.** The click reads the page's report title, the filter labels it can see and the table's cell text. It reads only on `ixl.com`, `quill.org` and `brainpop.com` pages; on any other tab it says "Open an IXL, Quill or BrainPOP report first" and reads nothing.
- **The handoff never touches Lulia's server.** The reading waits in the extension's session memory (`chrome.storage.session`: never written to disk, gone when Chrome closes) for at most 10 minutes. The Lulia page asks the extension for it over Chrome's `externally_connectable` channel, which Chrome opens only to Lulia's own address, and Lulia asks only the extension ID it is configured with. There is no `window.postMessage` path for another script to imitate. The reading is handed over once and deleted.
- **The same review code.** The dashboard lays the table out as the same input the OCR path produces and runs it through `reportEvidence.readReportFrame`. Report recognition, the confirm step, counts, duplicate names, grades and the Next Week rules stay one piece of code. A page Lulia does not recognise is refused, as it is today.
- **Privacy holds (decisions 10 and 42).** No student name or score reaches the API or a model. Only the class-level summary the teacher approves continues to Next Week, as now.
- **Off by default.** A setting lists the extension IDs Lulia accepts (`LULIA_REPORT_SHARE_EXTENSION_IDS`). Empty means Share a Report offers screen sharing only. The provider and mode flags still apply to both paths.

## The permission prompt

Chrome's documentation lists no install warning for `activeTab`, `scripting` or `storage`, so the install dialog reads only *Add "Lulia for Chrome"?* with no list of what it can see. Checked on 2026-11-25: Chrome 157's `management.getPermissionWarningsByManifest` returns no warnings for the store copy, and "Read your browsing history" when `tabs` is added as a control. Clicking the icon on a report needs no second prompt.

The Web Store listing still has to say what the extension handles: website content and personally identifiable information (student names), used only to fill the teacher's own review, never sold or sent anywhere. It links to `lulialessonlab.com/privacy`, which gets a short paragraph about the extension.

## Chrome Web Store

- **Fee:** a one-time $5 developer registration. Registering with the Google account that owns the `lulia-lesson-lab` project keeps the publisher as Lulia rather than a personal account. Verifying `lulialessonlab.com` makes it a verified publisher.
- **Review:** Google says most reviews finish within a few days and some take weeks, and 2026 has had longer queues. Narrow permissions help. Every update is reviewed again.
- **Listing:** name, icon, one screenshot, a single-purpose statement, the privacy answers and the privacy link.
- **Start Unlisted:** only people with the link can install it. Brian's own classroom first, then Public.
- **Extension ID:** the store assigns the real ID. The repo pins a development ID (a public key in `manifest.json`) so a local Lulia talks to the unpacked copy; the store's ID goes into production's setting.
- **Edge:** the same package can go to Edge Add-ons later, for free.

## School-managed devices

- Many districts set Chrome to *Block all apps and extensions except those I allow* for staff. That covers school Chromebooks and any Chrome profile signed in with a school Google account. On those, a teacher cannot install Lulia for Chrome, listed or unlisted, until the school's IT adds its ID. Some schools let staff send IT a request from the store page.
- Developer-mode (unpacked) installs are blocked on most managed devices too.
- Lulia sells to individual teachers, so this plan does not depend on IT approval. A teacher on a locked device keeps screen sharing (which some schools also block), and the extension works in a personal Chrome profile or at home.
- Share a Report checks whether the extension answers. When it doesn't, the panel shows screen sharing as it does now. Once the store listing exists, one line there can say the extension is an option, with its link. It never reads as required.

## Which providers come first

1. **IXL Score Grid.** It is the report where OCR struggles most (rotated student names), and Brian's school uses IXL.
2. **IXL's other reports:** Skill Score Chart, Student Score Chart, Trouble Spots. The recognition already exists in `reportEvidence.mjs`.
3. **Quill:** Activity Analysis, Class Summary, Student Results.
4. **BrainPOP:** Assignment Report.

Each provider stays behind its existing rollout flag.

## Risks

- **Provider terms.** IXL, Quill and BrainPOP restrict automated copying (the same check as section 8 of the Share a Report plan). Reading a page's text on the teacher's click is closer to copy and paste than to scraping, but reading text is more plainly "copying" than reading pixels. Check before turning it on for anyone but Brian.
- **Real markup.** IXL's real page needs a teacher login, so the first fixture is modelled on IXL's user guide. The reader reads tables in general (`<table>` and ARIA grids) rather than IXL's class names. Before a pilot, Brian saves a real Score Grid page (Ctrl+S), and its student names are replaced with fake ones before it becomes a test fixture.
- **Long lists.** The first version reads what is in the page. A list split across pages takes one click per page, merged by the existing overlap rules.

## Decisions (Brian, 2026-11-25)

1. **Build it?** Yes, IXL Score Grid first.
2. **Where it lives.** This repo, in `extension/`. The reading's shape is a contract between the extension and `reportEvidence.mjs`, and one test run covers both sides; the store upload is a zip of that folder. Its own repo suits something with its own release and users, like the scan upload helper (decision 37).
3. **When to pay the $5 and submit (Unlisted).** Still open. Not needed to try it: it loads unpacked (see `extension/README.md`).

## What is built (Phase 71)

- The extension loads unpacked in Chrome 157 with its pinned development ID. On the IXL Score Grid fixture (`extension/fixtures/ixl-score-grid.html`, a fictional class) one press of its button showed *IXL Score Grid · Class: Room 12 Math · Date range: Nov 1, 2026 – Nov 21, 2026* at Confirm report, then *6 student rows read*. That held with Share a Report already open and with no Lulia tab open. The press was made through Chrome's DevTools pipe (`Extensions.triggerAction`), not by hand.
- Not done: a real IXL page, a click by hand in Brian's own Chrome, the provider terms check, the store listing and production's extension ID.

Sources: [Chrome Web Store registration](https://developer.chrome.com/docs/webstore/register) · [Web Store review process](https://developer.chrome.com/docs/webstore/review-process) · [Permission warnings](https://developer.chrome.com/docs/extensions/mv2/permission-warnings) · [Allow or block apps and extensions (Google Admin)](https://support.google.com/chrome/a/answer/6177431)
