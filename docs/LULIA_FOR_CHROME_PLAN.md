# Lulia for Chrome pilot

The teacher starts a task in **Lulia → Work with a site** or in the Chrome side panel. The dashboard and side panel share the conversation for one signed-in teacher, class and browser tab. A teacher can keep two class dashboards open and choose which one receives a resource.

## What a teacher can do

| Teacher request | What happens |
| --- | --- |
| “Use my IXL results to make a ten-minute fraction warm-up for Friday and prepare it for Classroom.” | The teacher imports an official CSV or enters totals. Lulia previews the skill, covered learners, target and dates. On confirmation, Lulia creates the worksheet and prepares a private Classroom draft. The teacher checks the recipients, student copy and due date before publishing. |
| “Find the fraction comparison passage in my Moodle course, make an exit ticket and add it to Next Week.” | The teacher attaches the course tab. The extension searches visible resource links or a supported site search form and offers choices when needed. The teacher reviews the passage. Lulia passes it to Create and stages a class planning note in Next Week. |
| “What should I do with these Quill results?” | Lulia can suggest practice based on the recorded class coverage, link to relevant provider guidance and offer a warm-up or extension. The teacher can dismiss the suggestion, use it now, or save the reviewed fact to Today. |

An attached site must permit the requested operation. The extension supports visible instructional links, same-origin GET search forms and their recognized teaching filters. The side panel displays a site’s available grade, subject, level or resource-type options. Teachers can select or edit an instructional passage themselves. Account administration, grade changes and publication are outside the generic site executor. Classroom publication uses the authenticated Google connector.

## Data and site access

IXL and Quill use a teacher-generated export or entered totals. Quill CSV export requires an eligible Premium account. The review parses the file locally. A class aggregate with at least five learners can reach the model after review. The aggregate identifies the source, skill, target, date range and learners below target among those with a recorded score. Missing results are excluded. A limited export alone cannot establish whether a teacher uses a provider feature. [IXL terms](https://www.ixl.com/termsofservice) · [IXL export help](https://www.ixl.com/help-center/article/2441328/how_do_i_export_my_students__scores) · [Quill terms](https://www.quill.org/tos) · [Quill export help](https://support.quill.org/en/articles/1049942-how-do-i-use-the-data-export-feature-quill-premium)

The teacher matches a report item to a skill in the pilot catalog before sharing counts. Unmapped skills can still be requested as ordinary material topics.

The dashboard owns the session and uses the shared server-side OpenAI client. The extension requires a toolbar gesture to attach the tab. It keeps tab and class bindings in Chrome session storage. The conversation, page candidates and unshared preview are transient. The local report fixture uses an expiring, single-use document reference. Sign-in returns to a recognized Lulia destination. Switching accounts or classes closes the previous bridge. A material receipt allows the teacher to return to Create or resume a Classroom handoff after Google authorization.

## Run locally

1. Apply the API migrations through `0030_classroom_publication` and configure the existing OpenAI integration. Set `LULIA_BROWSER_ASSISTANT_ENABLED=1` and `LULIA_REPORT_SHARE_EXTENSION_IDS=amkphjjhladbnifgbibnckafibhohaln` on the local API. For report coaching, set `LULIA_REPORT_SHARE_PROVIDERS=ixl,quill` and `LULIA_REPORT_SHARE_MODES=ixl:lessons,quill:lessons`. Restart the API.
2. Load `extension/` unpacked in Chrome and pin Lulia. Open a signed-in localhost dashboard and select a class. On an authorized teaching site, click the toolbar icon, select the matching class in the panel and give Lulia a command.
3. To exercise Classroom, enable the existing Google Classroom integration and link a teacher-owned course containing only test recipients. The teacher can inspect or edit the private Google draft and refresh its preview. A stale or uncertain publication is reconciled against Google before another attempt.

Run `node --test dashboard/tests/*.test.mjs extension/tests/*.test.mjs` and the API suite against a migrated test database. The [extension README](../extension/README.md) covers the Chrome toolbar smoke and store packaging. The dashboard pilot smoke is `dashboard/scripts/smoke-browser-task.mjs`. It drives a running Next dashboard, intercepts Lulia API requests with fictional responses and supports an isolated Moodle course for the resource workflow.

## Verified locally on November 25, 2026

- Chrome 157 ran the dashboard report workflows with fictional IXL and Quill CSVs. It confirmed 4 of 5 scored learners below target for IXL and 3 of 5 for Quill. The IXL review excluded two ambiguous entries. The browser requests contained neither the fictional learners’ names nor the local filenames.
- The production dashboard and extension ran against a genuine Moodle 4.5.16+ course with a fictional teacher. The teacher attached the course, issued the command, reviewed the Page passage, opened the exit ticket in Create and checked the source note in Next Week. The dashboard smoke supplied deterministic planner, generation and Google responses. The Classroom flow created one private draft and published through the simulated service only after confirmation.
- Two separate live OpenAI calls used fictional inputs. One planned a worksheet and Classroom handoff from class totals. The other used a reviewed passage and preserved the requested exit ticket, Next Week note, Classroom course, due date and time. Backend tests checked the assignment writer’s actual input and the handling of repeated and interrupted requests.
- The migrated API suite passed 1,008 tests with 32 skipped. All 134 dashboard and extension tests passed. The Linux standalone dashboard served its compiled page and client JavaScript. The Classroom migration also passed a downgrade and upgrade on a disposable database.

## Before a public release

Use real teacher exports from the supported IXL and Quill report views with identifying data removed. Check headings, sparse cells, denominators and review wording. Use a teacher-controlled test Classroom to verify the OAuth return, private draft, destination, preview, explicit publication, remote receipt and retry. Keep the production gate disabled and the production extension ID empty until the pilot and store submission are approved.

Have five teachers try both workflows independently. Record which task finished, where help was needed, whether the teaching material matched the source, whether the Classroom recipient preview was clear and which recommendations teachers used or dismissed. Collect timings and outcomes with fictional or de-identified evidence. A store listing and managed Chrome installations also need the assigned extension ID and any district allowlisting.

The Google connector checks the draft immediately before publication and reads it back afterward. An edit made in Classroom during the publish request can still change the item. Lulia reports a mismatch so the teacher can inspect the published work in Classroom.
