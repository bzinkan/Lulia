# Next steps: making Lulia worth a teacher's subscription

See [the K–12 roadmap status](K12_ROADMAP_STATUS.md) for delivered features, local evidence and outstanding release gates.

The [December K–12 field trial](K12_FIELD_TRIAL.md) records the current implementation, visual audit, model comparison and remaining release gates.

Written 2026-11-11. This is the plan after the print layout, the grade looks, the K-2 pictures and the topic fix reached main (Phases 38 to 44).

Brought up to date on 2026-11-21, after Phases 45 to 51 reached main: the status table below, and the notes in steps 2, 3 and 5. The steps themselves and their order have not changed.

## The goal

A teacher pays for Lulia because it removes work a $20 chat subscription leaves with them. Making one worksheet from one request is not that: a chat app can do it too. The plan below gets the plain sheet reliable, finds out from real teachers what they would pay for, and then builds that.

Three rules for choosing work:

1. Does it remove a kind of work from a teacher's week? If not, it waits.
2. Could a chat app do it as well? If so, it is table stakes, not a reason to pay.
3. Is there a cheaper way to find out whether teachers want it than building it? Do that first.

## Where things stand

| | State |
|---|---|
| A sheet from a plain request, with a key, that prints properly | Works. About 80 to 90 seconds and about $0.07 a sheet, measured on 13 sheets in the setup running since 2026-11-18 (Phase 47): GPT-6.1 Terra plans and writes, GPT-6 Luna does the small jobs, Claude Sonnet checks. About $0.05 of each sheet comes out of the OpenAI credit on Brian's ChatGPT Pro plan. With everything on Claude the same sheets measured $0.15. |
| Stays on the teacher's topic | Fixed in Phase 44. Tested on two requests, one run each. |
| Grade looks and pictures | K-2 and 3-5 done. Grade 6 wears the 3-5 workbook look since 2026-11-11. Grades 7 and up print the plain sheet. Any sheet can be switched to an ink saver version with the Change look chip (Phase 51). |
| The checker | Rebuilt and merged on 2026-11-11 (PR 13). On the 32 stored test sheets 19 passed and 30 of 30 deliberately broken copies failed; before, none passed. Since then (Phase 47) it has passed 23 of 36 stored review sheets and 14 of 18 fresh sheets from three different writers, and what it objected to were real defects. It stays on Claude Sonnet on purpose: a checker goes easy on sheets written by its own model family. Its verdict still moves on borderline sheets. |
| Picture choices | A row prints as words when one of its words has no picture. |
| Labelled diagrams and maps | Four science drawings are in: a plant cell, a flowering plant, the water cycle and the Earth's layers (Phase 48). Code draws the numbered labels and the word bank. An online Label the Diagram activity is built from the same drawings (Phase 49). The writer is not told the library exists yet, so a fresh sheet uses a drawing only when it happens to name one. Any other diagram, and every map, still prints a word-bank task with no drawing. |
| A calendar for the week | In the launch app since 2026-11-20 (Phase 50), at Brian's request: each day's lesson from the approved plan, the materials made for it, the day type, and the teacher's own notes, reminders and meetings. |
| Scanning and grading a class set | The software is on main (Phase 52): a code on each sheet, a class roster, and grading a scanned stack from a PDF or photos. The pilot uses a retail duplex scanner; the custom machine is shelved (Brian, 2026-11-21). Tested on simulated bad copies and one live run of two three-page copies. Not yet tried on a real copier or with real handwriting. The plan is in `docs/LULIA_SCAN_PLAN.md`. |
| The side-by-side test against a chat app | Lulia's six sheets are ready. The chat app's six are still not made (checked 2026-11-21). |
| The four new ideas | Paper samples only (`review_set/idea_mockups/`). No teacher has seen them. |
| Online | Not deployed. Only this computer can use Lulia. The AWS setup is on hold (step 5). The database has been backed up to a private AWS bucket since 2026-11-15. |

## The steps

For grades 6–12 ELA and history, the next release decision depends on four classroom trials and the editorial review of the starter collection. [Humanities pilot](HUMANITIES_PILOT.md)

