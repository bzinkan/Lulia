# Lulia attached-tab browser agent and side-panel redesign

**Goal**

A teacher attaches a tab, chooses a class and gives one instruction. Lulia works through the site, asks for a decision when it matters, verifies the outcome and saves the result in the right class.

**Starting point**

The 0.8.0 pilot in PR #63 has tab attachment, a class-scoped dashboard bridge, site checks, a bounded OpenAI planning loop, reviewed writes, task receipts and cost tracking. It adds specific workflows for OptionC, IXL and ClassDojo on top of the YouTube material picker in PR #60. The new work expands the general browser tools and gives all these flows one panel design. The existing pilot passed fictional Chrome and Edge exercises. The school's live OptionC layout still needs a teacher trial. [Pilot PR](https://github.com/bzinkan/Lulia/pull/63) · [Existing Chrome pilot design](../../LULIA_FOR_CHROME_PLAN.md)

## What the teacher sees

Keep the site and class at the top, the current task in the middle and the command box at the bottom. The main card changes with the task. **Show activity** reveals the command and completed steps. The panel uses Lulia's existing type, colors and controls.

Example approval state, using fictional numbers

```text
Lulia                 OptionC · This tab
Grade 6 Math                          ▾

Review grades
Adding Decimals · Quarter 2 · 20 points

18 scores ready
 1 replaces an existing grade
 2 students will be skipped

[ Review 18 scores ]
  Show activity

Ask Lulia…                          Send
```

**Review 18 scores** opens the exact students, current scores, proposed scores, and skip reasons locally. **Approve and enter 18 scores** is the confirmation. If the teacher's command already has a unique class and assignment, this is the only approval. A single review card can include creation of a missing assignment, its settings, and its grades.

| Panel state | What stays visible | Teacher action |
|---|---|---|
| Ready | Attached site, class, command field | Give a command. If classes are missing, use **Load my classes** or **Sign in to Lulia**, according to the actual cause. |
| Working | The observed step, such as **Finding Adding Decimals** or **Checking 7 of 18 scores**, plus a visible **Stop** | Continue using the panel or stop the task. A tab badge and in-page indicator identify the working tab. |
| Needs a choice | One specific question and the evidence needed to decide | Choose a class match, review a sensitive lesson, select a video, or approve a change. |
| Switched tabs | **You’re viewing YouTube. This task is attached to OptionC.** | **Return to OptionC** or **Work on this tab**. Switching never transfers approval for a grade change. |
| Finished or interrupted | What saved, what was skipped, and what still needs checking | **View full results in Lulia** opens the exact receipt or material in the existing Lulia tab. **Resume** first checks what the site already saved. |

For YouTube the decision card shows the video title, creator, watch link and grade fit. Lulia opens that exact video in the attached tab. The three choices are **Find another**, **Make a worksheet**, and **Make slides with questions**. Generation starts after selection. Display the link in the extension even when automatic navigation is unavailable.

## How the agent works

