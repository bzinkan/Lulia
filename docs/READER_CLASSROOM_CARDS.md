# Reader 1.6 release checks

For Reader 1.7.0, follow the [unlisted rollout and connection checks](LULIA_READER_PILOT.md) and use the classroom checks below for regression testing.

The seven classroom menus use the ordered registry in `dashboard/src/lib/readerActions.mjs`. Reader checks a teaching page when the teacher clicks the toolbar icon. A visible player is a discovery result. Source review and generation are separate operations. The production Store ID is `mbhfognbencdgpilbniopckpbkcjpfeb`. Keep the separate browser assistant unchanged.

## Page recognition checks

- Verify the three-book toolbar mark and Reader header match the current dashboard. On a page with a reading and a video, expect **Article** and **Video** at the top. A reading of 1,500 characters or more comes first, except on a video’s own page. A highlight always comes first. On HMH, check the visible lesson, program and eBook actions.
- Every click opens a panel and no click ends in a question mark. Check a page with nothing to read, a visible sign-in box, a Google file, a new tab, a Chrome page, a local file and Lulia itself. Expect Type a topic, Paste a reading, Choose a PDF and Textbook lesson, with none of the page’s words. Where the panel cannot appear, Reader’s own page opens instead. A sign-in box the page never shows must not close a public article.
- On a long article check that sections from the top are checked up to 20,000 characters and 200 paragraphs, that going over is refused in the panel, and that only paragraph numbers and text are sent. Check a page with no marked article and a site whose address starts with `www.`. Lulia refuses a source name with `www.` in it, so Reader leaves it off. The smoke test puts every handoff through Lulia’s own receiving code.
- On OptionC My Classes, expect directions to Gradebook. After **Go**, verify that Reader recognizes a loaded gradebook without asking for columns. Check the selected class, assignment count and review of names and assignments in Lulia. On Assignment Grades only offer filling on an editable form.
- On a non-vendor results report, verify a single clear assignment needs no column choices. Test two assignments, percentages, unknown totals and a partial roster. A directory, an empty report or a sign-in form must never offer a grade transfer. Try replacing the original report before sending.

## Verify the build

Follow the [package commands](LULIA_READER_PILOT.md) with a fresh empty output directory. Use the actual release directory for every smoke test and ZIP that exact directory. Keep the package outside the repository. Check the root manifest, version, three existing permissions, absence of remote code, packaged icons and font licenses. Use synthetic students. Never include school records or private addresses in a screenshot, ticket or log.

- Run `node --test extension/tests/*.test.mjs` and `node --test dashboard/tests/*.test.mjs` with dashboard dependencies installed. Build the dashboard. Run the project CI stack against a clean database including `tests/test_reader_*.py` and `tests/test_create_video*.py`.
- Run `node extension/scripts/smoke-reader.mjs <unpacked-directory>` with Playwright and Chromium. The harness loads the real unpacked extension and opens fictional pages. It checks the teacher gesture, isolated cards, reviewed handoffs, wrong-tab rejection and original school workflows.
- Use the [teacher guide](LULIA_READER_TEACHERS.md) to check all 24 placements in the enabled environment. Exercise the older installed Reader against the new dashboard too. The production dashboard accepts the Store ID. A local unpacked copy has its own ID.
- Check dismissal, keyboard navigation, short windows, narrow screens, 200% zoom, mixed article/video pages, inaccessible viewers, changed source tabs, signed-out return, expired handoffs and changed classes. Review teacher keys separately from student views.

## Acceptance matrix

| Context | Actions | What to verify |
| --- | --- | --- |
| Video | Worksheet, Teaching slides, Quiz | A late fact after minute 12 is available. Check beginning, middle and end, warning override, partial consent, reuse and expiry. |
| Article | Reading check, Worksheet, Teaching slides, Vocabulary | Remove a paragraph. Check evidence, vocabulary and hidden sidebar exclusion. |
| Selection | Explain, Simplify, Create questions, Differentiate | Compare original and draft, numbers and examples. Review each version, objective and layout. |
| PDF | Worksheet, Study guide, Quiz, Teaching slides | Select pages 2 and 5. Confirm page references and a fresh quiz. Check a scan, a locked file and over-limit text. |
| Textbook | Lesson plan, Worksheet, Teaching slides, Exit ticket | Match program and permanent lesson ID. Check manual details, one period, changed ownership, schedule conflicts and approval. |
| Scores | Import scores, Who needs support?, Reteach | Preview without writing. Check zeros, cutoff equality, skipped rows, native IXL scale, changed destination and no student details in practice. |
| School gradebook | Review in Lulia, Fill grades | Check transfer direction, stale class or assignment, row and point changes, locked cells, duplicate names, zero, cancellation and manual save. In Reader 1.4 verify two independent confirmations, class memory after restart, Forget, mismatched totals, individual replacements, unchanged rows and a changed selection aborting the whole apply. Use only fictional students. Verify a teacher save and reload in a permitted practice account before wider rollout. |

On permitted live pages record separately whether Reader detected the player, found a usable source and produced the requested work. Check NASA SVS, NASA pages with other players, PBS and PBS KIDS, a Crash Course page, SciShow Kids, National Geographic, Amoeba Sisters, Khan Academy, TED-Ed and independent creators. Expect publisher-specific restrictions and topic-only routes. No arbitrary third-party URL fetching. Use authorized school accounts to verify IXL, HMH and OptionC. Automated fixtures do not establish live publisher or managed Chrome compatibility.

## Release and recovery

1. Use a draft PR and complete CI. Before any release verify the reviewed commit and passing push CI on the exact merged main commit. Follow [AWS deployment](AWS_DEPLOYMENT_PLAN.md) when authorized. Verify the snapshot, migration, service rollout and smoke results. Reader needs no schema migration.
2. Verify the dashboard and API before releasing the extension. Keep the existing video switch `LULIA_CREATE_VIDEO` and existing score mode. New source access is off by default. In a test environment set `LULIA_READER_SOURCES=public`, `LULIA_READER_GRADE_SUPPORT=on` and `LULIA_READER_GRADE_FILL=on`. Verify `/api/v1/config` and actual signed-in flows. Check that a disabled switch offers recovery and ordinary class tools remain available. The offline picker only displays packaged actions. Access is checked in Lulia.
3. Review [privacy disclosures](LULIA_READER_PRIVACY.md), school guidance and Store copy. Submit the tested ZIP to the existing item when authorized. Record source SHA, ZIP SHA-256 and installed version. Run the Store-installed and school checks before making public availability claims.
4. Keep Store distribution **Unlisted** for the 1.7.0 pilot. The `public` values in `infra/terraform/report_share.json` control Lulia features independently of Chrome Web Store visibility. Do not widen the separate humanities or browser-assistant pilots.
5. For recovery switch the affected capability off and redeploy the configuration. Disable school filling immediately for an unexpected write. A paused fill prevents new Reader copies. Discard previously copied text. Disable the affected package through managed Chrome if necessary and submit a corrected higher version. Keep file import and the prior workflows available. Monitor aggregate failures by route and action, without storing source text, private URLs or grades.
