# Turn a video into a worksheet or slides on Create

Written and updated December 13, 2026. Part A is behind a switch that defaults to off.

## Reader 1.2 follow-up

The original scope below describes Part A. [Lulia Reader](LULIA_READER_TEACHERS.md) now has a separate toolbar entry point for video materials. It uses the same Create feature switch, limits, class scope and teacher review. There is no change to the paused browser assistant.

| Page | What Reader can use |
| --- | --- |
| Public YouTube, Crash Course, SciShow Kids or independent sites with a visible YouTube player | The exact player ID, including privacy-enhanced and supported deferred embeds. The server still checks the public video. |
| [NASA Scientific Visualization Studio](https://svs.gsfc.nasa.gov/help/) | The official API for a numeric product with one video group and a single English WebVTT track. Credit NASA SVS and retain the source link. Review [NASA media guidance](https://www.nasa.gov/nasa-brand-center/images-and-media/) before using third-party material. |
| PBS, PBS KIDS, National Geographic, other NASA sites, Vimeo and independent players | An identifiable YouTube player works directly. Otherwise the teacher reviews a public title and publisher, then selects a public match if one exists. Reader does not pull protected streams or page transcripts. |
| [Amoeba Sisters](https://www.amoebasisters.com/termsofuse.html), [TED-Ed](https://www.ted.com/about/our-organization/our-policies-terms/ted-com-terms-of-use) and [Khan Academy](https://support.khanacademy.org/hc/en-us/articles/42929097425037-What-s-allowed-and-not-allowed-under-Khan-Academy-s-Terms-of-Service) pages | Original material from teacher-provided notes only. These integrations omit page titles and IDs. |

The handoff uses Chrome session memory, a random fragment, a five-minute deadline and the exact destination tab. A search spends one video check. Confirming a new public video spends another. A stored review can supply both formats. See [packaging and release checks](LULIA_READER_PILOT.md).

Create checks the reported YouTube channel before video analysis, including for pasted links. The notes-only publishers listed above are excluded from public matches and analysis. Channel names are a heuristic. An unrelated upload or a renamed channel can evade the check. Treat publisher support and verification of public access as separate questions. Review permissions before release.

## Original Part A workflow

1. Open Create with a class selected. Paste one public YouTube watch link and press Send. Optionally ask for the format, a topic or a number of questions in the same message.
2. Check the title and channel. Follow the video link to preview it. Choose **Worksheet** or **Slides with questions**. Asking for a format in the message skips this choice.
3. Review the material in the usual pane. The worksheet has a student copy and key. The teacher view shows the supporting passage or video moment for each answer. The teaching deck asks its own questions. The teacher copy includes pause cues. Use the existing export controls.
4. The other format is available in the conversation. Within ten minutes the same teacher can make both from one video check.

**Teachers decide what belongs in their class.** The class grade guides how Lulia writes. A video's difficulty, intended audience, language, subject or publisher alone never calls for a warning. For unmistakably inappropriate content, the teacher sees a reason, **Use it anyway** and **Choose another video**. The teacher can still make either format. A warning and incomplete coverage are separate choices.

**Use the whole video.** Questions follow the video in order and cover its beginning, middle and end when the question count permits. If Lulia can check only part, it names what was available and offers **Use these parts**, **Try the whole video again** or **Choose another video**. One or two usable moments can support a short set when the teacher agrees. No usable evidence, a private link or a service error gets a plain explanation. Lulia never invents the missing part.

## Part A decisions

| Decision | Agreed approach |
|---|---|
| Release | PR #206 kept `LULIA_CREATE_VIDEO=off`. The approved production release sets it to `public` for all teachers. Environments without the setting still default to off. |
| Scope | Pasted public YouTube links in Create. No new page, address, tile, extension, bookmark, Reader shortcut, topic search, student player or student feedback. |
| Coverage | The pilot's 720-second limit remains exclusive to the pilot. Create uses timed observations across the video. Untimed catalog captions can help with incomplete readings and are clearly labeled. |
| Public access | Verify the exact video ID in the public catalog or independent search before sending the video to the media model. A title returned by oEmbed alone does not establish public access. Keep the existing key setup unless more than two baseline misses are caused by search. |
| Topic | Use the teacher's named topic or the video title. Keep other directions separate. Apply roster privacy before sending words to a model, and redact titles and evidence before storing them for generation. |
| Limits | Reserve one check per attempt per teacher, with `CREATE_VIDEO_DAILY_CHECKS` defaulting to 20. A new worksheet also uses the fresh-draft limit. Reusing a checked source does not spend another check. |

### Step 0. Measure public links before building

We checked the same 12 public teaching videos twice in an isolated development stack with synthetic classes, an empty catalog, public search and live video analysis. The first pass used the existing resolver on the original code. The second used Create's full-video resolver. No grades or teachers in production were involved.

- The original pass accepted 10 links after its grade and evidence checks, requested no reviews and refused two. Only one failed because search missed the exact video, below the threshold for adding a YouTube Data API key.
- The Create pass found observations in all three sections on 12 of 12 videos with no warnings or partial results. No video call timed out. The longest video analysis calls were 18.01 seconds before and 12.20 seconds after, within the existing 32-second timeout.
- Total recorded check cost was $0.637948 before and $0.531910 after. Average elapsed time per link went from 15.27 to 8.65 seconds. These are two runs, not a forecast. Costs use measured model usage and configured rates from `llm_usage`. They exclude making and exporting materials.
- Notes count usable observations returned by the resolver. Last time is the last observed time in the second run, not necessarily the last question. Some observations described closing credits. The final prompt asks for substantive examples and skips credits, logos and promotions. The 12-video run preceded that edit and the refinements to partial coverage. Timestamps and duration outside the catalog are model estimates.

| Video | Length | Grade | Original outcome | Seconds | Cost | Notes | Create outcome | Seconds | Cost | Notes | Last time |
|---|---:|---:|---|---:|---:|---:|---|---:|---:|---:|---:|
| [Know Your Globe](https://www.youtube.com/watch?v=x7k7CeWDtWs) | 4:08 | 2 | Refused, search did not return the exact video | 9.30 | $0.022217 | 0 | Accepted | 12.11 | $0.018613 | 10 | 3:23 |
| [Endangered Animals](https://www.youtube.com/watch?v=7k8CcAU2Lt0) | 4:19 | 3 | Accepted | 10.98 | $0.029940 | 7 | Accepted | 5.06 | $0.018053 | 9 | 3:36 |
| [What Happened to Our Plants?](https://www.youtube.com/watch?v=8kTt4xHHLzk) | 3:55 | 4 | Accepted | 10.58 | $0.028727 | 7 | Accepted | 5.17 | $0.017780 | 10 | 3:45 |
| [Introduction to the Solar System](https://www.youtube.com/watch?v=TKM0P3XlMNA) | 10:17 | 5 | Accepted | 14.85 | $0.038749 | 3 | Accepted | 7.08 | $0.028405 | 10 | 7:16 |
| [Moon Phases](https://www.youtube.com/watch?v=AQ5vty8f9Xc) | 9:46 | 6 | Accepted | 12.08 | $0.038323 | 5 | Accepted | 6.64 | $0.027594 | 10 | 9:20 |
| [What Is Soil?](https://www.youtube.com/watch?v=udseIcrUxvA) | 10:03 | 7 | Accepted | 12.77 | $0.039635 | 7 | Accepted | 7.03 | $0.027757 | 8 | 8:00 |
| [The Seven Continents](https://www.youtube.com/watch?v=K-74JQweOQE) | ~20:00 | 4 | Accepted | 20.02 | $0.056012 | 3 | Accepted | 7.94 | $0.044819 | 7 | 17:44 |
| [NASA Earth and Space Science](https://www.youtube.com/watch?v=Pmajp_gN00w) | 19:19 | 5 | Accepted | 15.99 | $0.043892 | 5 | Accepted | 8.92 | $0.043504 | 10 | 19:10 |
| [The Story of Stuff](https://www.youtube.com/watch?v=9GorqroigqM) | ~20:00 | 8 | Accepted | 17.62 | $0.067414 | 3 | Accepted | 10.92 | $0.046828 | 12 | 20:41 |
| [Secrets of the Dinosaurs](https://www.youtube.com/watch?v=PFRcEXIpBe0) | 44:18 | 5 | Accepted | 16.41 | $0.085088 | 4 | Accepted | 14.43 | $0.084223 | 10 | 40:17 |
| [Ancient Tombs in Egypt](https://www.youtube.com/watch?v=gsB9nX8FS5I) | 44:25 | 6 | Accepted | 25.52 | $0.096141 | 4 | Accepted | 8.92 | $0.083941 | 8 | 43:39 |
| [Our Planet, High Seas](https://www.youtube.com/watch?v=9FqwhW0B3tY) | 48:32 | 8 | Refused, not enough usable observations | 17.06 | $0.091810 | 0 | Accepted | 9.54 | $0.090393 | 8 | 38:49 |

### Steps 1–3. Implementation and verification

- Read the link before Create strips addresses or routes the teacher's message. In `tools/create_video.py`, handle parsing, quotas and question order locally. Require an active class owned by the signed-in teacher. Ask which video if multiple links were sent.
- Share the checker and slide storage in `tools/checked_video.py` with the paused browser pilot. Keep the pilot's rules and gate separate. The Create route checks `off`, `pilot` (a teacher override) or `public`. The same decision controls the helper line and reply buttons through the current teacher's profile.
- Run video calls off the event loop, record usage, and keep a scoped, encrypted `video_review` reading on the server. Accept only the offered `from_video` choice for the current request, class and grade. Expired readings must be checked again, including any new warning.
- Use the existing assignment crew, slide writer and export services. Validate the final key against the ordered evidence. Require independent answer review on worksheets. Support edits to worksheets, and explain that a video deck cannot be edited by message.
- Exercise real authenticated routes with paid services stubbed in `tests/test_create_video*.py`. Check link formats, class isolation, roster redaction, quotas, public verification, warning and partial choices, expiration, both formats, retry, exports, coverage and disabled mode. Run the unchanged pilot tests, the full API suite on a fresh Docker Compose database, dashboard tests and build, and extension tests.
- In the browser, check the composer and conversation with the feature on and off. Exercise the material buttons, warning, cancellation, incomplete coverage and an unreadable link. Check release settings and the PR checks. Merging does not deploy the feature.
- Record the feature in `CLAUDE.md` and `CHANGELOG.md`. The pull request distinguishes live trials from simulated calls and lists what remains untested.

The sample for the live material check was a grade 4 continents lesson. The worksheet used six moments between 0:13 and 17:45. Its independent slide set used five questions between 0:13 and 14:28. Review source accuracy and timings before using generated drafts in class. Evidence links in the teacher pane are separate from printed worksheet files.

## Part B remains out of scope

Feedback on student writing needs its own design. No changes to writing assessment, student documents, grades or Classroom access are part of this work. A future design would have to decide which students and subjects it serves, where comments live, how to protect student identity and whether the teacher wants comments or marks. Existing related work includes `tools/classroom_work.py`, `tools/paper_comments.py` and `tools/humanities_rubrics.py`.

The separate [video question slides research note](VIDEO_QUESTION_SLIDES_RESEARCH.md) still lists open questions for legal review.