1. **Attach and bind the task.** Bind the teacher's command to the signed-in account, class, window, tab and site. Carry the explicit **Work on this tab** choice through dashboard routing. Recognize the established YouTube, grade-entry and report workflows. A compound request can continue from a found resource into a Lulia material.
2. **Observe the page and choose an action.** Give OpenAI a current map of permitted links, menus, tabs, search fields, choices and their positions. The model chooses a target and an action. Chrome executes it and returns a fresh observation. Reuse this loop across sites, including unfamiliar sites with no custom integration. Common actions include following links, opening menus, scrolling, searching, filling and selecting. Honor the selected class grade.
3. **Add visual navigation for controls the page map misses.** Use OpenAI computer use for visual navigation on eligible surfaces, including an ambiguous icon or a layout whose controls have poor labels. Pair each proposed click with the current tab, document and target bounds. Mask outside eligible instructional or navigation regions locally before transmitting an image. On a gradebook, keep the roster, grades and inputs local. If a safe visual view cannot be constructed, show **Take over this step**, then let the teacher continue the same task. Test this fallback independently before advertising visual support. [OpenAI computer-use guide](https://developers.openai.com/api/docs/guides/tools-computer-use)
4. **Preview changes at the point of consequence.** Ordinary navigation needs no repeated permission. Before the first action that can change external records, show the actual destination and values. Treat typing into an autosaving grade cell as the write. Once the teacher approves that batch, execute and verify it. A changed class, assignment, target, score, or tab invalidates the preview.
5. **Remember the result.** Persist the class, requested task, selected source, material or receipt link, verified outcome, skips and relevant recommendations. Keep separate outcomes for a site-verified change and a change the teacher reports making. Recheck before retrying after an interruption. Recommendations draw on saved, teacher-initiated tasks and reviewed evidence.

## Delivery sequence

### 1. Connect the command, browser target and panel state

- [ ] Preserve `siteArmed` from the extension through `dashboard/src/lib/browserBridge.mjs` and `browserTask.mjs`. Carry one task ID through navigation, review, generation and the result link.
- [ ] Use one panel state derived from the worker and dashboard events. Distinguish **working**, **waiting for you**, **verifying**, **saved**, **stopped** and **needs checking**. Report actual actions. Show **Stop** while an action is running.
- [ ] Add tests that start from the toolbar, use a prior class selection, switch tabs with a preview open, stop during a pending model response, and reopen the panel. Verify a late response cannot act on a new tab or restart a stopped task.

### 2. Broaden the browser tools and preserve the existing write flow

- [ ] Extend `extension/siteWork.mjs`, the isolated page adapter and `src/lms_agents/tools/site_work.py`. Extend the current authenticated `POST /site-work/step` contract. Include a short-lived target reference, role, enabled state, viewport bounds, available choices and a local topic match. Accept actions only against the current observation. Keep labels and page instructions untrusted.
- [ ] Add adaptive scrolling, actionable icon discovery, search, filter and menu traversal. Detect repeated page states and refresh stale controls. Check for progress every 24 steps and pause stalled tasks. After 96 steps, require the teacher to explicitly extend the allowance. Enforce these limits on the server across retries and reopened panels.
- [ ] Add the visual fallback behind the same task boundary. Check active tab, content safety and site restrictions before capture or execution. Support sensitive but legitimate lessons through the existing grade-specific teacher review. Preserve the existing IXL/Quill export and ClassDojo handoff flows.
- [ ] Exercise an unfamiliar fictional site with no domain-specific selectors. Move its navigation, change its menu names, and place the requested resource below the fold. Require successful navigation by visible controls and a separate successful icon-only visual trial. Verify private text or pixels never reach model input. Check that an injected page instruction cannot authorize a write.

### 3. Ship the task-first panel through every workflow

- [ ] Update `extension/sidepanel.html`, `sidepanel.js` and `sidepanel.css` using the states above. Make the task card visible without scrolling through a transcript. Keep the command field reachable, with keyboard focus and screen-reader announcements for status and decisions.
- [ ] Give each result an explicit destination. IXL shows **Import IXL Score Grid**, **How to download the CSV**, then **Saved to [class] → Reports → IXL** and **Open report**. Also index it under **Library → Imported reports**. A Quill export uses the equivalent class and source labeling. ClassDojo shows the recipient checklist, native award instructions and **I awarded these points**.
- [ ] Use task-specific links for the worksheet, presentation, grade-entry receipt, or imported report. Show the selected YouTube link in both places. Open an existing Lulia workspace tab wherever possible. Only report **Saved** after the artifact exists and opens. Test at 320 and 400 CSS pixels, with a long assignment title and large text.

### 4. Verify the full teacher journey and pilot cost

| Trial | Passing result |
|---|---|
| “Put my sixth-grade decimal assignment grades in.” | From the attached OptionC dashboard, find the approved Lulia work and destination, resolve ambiguity, show old/new/skip rows, wait for one batch approval, save, reload and verify. Interrupt mid-batch and verify resuming preserves saved entries and later teacher edits. |
| “Find a water-cycle video for this class.” | The attached YouTube tab goes to the selected watch URL. **Find another** excludes every previously rejected video in the search. **Make a worksheet** produces a native gradable worksheet. **Make slides with questions** produces a saved presentation with questions grounded in that same video. Both workflows return a working material link. |
| “Find a food-web activity on this teaching site and make a worksheet.” | On a previously unseen permitted site, navigate nested menus, search or scroll, locate the actual activity, review the source where needed and save a worksheet tied to it. The route still works after menu order changes. |
| Restricted or uncertain site | A prohibited site is blocked before reading or saving. A sensitive lesson with an ambiguous grade fit prompts for review. IXL and Quill point to the appropriate import or teacher action. ClassDojo records an award only after the teacher confirms performing it. |
| Interrupted connection, stale page, or wrong tab | Stop promptly, display the last verified step, offer recovery on the original tab, and prevent duplicate submissions, generation charges and result tabs. |

- [ ] Run the API suite on a clean local database and the extension/dashboard tests, then run browser trials in Chrome and Edge. Use fictional data for repeatable automation. Keep live OptionC entry available to the enrolled teacher for their own school-interface trial after deployment.
- [ ] In **My browser task costs and credits**, capture model steps, actual metered cost, credits used, verified outcome, active runtime and time waiting for the teacher. Distinguish actual usage from a price-based estimate. For video materials, measure selection-to-saved time separately from search and teacher review. Target 3–5 minutes after selection. Surface delays with the last confirmed step.
- [ ] Release first to the current teacher pilot through normal CI, migration, API/dashboard rollout and matching extension package. Verify the release with an ordinary teaching site and a saved material. Use pilot outcomes to decide when to expand access. Keep current pricing during the trial.
