# Lulia for Chrome

An optional Chrome extension for Share a Report. The teacher opens an IXL class report (Score Grid first), clicks the Lulia icon, and the report's table lands in Share a Report's **Confirm report** step. Screen sharing stays as the way in that needs nothing installed. The plan and the decisions behind it: `docs/LULIA_FOR_CHROME_PLAN.md`.

## What it can do

- Manifest V3 with `activeTab`, `scripting` and `storage`. No host permissions and no content scripts: it reads only the tab it is clicked on, at that moment, and only on `ixl.com`, `quill.org` and `brainpop.com` (`handoff.mjs`, `hostProvider`).
- It reads text, not pixels: the page's headings, filter labels it can see (Class, Date range and a few more) and the cells of the largest table, `<table>` or ARIA grid (`reportPage.mjs`). It makes no network calls.
- The reading waits in `chrome.storage.session` (memory only) for at most ten minutes. Lulia's page collects it through `externally_connectable`, which Chrome opens only to `lulialessonlab.com` (and `localhost` for an unpacked copy). It is handed over once and deleted. It never reaches Lulia's server.
- The dashboard checks the reading again (`dashboard/src/components/report-share/extensionReading.mjs`), lays the table out as the same tokens the OCR path produces and runs `reportEvidence.readReportFrame`, so recognising the report, confirming it and reviewing it are the same code as screen sharing.

## Try it locally

1. Turn it on for the local API, then restart it:
   ```
   LULIA_REPORT_SHARE_PROVIDERS=ixl
   LULIA_REPORT_SHARE_MODES=ixl:lessons,ixl:growth,ixl:grades
   LULIA_REPORT_SHARE_EXTENSION_IDS=amkphjjhladbnifgbibnckafibhohaln
   ```
2. In Chrome, open `chrome://extensions`, switch on Developer mode, choose **Load unpacked** and pick this `extension` folder. The `key` in `manifest.json` pins the development ID above.
3. Serve the fixture: `python -m http.server 8123 --bind 127.0.0.1 --directory extension/fixtures`, and open `http://127.0.0.1:8123/ixl-score-grid.html`. An unpacked copy also reads local pages whose address names the provider (a saved `IXL - Score grid.html` works once **Allow access to file URLs** is on).
4. Open Lulia (`http://localhost:3001` or a worktree's dev server on any localhost port), then click the Lulia icon on the fixture tab. With Share a Report open, its panel shows the report to confirm. With none open, the extension opens `/dashboard?report=extension`, which opens the panel.

## Tests

```
node --test extension/tests/*.test.mjs
cd dashboard && node --test tests/extensionReading.test.mjs
```

`extension/tests/miniDom.mjs` is a small, strict HTML reader so the page reader runs in plain Node. The dashboard test reads the fixture through the extension's reader and the dashboard's review, end to end.

## Before a pilot

- Save a real IXL Score Grid page (Ctrl+S), replace every student name with a made-up one, and add it beside the current fixture. The fixture follows IXL's user guide, not IXL's markup. A report drawn inside an iframe from another address would not be readable with `activeTab`.
- Check each provider's terms for teacher-initiated copying of the report (plan, "Risks").

## Chrome Web Store

`node extension/scripts/build-store.mjs` writes `extension/dist/` without the `key` (the store assigns the ID) and without `localhost`. Zip its contents: `Compress-Archive -Path extension/dist/* -DestinationPath lulia-for-chrome.zip -Force`. After the store assigns the ID, add it to `LULIA_REPORT_SHARE_EXTENSION_IDS` in production (`infra/terraform/report_share.json`, whose keys `tests/test_release_flow.py` checks).