The browser assistant pilot has two workflows to evaluate with five teachers. The [pilot guide](LULIA_FOR_CHROME_PLAN.md) lists the tasks, evidence to collect, and checks before enabling it in production.

The [dashboard adjustments plan](DASHBOARD_ADJUSTMENTS_PLAN.md) records the approved Create workspace, searchable thread history, Accommodations, account navigation, classroom icons and Billing & Credits.

Steps 1 and 2 run at the same time. Each later step waits for what the earlier ones show.

### Step 1. Find out what teachers think (Brian, about an hour in all)

This costs almost nothing and decides what gets built in step 4.

- Run the six prompts in `review_set/side_by_side/prompts.md` through Claude on the $20 plan and save the PDFs in `review_set/side_by_side/chat/`.
- Hand the blind packet and the judging sheet to three or more teachers. Then hand them the ideas packet (`review_set/idea_mockups/IDEAS_packet.pdf`) and its ranking sheet.
- Make one sheet on the Create page yourself, for a lesson you are teaching this week.

**Done when:** three or more judging sheets and ranking sheets are filled in, and you have used Create once for a real lesson.

**What it decides:** if the chat app's sheet wins on paper, Lulia cannot sell "a worksheet" at all and has to stand on the ideas in step 4. If Lulia wins, those ideas are extra. Either way the ranking says which idea to build first.

### Step 2. Make the plain sheet dependable (Claude)

A teacher's life is not easier if they have to wait two minutes and then check the sheet.

- **Fix the checker.** Done on 2026-11-11 (PR 13). It had been judging sheets against things a sheet cannot hold (a mascot, teacher notes, font sizes) and scoring by feel. It now reports defects from a fixed list and code works out the score. A sheet approved first time takes about 45 to 72 seconds and $0.14; one sent back once takes about 90 seconds and $0.21. That is about a third less, not half: planning the sheet is now the slowest part. Those figures were with Claude writing. Since 2026-11-18 GPT-6.1 Terra writes and Claude Sonnet still checks: about 80 to 90 seconds and $0.07 a sheet (13 sheets). The wait is not yet near one minute.
- **Picture rows.** When a picture question uses a word with no picture, swap in a listed word with the same sound, or rewrite only that question, so no row prints as words.
- **Topic boundary on a refine.** "Make it harder" must not take a sheet past the teacher's topic.

**Done when:** on a fresh set of sheets most are approved on the first pass, the median wait is near one minute, and no picture row prints as words.

### Step 3. Make it good enough for your own classroom (Claude builds, Brian uses)

You teach 5th and 6th grade math and science, and your room is the cheapest place to learn what is wrong. Science sheets can show four labelled diagrams so far.

- Give grade 6 a look. Done on 2026-11-11: grade 6 wears the 3-5 workbook look on sheets and slides (you said "Yes, use workbook").
- Draw labelled diagrams, starting with the ones 5th and 6th grade science uses most (parts of a cell, a plant, the water cycle, layers of the Earth). Done on 2026-11-19 for those four (Phases 48 and 49); you looked at a grade 5 water cycle sheet and a grade 6 plant cell sheet and said "Everything visually is looking better." Still to do: tell the writer which drawings exist, so a fresh sheet asks for one on purpose.
- You use Lulia for your own classes for two weeks and note every sheet you would not hand out, and why.

**Done when:** you have handed out Lulia sheets in your own classes for two weeks, and the list of sheets you rejected is short and understood.

### Step 4. Build the idea teachers ranked first (Claude)

My bet is morning work that builds itself from what the class was taught, because it gives a teacher a reason to open Lulia every day, and it rests on the one thing a chat app does not have: a memory of the class. The ranking from step 1 decides; if teachers pick something else, build that.

- Morning work: the setup screen (title, boxes, length, subjects, how far back it reviews), a page built each day from the class's own history, "print this week".
- Then, in the order teachers ranked them: the class set with every child's name and level, and sheets that check themselves.
- Sheets that read aloud wait for step 5, because the code on the page has to reach something online.

**Done when:** you run your own morning work from Lulia for two weeks without editing most days.

