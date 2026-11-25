# Optional connections and Share a Report

## Local verification

Apply the repository's Alembic migrations, then run the API and dashboard as usual. For clean-database tests, use `docker-compose.ci.yml`. Frontend tests run with `node --test dashboard/tests/*.test.mjs`. The dashboard build stages the OCR worker, engine, and English language data on its own origin.

A verified Google Super Admin can try the fictional sample in Dashboard or Next Week on the live site. Set `LULIA_REPORT_SHARE_SYNTHETIC=1` on a local API to open the sample to all local test accounts. This flow works with both Google connections disabled. You can review lesson suggestions, growth plans, and draft grades. Only class-level evidence approved by the teacher can be staged in Next Week.

## Google connections

Use a Drive Google Cloud project and a separate Classroom Google Cloud project. Register a web OAuth client in each and keep both separate from Lulia sign-in. Enable the Drive, Picker and Forms APIs in the Drive project and the Classroom API in the Classroom project. Two web clients in one project also work: the code needs two different clients, not two projects. Register these callbacks with the respective clients:

- Drive uses `/api/v1/integrations/google/drive/callback` on the API origin.
- Classroom uses `/api/v1/integrations/google/classroom/callback` on the API origin.

Configure the two clients, the encryption key, the Picker project number and restricted key, and the dashboard origins using the entries in `.env.example`. Use the platform's secret store for secrets. Turn on both Google feature flags for the approved pilot. The teacher authorizes each provider under Settings and separately chooses whether to check daily. The Google account can differ from the teacher's Lulia sign-in.

Select Drive pacing files explicitly in Picker. Link active Classroom courses to Lulia classes. **Refresh now** verifies the source before the teacher opts into daily checks. The Classroom draft dialog offers student activity links or a private student PDF where supported. Private PDFs require the same Google account on both connections. Draft publishing stays in Classroom.

Test with pilot coursework and synthetic scores before broadening the Google rollout. Confirm that revoking one connection removes its cached sources and stops future checks while the other connection continues.

## Live report rollout

Follow the [Share a Report repair and pilot plan](superpowers/plans/2026-11-24-report-evidence-repair.md) for reproduced failures, permission requirements, real-layout fixtures and the decision criteria for enabling each provider.

Use the [provider permission requests and pilot worksheet](REPORT_SHARE_PILOT.md) to request access, record the written scope, and evaluate one supported report with fictional learners.

Keep live providers off until teacher-directed on-device analysis has been confirmed with the provider and the pilot school permits processing student results. The API needs an explicit provider, output mode, and verified desktop browser/surface profile. For example, after verifying the specific combination, `LULIA_REPORT_SHARE_PROVIDERS=quill`, `LULIA_REPORT_SHARE_MODES=quill:lessons`, and `LULIA_REPORT_SHARE_SURFACES=chrome:windows:browser` enable only the initial Quill class-planning pilot for that surface. Teacher consent is still required on each share.

Use Score Grid where IXL student headers are readable, or use IXL's Skill Score Chart for a selected skill and Student Score Chart for one student's skill results. In Quill, use Diagnostic Class Summary or Student Results for proficiency, and Activity Analysis for numeric scores. In BrainPOP, use the Assignment Report for grades and an explicit skill or question view for instructional suggestions.

Validate the real picker, layout interpretation, row matching, and score scales with test accounts before enabling each mode. Test each browser and operating system combination before adding it to the allow-list. The browser must provide a verifiable report tab or dedicated window. If a device blocks capture, keep this feature off on that device.

## On the live site

Both clients live in the Google Cloud project `lulia-connections-515800` (school-pilot.net account), next to the sign-in project `lulia-lesson-lab`. Terraform switches both connections on and makes the token encryption key (`GOOGLE_INTEGRATION_ENCRYPTION_KEY`); the client ids and secrets go into Parameter Store with `python infra/scripts/set_google_connections.py --drive <file> --classroom <file>`, which prints names only. Store them before the next deploy: a deploy with placeholder values would show Connect buttons that fail at Google. The Drive Picker key is not set, so choosing a Drive pacing file is not available yet.

## Saving to Google Drive

Save to Google Docs, Slides and Sheets and Make a Google Form use only the Drive connection's `drive.file` permission. Lulia uploads the Word, PowerPoint or Excel file it already makes and Drive converts it; a Form is built through the Forms API. A Form's drawings are fetched by Google from short-lived links, so they only appear where the files address is public HTTPS (production), never from a local MinIO address. A teacher connects at the button and comes straight back; Settings only lists and disconnects.