### Step 5. Put it online and run a small pilot (Claude builds, Brian recruits)

No other teacher can use Lulia until it is on AWS.

**On hold since 2026-11-12.** Brian asked for the AWS plan to be saved and the setup held until he is convinced teachers would use Lulia. The plan, with what was found and what it would cost, is in `docs/AWS_DEPLOYMENT_PLAN.md`. One thing was created while the rest waits: the private bucket `lulia-backups`, holding a backup of the database from 2026-11-15. A restore on AWS would start from that file.

- Write a current deployment checklist first. `docs/PRE_AWS_CHECKLIST.md` is out of date: it still says Azure is the target.
- Deploy the API, the dashboard, the database and the storage buckets to AWS under the `lulia` profile. Check the sign-in hardening that is already on main (commit `e60566b`) against a real public address before any teacher is invited.
- Invite five to ten teachers for four weeks, free.
- Watch three numbers on the Create metrics page: sheets printed per teacher per week, how many teachers come back in week two, and how often a sheet is reported or remade.

**Done when:** at least five teachers have used it in two different weeks, and you know what they asked for that Lulia could not do.

### Step 5b. A phone app on Google Play (Claude builds, Brian owns the account)

Brian wants teachers to be able to download Lulia to a phone (2026-11-11). It cannot come before step 5: a phone app is a window onto Lulia running online, so there is nothing for it to open until Lulia has a public address.

What the phone is for. A teacher will not lay out worksheets on a phone, but three jobs suit it:

- Ask for a sheet from anywhere and send it to a printer or save the PDF.
- Photograph a stack of finished sheets so Lulia grades them (the camera is the reason to have a phone app at all).
- See and approve tomorrow's morning work.

The route, cheapest first:

1. Make the Create page and the scan page work on a phone-sized screen. They were built for a computer and a tablet.
2. Make the site installable (a manifest, an icon, offline shell). From then on a teacher can already add it to a home screen from the phone's browser.
3. Wrap the installable site as an Android app with Google's Trusted Web Activity tooling (Bubblewrap) and upload it to Google Play. This is the same site in an app shell, so there is one product to maintain, not two.
4. Only if the wrapped site cannot do something teachers need (printing to a classroom printer is the likely one) move to a native shell such as Capacitor.

Google Play's own requirements, checked 2026-11-11 (confirm in the Play Console before relying on them):

- A developer account, with a one-time fee and identity checks. A personal account opened after 13 November 2023 must run a closed test with at least 12 testers opted in for 14 days in a row before the app can go public. An organisation account skips that test but needs a D-U-N-S number, which can take weeks.
- The pilot teachers from step 5 can be those testers, so the two can run together.
- A privacy policy, a data-safety form and a content rating. The app is for teachers, not children.
- If a teacher can subscribe inside the Android app, Google takes a share of it. The rules changed during 2026 and sources disagree on the rate; the simple route is to sell on the website and have teachers sign in on the phone.

iPhone is a separate, later job: Apple is stricter about apps that are a wrapped website.

**Done when:** a pilot teacher installs Lulia from Google Play, makes a sheet and scans a stack of finished ones from the phone.

### Step 6. Decide the price and turn on billing (Brian)

Stripe billing is built and switched off. Set the price from what pilot teachers said they would pay and from the cost of a sheet after step 2.

**Done when:** a teacher who was in the pilot has paid.

## What this plan leaves out on purpose

- **Practice on a screen** (the IXL alternative). Parked as a separate project. The sample stays in `review_set/idea_mockups/digital_sample/`.
- **Live games and video.** Shelved, as before.
- **Grades 7 to 12** and anything for schools or districts.
- **Canva and Google sign-in.** They wait for the production address after step 5.

## Decisions that are yours

| When | Decision |
|---|---|
| After step 1 | Which idea is built first. |
| Step 5 | Which teachers to invite, and when. |
| Step 5b | Whether the Google Play account is personal (needs the 12-tester, 14-day test) or an organisation (needs a D-U-N-S number), and whether teachers can subscribe inside the phone app or only on the website. |
| Step 6 | The price. |
