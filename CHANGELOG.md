# Changelog

## Unreleased

- Reteach has been retired from Grades, Lulia suggestions, Classroom recommendations, and automatic weekly materials. Old Reteach links open Grades. Billing is available from the account menu.
- The dashboard isolates embedded HTML previews for Community, uploads, analytics, the legacy assignment form, and prebuilt activities. Dashboard images install the locked dependencies and no longer ship the retired report OCR assets.
- Create offers standard Lulia images or photorealistic Sunburst images. Generated student slides start with a tutorial and include worked examples in math or an opening reading in other subjects.
- Teaching slides, student slides and Google Forms quizzes place instructional visuals alongside the learning or question they support.
- The 🟧 Lulia bookmark imports visible assignment scores from an OptionC class gradebook. Choose the destination class, check student matches, scores, points, and dates, then import the assignments you want. Click the bookmark on an OptionC assignment entry page to fill grades from Lulia.

- Add from IXL adds only the skills the teacher keeps (2026-12-04; Brian saw "Add 3 skills to the gradebook" under three starred skills and wanted one). Beside the button, each skill it will add is named with an × to leave it out, and Choose other skills goes up to the list; each column of the preview has Only this one and Leave out. Once the teacher ticks or unticks, Lulia's own picks no longer come back when the list is worked out again (a name matched by hand, Next Week's tags arriving): `ixlGrid.startingTicks` / `keptTicks`. The server is sent exactly the skills the button counts. Checked in a browser with made-up students against a local API. Tests: `dashboard/tests/ixlGrid.test.mjs`.
- Review updates the displayed points and percentage when a teacher saves a different grade. In the Gradebook, Edit grades for the class can apply one score or full credit to every current student on an assignment.
- Next Week chat proposes new dates for requests like “Start Wednesday and plan three days.” Applying the schedule rebuilds the draft from its planning settings and shows the previous and new dates. Requests that need manual changes link to Pack setup, Lessons by day, or Calendar.

- Assignment generation now returns the correct error for a class that is invalid or unavailable to the teacher. Accommodated generation can complete while keeping the original template and theme. CI checks for undefined Python names.
- Printed accommodation versions can use larger text and more writing space while keeping the original template. Saved versions can be reopened and printed.

## Phase 176 — Typeset equations in classroom materials (2026-12-06)

- Authors and teachers can mark fractions, roots, exponents, logarithm bases and chemical formulas inside editable text. Printed pages use native MathML. Office exports use equation pictures with a readable text fallback. Forms, games and grading use a linear version of the same expression.

## Phase 175 — Course standards for unmapped Studio courses (2026-12-06)

- Open Course standards from Studio, Create or planning. Review suggestions from the loaded catalog and save the standards shared by the course’s periods. Where the state has no usable high-school rows for the subject, teachers can explicitly choose a named national framework. Planning and Create retain the selected standard's identity.

## Phase 172 — Teacher credits and reuse across classes (2026-12-06)

- Teachers on every plan can add all their K–8 classes or Studio periods, including when their balance is zero.
- Each teacher sees one available credit balance. Generating a material uses its credit cost once. Teachers can use the same finished version and key in other periods for free, with separate dates, print records and grades.

## Phase 171 — High School Studio (2026-12-06)

- Teachers can resume onboarding with their saved K–8 classes or Studio courses. A returning teacher who resets their password returns to their chosen workspace.
- Teachers can choose High School Studio during onboarding or opt in from Settings. Studio opens on courses and periods. Each period keeps its own class records, materials, planning and gradebook.
- A course shares its editable state standards across periods. Ohio Algebra 1 and Geometry use the state's course matrix. Ohio science courses use the catalog's named course groups. Teachers can select standards for other courses from the loaded state catalog.
- In Create, a teacher can select a K–8 standard for a high-school problem set. The work order retains the standard and framework IDs, and the section grade controls the audience and print presentation.

## Phase 170 — High-school worksheet and answer-key review (2026-12-06)

- Secondary worksheets preserve separate equations and lettered options across print and editable exports. Graphing items use numbered axes, and multi-step problems have room for written work. High-school class prints carry the course name.
- Graphs draw five function families, feature points, domains and inequalities from structured data. Geometry figures support marked triangles, circle constructions and intersecting lines. The checker and refiner inspect the same drawing specifications used by the renderer.
- Science worksheets can print a Punnett square and its completed key. The science writer and checker address evidence-based reasoning and plausible data. Six new Biology illustrations are staged for human anchor review.
- Eight additional Algebra 1 outputs were checked through Create, Next Week and Curriculum. The draft roadmap records the results, the original worksheet review and Gate A for the regenerated pairs. [High-school plan](docs/HIGH_SCHOOL_PLAN.md)

## Phase 169 — Days of your own: days a class keeps for the teacher's plans, which Lulia plans round (2026-12-06)

Brian, planning his 6th grade science week: "I want two days out of the week just me creating a project for the students", then "i dont need Lulias help with creating the project". He had asked Next Week's box to leave Dec 10 and 11 blank and move the Tissue Structure Investigation lessons to Dec 14 and 15, and Lulia said it could not: a change by message can rewrite a day's lesson, never leave a day empty or move lessons into another week.

- **Tell Lulia to leave days blank.** "Leave Thursday and Friday blank", "no lessons on 12-10 and 12-11", "I'm doing my own project on Thursday and Friday" and the like are read on the page with no model call (`lib/ownDays.mjs`). A less plain message goes to Lulia, which lists the days apart from any other change and changes nothing on them. Either way a card asks first: "Keep Thursday, Dec 10 and Friday, Dec 11 as your own?", with an optional name for them ("Tissue project"). After Keep, Build the preview again plans the other days, and Undo gives them back. A preview built before the days were kept cannot be approved until it is built again.
- **The lessons go round them.** A kept day belongs to this class only: Lulia plans no lesson or sheet on it, and the class's lessons go round it the way they go round a day off, in Next Week, Plan ahead, the year (its school days count two fewer) and Create's Today card. A plan of Lulia's or HMH's lessons goes on from the next school day. A calendar that dates its lessons moves each lesson on a kept day to the next school day, and the lessons after it move with it; a dated event keeps its day. The teacher's other classes keep the days.
- **On the Calendar** a kept day shows its name in teal and "Yours. Lulia plans no lesson or sheet for this class today", with Give it back to Lulia. Mark days off has My own plans beside No school and the rest, for the class that is open.
- **A later week on the Calendar goes on from the lessons before it.** The week view laid a plan of lessons from the week on screen, so the week after next began again at the plan's first lesson. It is laid from this week now, as the month view already was.

What a reviewer should know:

- `tools/own_days.py` keeps the days in `classes.template_prefs.own_days` as `[{date, label}]`. No migration, because Codex's open branch takes alembic 0066 and 0067. `keep` refuses a weekend, a past day, a day more than 400 days away and a day a built week holds (409: "Start that week over on Next Week first"). `give_back` returns days to Lulia's plan. The routes are `GET` / `PUT /own-days`, where `own: false` gives days back; the page's `today` is used only within a day of the server's.
- Two doors leave the days out of a class's teaching days:
  - `week_recap.school_day_check`, used by the year, Plan ahead, the Calendar's planned lessons and the overlay;
  - `school_calendar.get_school_days(class_id=)`, where a kept day is `day_type = 'own_day'`; used by Next Week's `_school_dates`, the planner's day filter and `today_lesson`.
- `week_recap.overlay(own=)` runs `_off_own_days` on a dated map after the check-ins. `_redate` is the old tail of `_overlay_daily`.
- The reviser's prompt has `own_days`. `own_days_asked` holds them to the days the message names, any change the model made to those days is dropped, and the sentence about them is code's.
- `approve_next_week` refuses a preview with a lesson on a kept day (`own_days.planned_on`). `plan_ahead.planned_days` lays the board from this week (`CALENDAR_WEEKS`, 40).
- A label is the teacher's words for the Calendar and never reaches a model.

Checked in a browser on the local stack with the dev models, on the made-up 6th Grade Science class with Lulia's year:
- Brian's own message was read with no model call, and Keep worked with a name.
- The old preview was refused, and Build the preview again planned Monday to Wednesday.
- The Calendar's week and month showed the two kept days, and Dec 14 started with Thursday's lesson.
- The year counted 123 school days in place of 125.
- Give it back and Mark days off worked.
- A less plain message about Wednesday was read by Lulia and asked about first.

The throwaway database had no standards, so three Ohio grade 6 rows were added for the check and removed after. Not checked: Brian's real class, a dated Drive calendar in the browser (tests only), and Plan ahead making a week by itself after a check-in.

Tests: `tests/test_own_days.py` (10), `dashboard/tests/ownDays.test.mjs` (6).

## Phase 168 — Teach it now: a unit still to come, ahead of written lessons nobody has started (2026-12-05)

Brian, the day Already taught went live: "im currently teaching cellular to multi cellular, on the last lesson and need to finsh. Then I will go to Matter and Motion. But i dont know how to change it". The year had written Matter and Motion's 15 lessons first, and the year always teaches written lessons first: its arrows move only units not written yet. It had also put Matter and Motion's first lesson on the past days of a week nobody built, so it said the class was on its lesson 2.

- **Teach it now** on a unit still to come, on The year and on Lessons and units, whenever a written unit nobody has started (no lesson ticked, none in a week built with Lulia) or another unit still to come is ahead of it. The window says what will happen first ("It goes ahead of Matter and Motion. Matter and Motion keeps its lessons and follows it.").
  - A unit with the teacher's own lessons brings them, with a tick for each lesson the class has had. Next Week starts at the first one not ticked. No model call.
  - A unit with no lessons gets Lulia's, for its standards not marked taught only, on the school days the teacher says are left ("6.LS.1, 6.LS.2 and 6.LS.3 are marked taught, so Lulia writes lessons for 6.LS.4 only"). One model call.
  - While the class is in the middle of a written unit, the button reads Teach it next and the unit goes right after it.
  - Undo takes its lessons out of the plan and puts the unit back where it was, while no week built with Lulia holds one of its lessons and none was ticked since.
- **A lesson nobody taught is not put on days already past.** In a plan of lessons in order, the next lesson starts today, or on the next school day, unless a week was built for the days before. The year, Plan ahead's weeks and the Calendar's month now start it where Next Week does. A built week keeps its days, and a calendar that dates its lessons is unchanged.

What a reviewer should know:

- `year_plan.teach_now` and `teach_later` behind `PUT /year-plan/units/{key}/now` (`now` false is Undo). `started(unit, made)` and `jump_at` put the unit after the last unit of the plan that has begun; `_made_lessons` reads the lessons the class's built weeks hold, and a preview holds none. `teach_options` is on every unit still to come in `year()` as `teach`, which `coming` passes to Lessons and units.
- `_write`'s two ways of making lessons are now `_own_lessons` and `_lulia_lessons`, shared with Teach it now, and `_append_unit(ahead=True)` puts a unit before the units nobody has started. The year's unit keeps `taught_now` (its days, its side of the test, the lessons ticked) so Undo can restore it. No migration.
- `plan_ahead.board` leaves out past days of an ordered plan unless a week was built for them, and `year()` counts its school days from the first day it plans. The test that asserted the old placement (the first lesson past on a previewed week) is now `test_a_week_being_planned_starts_the_year_this_week_but_not_on_its_past_days`.

Checked in a browser: the dev models on a local stack, with a made-up 6th Grade Science class built like Brian's: 6.ESS.1 to 6.ESS.5 and 6.LS.1 to 6.LS.3 marked taught, Lulia's Matter and Changes of State written (10 lessons), and Cellular to Multicellular a unit of the teacher's own after it, with a preview of the week before. The year started Matter and Changes of State on Monday, Dec 7, not on the past Monday. Teach it now on Cellular to Multicellular said it goes ahead of Matter and Changes of State and that Lulia writes lessons for 6.LS.4 only. With 3 days, Lulia wrote 2 lessons for Dec 7 to 9, and Matter and Changes of State followed from Dec 10 with its lessons as they were; Undo put it back. The same from Lessons and units with 2 days gave one 2-day lesson, and Next Week's lessons for the week of Dec 7 were that lesson on Monday and Tuesday, then Matter and Changes of State. Not checked: Brian's real class, and in the browser a unit with the teacher's own lessons (the tests cover it).

Tests: `tests/test_year_plan.py` (32), `dashboard/tests/yearPlan.test.mjs` (10).

## Phase 167 — Today, classes first, and a real sheet on the front page (2026-12-05)

Brian asked for feedback on a redesign another agent had proposed for the whole teacher flow ("I dont want to implement 100 percent of this"). About a third of it was worth building; the rest undid things he had asked for by name (class tabs, Games in the menu, Curriculum's own page, Reteach retired the day before) or showed things Lulia does not do. On the welcome steps he chose: "adding the teachers classes first is the way to go."

- **The Dashboard is Today.** The page opens with Lulia's note, then the day's lesson: its title, I can line and standards, each sheet made for it with a Print button (the same Print window as everywhere, and Printed once it was), slides and guides to open, and the week underneath. On a weekend it shows the coming Monday and says so. Beside it is Waiting for you. The tiles for total students, assignments, mastery and credits and the weekly activity chart are gone; mastery by standard, recent activity and what is coming up are folded under More about this class. It reads the days the Calendar reads, so the two never disagree (`components/dashboard/TodayLesson.jsx`, `lib/todayPage.mjs`).
- **A class with nothing planned gets its first steps.** In place of "No lessons planned for today": Make something now, Plan a week, Set up what you teach from. A week that could not be loaded says so, with Try again.
- **The menu marks what is waiting.** A number beside Grades for the papers not approved yet in the open class, and Draft beside Next Week while a week's preview is not approved. Counted with `GET /lulia/today` (`lulia_watchers.waiting_counts`), by the paper's own class.
- **The welcome steps add every class.** Three steps in place of four: About you (with the welcome), Your classes, Done. Each class is a row with its grade, subject and a name Lulia fills in; Add another class keeps the grade and offers the next subject; two classes with one name are asked to differ. They are saved together (`classes` step: all or none, never a second copy, the plan's class limit held once billing is on). Skip is still there, small. The older one-class step still works for a page loaded before a release.
- **The landing page shows a sheet Lulia made.** Beside the headline: the top of a real grade 4 fractions sheet, with tabs for the student copy, the answer key and Ink saver (`dashboard/public/samples/`, 23 to 36 KB each), drawn from a stored, checker-approved sheet by today's templates. Three short promises under the buttons, each true of the live site.
- **Gradebook.** Overall and Missing stay beside the student's name while the columns scroll sideways; a long name is cut with its full text on hover. On a phone only the name stays.
- **Create.** With a sheet open, the sheet takes about two thirds of the page (it had a little over half). Four changes stay in view (easier, harder, add 2 word problems, slides to teach this, and Label it online when it applies) and the rest are under More changes.
- **Calendar and Next Week link to each other** for the week on screen. They are still two pages.

No migration and no model call. Removed: `StatsGrid`, `WeeklyActivityChart`, `TodaySchedule` and two hooks only they used.

Checked in a browser on a clean throwaway stack with two made-up teachers: sign-up, the welcome steps with three classes and with Skip, Today empty and with a made-up week (lesson, four sheets, a Printed mark, the Print window, the lesson window), both menu marks, the gradebook scrolled sideways across twelve sheets, the Calendar and Next Week links, Create with a copied real sheet open, and the landing page with its three views, at 1366 by 768 and at phone width. Not checked: the live site, Brian's own classes, and a newly made sheet opening on Create (that stack has no job runner).

Tests: `tests/test_onboarding_classes.py` (14), `tests/test_class_environments.py` (5 added), `dashboard/tests/todayPage.test.mjs` (8), `dashboard/tests/onboardingClasses.test.mjs` (6).
## Phase 166 — Already taught: a unit the class had before the year was planned (2026-12-05)

Brian, the day Phase 165 went live: "I already taught Rocks and Soil this year. probably went too fast on it. I am on Cellular to Multicellular...we just covered and went over cells and organelles." His year still listed Rocks, Minerals and Soil as a unit to come. The only way out was its ×, which sets a unit aside without marking it taught, so Plan the units again put it back. He said yes to an Already taught button.

- **Already taught** on every unit still to come, on The year and on Lessons and units. It says what it does first ("Its 5 standards are marked taught, and it leaves the units still to come, so the units after it move up"), then Mark it taught ticks each of the unit's standards taught, as a tap on a standards tab does (decision 46), and the units after it move up. The year shows it on an Already taught line with Put it back, and the change has Undo.
- **Review it later.** The same window can keep 1 to 10 days for a review of the unit, after any unit still to come or after the test (after the last unit by default). The review is a unit of the year like any other, named "Review: Rocks, Minerals and Soil": it can be moved, given days (down to 1) or taken out, and Lulia writes its lessons when its turn comes, told that they review standards taught earlier and add nothing new.
- **Ticks on a standards tab count too.** A unit of Lulia's whose standards are each marked taught leaves the units still to come by itself, and shows on the same line. A unit of the teacher's own and a review leave only by the button, because their standards may be taught on purpose.
- **Put it back** takes off the marks Already taught made and the review not written yet. A unit taught by its marks alone has its marks taken off, or it would stay taught.
- Planning the units again keeps the taught units and the reviews, and plans no taught standard again. Next Week's year card, the units' places in the Add a unit window, and the lessons that join the plan by themselves all skip a taught unit.
- Fixed: Lessons and units kept the list it first loaded while The year was open, so a unit marked taught or a lesson ticked there still showed as before. It reads the plan again each time it is shown.

What a reviewer should know:

- `year_plan.is_taught` decides it: the unit's `taught` flag, or for a unit of Lulia's (no `calendar_id`, no `review_of`) every code in `class_standards_taught`. `waiting_units(units, taught)` leaves them out wherever the class's marks are read (`year`, `coming`, `due`, `settle`, `_write`, `_places`, `change_units`, `plan_year`); without the marks it leaves out flagged units only.
- `PUT /year-plan/units/{key}/taught` (`mark_taught`) marks each code through `class_standards.set_standard_taught`, so the marks are the same rows a standards tab writes, and keeps the codes it marked in `taught_marked` for Put it back. A review is a unit with `review_of`. No migration; the units live in `class_year_plans.units` as before.
- No model call, except the review's lessons when Lulia writes them.

Checked in a browser with the dev models on the local stack, on a made-up 6th Grade Science class, with Ohio's grade 6 to 8 science standards copied in for the check and taken out after. Lulia planned Matter and Motion first, split Rocks, Minerals and Soil into Rocks and Minerals and Soil and Earth Material Uses, and put Cellular to Multicellular last (14 seconds). Already taught on Rocks and Minerals, with a 3-day review after Cellular to Multicellular, showed 6.ESS.1 to 6.ESS.3 as Taught on the Ohio tab and moved the later units up 22 school days. Ticking 6.ESS.4 and 6.ESS.5 on the Ohio tab took Soil and Earth Material Uses out too. Put it back on Lessons and units brought it back, and Undo took it out again. Cellular to Multicellular's 11 lessons were then written, and the review's: 3 one-day lessons, one for each standard.

Not checked: Brian's own class, and Plan ahead making a week by itself when the next unit is taught (it uses the same `due`).

Tests: `tests/test_year_plan.py` (30), `dashboard/tests/yearPlan.test.mjs` (9).

## Phase 165 — Units of your own, with their lessons, in the year (2026-12-05)

Brian looked at his 6th grade science class the morning after Phase 164 went live: "if i click over to Lessons and units on 6th grade science i dont see Rocks and soil", and a unit he added, Patterns in the Solar System, with its lessons typed into its description, "doesnt show up in the This Year plan. If i create a new unit have it automatically ask how many lessons, what those lessons are covering and have a taught or check mark system for those as well." Then: "when adding a unit and teacher has their textbook linked up they use any unit that is in the book to add even if it is not grade level ... give the teacher a warning of what grade level it is, they can hit accept, and then bam they have another unit".

- **Lessons and units shows the whole year.** Under the units whose lessons are written, the pacing map lists the year's units still to come (Still to come this year), each with its dates, days and standards, the teacher's own lessons where it has them, and Write its lessons now for the next one (`GET /year-plan/coming`).
- **A tick on every lesson.** Each lesson on Lessons and units has a round tick for taught in place of Mark complete, and a unit says how many of its lessons are taught. The year's lesson rows have the same tick. A ticked lesson is done: the lessons after it move up, and a unit with every lesson ticked goes to Earlier this year.
- **Add a unit asks for its lessons.** The window (Add a unit on the plan, on The year, and Add my own unit under the standards) asks How many lessons?, what each covers and its days, and where in the year it goes (next, after any unit still to come, or after the test). The unit is the unit on Curriculum, as before, and a unit of the year with those lessons. When it is the next unit its lessons join the plan at once, with no model call; otherwise they join when the units before it are written (`year_plan.settle`). With no lessons, a unit with standards in a planned year is one Lulia writes when its turn comes. It takes its standards out of Lulia's units still to come, so each standard is planned once.
- **Any HMH unit.** In a class whose bookmark saved HMH lessons, the window has From HMH: every unit the bookmark saved, whatever grade, with a tag on a unit the state teaches in another grade. Choosing one shows its lessons; one from another grade says so ("Ohio teaches this unit in 7th grade. Your class is 6th grade. You can still add it.") and the button reads Accept and add it. Its lessons take HMH's titles and the days the teacher gives each, and once in the plan each is matched to its HMH lesson as the teacher's own (decision 56), so its link, I Can and standards come with it.
- **Edit keeps the lessons.** Edit on a unit shows its lessons and place while they wait in the year, and the lessons in the plan once they are there. A unit made before this (Brian's Patterns in the Solar System) gets lessons and a place through Edit. Deleting a unit takes it out of the year; lessons already in the plan stay.
- The list under the plan is headed Standards by unit, so it reads as the standards tracker it is.

What a reviewer should know:

- A unit of the teacher's is linked to its Curriculum unit by `calendar_id` in `class_year_plans.units`, with its lessons (`title`, `days`, `standards`, an HMH lesson's `hmh_key` and I Can). No migration. A class with no year planned keeps the units in a year row with no dates, so a unit's lessons go to the end of its plan, and a class with no plan gets one of Lulia's (`lulia_source`, as Plan ahead's suggested lessons do). A class that plans from its own calendar or HMH keeps units of standards only, and the window says where its lessons come from.
- A lesson's target standards stay the class's own grade, as the plan's save requires. Another grade's codes on an HMH lesson reach it from its HMH match when the plan is read (`class_textbook.enrich_units`), as on a calendar the teacher matched; a typed lesson's other-grade codes go in as review. `custom_units.save_units` takes an HMH unit's codes beyond the grades beside the class (`extra_allowed`).
- Plan the units again keeps the teacher's units still to come after Lulia's new ones, and does not plan their standards again. Their days come from their lessons, so the − / + and the shorten-a-unit fix leave them alone.
- Lesson words reach the planner, so a lesson naming a student on the class list is refused (decision 10).

Checked in a browser with the dev models on a clean stack, with Ohio's grade 6 to 8 science standards copied in for the check and taken out after, and a made-up 6th Grade Science class with five made-up HMH lessons: the year planned in 11 seconds; Still to come this year listed its three unwritten units; From HMH listed both units with a 7th grade tag on one, warned, and Accept and add it put Patterns in the Solar System after the first unit with both lessons ticked as the teacher's; a typed unit of two lessons went after Soil and Earth Materials and the later units moved; ticks on both views moved the year; Edit showed the lessons and place.

Not checked: Brian's own class, a real HMH page, and Next Week's card when the next unit is one of the teacher's (it joins the plan before a week is planned, so the card should not appear).

Tests: `tests/test_year_plan.py` (26), `dashboard/tests/unitLessons.test.mjs` (4).

## Phase 164 — The rest of the year, planned unit by unit (2026-12-04)

Brian's math coach fills in a calendar that Lulia follows, and nobody does that for his science. He asked what Lulia could plan, then what a whole year would look like, approved a mockup (`docs/mockups/year-plan.html`) and said "Yes, build it".

- **The year** is a view on Curriculum's My Plan, beside Lessons and units (`?view=year`, kept when the class changes). A class with no calendar sets it up once: what is left to teach (the state's standards not marked taught), where the units come from (the state's topics or the teacher's own units), the two dates Lulia can't know (finish the tested units by, the last day of school), the review's days, and the days off already on the Calendar. Plan the year makes one call for the units, their order and about how many days each needs, and one more for the first unit's lessons.
- **Every date is worked out by code each time** (`tools/year_plan.py`, nothing dated is stored): the written lessons where Plan ahead's board puts them (with the check-ins and lesson lengths), then the units not written yet on school days, then the review, ending on the finish date, then the weeks after the test. A strip shows every school day to the last one, coloured by unit, with the breaks, today and the finish date.
- **On track or behind.** The line at the top says how many days are planned for the school days to the finish date and how many are spare. When the year runs past it, the line says by how much and why (a unit running longer than planned) and offers three fixes: take the days from the longest unit not started, shorten the review, or let it run past. Nothing is shortened by itself, and every change has Undo.
- **Lessons one unit at a time.** Only the next unit's lessons can be written, so the plan keeps the year's order: Write its lessons now on the year; Write its lessons on Next Week, when a week reaches past the lessons written so far (`year_due` on `GET /next-week/focus`); and before a week Plan ahead makes by itself (`plan_ahead.build_week`). A written unit joins the class's plan of Lulia's lessons after the others (Phase 145's `lulia_source` map, which a year plan adds to instead of replacing), and from then on it is dated, checked in and lengthened like any lesson of that plan.
- **Units not written yet** change by hand: − / + days, ↑ ↓, take out (Undo brings it back), and Add a unit after the test, from the class's units or the state's topics. A lesson's − / + is Plan ahead's own (`PUT /next-week/lesson-days`). Why the year moved lists the check-ins and the days the teacher gave lessons.
- **A class with its own calendar or HMH** gets the same view of that plan once its two dates are in, with nothing for Lulia to plan. Where the calendar ends, the rest of the year shows as open.

What a reviewer should know:

- The year starts from this week only when this week is built or previewed, or today is its Monday; otherwise it starts next Monday (`start_monday`), because Next Week plans a new week from the first lesson not taught. The first trial put a Friday plan's first lessons on the Monday to Thursday before it and called them taught. A lesson whose days are past is now "taught" only when a check-in said so; otherwise its days are past.
- The units are asked for about the days there are before the review, less about a week and a half of slack in a term (`slack`). Told to fit the units in every day, the model gave the solar system 41 days and a lesson for each planet; told the days were only a ceiling, it planned 32 of 67. The unit's lesson writer is now told that extra days go to investigations, labs and practice, never to a lesson for each example, and what only a later grade teaches, from Phase 132's grade line (`lessons_note`, passed as `plan_ahead.write_lessons(planning_note=)`).
- `plan_ahead.write_lessons` is the lesson call `suggest_lessons` made, moved out so the year uses the same writer; `span` and `board` now reach as many weeks as asked, up to a school year.
- Code holds the model's units to the class's standards: each code once, unknown ones dropped, a left-out code joins its topic's unit, 3 to 60 days a unit, cut in proportion when they do not fit (`settle_units`, `fit`). The teacher's own units keep their names and order, and only their days are the model's. A unit's lessons are fitted to its days on the teaching lessons, never its review or quiz (`fit_lessons`).
- Writing a unit locks only the year's row, because saving the plan locks the class on its own connection; the first version timed out on that.
- Alembic 0065 (`class_year_plans`). No student data goes to the model: standards, the grade and the subject, and unit names pass `scrub_students`.

Checked with the dev models in a browser, on a clean local stack with Ohio's grade 5 science standards copied in and a made-up 5th Grade Science class with two standards marked taught and 18 days off: Plan the year (10 seconds; four units of 13 to 18 days, 5 spare, the review Apr 5 to 9, lessons with investigations), Write its lessons now, a day more and Undo, running 2 days behind and Take 2 days from Light and Sound, a lesson's day more moving the year and naming it in Why the year moved, a unit added after the test, and Next Week's card writing Forces and Motion in 8 seconds and filling the rest of that week.

Not checked: Brian's own classes, the job runner writing a unit before a week it makes, and a unit with no lessons yet on the Calendar's month (the month shows the plan's written lessons only).

Tests: `tests/test_year_plan.py` (18), `dashboard/tests/yearPlan.test.mjs` (8).

## Phase 163 — Names IXL spells differently, and a class list that renumbers without moving anyone's work (2026-12-04)

Brian imported an IXL skill and two students who had done it got nothing. IXL spells them "Kae'den" and "Nicole"; his class list has "Kay'den" and "Nichole". Add from IXL pairs a name only when it is spelled the same, and the two were in a folded list of every unmatched IXL name, mixed with his other class. He then asked for suggestions, a way to update the class numbers (he had removed his first student, so the list ran 2 to 24), and a clear-the-class or reload-from-Classroom.

- **Add from IXL asks about a near spelling.** For each student of the class IXL did not find, Lulia names the one leftover IXL name spelled nearly the same (the same last name and a first name a letter or two off or a short form, or the same first name and a last name a letter or two off) and asks "Same student?". Yes pairs them on this computer, as a hand pick always did; No is remembered so it is not asked again. A name with two possible matches is never suggested. The rest are listed from the class's side, each with a choice of IXL's leftover names, nearest first. "Paired by you" lists each hand pick with Undo (`lib/nameMatch.mjs`, `ixlGrid.nearMatches`).
- **A student keeps their record when their number changes.** The class list page sends each student's id with their number (`keeps_ids`), and the server moves numbers, not records (`tools/class_list.py`). Before this, changing a number box and saving gave the student's papers and marks to whoever had held the new number. A new row is a new child, unless it is spelled the same as a student who left the list: then that student comes back with their own record, on whatever number.
- **Renumber 1 to N**: in the list's own order (closing gaps) or A to Z by last name. Each moved student shows "was #N", and the page says that on a master or spare copy, where students fill in their number, they use the new one.
- **Remove everyone** takes every student off the draft, with Put them back.
- **Update from Google Classroom** (in place of Copy) reads the linked courses' names (`GET /integrations/google/classroom/class-lists/{class_id}`, which writes nothing) and sets them beside the list: everyone in both keeps their record and number, new names get the next free numbers, students Classroom does not have come off, and a name spelled nearly the same as one of yours is a question that must be answered before saving. After Remove everyone it brings each student back with their own record.
- Nothing on the page is saved until Save list. A student taken off is retired, never deleted: their papers and grades stay, and they come back with them when added again by the same name.

What a reviewer should know:

- Without `keeps_ids` (a page from before this, Add from IXL's "add the students") the route behaves as it did: a number keeps its student when only the name changes, and `new_student` gives the number to someone else.
- Numbers move in one transaction with the class row locked first, as a Classroom copy does. A student in the way of a number the list gives someone else is retired below zero, as a replaced child always was.
- A Classroom copy (Settings, Lulia's list) now brings back a student retired below zero with their own record on a free number, where it used to add them again as someone new.
- The class number matters only to bubbles on a master or spare copy and to sort order: personal copies carry the student, never the number (decision 37).
- No migration, no model call.

Checked in a browser with made-up students on a clean local stack: renumbering 2-24 to 1-23 kept all 23 records; Update from Classroom (a stand-in course) added one, took one off and asked about one spelling; Remove everyone then Update brought all 23 back with no new record; Add from IXL with a Score Grid file asked about both spellings, paired one and undid it.

Not checked: a real Classroom course, and Brian's own class.

Tests: `tests/test_class_list.py` (5), `tests/test_google_class_lists.py` (2 new), `dashboard/tests/classList.test.mjs` (8), `dashboard/tests/ixlGrid.test.mjs` (1 new).

## Phase 162 — A PDF or Word quiz becomes a Google Form (2026-12-04)

Brian, on Create: "I want to upload a pdf or word doc to create a google forms quiz." Lulia could not: a worksheet a teacher uploads is kept only to print and scan, and a Google Form could only be made from a sheet Lulia wrote. Typed into Create, his sentence made a quiz on the topic "upload a pdf or word doc".

- **Where.** Under "Already have a worksheet or a quiz?" on Create's first screen: Make a Google Form from a file. A message that names a file and a Google Form opens the same window, with no model call (`create_orchestrator.file_request`). A quiz in a file with no word on where it is going gets both roads as buttons: a Google Form, or print and scan. The own-worksheet reply names the Form road too.
- **What is read.** A PDF, a Word file (.docx) or photos of the pages, up to 10 pages and 20 MB, and an answer key if it is a separate file. One call copies the questions as printed (`tools/file_quiz.py`): words, choices, answers, points, and the picture or table a question needs. Matching becomes one question an item, lettered parts one question each, true or false a two-choice question, "select all that apply" its own kind. Nothing is rewritten.
- **Whose answers.** The key in the file, the key file beside it, or Lulia's. Lulia's are checked once more by text, and what it doubts, a question with no answer, an answer that is not one of the choices and a picture it could not bring over are listed above the quiz and named in the reply. The trust line says "From your file · answers from its key" or "· Lulia worked out the answers".
- **Pictures and tables.** A picture is cut from the page. The reader's box is only a guess, so the cut grows to hold every picture or drawing the box mostly covers. A Word file's picture is taken as it is, by the `[picture N]` mark its place gets in the text (`office_reader.word_markdown_with_pictures`). They are kept privately and drawn by a new `file_picture` visual, so the page, its PDF, Word and PowerPoint copies and the Form all show them. A Word table a question needs is drawn as a table.
- **What it is afterwards.** An ordinary quiz of the thread (`quiz_test`, the whole content stored), with Google Form first under Save to. Click a question to change it, change it by message, check the key, print it. The Form is the Form any quiz gets.
- **On the Form.** A question that asks for a sentence is always left for the teacher to mark. A select-all question is a checkbox question, marked only when the key names every right box (this holds for every Form, not only these). A key with no answer never marks a student wrong.
- **A file with no questions** (notes, a reading) stores nothing. Lulia says so, says what it is about, and offers to write a quiz on that in its own words.

What a reviewer should know:

- The quiz is marked as the teacher's file (`work_order.source = 'teacher_file'`). It is never shared with other teachers (409, as for an own worksheet) and is not written into the class's history of what Lulia made.
- Words from a file are stored the way typed words are (`sheet_editor.clean_text`), since the templates print question text as stored.
- A refine may only copy a file picture the sheet already has; `picture_uri` reads only keys of its own shape.
- `POST /create/turns/file` is a Create turn (action `from_file`): a file Lulia cannot read is a reply in the thread. A teacher has 25 readings a day (`FILE_QUIZ_DAILY_READS`).
- No migration, no new job. One model call a file, and a second, small one when Lulia worked out answers.

Checked: with the real model on a local stack, a two-page text PDF (12 questions and both pictures in 21 s), the same with a key page and with the key as a separate file (answers from the key), a crooked grey scan of it (same 12 questions, pictures cut from guessed boxes), a Word file with a picture and a table (7 questions in 13 s) and a page of notes (no questions, 2 s). Every answer was right. In a browser: the button, the typed request, both uploads, the quiz in the pane with Google Form first, a change by message that kept both pictures, and a refused share.

Not checked: a real teacher's file; the Form in real Google (the local stack has no Google account); a file near the 10-page limit.

Tests: `tests/test_file_quiz.py` (46), `dashboard/tests/fileQuiz.test.mjs` (4).

## Phase 161 — A change that is asked for is made, or the teacher is told it was not (2026-12-04)

On Create, Brian pasted a picture of a coordinate grid from his sheet and wrote "use the full width of the sheet. make the grid and grid boxes bigger students should see all 4 quadrants with the origin centered". Lulia answered "Done. Changed question 4. This is v2", and v2 looked the same as v1. Three causes. A first pass fixed them for a coordinate grid only; Brian read its list of what was left and said it was not all fixed, so the same request now works for every drawing, for the page's print and for room to work.

- **"All 4 quadrants" was read as question 4.** Any bare number from 1 to the question count was taken as a named question, and a refine that names questions rejects a change to any other, so the retry was told to change question 4 only. "From -5 to 5" read as question 5 and "up to 10" as question 10 in the same way. A number is now a question only when the words make it one (`assignment_refiner._expand_named_questions`): after "question", "number", "#", "Q" or "the answer to"; or bare, when the word before it is not an amount word ("all", "to", "by", "is") or a sign, the word after it is not something being counted ("quadrants", "decimal places"), and one side gives a reason ("make 3 easier", "fix 1 and 3"). "The first 3" and "the last 2 questions" name those questions, and "make the first 3 questions easier" is no longer read as "make it 3 questions". When the words do not settle it, the number is not a question: that only drops the guard, where the wrong guess held the whole change to one question.
- **A drawing had one size.** Any drawing now takes `"size": "large"` (about a third bigger) or `"full"` (as wide as the page allows, at most a little over twice as big). A coordinate grid is drawn afresh at its size, so its lines stay hairlines: large is 380 px (two questions still print to a page) and full 640 px, both chosen from a measured Letter page. Every other drawing that is one SVG is the same drawing scaled through its viewBox, and a row of picture cards is zoomed on a sheet. Tables and Mermaid diagrams flow as text and keep their size; `visual_renderer.can_resize` says which drawings a size changes, and a size that would change nothing is dropped, so nobody is told a drawing grew when it did not. With no size a drawing is drawn as before.
- **A grid's boxes are square and big enough to count.** A grid was always a 280 px square, so six across and five up drew boxes taller than wide. Boxes are now square whatever the two ranges, and never under 17 px (about the 5 mm of squared paper): a grid of many boxes grows to fit them, up to the large size. A grid from -10 to 10 prints at 376 px instead of 280; a grid whose two ranges match and has 14 boxes or fewer draws byte for byte as before.
- **Bigger print and room to show work.** A sheet may carry `"layout": {"text_size": "large" | "extra_large", "work_space": "medium" | "large"}`. Both are a stylesheet added after the render, as the ink saver is, so every look takes them (`template_renderer.apply_page_layout`): the directions, boxes and stems grow by zoom, and the answer line gets about an inch, or two and a half, of blank room over it. On a worksheet and a quiz; a packet's boxes, a half-page ticket and task cards keep their page, and say so (`FIXED_PAGE`). A layout a sheet has stays through later changes unless the request takes it off ("normal").
- **How a bigger drawing sits on the page.** It never changes whether a sheet prints two across: on such a sheet it takes a row of its own and the rest stay in pairs (`own_row`). A full-size drawing on the first question, under a worked example, would start on page two and leave page one a header and a box: in print only, that drawing is held to the height left on page one (`first_drawing_cap`, worked out from the words before it, never measured), and on screen it is full size like the rest. A flex column that lets the drawing shrink to fit was tried first: Chromium does not shrink it across a page break and the drawing printed over the next question.
- **"Done" was said whatever happened.** A refine that came back with the sheet as it was stored a second copy and reported "Done. Updated the sheet text." It now tries once more with the stronger model, and if nothing changes again it stores nothing and tells the teacher what can be asked for (`NOTHING_CHANGED`). The editor's rules say how a page can change and to change nothing else instead. When something did change, the reply says what: "Made the drawings bigger on questions 1, 3, 5 and 8", "The page now has bigger print and more room to show work".
- **Around those.** A grid moved to another range must still hold its points: one left outside is named and sent back (`visual_renderer.off_grid`). A question whose drawing changed only in size or range (`layout_keys`) has the same answer, so it skips the answer check and keeps its key item whole, accepted answers included. The schema block tells the writer to give a four-quadrant grid one number on every side, and to use a size or a layout only when the teacher asks.

Checked. His session run again through Create's own turn code (`create_orchestrator.run_turn`) on a clean stack with the production model setup (Terra and Luna, Sonnet as judge) and a pasted picture of the first grid: the sheet was written by the real crew, and his message got "I see a coordinate grid with two labeled points in the first quadrant. Done. Made the drawings bigger on questions 1, 3, 5 and 8." with all four grids full size on screen (640 px, was 308), every answer unchanged, in 29 s. "Make the print bigger and leave room for students to show their work" set both (stems 14 px to 16.8, answer lines 26 px to 106). "Use a fancier font and make the margins smaller" got the plain answer and stored nothing. Printed and looked at in the classic sheet and all four looks: with a five-step worked example, 10 grid questions are 6 pages at the usual size, 6 at large and 10 at full, with question one on page one; on a grade 4 sheet printed two across, one full-size number line takes its own row and the sheet stays one page; a grade 1 sheet with bigger pictures and a full-size ten frame prints one to a row.

Not done: his real sheet was not re-run (it is on the live site). The job runner was not part of the run (the sheet was written in the same process). Fonts, colours, margins and the number of columns cannot be asked for. Page settings are not carried into the Word, Google and student-slides copies of a sheet (a bigger drawing is). Under a long worked example, or with bigger print and work space together, a full-size first question still starts on page two. A grid with more than 14 boxes across now prints bigger, so such a sheet made before this prints on more pages when it is next changed.

Tests: `tests/test_refine_layout_requests.py` (76).

## Phase 160 — Make something from a day's lesson, in that day's window (2026-12-03)

Brian opened Friday's lesson on Next Week (Find Distance on the Coordinate Plane, 6th grade math): "This tells me what to do and how to do it but doesnt give me any materials to create ... i wanted a work sheet, google slides or something for this lesson plan is there an easy way to make it happen?" The day had only a warm-up because his HMH book covers that lesson's worksheet and exit ticket, so Next Week makes neither, and slides are only made from a finished sheet. A sheet could be asked for in the change box under the pack, made from the HMH tab of Curriculum, or made from Create's lesson card on the right day, but the window he was reading had no button.

- **A Make row in the day's window.** Under the day's planned sheets on Next Week, and in the Calendar's lesson window: Worksheet, Slides to teach from, Slides students fill in, and More (`components/next-week/MakeForLesson.jsx`). One press opens Create, which makes it at once from that lesson, on its standards, and puts it on the Calendar for that day. Slides are Google Slides when Google Drive is connected, as on Create's first screen (`makeChoices.quickMakes`). More opens the same window Curriculum has (`MakeChoices`): the other kinds, the file, and the class's level.
- **Nothing new makes anything.** Each button is a link to Create (`makeChoices.dayTarget`, `makeHref`) that sends the `from_day` turn Create's own lesson card sends (Phase 140), so a sheet made here is written, checked, dated and listed like any other.
- **The lesson on screen is the one made, in a preview too.** The link names the week it came from (`plan_id`). That plan decides its own days even before it is approved (`today_lesson.named_last`), and over an older approved plan for the same day, as when a week is being started over. It is read only as that teacher's plan of that class, and never when the week was started over or turned down; anything else falls back to the class's approved plans and calendar, as before. The date is the plan's Monday plus the weekday, the Calendar's own rule.
- **A plan day is written from its plain topic.** Create's lesson card used the plan's title as the topic ("Across the Axis: Map a Distance"), while the week's own sheets are written from the day's plain topic ("Find Distance on the Coordinate Plane"). A sheet made for a plan day now uses the plain topic too, and the title only when the day has none (`today_lesson._for_model`; the Calendar's lesson carries `topic`). The thread and the card keep the teacher's title, a textbook lesson is still named by its publisher, and a topic a student's name is found in is still kept from the writer.
- **What HMH covers still is not made unasked.** `day_shape.hmh_covers` is unchanged: it stops Next Week making a second worksheet by itself, and the note in the window still says so. The row is how a teacher asks for one anyway.

No migration, no new model call.

Checked in a browser on a throwaway stack with a made-up 6th grade math class and week: the row shows in Friday's window while the week is a preview and after it is approved, and in the Calendar's lesson window; More opens the Make window with the kinds, the file and the level; pressing Worksheet, then Slides to teach from, opened Create, which answered "Requested slides to teach from on Find Distance on the Coordinate Plane (6.NS.8, 6.G.3) ... It goes on your Calendar for Friday, Dec 4" and stored each request dated 2026-12-04 from the preview's own Friday. Against a real database, the week on screen decided its day over an approved one, another teacher naming it got nothing, and a week that was turned down was passed over. Not checked: a finished sheet from the press (that stack has no job runner or model keys; from there it is Create's existing path), Brian's own HMH class on the live site, and Google Slides with Drive connected. Tests: `tests/test_today_lesson.py` (20), `dashboard/tests/makeChoices.test.mjs` (10).

## Phase 159 — On a Classroom assignment, only a student who did not turn it in is missing (2026-12-04)

Brian's gradebook marked 20 of his 6th grade science students Missing on "Animal body systems", while Classroom showed 17 turned in and 6 not. A sheet's column marked every student with no Lulia paper Missing once it had any paper, which is right for a scanned stack, where the whole pile comes in at once. A Classroom assignment is graded a few copies at a time, and he had graded 3.

- **Lulia keeps who turned it in.** Each time it asks Classroom (the assignment's copies on Grade from Classroom, or one student's copy from a gradebook cell), it stores each matched student's yes or no in `classroom_turn_ins`, by Lulia's own student id only: no name, no Google id, no file (alembic 0064). A student Classroom no longer lists is forgotten.
- **The gradebook reads it.** On a column graded from Classroom, a student with no paper is Missing only when Classroom last said they had not turned it in; one who turned it in shows **Turned in** (graded from Classroom next), and one Lulia has not asked about shows nothing. The column heading counts the copies "turned in to grade", and the missing-work list and the school export say "Not turned in on Classroom". Scanned sheets keep their rule.

Checked with a stand-in Classroom: before Lulia asks, nobody is missing; after, only the student who had not turned it in; a student who turns it in later, or leaves the course, changes on the next look; a graded copy takes the place of Turned in. Tests: `tests/test_classroom_work.py`, `tests/test_missing_work.py`, `dashboard/tests/gradebook.test.mjs`.

## Phase 158 — The version the class got, downloaded the way Google hands it over (2026-12-04)

After Phase 155 went live, Brian's Animal Body Systems setup found one box, Date on the cover, and the key could not be saved ("Grade at least one box"). Lulia now read the tables, but the file it opens had the answers typed into it after the class got its copies, and the earlier blank version never came in. Lulia skipped it without a word: the live logs show no error, and Google calls are not logged. An export link is answered with a redirect to another Google address, and httpx drops the token on a redirect to another host, so what came back was most likely a sign-in page that was not slides.

- **Google's redirects are followed with the token, on Google's addresses only.** `GoogleAPI.google_file` follows an export link's redirects itself and sends the token only to `docs.google.com`, `drive.google.com`, `www.googleapis.com` and `*.googleusercontent.com` (`google_file_host`); a redirect anywhere else is refused before anything is sent. A download that is not a PowerPoint file (it does not start with `PK`) is passed over.
- **More than one earlier version is tried.** The version saved last before the assignment was posted comes first, then the one before it, then the first saved after it (an assignment drafted before the slides were finished), four at most (`classroom_work._earlier_layout`). Lulia stops at the first version the class got that has more boxes than the file now.
- **Every step is logged, with no file contents:** why a file counts as unchanged since it was assigned, how many versions Drive lists and which are tried, and for each one whether it had an export link, downloaded, read as slides and how many boxes it had. The next miss says which step failed.
- **The teacher is told when Google gives no earlier version.** Instead of a key of left-over boxes, the setup says the slides were changed after they were assigned and Google would not give the version the class got, and to clear the answers typed into the slides and read them again (`changed_after`); with no box left, Find the boxes says the same.

Checked with a stand-in Google: a redirect to Google's file server keeps the token, a redirect elsewhere is refused unsent, a version that downloads as a sign-in page is passed over for the one before it, and a file Google gives no version of says so. Not checked against real Drive yet: after the release, Read the slides again on that assignment, and the logs show each step. Tests: `tests/test_own_slides.py`.

## Phase 157 — A shelf of games: loop cards, around the room, words and a top-up (2026-12-03)

Brian, with the Games page open on his 6th Grade Science class: one sheet, "3 bingo squares", and a greyed-out Make the game. "I feel like the game feature can be better and provide more of an option for games." The game's own rules, run over the stored sheets in the dev database that record a subject, showed why the page ran dry: 19% of 354 math questions and 20% of 1,448 science questions could be a bingo square (drawings in math, long answers in science), and 2 of 46 math sheets and 3 of 146 science sheets had enough for bingo alone. He approved a mockup (`docs/mockups/games-shelf.html`) and this is that page.

- **Pick a game.** Make a game now starts with a shelf: Quiz board, Bingo, Loop cards and Around the room, with a filter for No screen, On my laptop and Out of their seats. Picking one shows how it plays in three steps and an example of what it prints or shows (`components/games/GameShelf.jsx`). The page used to ask "How will you play?", where each answer was secretly one game.
- **Loop cards.** Every student holds a card that says "I have" one answer and asks one question. The student with the star reads their question, whoever holds the answer says "I have" and reads theirs, and the loop ends back at the star; the class times it and tries to beat the time. It prints a page for the teacher with the loop in order and a line for the time, then the cards eight to a page. The game has a card a student when the class has that many answers, and never more than 30; with fewer cards than students, pairs share one.
- **Around the room.** The same loop on the walls: each wall card has the answer to another card at the top, a letter, and its own question. A pair answers a card, finds the card with that answer, and is done when it is back where it started; an answer on no card is wrong. It prints the teacher's key with the order of the letters, up to 12 wall cards two to a page in the order of the alphabet, and recording strips four to a page. The letters are mixed, so the loop is not the alphabet.
- **Words we've learned.** A third place for questions to come from: the word lists already on the class's sheets (`class_games.sheet_words`, from `scaffolds.vocabulary_box`). The meaning is read out and the word is the answer, in any of the four games, with no model call. A word whose meaning says the word is left out, and a word is listed once, under its newest sheet. The words of the last two weeks start ticked.
- **Keep these and let Lulia write the rest.** When the ticked sheets or words are too few for the game, the page no longer stops at a grey button: it says what they have and offers to keep them and write only what is missing (never fewer than 4, up to 16 squares or cards and 12 wall cards; the writer is asked for two to spare, because a written question can repeat a kept one). The extra questions are a task cards sheet through the same writer, checker and daily limit as before; the kept ones go in first, and a written question that repeats one is dropped. The writer is told which answers are taken. The topic is the titles of the sheets the kept questions came from, and a title or an answer with a student's name in it is never sent (decision 10). If the extra sheet fails, the game is made from the teacher's own when they are enough, and says so.
- **A sheet with nothing to use says why.** A sheet whose questions need a drawing, a passage or the page was left off the list, so a class looked as if it had one sheet. It is now listed, greyed, with the reason (`class_games.sheet_read`).
- **Under the page.** `class_games.game` (alembic 0063, `scripts/init.sql`) names the game; `way` still says laptop or paper. The column is empty on a row an older API wrote and is read through `game_of`, so a release can go back. `POST /class-games/classes/{id}` takes `game`, `word_ids` and `topup`, and still takes a request that names only `way`. `POST /class-games/{id}/print` prints whichever paper game it is. CLAUDE.md gains decision 78.

Checked in a browser on a clean local stack with a made-up class of 24 students and four science sheets: the shelf and its filters; bingo from three sheets with a quiet offer of 5 more; with one sheet unticked, the bar "These sheets have 6 bingo squares. Bingo needs 8." and Keep these 6 and let Lulia write 10 more; that game waiting, then ready with the class's 6 first and 9 of Lulia's (the tenth repeated a kept question and was dropped, which is why the writer is now asked for two to spare); the same request ending in a plain sentence when the extra sheet failed; loop cards from the class's 16 words, with the example on the page made of those words; around the room from the sheets, 12 of 21; a quiz board from words, which says "Read this meaning out. Which word is it?"; a sheet that needs its diagram listed with the reason; and the other class's Games page with only its own sheet, no words and no games. The printed pages were looked at as pictures: the loop's page for the teacher and its cards, and the wall game's key, wall cards and strips. After that look the loop cards' type was made larger and they print in a mixed order. The extra sheet's progress was set by hand in the database, because that stack has no job runner. Not checked: a real model writing a top-up's questions, the pages on a real printer, and a class playing either new game. Tests: `tests/test_class_games.py` (58), `dashboard/tests/classGames.test.mjs` (19); the whole suite on a clean stack, 2,311 passed.

## Phase 156 — A class card says where the class is and how it did (2026-12-03)

Brian, looking at Classes on the live site: "teacher looks at this and sees 'sheets' and 'approved' how is that helpful?" It was not. Both numbers were running totals of what is stored: "sheets" counted every finished item filed in the class or printed for it, slide decks and every saved version included, and "approved" counted student papers, so a class read "4 sheets, 45 approved".

- **The lesson the class is on.** A card's first line is Today and the lesson built for today. With none today it is Next lesson with its day, and when the week's lessons are behind it, Last lesson with its day. With nothing built it says No lessons planned yet. The lessons come from `teacher_calendar.lessons_by_date`, the reader behind the folder's This week tab, so the card and the tab agree; a day off holds no lesson, and at the weekend the card looks at the coming week (`class_folder.school_week`, `lesson_now`). The browser sends its own date (`?today=`), because the server's day is a different day for part of every evening.
- **How the last graded sheet went.** The second line names the sheet whose papers were approved most recently, the day, the class's average, how many papers that is, and how many scored under 70%. It is worked out by the gradebook's own rules (`class_folder.sheet_result` through `gradebook.cell_for`): approved papers and typed scores count, a draft or an excuse does not, and a score typed over a paper counts instead of it, so the card and the gradebook column show the same average. A sheet hidden in the gradebook is passed over. Nothing approved yet, no line.
- **What went.** The sheets and approved counts are gone from the card and `approved` from `GET /class-folders`. The number of students moved up beside the grade and subject, and reads No class list yet when there is none. A class with nothing in it says Nothing made for this class yet. The "N to approve" badge stays as it was.
- **Off the event loop.** `GET /class-folders` is a plain `def` now that it reads more (five queries for every class together, whatever the number of classes).

Checked in a browser on a clean local stack with six made-up classes: today's lesson, a next lesson, a last lesson, no plan, a class with nothing made, a class with no list, 5 to approve, "Average 83% on 18 papers · 3 under 70%", and "90% on 1 paper". Not looked at on Brian's real account. Typed-only columns (an IXL score, a lab) are never the last graded sheet: only a sheet with approved papers is. Tests: `tests/test_class_folders.py` (12), `dashboard/tests/classCard.test.mjs` (3).

## Phase 155 — Answer boxes in tables, and slides read as the class got them (2026-12-03)

Brian set up his 6th grade "Lesson 3 Animal Body Systems (6.LS.4)" slides on Grade from Classroom and Lulia said it "found no empty boxes for students to type in on these slides." Every place to type on those slides is a yellow table cell, and Lulia read a table as one block of text, so an empty cell was never a box. The file Lulia was given also had answers typed into nearly every cell after the class got its copies (Drive's revision 1078 on 12/02), while the copies were made on 12/01 from revision 3.

- **A table is read cell by cell.** `slide_answers.read_deck` turns each cell into its own shape, named after its table and its place (`Table 3 [r1c2]`, `cell_place`), placed from the column widths and row heights, with a merged cell read once across its span. An empty cell is a box like an empty text box; a cell with words is one of the slide's lines.
- **A cell's label is its row and its heading.** In a grid the label is the row's first cell and the top row's heading ("Tissue — Definition (your own words)", "Respiratory — Main organs"); a cell under a question in a one-column table takes the question above it ("1. What job do gills and lungs both do?"). The judge's question text leaves the row and heading words out of the context, since the label already says them.
- **A student's cell is found by name.** A copy's rows grow when a student types a long answer, which moves every row under it, so a table cell is matched by its name, else by its row and column when only one table on the slide has that cell, before position.
- **Slides read as they were when the class got them.** When the file changed after the assignment was posted (`creationTime`, or `scheduledTime` when later), Find the boxes also reads the last version Drive saved before then (`classroom_work._as_assigned`: the revisions list, then the revision's PowerPoint export link, fetched only from Google's own addresses) and learns whichever version has more boxes. The setup says so: "Boxes on your slides were filled in after you assigned them, so Lulia read the slides as they were on December 1, when your class got them." Uses the Drive connection's existing `drive.file` permission.
- **A Name box keeps its slide's stray typing unread.** A cover with a Name cell and a Date cell now has a box on it, so a student's name typed in the Name cell or beside "Name:" could have been read as typing near the Date box. The Name box is stored (`slides[].names`) and taken first when a copy is read, and typing outside the boxes is not read on a slide that has one (decision 10).

Checked against a deck built like his (Name and Date, the levels table, vocabulary, organ systems, gills questions, the exit ticket): 28 boxes with the expected labels, read back after rows grew and after Google renamed the tables. Not checked on his real file: Drive's revision export and a real Google copy. Tests: `tests/test_own_slides.py`.

## Phase 154 — A class's materials as lessons, each named in words (2026-12-03)

Brian, looking at a class's Materials tab on the live site: "i need a better way of organizing this. feedback and suggestions. I also cant tell between warm up and worksheet". The tab listed every sheet by the day it was made. Each had a one-letter badge, W for a worksheet and U for a warm-up, and a warm-up's title is the lesson before's topic, so it read as yesterday's worksheet. The two days of a two-day lesson were two lines with the same name, and nothing said which day a sheet was for. He approved a mockup.

- **A card a lesson.** Materials shows the class's lessons (`GET /class-folders/{id}/lessons`, `tools/class_materials.py`, no model): a card for each teaching day, titled by the lesson the class's approved plan puts on it (the Calendar's lesson), else by the day's worksheet. Inside are the lesson's materials in the order they are used: warm-up, teacher guide, slides, worksheet and the rest, exit ticket last. A lesson on days in a row is one card ("Mon Nov 30 – Tue Dec 1 · 2-day lesson") and two of a kind say their day ("Exit ticket · Day 2"). A version, a deck or student slides made from a sheet are on the sheet's day. Sections are This week with today's card outlined, Coming up (with a line to plan next week when nothing is made for it), Earlier folded into one line a week, and Not on the calendar, grouped by topic.
- **Every kind in words with its own icon.** Warm-up is an orange sunrise, Worksheet a green pencil, Exit ticket a ticket, Teacher guide a book, Slides a screen, Student slides a laptop. A reteach, challenge or fluency sheet is named for its job, not as a worksheet (`work_order.sheet_job`), and a game's task cards are Game questions. The same names and icons replace the letters on the Calendar, the Classes page's tray and the class's This week tab (`lib/materialKinds.mjs`, `components/MaterialBadge.jsx`; the server's `class_materials.kind_of` gives the same kinds). "Sheet" became "Worksheet".
- **What each thing is and what happened to it.** A warm-up says which lesson it reviews ("Reviews Wednesday's lesson"), from its own topic matched to an earlier card. A sheet says printed, scanned or approved for this class (any version's prints and papers count), an edited one says "You edited it today" in place of "version 3", and a card's corner says what is left ("3 to approve", "Not printed yet", "All approved"). A sheet for today or a day ahead that is not printed has the coloured Print button ("Print for Friday"). Anything else opens.
- **Find and filter.** A search box takes words of a lesson, a kind, a weekday, a date or "not printed", and the filters are the kinds the class has (Warm-ups, Worksheets, Exit tickets, Slides and so on).
- **One list, not two.** The Phase 153 Sheets to print list and the Everything list are now this one view (`components/classes/ClassMaterials.jsx`; `PrintShelf.jsx` is gone). A sheet filed in no class stays in the Classes page's tray rather than showing in every class (decision 41). Scan's print-first card still reads `GET /class-folders/{id}/printable`. A sheet with no day is never nudged to print.
- **A day in lesson order, with its student slides.** On the Calendar and the class's This week tab a day's materials are in the order a lesson uses them (`inLessonOrder`). Student slides made from a day's sheet were missing from the Calendar, because its query took them for a newer version of the worksheet; they are now a material of their own (`teacher_calendar`, grouped by how a sheet is given).

No model, no migration. Checked in a browser on a clean local stack with a made-up class of 24 students and a week of materials: a two-day lesson as one card with its exit tickets as Day 1 and Day 2, Wednesday's warm-up reading "Reviews Tuesday's lesson" and Thursday's "Reviews Wednesday's lesson", today's card outlined with one coloured Print, the Warm-ups filter, a search for "tuesday exit" opening an earlier week, the print window opening with the class chosen, and the icons and lesson order on the Calendar and This week. Not checked: on the live site, a real print turning a card to printed (the made-up sheets had no answer key, so they print without codes), and Brian's own classes. Tests: `tests/test_class_materials.py` (11), `tests/test_teacher_calendar.py`, `dashboard/tests/classMaterials.test.mjs` (8), `dashboard/tests/printShelf.test.mjs`.

## Phase 153 — Printing moves out of Scan: the class's sheets and the Calendar print, Scan only scans (2026-12-03)

Brian, looking at the Scan page, where "1. Print for a class" filled the first screen and the tray was below it: "I feel like printing materials for the class is in the wrong spot here. This is "scan and grade" feature." A teacher prints days before the papers come back, and comes to this page with a stack in hand. He chose the first three of four suggestions.

- **Scan & Grade only scans.** The page is titled Scan & Grade and opens on the tray, with the results under it. Printing is one line above the tray ("Papers have to be printed from Lulia, so each page has its code." with Print sheets and Class list). A class that has nothing printed and no paper back is told so in a card with a Print sheets button, because that is the one time printing comes first (`printedAny` in `lib/printShelf.mjs`). The buttons that open the page say Scan & Grade everywhere.
- **The print list is in the class's Materials.** A class folder's Materials tab opens on Sheets to print: the Phase 135 list (a lesson a line, each sheet once at its newest version, its day, and printed, scanned and approved), moved from Scan as `components/classes/PrintShelf.jsx`. Each sheet is two buttons in one: its kind opens the sheet, Print opens the Print window. Upload my own worksheet sits beside it, and Everything, Slides, Teacher guides and Activities are the other choices, as before. Printing a sheet no longer blanks the list while it reloads, and a failed load says so with Try again (decision 72).
- **Print from the Calendar.** Each sheet on a day has a Print button, and a sheet already printed for the class says Printed, with the day in its tooltip. Slides, student slides, teacher guides and online activities have none (`print_shelf.can_print`). `GET /teacher-calendar/days` gives each material `printable` and `printed_at`: the first print for this class of any version of the sheet, so a sheet printed and then edited still reads as printed, and a print for another class does not count. No model, no migration.
- **Every print is still the same print.** All three places open `PrintDialog` and `POST /assignments/{id}/print`, so a copy's code carries its class as before (decision 39).

Checked in a browser on a clean local stack with made-up students: Scan & Grade with the tray on the first screen, the print-first card for a class with nothing printed, Materials opening on Sheets to print, a print from the list and one from the Calendar each turning the sheet to printed, and no Print button on a teacher guide, student slides or a slide deck. Not checked: on the live site, or on paper. Left as it was: student slides are listed among Sheets to print as a worksheet, as they were on Scan, and the class folder's This week tab has no Print buttons. Not built: the fourth suggestion, a list on Scan of sheets that are printed and not back yet. Tests: `tests/test_teacher_calendar.py`, `tests/test_print_shelf.py`, `dashboard/tests/printShelf.test.mjs`.

## Phase 152 — Games for a class: a quiz board on the teacher's laptop, or bingo on paper (2026-12-03)

Brian: "my 6th grade math class needs a break from lecture, worksheet, IXL's ect...I am trying to figure How can play a game today." He has no projector, and he asked that nothing cross between classes: "i need each class environment to remain isolated. I just need a feature on the side panel where I can create a game of what I want for that specific grade and what i am teaching." This is the first version he approved: the menu entry, the laptop way and the paper way. Chromebooks come later.

- **Games in the menu.** `/games` is the open class's own page: Make a game, and This class's games under it. The grade and subject are the class's, a game is listed and opened only in its class, and a click on another class's tab leaves a game for that class's own Games page (`classRoutes`, `routeModes`; decision 64). Another teacher's game reads as not found.
- **How will you play?** On my laptop is a quiz board on the teacher's own screen: rows of 100, 200 and 300 point tiles, two to six teams with names the teacher can change, and for each question Read this out, the answer, and Who got it? The teacher taps the teams that got it; Undo takes a mis-tap back, points can be added or taken by hand, and answers can be hidden until tapped for a room that can see the screen. The score is saved as it changes, so the page opened again offers Carry on. On paper is bingo: a calling sheet for the teacher (every question with its answer and a box to tick) and a different card for every student, two to a page with a line to cut on; 8 answers make 3 by 3 cards, 16 make 4 by 4 and 24 make 5 by 5. The cards default to one a student and two spare, and the same game prints the same cards every time.
- **What is it about?** From sheets we've done uses the questions and keys the class already has, through `answer_rules.grading_key`, so a key the teacher fixed is the fixed one. The sheets of the last two weeks start ticked, each says how many of its questions a game can use, and the game is ready at once with no model call. Lulia writes the questions takes a topic or a standard in the teacher's words, prefilled with what the class is on today when Lulia knows it (`today_lesson.for_create`); the questions are written as a task cards sheet through the same writer, checker and daily limit as Create (`enqueue_generation`, `class_games.WRITER_NOTE`), the page shows the stage, and the game is ready when the sheet is. A topic with a student's name in it is refused before anything is sent (decision 10).
- **Only what can be read aloud.** `class_games.unfit` leaves out a question with a drawing, one about a passage, one that says circle, shade or draw, one that asks for an explanation, one whose answer is long, and a lone choice letter. The teacher sees every question and its answer before playing and can take any out; the sheet it came from is not changed. On a bingo card one number is one square however it is written and whatever it counts: a first printing had "$0.25" and "0.25", and "8" and "8 pages per day", as separate squares of one card.
- **What a game does not touch.** A score is a team's. It is never a grade and never goes in the gradebook, mastery or Lulia's list (decisions 40 and 52), and no student's name is used. Today's lesson stays where it is on the Calendar, and nothing is marked as taught. The shelved live games (`routers/games.py`, the `game_*` tables, `/api/v1/games`) are untouched; this is `/api/v1/class-games` and the `class_games` table (alembic 0062, and `scripts/init.sql`).

Checked in a browser on a clean local stack with made-up students: a laptop game from three sheets (award, Undo, reload to Carry on with the score kept), the 5th Grade Science tab showing only its own sheet and no games, a bingo game whose PDF opened as one calling page and seven pages of cards for 14 cards, Take out (24 questions to 23, and the cards from 5 by 5 to 4 by 4), Remove, and the writing, ready and failed screens of a game Lulia writes (the writer's progress was set by hand in the database: that stack has no job runner). Not checked: a real model writing a game's questions, and the cards on a real printer. Tests: `tests/test_class_games.py` (40), `dashboard/tests/classGames.test.mjs` (16), `dashboard/tests/classRoutes.test.mjs`.

## Phase 151 — Print a sheet for one student (2026-12-03)

Brian needed to reprint an assignment for one student, and Lulia had him print the whole class and pick the pages out in the printer's own dialog.

- **Only the students I choose.** The Print window has a third choice beside A copy for each student and One master: tick one student or several from the class list. Each gets the personal copy a class set gives them, with their name and the same scan code (`kind: "students"`, `student_ids` on `POST /assignments/{id}/print`; `sheet_codes.ensure_coded_pdf(kind="students")`), so the reprint scanned is that student's paper and files itself like the rest of the stack. A copy for a student not on the class list is refused, and a name ticked twice prints once. The choice is a one-off: the next print opens on the class's usual choice.
- **From the gradebook.** A sheet's cell for a student with no paper has Print a copy for (their first name), which opens the Print window with that student already ticked.

Checked in a browser with made-up students: Print a copy for Cal opened the window with Cal ticked, and the PDF held only Cal's two pages with his name and his own code. If the original and the reprint are both scanned in one stack, the second is reported as scanned twice, as it always has been. Tests: `tests/test_print_for_class.py`, `dashboard/tests/printChoices.test.mjs`.

## Phase 150 — Mark missing saves and closes, and a missing-work list as Excel or a Google Sheet (2026-12-03)

Brian, in the gradebook: after Mark missing the box stayed open with an empty Points box, and pressing Save there said "Type the points, for example 8." He asked for Mark missing to save and close, and for a file with each student's name and the assignment they are missing, as a Google Sheet or Excel.

- **Missing, Excuse and Clear save and close.** In the cell popover these buttons leave nothing to type, so after the save the box closes and a line says what was kept ("Dee Park is marked missing for IXL 5.F.2."; `markedLine` in `lib/gradebook.mjs`, `markAndClose` in `CellPopover`). Typing a score still saves and opens the next student.
- **The missing-work list.** Export in the gradebook has a Missing work section, and the Missing card has Get the list, which opens it. Missing work (Excel) downloads `GET /gradebook/classes/{id}/missing.xlsx?term_id=` and Save to Google Sheets sends `sheet: "missing"` with the same term to `POST /google-exports` (Drive converts the same file, decision 49). The file has a Missing work tab with one row a missing piece of work (class number, student, assignment, date, kind of work, why it shows missing: marked missing, not in the scanned stack, no copy graded from Classroom yet) and a By student tab (each student, how many, and the list).
- **The same cells as the card.** `gradebook.missing_rows` reads `build`'s own cells for the term on screen: hidden columns, excused work and students who have left are left out, as the Missing card counts, so the file and the card agree (decision 52). No model; names and titles are stored as text, never as formulas (`office_sheets.missing_work_xlsx`).

Checked in a browser with made-up students on a clean local stack: Mark missing closed the box and the card went from 3 to 4, and the downloaded file held the same four rows. Saving to Google Sheets was checked with a stand-in for Google. Tests: `tests/test_missing_work.py`, `dashboard/tests/gradebook.test.mjs`.

## Phase 149 — Your own grade, or Missing, over a paper Lulia graded, and a link to the student's file (2026-12-03)

Brian, grading Classroom morning work: a student who turned in a blank copy showed 0/18 in the gradebook, and clicking it offered only Open paper and Excuse. He wanted to mark it missing, and to type a grade of his own, in the gradebook and on the paper's page (where the total read 11 of 18 points with no way to change it), and a link to the student's own slides (or doc, sheet or form) from the gradebook and while reviewing. Until now a typed score was refused wherever a paper was in ("This student's paper is scanned. Change its marks in Review."), and a missing mark was stored but never shown over a paper.

- **A typed score or a missing mark sets the paper aside.** `gradebook.cell_for` shows the teacher's mark over a paper Lulia graded, with the paper's own score beside it (`set_aside`), when the mark was made after the student's newest paper for the sheet came in (`sets_aside`, `newest_at`). New work turned in later is a newer paper and shows again. An excuse still covers any paper. The paper and its marks stay as they are, in Review; clearing the mark counts the paper again.
- **The gradebook popover.** A cell with a paper has Give a different score (it counts instead of Lulia's marks) and Mark missing beside Open paper and Excuse. A cell the teacher decided over a paper says so ("You typed this score. It counts in place of the paper Lulia graded (11/18).") and offers Use the paper's score and Open paper (`teacherMarkWords`, `asideScore`).
- **The paper's page.** Under the total, Give a different score saves the same gradebook mark, and a typed score, missing mark or excuse is shown there ("Gradebook: 15 of 18, typed by you"), with Use these marks to undo it (`gradebook` on `GET /submissions/{id}/review`, from `gradebook.marks_on_papers`).
- **A link to the student's own file.** A paper graded from Classroom carries its copy's link into the gradebook (`file_url` on the cell, from `classroom_papers`), and the popover offers Open their slides (doc, sheet or form, by the link: `googleFileName`). For a student with no paper on a sheet graded from Classroom, the popover asks Classroom for that one student's copy (`GET …/classroom/work/student-copy`, `classroom_work.student_copy`: the course's students and that student's submission, matched by name as grading matches them; nothing is read from the copy) and says whether it was turned in. The paper's page has the link under the student's name as well as in the slides panel. On a Classroom sheet, an empty cell says "No copy graded from Classroom yet." instead of "Not in the scanned stack."
- **The same rules everywhere.** `PUT …/marks` and `PUT …/marks/class` take a typed score where a paper is in, capped at twice what the sheet is out of (`_sheet_possible`). Scores sent to Classroom follow the gradebook: a typed score goes in place of the paper's, and an excused or missing paper sends nothing (`classroom_work.send_scores`). The browser agent's grade source leaves out a paper the teacher typed over or marked missing, as it does an excused one.

Not changed: the class folder's gradebook file still lists approved papers' own scores (decision 41), and a set-aside draft still waits in Review. Tests: `tests/test_gradebook.py`, `tests/test_classroom_work.py`, `tests/test_teacher_site_tasks.py`, `dashboard/tests/gradebook.test.mjs`.

## Phase 148 — A key drafted from the story, with no number badges for boxes (2026-12-02)

Brian, checking the key for his 11/19 Reading & Language morning work: Lulia said "The story is not provided" under every reading answer, though the story is the deck's second slide, and listed five boxes as "No answer required; no question is associated with this box."

- **The story reaches the draft.** `draft_key` sent the model only the slides with boxes, so a story on a slide of its own never reached it. Every slide's words go now, a slide with no boxes up to 6,000 characters (`PASSAGE_WORDS`), and the prompt says such a slide may hold the story the questions ask about. A line is stored up to 4,000 characters (`MAX_LINE`; it was 600), so a story in one text box is kept whole.
- **A number badge is not a box.** Each question's number sat on a coloured shape exactly its size, and the box finder skipped an empty shape only when the words on it were smaller. Words of the same size now make it a panel too (`_is_box`). On Brian's deck that took the boxes from 14 to 9.
- **A box no one answers starts unticked and says why.** The draft can mark a box `not_an_answer` (the light box under the directions on the title slide); it is stored ungraded with an empty answer and the note "Lulia thinks students do not answer in this box, so it is not graded. Tick it to grade it." (`own_slides._item`, `why_off` in the view).
- **Read the slides again.** Until the key is saved, the setup has a Read the slides again link (`POST …/own` with `again: true`, `own_slides.redo`): new boxes and a new draft in the same row, for slides changed since or a setup drafted before this fix. A saved key is never re-read (409 `key_saved`).

Checked on Brian's real deck (the template copy Classroom gave the class, read from Drive): 9 boxes, and one real draft gave all eight reading and language answers from the story with no "not sure" notes, and left the title-slide box unticked. Not checked in a browser. Tests: `tests/test_own_slides.py` (a badge deck with a long story, the story slide in the draft, read again until the key is saved).

## Phase 147 — The chooser asks only for files Lulia cannot open (2026-12-02)

Brian set up four morning work assignments with Grade several. The button said "Choose the 4 slides files", but Google's chooser listed only two: he had already chosen 11/19 and 11/20, and Google's chooser lists only the files Lulia cannot open yet. He asked whether he could choose them all at once, and for a "Select all" box.

- **Grade several counts only what is left to choose.** Before the setup step shows, Lulia asks which slides files it can open already (`POST /integrations/google/classroom/work/opened`, `classroom_work.opened_files`: the teacher's own Drive connection, which sees only files the teacher chose or Lulia made). The step says "Lulia can open 2 already, so the chooser opens on just the other 2" and the button reads "Choose the 2 slides files"; the chooser gets only those two. It asks again when the button is pressed.
- **No chooser when there is nothing to choose.** When Lulia can open every file, the step says so and the button is Find the boxes: Lulia goes straight to reading the slides.
- **If Lulia cannot tell** (the check fails), the step asks for every file, as it did before.
- **How to select several.** Google's chooser is Google's window, so Lulia cannot add a Select all box to it, and Google documents no shortcut for one. Each chooser button now says how: "Click the first, then hold Shift and click the last, or hold Ctrl (⌘ on a Mac) and click each one" (`chooserTip`), on Grade several's slides and copies steps and on one assignment's copies.

Checked in a browser with a stand-in Lulia API and a stand-in Google chooser: with two of four files open the chooser got only the other two; with all four open no chooser opened and all four setups ran; with the check failing the step asked for all four. Not checked against real Google. Tests: `tests/test_own_slides.py` (a file chosen before is reported, a bad id is refused), `dashboard/tests/classroomGrading.test.mjs` (13).

## Phase 146 — Grade several Classroom assignments at once (2026-12-02)

Brian, looking at a list of his own morning work assignments, each waiting with "set up grading first": "can i have it so I can have lulia grade multiple google classroom work assignments or all of them at once?" Each one had to be opened, set up, keyed, chosen and graded on its own.

- **Grade several** on Grade from Classroom: tick the assignments, or Select all with work turned in, and press Grade the N chosen (up to 40, the list's own limit). The chosen ones are in the address (`?several=course.work,…`), so opening one and coming back keeps the batch.
- **The same steps as one assignment, in order.** Every slides file of the teacher's own not set up yet opens in one Google chooser, and Lulia finds the boxes and drafts a key for each, two at a time; assignments that give the same file share one setup. A file Lulia cannot read, or one with no boxes, is left out and says why, and leaves the address so it is not asked for again. Then each key is checked in turn ("Check each key: 2 of 5", Save the key, then the next, or Leave this one out); nothing is graded before its key is saved. Then every turned-in copy across them opens in one chooser (50 at a time when there are more), and one button grades every paper (`gradeEach` with a group: a failure that belongs to one assignment, such as one whose questions cannot be found, leaves only that one's papers and the rest go on; a lost connection still stops everything).
- **A line for each assignment** says where it is: set up first, check the key, copies to choose, papers to grade, how many need the teacher, or why it stopped. Approve the N ready approves every unflagged paper of the batch at once; Review, sending scores and the key stay on each assignment's own page, reached by Open.
- The list gives a not-set-up assignment its slides file (`file_id`), so the setup chooser needs no extra request per assignment.

Every grade is still a draft until approved (decision 40), and the batch adds no server route. Checked in a browser against the real API with a stand-in Google: three assignments set up from one chooser (one left out as unreadable), two keys checked in turn, eight copies chosen at once with one left unselected, seven papers graded together and three approved. Not checked in a real Classroom yet. Tests: `dashboard/tests/classroomGrading.test.mjs` (12), `tests/test_own_slides.py`.

## Phase 145 — Plan up to four weeks ahead, with lessons that take longer (2026-12-02)

Brian: "I need to plan for more than a week. some lessons take longer." Next Week planned five days at a time, and a lesson's length was whatever its calendar said. He approved a mockup first.

- **Plan ahead** on Next Week: 1 to 4 weeks, kept for the class, with a line such as "20 teaching days · 11 lessons · through Fri, Jan 8. Winter break (Dec 21 – Jan 1) is skipped." A week with no school is passed over and shown as a strip (`plan_ahead.span`). Nothing about it is stored as dates: the board is worked out each time from the class's map, its check-ins and the lengths below (`GET /next-week/ahead`, no model).
- **Each lesson across its days**: one colour, "Day 2 of 3", and its sheets as chips (filled when made, dashed when planned). **− / +** on a lesson's last day gives it a day more or less; the lessons after it move a school day at a time, days off are passed over and a dated event keeps its day (`apply_lengths`, `pull`). The page says what moved, with Undo. A length is kept as a change in days (`class_lesson_days`, alembic 0061), never a date, so Next Week's own week, Create's Today card and the Calendar follow it, and a Drive re-sync keeps it.
- **A built week is never moved**: a change that would move one of its days is refused with the day it would move, and a lesson whose last day is built changes through How did this week go? or by starting that week over.
- **Approve the plan**: from then on, answering How did this week go? starts the next week, if nothing is planned for it: the job runner builds its preview the page's way and approves it, so its sheets follow what really happened (`plan-ahead/week.requested`, `inngest/functions/plan_ahead_week.py`). The check-in says "Lulia is making the week of Dec 7 now"; the board shows Lulia is planning this week now, Sheets being made now, then Pack made, and a week that could not be made says why with Try again. A week the teacher built by hand meanwhile is left alone.
- **One worksheet a lesson**: a day whose lesson began in a week already built gets no second worksheet or slides (`sheet_made`, `sheets_made_before`); its warm-up, teacher guide and exit ticket stay. The board's planned chips follow the same rule.
- **A lesson drawer** opens from any day of a lesson: each day with its sheets, the lesson's − / +, or why it cannot change, and Open its first week.
- **The Calendar** shows the plan's lessons on the days not built yet: in Month as one colour across their days with Day 2 of 3, in Week as a "Planned, not made yet" card that opens that week (`planned_days`).
- **A class with no calendar**: under the unit and standards on Next Week, Suggest lessons and their days asks Lulia once for the lessons of the unit, each with its days and standards (codes held to the ones chosen). The teacher changes names and lengths, removes any, sees how the days add up against the school days and which standards are left, then saves them as the class's plan (`lulia_source`), which is never saved over a calendar, HMH or typed lessons.

Tried on the dev models against a test database with a made-up December calendar: two weeks made in a row the job runner's way (73 to 121 s each); the second week's Monday was day 3 of a lesson begun the week before and got only its exit ticket. Ten days of cells lessons were suggested for ten school days with every standard taught ($0.002). The board, − / + with Undo, the drawer, Approve and the Calendar month were checked in a browser. Not checked yet: the job runner itself (its steps are the functions the tests call), and Brian's own calendar.

## Phase 144 — Paste a picture to show Lulia what you want (2026-12-02)

Brian asked to "copy and paste pictures in Create and all the Next Week chats to tell Lulia what exactly I want it to make or something similar". Until now a teacher could only describe a worksheet they had seen. Now they can show it.

- **Paste, drop or attach.** Create's box and both of Next Week's "Tell Lulia what to change" boxes (the preview's and the built pack's) take up to 4 pictures with a message: Ctrl+V a screenshot, drop a file, or press the picture button. A PNG, JPEG, GIF or WebP up to 12 MB; a PDF is answered with "take a screenshot of it". Each waits as a small tile that can be taken off before sending, and a sent message keeps its pictures in the conversation.
- **A picture is read once, into words** (`tools/chat_pictures.py`): what it is, what it teaches, how it is built and what each question asks. One call reads the pictures of a message when it is sent, never when they are attached, so a picture taken off again costs nothing; the reading is kept beside the picture and is not made twice. Lulia's reply starts with what it saw ("I see a 12-question worksheet on adding fractions, with number lines and two word problems.").
- **Lulia makes its own.** The reader describes and never copies a page out, and the writer is told to build the material the way the picture is built (the same kinds of question in the same order, the same sort of numbers and visuals) and to write it fresh. The picture itself is never printed on a sheet. Only when the teacher's words ask for the picture's own problems are its numbers and tasks kept.
- **On Create** a picture alone is enough: Lulia makes a sheet on what the picture teaches, as long as the picture's when that is a whole sheet (5 questions or more; a snip of one problem sets no length). Words with it decide the rest: "make a quiz like this" makes a quiz on the picture's topic, "a worksheet on equivalent fractions like this" keeps the teacher's topic and takes only how the picture is built, and with a sheet on the screen "make question 3 look like this" changes that sheet (a refine, decision 28). When Lulia has to ask something first (the grade, which slides, what to do with the picture), the picture waits for the answer; any other message lets it go.
- **On Next Week** a picture goes with words, because a week has many things it could be for ("make Thursday's worksheet like this"). In a preview the day's sheet is marked to be built like the picture, and is then made fresh rather than swapped for a ready-made one. In a built pack a sheet that is edited is refined with the picture and a sheet that is added is written from it, and Undo still works. A request about dates is settled by the page as before, and a picture sent with it stays in the box.
- **Names stay out of what Lulia makes.** The reader is told never to write a person's name, what it returns passes the teacher's class lists, and so do the teacher's own words before they travel with the picture (decision 10). The page asks for pictures without students' names, and a reply says when a picture showed one. The picture itself does reach the model that reads it, as a blank worksheet a teacher uploads does (Phase 103).
- **Kept privately.** A picture is saved again as a JPEG (upright, with none of the camera's own data) in the private uploads bucket under its teacher's id (`POST /chat-pictures`, `GET /chat-pictures/{id}`, `DELETE /chat-pictures/{id}`); another teacher's id finds nothing. Lulia reads pictures for a teacher up to 60 times a day (`CHAT_PICTURE_DAILY_READS`), with the scan reader's model unless `ANTHROPIC_PICTURE_MODEL` names another.
- A picture nobody could read, one that is gone, a fifth picture and a file that is not a picture each say so in plain words, and a message that failed puts its words and its pictures back in the box.

The "What are we covering?" note on Next Week is a form field, not a chat, and takes no pictures. No migration and no new table. Tried on a clean stack and in a browser with a made-up teacher: pasting, dropping, the tiles, sending, the pictures in the conversation, and a date request sent with a picture. No real model has read a picture yet: the reader ran only as a stand-in. Tests: `tests/test_chat_pictures.py` (55), `dashboard/tests/chatPictures.test.mjs` (7).

## Phase 143 — Grade the teacher's own Classroom slides (2026-12-02)

Brian asked how to grade his 5th grade morning work in Classroom. Grade from Classroom listed only slides Lulia made, and his morning work is his own: Google Slides with several light boxes a slide, each beside a line ("Factors of 12:", "My prediction:", "Explain:").

- **Every slides assignment is listed.** Grade from Classroom now shows each assignment in the class's courses that gives every student a copy of Google Slides. The teacher's own say "set up grading first" until they are set up.
- **Set up once** (`tools/own_slides.py`, `components/grading/OwnSlidesSetup.jsx`): the teacher chooses the file in Google's chooser (opened on just that file), and code finds every empty box a student can type in and the line beside or above it. A panel behind other words is not a box, and a box labelled Name is never read. One call drafts an answer for each box from the slides' own words, with the names on the class lists hidden. The teacher corrects the answers, ticks Sentence for an explained answer, sets points and unticks what is not graded. Nothing is graded until the key is saved.
- **Read box by box**, with no model, against the file the class was given: a slide is found by its own words, so moved and deleted slides are handled. Typing after a box's line ("GCF: 6") or in a box the student added goes to the nearest box and is flagged. An empty box, or a picture in place of an answer, is flagged too. Then the same grader as Lulia's slides marks it, as a draft.
- **A changed key** shows the copies graded before as "Key changed", and grading them again marks them with the new key. A key saved again unchanged leaves them as they are.
- The setup is an `assignments` row with template `own_slides` and status `classroom`: papers, Review and a Gradebook column, but never a finished sheet in Materials, the Library or the Calendar. No migration.
- Scores cannot go back to Classroom for slides the teacher posted: Google allows that only for assignments sent from Lulia. The page says so.

Checked in a browser on the real API with a stand-in for Google, a made-up deck shaped like Brian's morning work and made-up students. Not checked in a real Classroom: how Google exports the teacher's own boxes, and that the chooser opens on the file the class was given. Tests: `tests/test_own_slides.py` (22), `dashboard/tests/classroomGrading.test.mjs`.

## Phase 142 — The bookmark card names only the teacher's sites (2026-12-02)

Brian noticed that Settings told every teacher the 🟧 Lulia bookmark is for "IXL scores, HMH lessons and student book pages, and filling OptionC", though most teachers use none of them. Lulia already knows which of them a teacher uses from what they have done, so nothing is asked.

- **`GET /bookmark/sites`** (`routers/bookmark.py`, `tools/bookmark_sites.py`) answers `{ixl, hmh, optionc}` for the signed-in teacher with no model: IXL is on their practice sites (Next Week), they imported IXL scores, or a class has an IXL grading rule; HMH Ed is on their practice sites, or a class holds lessons or student book pages read from HMH; a class sends its grades to OptionC.
- **The card names only those sites** (`bookmarkPurpose` in `dashboard/src/lib/luliaBookmark.mjs`): "One bookmark for IXL scores and filling OptionC." With none known it names all three, as before.
- **A teacher who uses none of them sees one line**, "Use IXL, HMH Ed or OptionC? The 🟧 Lulia bookmark works with them.", with Get the bookmark to open the card (`bookmarkCard`). The whole card shows when the bookmark is on this computer's bar, when the teacher comes from an "Update it in Settings" link (`#bookmark`, which also scrolls to it), and when the sites cannot be read. Nothing shows until the answer arrives, so the card does not flash.
- The bookmark itself, its version and the update notices are unchanged.

No migration. Checked in a browser on a clean stack with two made-up teachers: one with no sites saw the line and opened the card; one with IXL and OptionC saw "IXL scores and filling OptionC"; an update link and a bookmark on the bar both showed the whole card.

- Tests: `tests/test_bookmark_sites.py`, `dashboard/tests/luliaBookmark.test.mjs`.

## Phase 141 — A load that failed says so, in plain words (2026-12-02)

Brian asked where Lulia is hard for teachers to use, then said "Yes, start batch 1": the trust and wording fixes from that list. A page whose data did not load looked like an empty one ("All caught up!", "Create your first class"), a failure showed server text ("API 500: Internal Server Error"), and two messages promised things Settings did not have.

- **A failed load is never shown as nothing.** Each of these now says it did not load and offers Try again:
  - *Your classes.* `ClassContext` tells "could not read the list" from "has no classes" (`classesFailed`, `loadClasses`). The teacher sees "Lulia couldn't load your classes", not the welcome card or the class picker, and archiving no longer acts on a list it could not read again.
  - *Who is signed in.* Only a 401, 403 or 404 from `/auth/me` is a sign-out. Anything else leaves the teacher signed in (`AuthContext.unreachable`) and shows "Lulia couldn't be reached. You are still signed in and your work is saved." Before, a server fault sent a signed-in teacher to the sign-in page.
  - *Grades.* "These papers didn't load" in place of "All caught up!", and a failed approve says so.
  - *Next Week.* A class whose units and lessons did not load is told so, not "Tell Lulia what you are teaching this week."
  - *Print.* A class list that did not load is no longer treated as a class with no list. That asked "How many students?" and would have printed numbered copies for a class that has names.
  - *Scan.* A failed "Approve the N" or a failed student choice says so. A stack that failed reads "Nothing in this stack was graded", and its stored error is a plain sentence (`scan_ingest.STACK_FAILED`) with the exception kept in `detail`.
  - The uploads list in Library, and the gradebook's cell note, which turned its wheel for ever.
- **One helper for what a teacher reads** (`dashboard/src/lib/plainError.mjs`). A 4xx shows the server's own sentence, a 5xx or a browser error shows the page's own fallback, no connection says so, and anything that is not a sentence (JSON, a stack trace, "Internal Server Error") is never shown. Pages that printed `e.message` use it, and the four older helpers call it. The message `apiFetch` throws is unchanged, because several pages read its status from it.
- **One word for a class.** "Environment" is gone from the screen: the sidebar and account menu say Switch class, the picker says Your classes and New class. The address `/environments` stays.
- **The teacher's own state, not Ohio.** Add from HMH and Add from IXL said "Ohio standards" to every teacher; they name the teacher's state (`usStates.standardsOf`), or "your state's standards" when there is none.
- **Class names.** Grade 1 was offered "1th Grade Mathematics", and the name stopped following the grade once it held the word Grade. `lib/classNames.mjs` gives "1st Grade", "2nd Grade", "Kindergarten"; the form's name follows grade and subject until the teacher types their own, and the welcome steps make "4th Grade Mathematics" where they made "4 Mathematics".
- **Old pages.** In launch mode `/planner` opens Next Week and `/assignments/new` opens Create (`routeModes.launchReplacement`). Both pages are kept for full mode. A message that pointed to "the Assignments page" names where the sheet will be.
- **Settings keeps two promises.** *State* has Change (`PUT /api/v1/auth/me/state`, the 50 states and DC): it says that what was already made keeps its standards, and says so when Lulia does not have that state's list and will use national standards. *Archived classes* lists them with Restore. Archiving a class had said "You can restore it later from Settings", and the Curriculum page had said "Add your state in Settings".

No migration. Checked in a browser on a clean stack with a made-up teacher: the welcome steps and the class form name classes correctly, both old addresses open their replacements, Settings changes the state and restores a class, and with the API stopped or one request made to fail the pages show their new messages and recover on Try again. Not checked in a browser: the print window with a class list that fails (it needs a made sheet), and Scan's messages on a real failed stack. Tests: `dashboard/tests/plainError.test.mjs` (9), `tests/test_account_state.py` (5).

## Phase 140 — Create starts with what you are making (2026-12-02)

Brian asked what a teacher who needs "a lesson for the day, a simple work sheet, random google slides" sees on Create. The first screen was a chat box with suggestions and a row of Google choices, so the quickest things took the most words. He looked at a mockup and said "Yes, build it".

- **What are you making?** Create opens on four choices: Lesson for today, Worksheet, Slides and More. Worksheet is chosen at first and sends no kind, so a typed "exit ticket on fractions" still decides what is made. Slides asks which slides first (slides to teach from, or slides students fill in; Phase 130), and nothing is sent until one is chosen. More lists the rest of the Make window's items (`makeChoices.moreItems`): exit ticket, quiz, warm-up, task cards, packet, study guide, teacher guide, and a Google Form quiz when Google Drive is connected. The box under them is labelled Topic and says what will be made ("A worksheet, under the standard that fits your topic").
- **The Today card** shows the open class's lesson today, or the next school day's with its date ("Tomorrow in 5th Grade Science · Thursday, Dec 3"), its standards, and where it came from (your Next Week plan, your calendar, your HMH lessons, your pacing guide). A class with no plan and no calendar gets no card. `GET /api/v1/create/today` (`tools/today_lesson.py`, no model) reads an approved Next Week plan first, as the Calendar shows it, else places the day from the pacing map the way Next Week does, with the weeks before as the teacher answered them.
- **Use today's lesson** puts the lesson in the box; Make then makes the chosen kind on that lesson (the Create action `from_day`): its standards pinned, its HMH lesson kept, its "I can" given to the writer as the learning objective, and the sheet dated to that day, so it is on the Calendar and Scan's print list for that day. Changing the words in the box makes an ordinary sheet instead.
- **What the writer is given** follows decision 10: an HMH lesson's title, a Next Week plan's own words, a Drive calendar's words only with a class list to hide names, and never words a name was found in. Otherwise the standards' wording is the topic, and with no standards Lulia asks the teacher to type it.
- **Warm-up on Create.** A warm-up is a half page that reviews the lesson before (decision 60): made for a day, it is written on the previous lesson in the plan or calendar, else on the earlier skills the lesson builds on, never as the HMH lesson's own sheet. It takes the class's warm-up count from Pack setup (2 to 6 questions). "Bell ringer" and "do now" are read as a warm-up too.
- **Google moved to where things are saved.** The "Make it for Google" row is gone from the first screen. A finished material has a Save to row (Google Doc, Slides, Sheets or Form, as before), and a typed "Google Form quiz on fractions" still makes a quiz and offers the Form first.
- Every sheet Create makes with a day now gets `assignments.assigned_date` (`enqueue_generation` passes `_assigned_date` to `create_pending_assignment`); before, only Next Week's sheets were dated.

Lesson for today opens Next Week for now; making a whole day's lesson on Create is the next step. No migration. Tests: `tests/test_today_lesson.py` (14), `dashboard/tests/todayCard.test.mjs` (3), `dashboard/tests/makeChoices.test.mjs` (2 more).

## Phase 139 — Scores from any site's report file (2026-12-01)

Brian wants scores from more of the sites his students use (i-Ready, Quizlet and others), not only IXL, and a way in that works for any of them. Almost every site lets a teacher download a report as CSV or Excel, so the gradebook now reads that file. There is no bookmark and no extension, and nothing changes when a site changes its pages.

- **Import scores** on the gradebook (and on an empty one) opens a window: choose the file, check what Lulia read, import. Nothing is stored before the teacher presses Import (`POST /gradebook/classes/{id}/score-file/read`, then `PUT /gradebook/classes/{id}/score-file`).
- **The file is read by code** (`tools/score_file.py`): the heading row even under a report's title lines, the student names (one Name column, or Last and First), and every column that holds scores. Dates, times, IDs, emails, the grade level and a game's rank are never scores. A score may be a percent (85%, or an Excel cell formatted as one), a fraction (8/10, "8 out of 10", a Google Form's "8 / 10") or plain points. Plain points need what they are out of: Lulia takes it from a heading such as "Score (out of 20)", and otherwise asks the teacher to check its guess.
- **A file with a row a try** (Student, Lesson, Score, as i-Ready's lesson reports are) becomes one column a lesson, each student's best try kept and the column dated from the file's latest completion. A workbook is read from the sheet with the scores (a quiz game's Final Scores, not its Overview).
- **Names are paired by code** with `school_gradebook.pair`: the same name in either order, or the same first and last name with a middle name or initial between, which is marked to check. Two candidates, or a first name alone, are never guessed: the teacher chooses or leaves the line out, and someone not in the class (another class in the same report) stays out.
- **The import carries Lulia's student IDs and each score as the file wrote it**, never a name; the server works out the points again (the column's worth times the score's share, to a tenth). `dashboard/src/lib/scoreFile.mjs` does the same arithmetic for the preview.
- **The same file again updates its columns.** A column made by an import keeps the site and heading in `source`; the next import of that heading from that site offers it. A file can also fill a column the teacher added by hand, which keeps its name, kind and date. A score the teacher typed (a mark with no `detail`) is never replaced; "Mark them missing" fills only cells with nothing of the teacher's.
- **Where a score came from shows**: imported columns carry an Imported label and a file icon, and a cell's note says what the file said ("From i-Ready: 85%").
- An IXL file is pointed to Add from IXL, which grades it with the class's SmartScore goal; a PDF, an old .xls or a file with no names says what to do instead.

No migration: the columns and marks use `gradebook_columns.source` and `gradebook_marks.detail`. Tried on a clean stack with a made-up class and an i-Ready-shaped file: the preview, the import, the gradebook and a second reading of the same file. Not tried yet: real exports from i-Ready, Quizlet and the other sites, whose headings may need adding. Tests: `tests/test_score_file.py` (17), `dashboard/tests/scoreFile.test.mjs` (7).

## Phase 138 — A week can start on any day (2026-12-01)

Brian, planning on Tuesday evening: "I tried setting the Week Start to Wednesday but it doesn't let me... I set 3 day weeks, and it gave me Monday, Tuesday and Wednesday. Monday and Tuesday of this week are gone." The date box snapped every day to its week's Monday, and "3 days" always meant the first three days of the week.

- **"Week start" is now "First day"**, and it keeps any weekday. A Saturday or Sunday means the Monday after it. The week itself still starts on its Monday, so the calendar, the sheets' dates and the stored plan are unchanged.
- **Teaching days count from the first day.** From Wednesday the choices are 1 to 3 days, and 3 days are Wednesday, Thursday and Friday. A line under the boxes says which days: "Plans Wed, Dec 2 to Fri, Dec 4."
- **The page opens on the first day still to plan:** today until 3 in the afternoon, then the next school day (the Friday-afternoon rule, every day of the week). A week that is not under way opens on its Monday, and a stored week opens on its own first day.
- The preview is built the way starting a week over already was (Phase 111): the page sends the week's Monday and `replace_from` for the first day, and the server plans only the days from it. A paced week also sends the lessons of the days before the first day, so a lesson begun on Tuesday is still day 2 on Wednesday, and the server now looks up standards only for the days it plans. "Start this week over" offers the later of today and the page's first day.

No migration and no model. Checked in a browser on a made-up grade 5 science class at 11 pm on a Tuesday: the page opened on Wednesday with Wednesday to Friday, Thursday gave Thursday and Friday, a Saturday moved to the next Monday, and Build preview sent the Monday with Wednesday as the first day. Tests: `dashboard/tests/schoolWeek.test.mjs` (3 more), `dashboard/tests/startOver.test.mjs` (3 more), `tests/test_start_over.py` (1 more), `tests/test_lesson_standards.py` (1 more).
## Phase 137 — Comments for students on marked papers, if the teacher wants them (2026-12-02)

Brian looked at a plan for a comment under each wrong answer and a printed marked copy, and said: "I want the teacher to have the option of making a comment or not." This is the first half of that plan: comments on Review. Printing them is not built yet.

- **A box under each question for the student** (`components/grades/StudentComment.jsx`). It stays closed ("Comment for the student") until there is a comment or the teacher opens it. It saves as the teacher types (`PUT /grades/{id}/comment`), and an empty box is no comment. A label says whether it is Lulia's draft or the teacher's own; editing a draft makes it the teacher's.
- **Draft comments, on the teacher's tap** (`POST /submissions/{id}/comments/draft`, `tools/paper_comments.py`). One call for the stack (the sheet's papers in this class) writes a comment, in a child's words for the class's grade, for every answer that lost points and has no comment yet. Answers that say the same thing and got the same mark share one comment. A box that has a comment is never written over, a blank answer or one still waiting for the teacher's mark gets none, and a draft that names anyone or talks about marking, the key or AI is dropped and left for the teacher.
- **On or off for a class** (`gradebook_settings.paper_comments`, on by default): a "No comments" button on Review and a box in the gradebook's settings. Off hides every box and drafts nothing; turning it back on shows what was written.
- **A comment belongs to its mark** (`comment_basis`: its points, what was read and the key). When the teacher changes the mark, corrects the reading or fixes the key, Lulia's draft is no longer shown and can be drafted again; the teacher's own stays, flagged "The mark changed after this was written", with an "It still fits" button.
- **The teacher's reason stays the teacher's.** `grades.feedback` holds a copy of it, so comments are a column of their own and the reason is never shown to a student (decision 38).
- **Privacy** (decision 10): the model gets the question, the key, the child's answer and the mark. The child's own name is taken out and any other name on the class lists becomes a token. The privacy page says so.

Measured on Brian's real stack (his two scanned PDFs graded again on a throwaway database, students as numbers only, reader Terra, drafts on Luna): 66 answers lost points, 3 of them blank. Draft comments wrote 63 comments on 20 papers in 2 calls, 13 s, $0.002. Read one by one, none had wrong math. Three were worth rewording: two guessed the wrong mistake where a student had copied another question's work under the question, and one said "you repeated one way" to a student who showed one way. Handwritten answers rarely match word for word (63 answers made 59 groups), so the comments agree because one call writes a question's comments together. Checked on the page with a local test account: drafts show, typing saves as the teacher's, Full on a drafted question removes the draft, and No comments / Turn on work. Alembic 0060. Tests: `tests/test_paper_comments.py` (9), `dashboard/tests/studentComments.test.mjs` (3).

## Phase 136 — Reviewing a stack: how far through, which questions, and a fixed key that marks itself (2026-12-02)

Brian, reviewing his first real stack: "make it so there's a small tracker so teacher knows how many papers they have graded out of the stack", "when a yellow banner says '1 answer still needs your mark' tell the teacher which numbers", and after fixing question 4's key, "have it auto fix the grade too without needing an 'answer still needs your mark' message."

- **"13 of 20 reviewed"** under the student's name, with a small bar: the papers of this sheet for this class that are approved, of all of them.
- **The banner names the questions:** "Question 4 still needs your mark", "Questions 2 and 7 still need your mark". Each number jumps to its question (`grade_review.open_questions`, `open_questions` on the review).
- **A fixed key marks itself.** The rules mark what they can, and what they cannot goes to the judge at once, the way a scanned stack is judged (`fix_key` returns it, `judge_stack` marks it, alongside the marks the teacher has already approved). It used to wait for the teacher, answer by answer. The note says how many went to the judge and how many still need the teacher. A paper that must go to the teacher anyway (no student, a missing page) still does.
- **A corrected reading marks itself the same way** when the rules cannot.
- **None and Full always count.** A question waiting for the teacher is shown at 0, so pressing None there changed nothing and the paper could not be approved (Brian, grading his stack). Pressing None or Full, or confirming the number shown, is now always the teacher's mark (`lib/reviewMarks.mjs`), and its reason says "You marked this."
- **A key the teacher types the way it comes is marked by rule:** "8/12 of the book" is 8/12, and "8/12 or 2/3" and "8/12 = 2/3" accept both (`answer_rules.key_numbers`).

No migration. Checked in a browser with the real judge on a made-up class like Brian's: fixing question 4's key marked both waiting papers in 3.4 s (one by rule, one by the judge), and the banner and the lock on Approve went away. Tests: `tests/test_review_marks.py` (5).

## Phase 135 — Find a sheet to print by lesson and day (2026-12-02)

Brian, on Scan's "Print for a class": "this rather hard to read and find a sheet." The list was every sheet's title, newest made first: an edited sheet beside the version it came from with the same name, a worksheet and its exit ticket as two unrelated lines, and nothing about the day or whether it had been printed.

- **One line for each lesson** (`tools/print_shelf.py`, `GET /class-folders/{id}/printable`). A sheet is listed once, as its newest version: an edited or re-styled copy belongs to the sheet it came from and takes its day, the calendar's own rule. A worksheet and its exit ticket for one day are one line, each with its own Print button, and "Exit Ticket:" moves from the title into the button.
- **The day it is for and what has happened to it in this class:** not printed yet, printed on a day, 18 of 20 scanned, 20 of 20 approved. Prints and papers of every version of a sheet count for it.
- **Sorted the way a teacher looks:** This week (in day order), Coming up, Earlier (five shown, then "Show more") and Not on the calendar.
- **A search box** that matches words of the title, a kind ("exit ticket"), a day ("Tuesday", "Dec 1", "12/1") or what is left ("not printed").
- A worksheet just uploaded for another class stays in reach as "Just uploaded".

No migration and no model. Checked in a browser on a made-up class copying Brian's list: his 11 lines became 4, search, the Print buttons and a phone width. Tests: `tests/test_print_shelf.py` (8), `dashboard/tests/printShelf.test.mjs` (6).

## Phase 134 — The same answer gets the same mark (2026-12-01)

Grading Brian's 20 papers twice (Phase 133) gave the same kind of answer 0, half and full on the questions that asked for an explanation or two ways, some with no flag, and moved 10 of 200 marks between the two runs. He asked for it to be fixed before Scan goes live.

- **A class's answers to one question are marked together** (`answer_matcher.judge_class`): the judge writes the question's rule once and marks every answer by it, and the same words are judged once. A scanned stack is read copy by copy as before, then judged question by question (`grading_crew.judge_stack`): 3 calls for Brian's 20 papers instead of 20. The papers are stored first, so if the judge cannot be reached its questions stay flagged and nothing is lost. A reply that leaves answers out is asked again for them.
- **Working is read for the answer it comes to** (`answer_rules.final_number`): "2/8 + 3/8 = 5/8" and "7 - 4 = 3; 3/10" are marked by code like the bare answer, when it is right. A wrong or unclear end still goes to the judge, so working never gives a silent 0, and working with none of the question's numbers in it (another question's, copied under this one) is not marked right by code. A circled right letter is the answer whatever the working beside it says. A sign with nothing after it ("3/10 +") is marked and flagged.
- **A question that asks for two things is marked in two halves** (`second_ask`: an explanation, or two ways). Code says whether the key's value is there; the judge says only whether the explanation or the second way is, and code adds the halves. The right value alone is half with no model call. Anything short of full marks is flagged, every time.
- **The teacher's own marks are the standard.** When a paper of the same sheet is scanned later, the answers the teacher already approved or marked by hand go to the judge with their marks.

Measured on the stored readings of the 20 papers (two readings, three judge runs each) against marks read off the handwriting by eye: no wrong mark went unflagged in any run (about 9 a run before), and the judge gave the same marks run after run (1 or 2 answers moved, all flagged). One end-to-end run through the scan job: 0 unflagged wrong marks, $0.25, 125 s. The cost of this: every paper with an explain or show-two-ways question now needs a look (20 of 20 here), because a half mark is always flagged. Not changed: the reader, which still reads a few answers differently from one run to the next (all flagged); typed slides and quizzes are still judged one copy at a time. Tests: `tests/test_fair_marking.py` (26).

## Phase 133 — Scans from a real printer and a one-sided scanner (2026-12-01)

Brian's first real stack read 0 of 80 pages, and grading began after the first of his two PDFs. Measured on his own files: his printer leaves the top 1/6 inch of the paper blank, and the code began 0.14 inch from the top, so the top row of every code was never printed. The code had only ever been tested on simulated copies.

- **The code is clear of a printer's edge.** The symbol starts 0.25 inch from the paper's edge, like the corner marks (`sheet_codes.QR_RECTS`), and the small print under it moved down. The prefix says where a code was printed (`LL2`; `LL1` is every sheet before this and still reads). Stored coded PDFs carry the layout in their name, so an old one is never printed again. A test blanks the outer quarter inch.
- **Codes already printed are rebuilt** (`scan_ingest.rebuild_code`): the three corner squares' centres place the grid, the parts that are the same on every code are painted back, and the code's own error correction does the rest. No model, 0.08 s a page. 80 of Brian's 80 pages read and all 20 papers are complete. What cannot be decoded stays unread.
- **A corner mark must fit before it is trusted** (`place_page`): with the other marks, with the code and with a page that is not bent. The printed name beside the top-left mark used to be weighed with it, and where a copier printed that mark as a pale pattern of dots the page landed 13 points off. All 80 pages now land within 1.7 points. These marks place the boxes that cover names.
- **Nothing is graded until Grade is pressed.** Scans are added one after another, dropped or chosen, and can be taken out. Each time, `scan_check` reads the codes with no model and says whose papers are here, which pages are missing, who is not in the stack, and which pages could not be read and why. `POST /scan-batches/{id}/check`, `DELETE /scan-batches/{id}/files/{file_id}`. What was read is kept with the file (`scan_files.reading`), so a file is read once. The stack's address survives a reload.
- **Copies with no names from a one-sided scanner** (`scan_sides`): when the page numbers show two passes, one question is asked (last paper first, or the same order), and it is never guessed. Named copies in the pile settle it. A copy of a master no longer continues from one PDF into the next: fronts of two-paper packets used to let the next PDF's backs join the last child's copy.
- **A black-and-white scan is named** in the check, with a tip to set the scanner to grayscale at 300 dpi next time (`scan_ingest.how_scanned`, from the picture on each page). Both of Brian's files were black and white, which breaks light pencil into dots. Grading is not held up.
- **"Only: this sheet"** listed the open class's sheets and held every page of any other. It is gone. When a stack holds more than one sheet, the report offers those sheets.
- **Pages that were not matched are one line for each reason**, with the file and pages, and say whether the page is Lulia's. A nearly empty Lulia page with a bad code was filed as blank.
- **The blank top of every page is covered** before a page is read (`sheet_codes.find_tops`): one child had written a name above the first line of page 3, half under the strip. Sheets already printed are measured when they are scanned.
- **Pictures of unread pages are deleted after two weeks** (`cron-scan-cleanup`, nightly). They show the whole page, name and all. The uploaded scans themselves are still kept.

Alembic 0059. The 20 papers were graded twice on a throwaway database with the live site's models (reader `gpt-6.1-terra`, judge `gpt-6-luna`), a key rebuilt from the printed sheet and no student names: about 145 s and $0.25 a run, names covered on all 80 pages. Every mark was compared with the handwriting by eye. Questions 1 to 7, one answer each: no wrong mark went unflagged. Question 8 (correct and explain) and 10 (show two ways): the judge gave the same kind of answer 0, half or full, some unflagged, and 10 of 200 marks moved between the two runs. Not fixed here. Not checked: a new print on his printer, a grayscale scan, the live site. Tests: `tests/test_scan_check.py` (38), `dashboard/tests/scanCheck.test.mjs`.

## Phase 132 — Make anything from a standard or an HMH lesson, at the class's level (2026-12-01)

Brian used his HMH lessons for the first time: "1. the work was too advanced for my 5th and 6th graders. 2. Im still not quite sure how to use HMH here. 3. Ohio state standards are more understandable and if I click on the standard it asks me to create a sheet. I would like HMH to behave more like Ohio state standards. And ... give me the option of more than just a sheet."

Why it was too advanced: HMH Into Science is one book for grades 6 to 8, and Lulia took all 70 of its lessons as 6th grade. Of the five units on his screen Ohio teaches one in 6th grade. Lulia could also hand a lesson the next grade's standard, the middle school science pack is one list for three grades, the checker's above_grade named only the reading and the mathematics, and Next Week's planner is told every lesson must require analysis and evaluation.

- **One Make window.** Clicking a standard on any tab of Curriculum, or an HMH lesson, offers the same choices. Print: worksheet, exit ticket, quiz, task cards, homework packet, study guide. Teach: slides, teacher guide. On Chromebooks: Google Form quiz, slides students fill in. Then the file (PDF, Word, PowerPoint, Google Doc, Form or Slides) and the level. Make opens Create, which makes it at once and shows that file's button first. Google's choices show only when Drive is switched on.
- **A teacher guide from a topic.** It needed a planned day before. It is made, shown, printed and changed by message on Create, and its board pictures save to PowerPoint or Google Slides.
- **A level for each class**: Easier, On grade (as every sheet was) or Challenge, set in the window, on Create or in Next Week's Pack setup. It changes the mix of easy and hard questions and what the writer, the slides, the guide, the week's planner and the checker are told; Easier also drops the planner's rule about analysis and evaluation.
- **Where the grade ends.** For science and social studies in grades 3 to 8, the brief, the writer and the checker read what the state teaches in the next two grades, and a question that needs it is above_grade. In any subject, a topic whose standard is a later grade's is introduced at the class's level and says so.
- **The HMH tab reads like the state's tab.** Lulia matches every lesson to the state's standards (one call for about 60 lessons, kept, asked once), with no need to open each lesson with the bookmark. The class's own grade comes first, each lesson with its standard and a Make button. "Ohio teaches these in other grades" and "No Ohio standard" are folded below. A lesson's window shows its standards, the teacher's taught marks, what was made for it, and Change to choose other standards. HMH's own codes still come before a match, and the teacher's choice before both.
- **Planning from HMH** can choose only the class's own grade, and a planned or calendar lesson takes the same standards. The state's tab counts the matched lessons.
- **Units that share a number** ("Unit 1" in three disciplines) are named by their topic.

Built on Phase 130. Migration 0058 (`class_textbook_standards`). Checked in a browser on a clean stack with a stand-in for the AI: all the choices, the five kinds of finished material, changing a lesson's standards, planning, Next Week, and a phone-size screen. Not checked, because there are no keys on this computer: how well a real model matches Brian's 70 lessons, how an Easier sheet reads, and whether the new lines make the checker stricter than they should. Not checked in real Google. The matching is automatic the first time the HMH tab is opened for a class. Tests: `tests/test_curriculum_make.py` (23), `dashboard/tests/makeChoices.test.mjs`, `dashboard/tests/hmhShelf.test.mjs`.

## Phase 131 — How did this week go? (2026-12-01)

Brian, in his first week of real use: "this all kind of links together... After this week is up how does Next Week work?" Read and run on his own calendar, each week started on the calendar's dates as if the one before had gone to plan. A lesson picked again on Monday was planned as day 1 of 2, the lesson it pushed out began on day 2 with day 1 never taught, and nothing after it moved. The planner was told the week's lessons and the one before, never the ones after, so his December 4 was "Regrouping to Subtract" while his calendar has "Borrowing from the whole" on the 11th.

- **How did this week go?** When Next Week opens on a week not built yet, it lists the lessons of the week before with their days and, beside each, its graded sheets as class averages (approved papers only). One tap a lesson: Finished, Needs another day (one to five), Didn't get to it, Leave it out. A lesson with days still to come is On track or Finished early. "Everything went as planned" is one button. Nothing is required, nothing is built, and no model is called.
- **The later lessons move.** A lesson that needs another day takes the next school day and pushes the rest one day each. Days off are passed over, an empty school day takes up the move, and a dated event (a party, MAP testing, MASS) stays. The new dates show before they are kept, and the teacher can leave the later lessons where they are and fit it in.
- **Only Lulia's dates move.** The answers are kept by class and week (`class_week_recaps`, alembic 0057) and the weeks after are worked out from the calendar and the answers each time (`tools/week_recap.py`). The pacing map's dates and the Google calendar are never rewritten, Change takes an answer back, a Drive update keeps the answers, and a day the teacher has since added in Drive is not added twice. Curriculum's pacing list shows the lesson's progress.
- **Suggested answers** come from code: a snow day is a day still owed, and a calendar lesson the built week left out was not taught.
- **A day's number counts real days.** Day 3 of 3 is the lesson's days before the week plus the ones chosen in it, on the page and in the plan, with or without answers (`resolve_pacing`, `dayNumbers`). An extra day says so, and the planner re-teaches it another way instead of starting it again.
- **The planner sees what comes after.** Each day names the lessons the class has not reached (`comes_later`): none may be taught, previewed or asked for, and a lesson's second day goes deeper into its own skill. A day's sheets get the same list, so their briefs rule those skills out. Review, test and event days name no skill. The planner is also told how last week went, and what its days were called, so it uses other situations. A Drive lesson's words go only where a class list can hide names, as before.
- **A reopened week keeps its lessons.** The day dropdowns went back to the calendar; they show what the week was planned with, so Start this week over starts from that. A preview built before the answers says it is older.
- **Plan next week, from Thursday.** The reminder opened the week under way until Friday at 3. It names its week now, and a link to another week works while the page is open.

Not changed: a week planned from a unit or standards has no dated lessons, so nothing is asked. Standards are marked taught by the teacher's tap alone (decision 46). A two-day lesson still gets its worksheet on the first day only.

Measured on the dev models with a made-up Ohio class and the wording of Brian's calendar: the week of November 30 planned three times each way. Before, all three taught mixed numbers on Wednesday and regrouping on Friday; after, none did. With Subtracting fractions given another day, December 7 was planned as day 3 of 3 with new problems and its own new worksheet, and the sheets' briefs ruled out mixed numbers and borrowing. Run in a browser at desktop and phone width: answering, the dates shown first, Change, Cancel, leaving the later lessons, an older preview, a reload, and a link to another week. Not checked: the live site, Brian's own class, and a real Drive update after answers.

Tests: `tests/test_week_recap.py` (29), `dashboard/tests/weekRecap.test.mjs` (6).

## Phase 130 — Slides straight from a topic, and the standard a teacher typed (2026-12-01)

Brian, on Create: "This should be for a teacher that needs to create a lesson for the day, a simple work sheet, random google slides, ect. What I just tried to do is create a quick google slides and was unable to." He pasted a lesson from Curriculum ("Lesson 3 Animal Body Systems Open in HMH 6.LS.4") and typed "create Google SLIDES assingment for it." Both turns gave him a worksheet, filed under 68.NS.2. He agreed to fix slides and standards first, then see a mockup of a new Create screen.

- **Asking for slides makes slides.** Create could only make six kinds of sheet: "Google Slides" was taken out of a message before it was read, and slides could only be made from a finished sheet. A message now makes slides to teach from or slides students fill in (`tools/create_slides.py`, no model call). When it does not say which, Lulia asks with a button for each; the answer can be typed. Both kinds are buttons on a topic and choices on the first screen, and a follow-up ("create Google slides assignment for it") keeps the thread's topic and standard.
- **Slides students fill in, from a topic**: a sheet written for typing, as Next Week makes them, at the class's own count. The pane opens on the slides, with Google Slides above them. A finished sheet becomes them with no model call ("Slides students fill in" under a sheet).
- **Slides to teach from, from a topic** (`tools/topic_deck.py`, a job of its own): a goal and its words, teaching slides with speaker notes and drawings, one to work through together, a few practice questions with their key, and an exit question. 11 slides unless the teacher says ("8 slides on cells"). They count toward the daily limit, as a sheet does.
- **Every teaching slide is checked before it is stored** (`tools/deck_check.py`), slides made from a sheet included. Those used to show the sheet's own score. Number sentences are worked by code; the checker answers every question itself and reads every bullet and note; what it finds goes back once; what it still doubts is listed under the title by slide number. "Not checked" is said in so many words.
- **Slides are changed by message** on Create and on their own page ("make slide 4 simpler", "add a slide on the heart"). The model sends back only what it changes, code keeps the rest word for word, and the reply says which slides changed (`tools/deck_patch.py`). Before, the only way was to change the sheet and make the slides again. Slides made from a sheet keep the sheet's questions.
- **A standard's code is used as typed** (`tools/topic_standards.py`), in brackets or not, with or without Common Core's cluster letter, and "Open in HMH" copied along with a lesson is left out. One Lulia does not have, or another grade's, is said. Without a code, the topic is matched to the state's clean list for the grade and the grades beside it, plus the teacher's own uploads, and "nothing fits" is an answer. Create used to search every imported row, the practices and alternate-assessment ladders included.
- **Create creates.** The first screen's button said "Find a sheet"; Brian: "I just just say create". He then asked what happens when Lulia finds a ready-made sheet. It stopped and made nothing, even for "make me a worksheet on adding fractions". He chose to make it right away. A topic is now made at once, as a worksheet unless the teacher names something else; the ready-made sheets that match and the same topic in other formats are two closed notes under it. "Show me ready-made sheets on fractions" shows those and makes nothing, as do a thank you and a message the reader could not read. "Make a sheet" on a standard in Curriculum makes one too. At the daily limit the reply still shows the ready-made sheets. Slides asked for while a worksheet is on its way are made from the topic, not made to wait.

- **No standards.** Brian: "can Create create something without referencing the standards or curriculum? ... Google Slides on horses. Or something random." It could, but it looked for a standard first and said it found none, wrote horses as science in a science class, asked for a subject with no class open, did not understand "no standards", and made every deck a lesson. A No standards choice now sits beside Create, and "no standards", "not tied to the curriculum" or "just for fun" in a message does the same; it stays with the thread. Nothing is looked up, and no subject, lesson plans, knowledge base or class context reach the writer: the topic and the grade alone. With no class only the grade is asked. Teaching slides are plain (a title and content slides, 8 unless asked), with no goal, practice or exit question unless asked for, no made-up dates or places, and are still checked. What is made does not count as something the class is learning. A typed code turns it off. Without the choice, a topic no standard fits now says "No standard attached."

No migration. A new job, so a release has to reach the job runner (Phase 120). Checked in a browser on a clean stack with a stand-in for the AI: Brian's two messages word for word, both kinds of slides, a change by message, the files, and a phone-size screen. That run caught the checker taking out a sound "put in order" question, so code now takes out only what it can prove. Not checked: slides written or judged by a real model (no keys on this computer), a save to real Google Slides, and how well the checker does on sound and damaged decks. A topic with no typed code and no plain word match now takes one more model call. Every topic now uses one of the 30 fresh sheets a day. Not done: a lesson for the day and the new first screen.

## Phase 129 — A click on a class enters that class, whole (2026-12-01)

Brian had a 5 Mathematics sheet open, clicked 5th Grade Science, and the math sheet stayed under the science tab: "when i click on a different class environment it should take me to entirely to that class environment. no leakage." A tab only moved a highlight and a remembered class; each page was left to notice, and many did not.

- **A click on a class goes to that class.** From Curriculum, Next Week, Calendar, Grades, Reteach, Library or the Dashboard it opens the same page for the new class, on the same week, tab or view. From a sheet it goes where the sheet was opened from (Next Week, the Calendar, a class folder), else to the class's Dashboard; from a paper to Grades; from one Classroom assignment or a stack to its list; from Classes to that class's folder. A filter, a standard or a report named for the class before is dropped (`dashboard/src/lib/classRoutes.mjs`). Making or archiving a class goes the same way.
- **Nothing of the old class is drawn meanwhile.** The page starts again for every class entered, and until the new address is there the old page is already gone. This also ends a set of races: a slow answer for the class before could fill Grades, Reteach, the Calendar or Curriculum, and Grades could still approve the old class's ready papers under the new tab.
- **A sheet and a paper open in their own class.** The tab, the menu and Lulia's list follow. A sheet opened from a class folder stays in that folder's class, because one sheet can be printed for two, and has a link back to the folder. The browser's Back returns to the sheet and its class.
- **Lulia's note and list are the open class's** (`/lulia/today?class_id=`). What waits in another class is a dot on its tab, with how many on hover.
- **The Dashboard counts one class.** Sheets this week, papers waiting, the week's chart and Recent Activity counted every class. Mastery follows the paper's class, not the sheet's.
- **Library, Scan and Reteach.** Library left out nothing uploaded for another class; Scan listed every class's sheets (and discarded ones); Reteach's Analyze read every class's papers of a shared sheet and filed the result under the sheet's class.
- **Add from IXL** filled a class of its own, whatever tab was open. It now fills the open class, and choosing a class on the page opens it.
- **Nothing is lost or pulled back.** Unsaved changes on a sheet or a class list ask before leaving. A refine, an edit or a guide that finishes after the teacher went to another class no longer opens itself.
- **The Calendar's address keeps its week and view**, so Back from a sheet and another class's Calendar show the same days.

Left as they were, on purpose: Classes lists every class, the ask box answers about any class the teacher names, a scanned stack shows every class in it, day types and the teacher's own calendar items show on every class, and Add from HMH still says in one line when it is reading for another class.

No migration. Checked in a browser on a clean stack with made-up classes: every frame of the click from the math sheet, the seven pages with math's answers held back 2.5 seconds, Back, the folder, a paper, unsaved changes, a refine left running, and the phone menu. Not checked: the HMH and IXL bookmarks against the real sites (their pages are not restarted and keep the handshake they had). Tests: `tests/test_class_environments.py` (10), `dashboard/tests/classRoutes.test.mjs`, `dashboard/tests/materialView.test.mjs`.

## Phase 128 — Upload my own worksheet on Create and Scan, upright pages, and names covered on every page (2026-12-01)

Brian asked how to bring his own worksheet into Lulia to grade it: "should there be an 'upload work sheet' here in Create?" The upload was only in a class folder's Materials. He then uploaded one from the school copier, and it printed sideways and cut off; its pages each had a Name line, and Lulia covered only page 1's before the reader saw a scan.

- **Create** has Upload my own worksheet under "Already have a worksheet?". It opens the same window as Materials (Phase 103), asks which class the sheet is for, and says where the sheet is kept when the window closes. A message that asks for it ("can I upload my own worksheet?", "grade a worksheet I made") opens it too, with no model call, no grade or subject asked and nothing made (`looks_like_own_sheet`). A sheet to be made like theirs is still an ordinary request.
- **Scan** has the same link, and its two lists now include uploaded sheets, which they left out.
- **Library** says Upload Materials is for Lulia to learn from, and points to the upload (`/create?upload=1`). Materials uses the same words.
- **The Print dialog** sends the teacher to finish an uploaded sheet whose name box is not confirmed (`finish_first` on print-options). Print is off until then.
- **A turned page prints upright.** A copier stores a page sideways with a mark that turns it when it is shown. Lulia's preview and reader followed the mark; placing the page under the codes did not, so it printed sideways and cut off, with the box that hides the name in the wrong place. `sheet_codes.upright` takes the turn out when a sheet is uploaded and again when it is printed. A name box found in the text of a turned page was wrong as well, and is right now.
- **Names are covered on every page, and more than once on a page.** Checking an uploaded sheet shows all its pages; the teacher drags a box over each place a name is written, takes one off with its x, and for a sheet of several pages ticks that they looked at them all. Until then it prints no codes and a scan of it is held. Only a sheet that is all text, with its Name lines in the page headings, needs no word from the teacher (`found_names`). The reader is asked for every place on every page, as a guess.
- **Lulia's own sheets had the same gap**: a packet prints Name on every night and task cards on the recording sheet. `sheet_codes.find_name_rects` finds each "Name ... Date" heading; "Name ____" as an answer line is left alone. Copies printed before this have their page looked at again when they are scanned, and are held if that fails. A page borrowed from an earlier scan is covered again first.
- **Sheets uploaded before this** are looked at the first time they are opened, printed or scanned (`own_sheets.ensure_looked`): turned pages stored again upright with a new version so every copy gets a new code, boxes the teacher drew kept, and the other pages looked at. A sheet of several pages waits for the teacher once. Copies already printed sideways are held when scanned, with a note to print again. They are never stored as pictures or sent to a model (decision 10).

No migration. Checked with Brian's own four-page file from the copier, in a browser with a made-up sheet and a stand-in reader, and with the fix taken out to see the tests fail. The real reader has not been tried with the new question about Name lines (no key on the machine); its answer is only a guess the teacher confirms. Not covered: a name written anywhere but a marked place. Not done: his file's question numbers start over on each page, which is really four worksheets in one file. Tests: `tests/test_names_every_page.py`, `tests/test_turned_pages.py`, `tests/test_create_own_sheet.py`, `dashboard/tests/ownSheets.test.mjs`.

## Phase 127 — Lulia makes its own sheets in place of HMH's (2026-12-01)

Brian's plan said "Students complete the HMH print Problem of the Day", and he asked whether Lulia could provide HMH's worksheets. It cannot: the files are HMH's, behind his sign-in. He then asked for Lulia to read what HMH has and make the worksheets itself.

- **A fourth way a class uses HMH: Lulia makes its own** (`hmh_use` = `lulia`, beside Print, Online and Both, which keep their meaning). It is on Next Week under Lessons by day (HMH worksheets for this class) and on Add from HMH, kept on the class.
- **What HMH lists for a lesson decides what Lulia makes** (`tools/textbook_sheets.py`, no model call). Problem of the Day: a warm-up. Practice and homework pages, or student book pages: a worksheet. Reteach, Challenge and Fluency: a sheet of each. Exit Ticket or Quick Check: an exit ticket. The teacher's own pieces call for none, and a test day keeps its quiz. A warm-up and an exit ticket come every day; the rest once an HMH lesson, also when one calendar lesson holds two. Pack setup's ticks still add to it.
- **The plan is written around Lulia's sheets.** The planner is told each day's sheets and who uses them, and no longer the HMH pieces or page numbers, so the steps name Lulia's sheets. Student book pages still show to the teacher.
- **Reteach, challenge and fluency sheets** are kinds of their own in a week and worksheets underneath, so they print with codes, scan, grade, edit and refine like one. Each has a job for the writer, a split of easy and hard that adds up to its count, and a count of its own in Pack setup. Any teacher can add one by message ("add a reteach sheet on Tuesday"), in a preview or a built pack. A sheet made again keeps its job.
- **Every problem is Lulia's.** The sheets are made from the lesson's title, its I Can, its standards and which pieces it has. HMH's problems, pages and wording are still never read, stored or sent (decision 56), and the writer is told to copy nothing from any published program.

No migration, no new bookmark. A five-day week of three lessons is 19 sheets. Checked end to end with a stand-in planner (HMH lessons saved, the choice, the preview, the rows a build starts) and in a browser on that stack. Not checked: a sheet written by a real model (no keys on this computer), so how the reteach and challenge sheets read, and whether the checker passes a challenge sheet, are open. Tests: `tests/test_textbook_sheets.py` (27), `dashboard/tests/hmhMatch.test.mjs`.

## Phase 126 — Student slides turned in on Classroom, graded (2026-12-01)

Brian asked how Lulia grades his Google Classroom assignments. It could not: it sent work there and read back only counts of returned grades. Asked which to build first, he chose student slides.

- **Grade from Classroom** is on Grades. It lists the class's Classroom assignments that give each student a copy of Slides Lulia made, whether sent from Lulia or posted by the teacher, with how many turned it in.
- **Google opens a copy only when the teacher chooses it.** With the `drive.file` permission a student's copy stays closed to Lulia until then, so the page opens Google's chooser on exactly the turned-in copies (`setFileIds`): select all, press Select. No new Google permission is asked for, beyond seeing class lists.
- **Code reads what was typed** (`tools/slide_answers.py`, no model): each copy is compared with the file the class was given, a question is found by its label, and the answer is what is left in the box once its own words are gone. Slides added, moved, copied or deleted are handled. Typing outside the box, a blank, a deleted slide or a picture in place of an answer is flagged, never a silent zero. On math slides only the final answer is marked; the steps are shown.
- **The grader that marks scans marks it** (`grading_crew.grade_typed_copy`): the rules first, then one judge call a copy for what they cannot prove. Every paper is a draft in Review, with the typed answer, the steps and a link to the copy.
- **Whose copy it is**: Classroom names are matched to the class list by code (the school gradebook's pairing). No match waits for the teacher and is remembered; a first-and-last-name match is kept but flagged.
- **Turned in again**: unchanged work is not graded twice, new work replaces a draft, and an approved or hand-corrected paper is kept.
- **Send scores to Classroom**: approved scores go back as draft grades, so students see nothing until the teacher returns the work. A grade typed in Classroom is never changed. Google allows it only for assignments sent from Lulia, and the assignment needs points: new student-slides drafts now carry the points of their key.
- **Names**: the cover slide, where a student types a name, is never read. Every name on the class lists is hidden before the judge call, in the answer, the question and the key alike, so a key that is a name still matches. Lulia does not keep a copy, or Google's id for a student (`classroom_papers`, alembic 0055).

Checked in a browser on the real API with a stand-in for Google and made-up students. Not checked in a real Classroom: that Google lets Lulia open a copy chosen this way, and how a real Google export comes back. Not done: Google Forms, grading work that was typed but not turned in. Tests: `tests/test_classroom_work.py` (52), `dashboard/tests/classroomGrading.test.mjs` (7).

## Phase 125 — Send several to Classroom (2026-12-01)

Brian, looking at four student slides in a built pack: "If i have several Google Classroom assignments can we make it so i can put them in my Google Classroom at once?"

- **Send several to Classroom** is over the Generated pack on Next Week, when two or more finished materials could go. One window lists them by day with their titles; the teacher ticks the ones to send and chooses the course once. Student slides start ticked; in a pack with none, everything ready does. Titles, and the attachment where there is a choice, can be changed.
- **Each one is its own private draft**, made one after another through the route a single one uses (`POST /classroom/drafts/{id}`), so nothing about drafts changed: never published, never made twice for one version. One that fails stays ticked to send again and the rest carry on; a problem every one would meet, such as a lost connection, stops the rest. Stop after this one stops between two.
- **What is already there shows** as In Classroom with a link, for the course chosen, so a class with two sections can send the same week to each (the Slides file is made once).
- **A draft Google never confirmed** opens the single draft's window to check it, as before.
- `GET /integrations/google/classroom/drafts?assignment_id=…` (`draft_choices`) is the one new read: each material's attachments and drafts, and the courses all of them may go to. It sends nothing to Google.
- Connecting Google, allowing drafts and linking a course happen in the window, and coming back from Google reopens it with the same ticks.

No migration and no model calls. Not done: due dates, and the same button on a class folder. Checked in a browser on the real API with a stand-in for Google, on a desktop and a phone size; not in a real Classroom. Tests: `tests/test_classroom_batch.py` (6), `dashboard/tests/classroomBatch.test.mjs` (6).

## Phase 124 — Tabs on Curriculum: My Plan, HMH, a state's standards and the teacher's own (2026-11-30)

Brian: "if i want more than one curriculum here can it be done? like a tab between HMH, Ohio Standards, standards I upload?" The bookmark's lessons were saved, but Curriculum read another table and showed none of them. After the first two tabs he asked for what they could not do yet: marking a standard from any tab, planning from HMH with no calendar, and the other two tabs.

- **My Plan** is the page as it was: the pacing map and the class's units, the one plan Next Week follows. It stays in the page while another tab is open, so a pacing map being edited is not lost.
- **HMH** lists everything saved from HMH (`GET /textbook/classes/{id}/shelf`, `tools/textbook_shelf.py`): program, discipline, unit and lesson, each with its link, I Can, standards, student book pages, pieces and days. It opens on the unit the plan is on and can be searched. Lessons known only from the student book's contents are in it too.
- **Plan from these lessons** (`PUT /textbook/classes/{id}/plan`, `tools/textbook_plan.py`): a class with no lesson calendar chooses HMH lessons, in the book's order, and they become My Plan, each with its HMH lesson as the teacher's own match. Next Week offers the next ones not taught. The teacher can edit it; choosing again keeps what was taught and changed. A class with a calendar of its own is refused, and a Drive calendar chosen later takes its place.
- **Ohio Standards** (the teacher's state, or any other state Lulia has loaded; `tools/standards_shelf.py`): the state's real standards by its own topics, each with its taught mark, HMH lessons, sheets and units. Looking at another state changes nothing else.
- **My Standards**: each uploaded file with its own list, for the class or all of it, with upload, remove and bring back (`PATCH /standards/frameworks/{id}`; nothing is deleted).
- **A standard is marked as taught from any tab, with or without units** (`class_standards._known`: the class's units, its HMH lessons, or its subject's state, national and own lists). One tap marks the units' own spelling too. Any code opens the same panel, and Make a sheet works from it.
- **A standards file is read to its end.** One call saw its first 12,000 characters and the rest was lost without a word. It is read in overlapping parts, up to 120,000 characters, each standard kept once with its fullest wording; a part that cannot be read is read again in halves, and the teacher is told what is missing. The route no longer runs on the event loop, and is limited to 10 a minute.
- **A receipt after each bookmark run**, with a link to the tab. It shows only on the class the run was for. Coming back from the bookmark's window reads the tab again.

No migration and no new bookmark; the only model calls are the upload's. Production has Ohio and national standards loaded, so its state list has Ohio only until another state is seeded. Not done: the teacher's own standards in My Plan's units, and a calendar lesson matched to them. Checked in a browser against a stand-in API with a pretend HMH tab, on a desktop and a phone size; not on the live site, real HMH pages or a real upload through a model. Tests: `tests/test_textbook_shelf.py` (5), `tests/test_curriculum_tabs.py` (14), `dashboard/tests/hmhShelf.test.mjs` (7), `standardsShelf.test.mjs` (5).

## Phase 123 — Share a Report removed (2026-11-30)

Brian: "can you remove this feature...i will not be needing it". Share a Report was the button on Dashboard and Next Week that read a shared IXL, Quill or BrainPOP tab or window.

- **Gone:** the dialog, the tab and window capture, the on-device reader (Tesseract, its two packages, the build step and its Content-Security-Policy header), the report layouts, the skill matching and grade drafts only it used, the fictional sample, and its section of the privacy page.
- **Settings gone:** `LULIA_REPORT_SHARE_SURFACES` and `LULIA_REPORT_SHARE_SYNTHETIC`, `report_share_surfaces` and `report_share_synthetic` in `/api/v1/config`, `report_share_synthetic` in `/auth/me`, BrainPOP as a source, the `grades` mode, and `state_if_missing` on the curriculum catalog.
- **Kept:** IXL class growth reports, Quill and IXL files, student practice, the bookmark, the planning note Google suggestions use, and Lulia for Chrome. `LULIA_REPORT_SHARE_PROVIDERS`, `_MODES` and `_EXTENSION_IDS` still switch those, so their names stay. The IXL class growth reports link keeps its place on Dashboard.
- **The extension is unchanged.** A developer copy can still open a fictional report page, which now opens nothing in Lulia.

Nothing was stored by Share a Report, so there is no migration.

## Phase 122 — Word and Excel files from Google Drive (2026-11-30)

On 2026-11-25 Brian opened the Drive chooser twice and picked nothing. Many teachers keep pacing guides and lesson plans as Word or Excel files uploaded to Drive, and the chooser hid them because Lulia could not read them.

- **Choose from Google Drive** shows Word (.docx) and Excel (.xlsx) files beside Google Docs, Google Sheets, CSVs and PDFs, and a folder linked before Phase 72 lists them too. The help text under the button names them. Old .doc and .xls files stay hidden.
- **Drive cannot export an uploaded file**, so Lulia downloads it (shared drives included, 8 MB at most as before) and reads it in `tools/office_reader.py`, with no model. Everything after that is what a Google Doc or Sheet already gets: Next Week suggestions, the Curriculum pacing draft, Use my pacing guide, a unit guide, a month-grid planner, days off, and passages kept for the class's sheets with names hidden.
- **Word** gives the text a Doc gives: headings (from any style based on one), paragraphs, lists and tables. Words in a template's form fields are read and its unfilled prompts are not; tracked deletions and the table of contents are left out; an equation's fraction reads 1/2. A title row across a table, such as a month's name, is the line above it, and on a month grid a break merged across days is each of those days.
- **Excel** gives the CSV a Sheet gives, from the first sheet that is not hidden. A date reads as the sheet shows it: Excel stores the year a date was typed in behind "1/11", so a year the sheet does not show is left out and the school year decides. A formula gives the value Excel last saved.
- **A file Lulia cannot read** (a password, no text, or one that unpacks past 60 MB) is marked "Last check incomplete" and keeps its last good reading.
- No model call is added. A Word or Excel file that is a school calendar but not a month grid goes to the calendar reader a Doc already goes to (Phase 74).

Also read without a problem: the 1,593 Word files of Lulia's worksheet library. Not checked: a file made in Microsoft Word or Excel by a teacher, and real Google Drive.

Tests: `tests/test_drive_office_files.py` (41), `dashboard/tests/drivePicker.test.mjs`.

## Phase 121 — What is saved stays, and stays shown (2026-11-30)

Brian: "do the things that bookmark puts in curriculum save properly? sometimes i see it and sometimes I dont." They saved. These made them look lost, or lost them.

- **A load that fails says so.** Curriculum answered "no curriculum" when its query failed, so a class with units was offered Set Up Your Curriculum. It is an error now, with Try again, and nothing is offered over it. Add from HMH showed the bookmark's setup while it loaded and after a failed load; it shows that it is loading, or what failed.
- **A slow answer for the class before is dropped** (`lib/latestFor.mjs`), so a quick change of class tab cannot show one class's units under another's name.
- **An HMH match keeps its lesson.** It was kept by number ("1.2"), and a second Science discipline has its own Unit 1 Lesson 2: the match then found nothing and read as the teacher's "none of HMH's". It is kept by HMH's own lesson id (`textbook_match.permanent`), older ones are found by which lessons the class had when they were kept (`find`), and one that cannot be placed is asked again.
- **A match follows a reworded lesson** (`follow_rewording`), by the lesson's id or, for a Drive calendar, its own days. The same words said another way keep the answer (the teacher's own standards too); other words on the same skill make it a yellow suggestion, which puts nothing on a day.
- **Choices not saved yet stay with their class** in that tab, and the page counts them. Changing a matched lesson no longer clears the others.
- **Uploaded standards belong to their teacher.** They were stored with no owner, so nothing that plans or makes a sheet used them. Their grade and subject are written as the rest of the table writes them ("Grade 5", "Mathematics" → 5, Math). `GET /standards` and `/standards/frameworks` need a signed-in teacher and, with every other lookup that missed it, leave out another teacher's uploads (`OWN_STANDARDS_SQL`).
- **A pacing map made from the teacher's Drive file shows on Curriculum** without the `class_pacing` switch, as Next Week already plans from it. Editing it there still needs the switch: the Drive file is where it changes.
- **A Science lesson keeps its discipline** (alembic 0054, `group_name`). Lessons read before this have none until the bookmark reads their page again.

Standards uploaded before this have no owner and nothing says whose they are: upload them again. No new bookmark is needed.

Tests: `tests/test_curriculum_saves.py` (29), `dashboard/tests/latestFor.test.mjs` (3), `hmhMatch.test.mjs`.

## Phase 120 — A release tells the job runner its jobs (2026-11-30)

Found while releasing the teacher guide: the new job showed in the API and would never have run. Production's job runner (`inngest start`) asks the API for its jobs when it starts and not again, and a release does not restart it. It had last done so on 2026-11-23, so the opt-in 6 a.m. Google check, shipped on 11-24, had never run. The runner was restarted by hand that evening.

- **After the rollout, the release asks the API to send the runner its jobs** (`PUT /api/inngest`, `deploy.tell_job_runner`), up to ten times over two minutes for a runner that has just started. The runner answers through the API, so a 200 means it has them. If it will not take them the release fails and rolls back. No restart, so no minute in which a week cannot be approved.
- **A rollback sends the previous version's jobs back**, when that version knows its address.
- **The address is fixed.** Without `INNGEST_SERVE_ORIGIN` the SDK uses the address it was asked on, and the request needs no signature: anyone asking the public API would have moved the runner to the public address, where the load balancer cuts a job off at three minutes. The release sets it from `INNGEST_BASE_URL`, and Terraform declares the same value. A release that cannot work it out stops before anything changes.

Checked against the production runner version (v1.51.0) in a local copy: a new API behind an already running runner was not noticed in 20 seconds of polling; told once, the runner had the new job at once; an older version told put the old list back; without the fixed address the runner moved to the public one; with the runner down, the release waited and went on when it came up. Not checked: a real release, which the next one will be.

Tests: `tests/test_release_flow.py` (27).

## Phase 119 — A teacher guide for direct instruction, with pictures for the board (2026-11-30)

Brian: "When Lulia makes its plans and has a 'teacher direct instructions' and requires no worksheet for the student, I still want a work sheet teacher guide and visual/pictures (from Sunburst) that helps the teacher." He approved a mockup made from his own Monday lesson.

- **Teacher guide in Pack setup**, saved for the class. Every day with a Direct Instruction part gets one, written from that day's plan: 3 to 5 steps whose minutes add up to the plan's, each with what to say, write and ask and what to listen for; the mistake to expect; the answers to the guided practice; moves for a student who is stuck or ready; words; a quick check; and a page of fraction strips when the lesson uses them. A test day has none.
- **Pictures for the board.** Sunburst paints a scene, a bare square and that same square with one thing in it; code places and counts the squares, so 5 of 8 is 5 of 8. Bars, number lines, area models, tables, charts and the labelled science drawings are drawn by code as on sheets. Reading, science and social studies may also have up to two painted scenes, never anything that has to be exact.
- **Show on the board** (Next Week, Calendar and the guide's page) opens the day's objectives and then steps through the pictures with the arrow keys or a clicker. Board pictures also save to Google Slides and download as PowerPoint, with what to say and ask as notes.
- **What is checked.** Code works every number sentence it can read (`tools/equation_check.py`), holds a picture's parts to the numbers beside it and takes out what stays wrong after one fix. Claude checks the rest; what it still doubts is read once more and then printed on the guide as "Check before you teach".
- **Changed by message**, in the pack's box or on the guide's page ("use a bookshelf instead of a garden"): a new version in two or three minutes, the sections not asked about word for word, and pictures drawn again only when their subject changed.
- **For the teacher only:** no student copy, scan code, grade, Word file or Classroom draft.

Measured on the dev models (GPT-6.1 Terra writes, Claude Sonnet checks): about 2 cents and 35 seconds before pictures, about 5 cents a picture, so roughly 5 to 20 cents and one to three minutes a guide. The checker as first written caught 0 of 18 damaged guides, because Claude refused the prompt and the empty reply read as "nothing wrong"; now 18 of 18 with 11 of 12 sound ones passed, and after the second reading 17 of 18 with 12 of 12. Run end to end in the app with the job runner: an approval, two guides, the board, and a change by message. Not checked: real Google Slides, a projector, the live site.

Also: `area_model` takes `products`, so a picture can show only the areas found so far.

Tests: `tests/test_teacher_guide.py` (87), `dashboard/tests/boardPictures.test.mjs` (4).

## Phase 118 — Tell Lulia what to change in a built pack (2026-11-30)

Brian, with a pack built: "before there was a dialogue box at the bottom after Lulia generated my pack for any changes to the pack. I am not seeing it." The box belonged to the preview and had closed once a pack was built since Phase 62.

- **A box under the pack** (`POST /next-week/{plan}/pack/change`, `tools/pack_changes.py`). "Make Tuesday's worksheet easier", "add a warm-up with 4 questions on Wednesday", "drop Friday's exit ticket", "redo Monday's worksheet", "make all the exit tickets 3 questions". One call reads the message into changes from a closed list; code holds them to the days and kinds of sheet it names, carries them out and writes the reply.
- **An edit is a refine** (a new version, answers checked), several at once on threads. **An added sheet** takes its place in the day and goes to the job runner. **A sheet taken out** goes with its versions, unless it was printed, downloaded, sent, saved, shared or graded.
- **Undo** puts the pack back, up to five changes, and refuses when a sheet it made has been used or the pack changed another way.
- **The lessons stay as approved;** asking about one says so. Student names are hidden from the model. Two messages never change one pack at once.
- The preview's box and this one are one component (`ChangeBox.jsx`). A pack card names its day and kind of sheet in plain words ("WEDNESDAY · WARM-UP") in place of "wed · exit_ticket · generate_fallback".

Checked in a running app on the dev models with a job runner: an edit and a removal in one message (about 35 seconds), a warm-up added by message and made (about a minute), and both undone. Ten messages read by the real model, before and after the fixes that came of it. Not checked: the live site.

Tests: `tests/test_pack_changes.py` (10).

## Phase 117 — A warm-up sheet, and messages that keep their word (2026-11-30)

Brian: "I dont see my warm-up generated in the 'pack.' I asked it to be a 4 question work sheet." A day could have a worksheet, student slides and an exit ticket or quiz; code took out anything else, while Lulia's own reply said the change was made.

- **Warm-up in Pack setup**, 4 questions by default (2 to 6): a half page, two to a sheet of paper, every day. It reviews the lesson before (the day before in the week; on the first day, the lesson before it in the pacing map, else the earlier skills that day's lesson builds on) and is written from the plan's own Warm-up step, so the paper matches the plan. The planner is told about it and no longer gives the warm-up other papers.
- **Messages about sheets** (`tools/week_materials.py`). A sheet asked for by message is kept on its day through every later change, one taken out stays out, and a count goes on the sheet it was asked for: "a 4 question warm-up worksheet" can no longer put 4 questions on the worksheet. "Every day" means every day beside a named one.
- **Code says what changed about the sheets**, or that they stayed as they were. Lulia's reply no longer reports on them.
- **A day changed by message keeps all its sheets**; only the first two used to survive the model's answer.
- **What Next Week makes is kept on the class.**
- **Fixed:** the sheet editor (Phase 112) let an exit ticket go past the 5 questions its page prints, and the rest were silently left off. It stops at what the page holds.
- In the gradebook a warm-up sits with exit tickets ("Exit tickets and warm-ups"), which do not count unless the teacher says so.

A real warm-up on the dev models: 44 seconds, about 3 cents, checker 100. Its fourth question could be read two ways and the checker did not mind; the writer is now told to give each problem one meaning.

Tests: `tests/test_warm_up.py` (23).

## Phase 116 — The newest bookmark, in Settings (2026-11-30)

Brian found no easy way to update the 🟧 Lulia bookmark after a fix: the setup screens hide once a class has data.

- **Settings › 🟧 Lulia bookmark** (`components/bookmarks/LuliaBookmark.jsx`, `/settings#bookmark`) always has the newest one to drag or copy, says whether this computer's is up to date, older or not set up, and lists what is new since the one it has (`BOOKMARK_CHANGES`). Copying it also updates the old one in place: right-click, Edit, paste over the URL.
- **Lulia knows which one was clicked.** From version 6 the bookmark says its version to the HMH and IXL pages (`sawBookmark`); one that says nothing is older, even if the teacher told Lulia they had the newest, because an old one may still be on the bar beside it. The page it opened says so in one line, with a link to Settings in a new tab so a run is never left, and clicking the newest settles it. On OptionC the copied scores carry the newest number, and an older bookmark says so in its panel.
- The HMH, IXL and gradebook setups share one memory of it (`keepBookmark`, `bookmarkHere`) and point to Settings.

Dashboard only. Version 6, so it is dragged once more. Raise `LULIA_BOOKMARK_VERSION` with a line in `BOOKMARK_CHANGES` whenever the bookmark's own code changes; a test checks it. Tests: `dashboard/tests/luliaBookmark.test.mjs`, `schoolFill.test.mjs`.

## Phase 115 — Calendar days with no lesson number, matched to HMH lessons (2026-11-30)

Brian's 5th grade calendar says "Adding fractions · Unlike denominators", so 0 of its 56 lessons matched HMH and no day had its student book pages. He asked for the match to be built: Lulia suggests, he accepts or changes.

- **Suggest, then the teacher decides** (`tools/textbook_match.py`, `class_lesson_textbook`, alembic 0053). The candidates are the class's own HMH list: the lessons the bookmark read and every lesson of the Student eBook's contents, with their pages. One call for the coming lessons that name none, keeping the teaching order and any page the calendar writes ("Pg. 82"); code drops anything not on the list, and review and test days are never asked. A suggestion puts nothing on a day, because a wrong one would hand out the wrong pages and stop Lulia making its sheet. "Lulia found none" is not the teacher's answer and is not saved as one. What the teacher accepts or chooses ("none of HMH's" too) is kept by the lesson's words, so a Drive re-sync keeps it, and nothing replaces it.
- **A number is doubted when the day's words name another lesson** (`doubtful`). Brian's October days sit under an old "Module 2" heading, so "L1 write expressions" had matched Module 2 Lesson 1, division. On his calendar five of the ten numbered days were wrong this way, and all five are now asked instead of used.
- **A lesson of several days takes its HMH lessons one after the other** (`parts_for_day`): pages, pieces, link and I Can each day, in Next Week and the plan.
- **Where:** a card on Add from HMH, in the bookmark's own run (it lists HMH, shows the suggestions, and after Use these reads just those lessons for I Can, standards and pieces), and a line on Next Week that says how many of the week's lessons have none. Changing or taking off a match later is in the same card.
- `needs` no longer counts review days or lessons the teacher said HMH does not have, and asks HMH for the module of a match whose page is known only from the book.

Measured on Brian's real calendar and the 98 lessons of his Grade 5 book, with the model production uses. Six runs on the seven coming lessons: the five fraction days always got a lesson, the games day never did, and there were two odd picks in 42 (an estimating lesson for "Subtracting fractions" once, and 6.1 once for the day on like denominators, a fourth grade skill). Three runs on the year's 47 unnumbered or doubted days: the same lesson or its neighbour each time, and nothing for events, reviews and other grades' skills. A Drive lesson's words are sent only with a class list to hide names; without one, code matches what it can and says why.

- **The bookmark's run stays on its own class** (Brian clicked 6th Grade Mathematics while 5 Mathematics was loading, and its panel showed there; the lessons had gone only to 5 Mathematics). The panel, its questions and its messages show only on the class the run is for. Another tab shows one line that leads back while it runs or waits, and nothing once it is done.

Tests: `tests/test_textbook_match.py`, `dashboard/tests/hmhMatch.test.mjs`.

## Phase 114 — The class open in Lulia decides what the HMH bookmark reads (2026-11-30)

Brian asked whether opening 6th Grade Science in Lulia and clicking 🟧 Lulia anywhere in HMH would load his 6th grade science. It did not: one click went through every class's calendar, and a class without one got nothing. He said yes to the open class deciding.

- **One click reads the open class's program.** From any HMH page Lulia opens that class's program (`hmhContents.programNameFor`: HMH Into Science: Grades 6-8 for 6th Grade Science, Into Math: Grade 5 under Also Available for 5 Mathematics). Other classes that still need HMH are only named. `tilesToRead` reads what the class's calendar names first, and stops there when the calendar's lessons all match. With no calendar, or one whose lessons match none of HMH's, it lists every module or discipline, once, and goes on where it stopped (`readTilesKey`, on this computer).
- **The teacher picks the unit.** When the calendar cannot say which lessons, Add from HMH asks "Which unit is 6th Grade Science on?" with HMH's own units, and reads that unit's I Can, standards and pieces in HMH; it can be asked again for the next unit. Into Science holds three grades, so reading every lesson would be slow and mostly not his.
- **The bookmark puts nothing where it does not belong** (Brian: "5th grade math content/info should not be in 5th grade science", and a clear message if it happens). `tools/class_fit.py` decides by the subject and grade in the program's own name (or IXL's own menus) and the class's, on the server, and `lib/classFit.mjs` says the same in the browser before anything is sent; `tests/fixtures/class_fit_cases.json` keeps the two in step. Another subject is refused always, even when chosen. Another grade, a program that names no grade ("Into Math: Accelerated 7", which used to fit any math class) and a class that is neither subject need the teacher to say so (`chosen`). A refusal is an alert: "Nothing was saved. That is Into Math: Grade 5, which is math, and 5th Grade Science is a science class", with the class it belongs in. The same rule covers the Student eBook's pages and IXL's skills and class list (`PUT /gradebook/classes/{id}/ixl` takes `subject`, `grade`, `chosen`; another grade used to be only a warning).
- **What comes back must be what was asked for** (`wrongPage`): HMH can still be showing the page before, so a lesson is kept only when its program, its link and its title are the ones Lulia asked for; it looks once more, then says what HMH showed and saves nothing. Checked on six of Brian's real lesson pages that HMH's list and page titles agree.
- **A row of another subject kept earlier is never shown or used** (`class_textbook._of_this_subject`). Nothing is deleted.
- **OptionC's page is checked for the class's subject** before 🟧 Lulia fills it: the copied scores now name their class and subject, and a page whose headings name another subject gets "Nothing was filled" with the teacher's way past it. Student names already had to match, and Save Grades is never pressed.
- A page of another class's program is left alone while a class is open: with 6th Grade Science open, a click on a math page opens Into Science and saves no math (this replaces Phase 113's saving to the other class). A class HMH has no program for is told so. On one of the class's own lesson pages the click still reads only that lesson.
- A second click in the same HMH tab stops the first (`window.luliaHmhStop`). `LULIA_BOOKMARK_VERSION` 5 carries this and the OptionC check; an older bookmark keeps working, and every HMH and IXL rule applies to it too.

No migration and no model call. Not done: HMH's units as a class's own curriculum, so a class with no calendar still cannot use these lessons in Next Week, and the page says so. Tests: `tests/test_class_fit.py`, `dashboard/tests/classFit.test.mjs`, `hmhContents.test.mjs`, `schoolFill.test.mjs`.

## Phase 113 — Add from HMH follows the class tab (2026-11-30)

Brian opened 5th Grade Science, clicked 🟧 Lulia on an HMH page, and got 5th grade math under the Science tab. The math had gone to the right class; the page kept showing the first class it opened with and ignored the tab.

- **The tab decides what Add from HMH shows.** The page's own class list is gone. An HMH page is saved to the class its program is for (`hmhContents.classForProgram`: the open class when the program is for it, else the class this program went to before, else the one it fits). When that is another class the page stays where the teacher is, says "That HMH page is Into Math: Grade 5" and offers Show 5 Mathematics.
- **A class with no HMH program is told so** ("Your HMH lists no grade 5 Science program"), once Lulia has seen the program menu on that computer. Looked up on Brian's HMH, looking only: his menu has HMH Into Science: Grades 6-8 and no 5th grade science, also not under Also Available.
- **"Your calendars already have their HMH lessons" was wrong** when the calendar's lessons match no HMH lesson. 5 Mathematics showed 0 of 56: his calendar says "Adding fractions", with no lesson number and none of HMH's titles. Each class with an HMH program now gets a line with how many of its next four weeks' lessons could not be matched, and how Lulia matches.

Dashboard only, no server change and no new bookmark. Checked in a browser against a stand-in API and a stand-in HMH page (14 checks). Not done: matching those calendar lessons to HMH lessons. Tests: `dashboard/tests/hmhContents.test.mjs`.

## Phase 112 — Click a sheet to edit it, and add or remove questions (2026-11-30)

Brian, on a worksheet's page: "can you also make it so when teacher clicks on work sheet here they can edit it. one of the edit features needs to be 'adding and removing' the number of questions". Until now a sheet could only be changed by describing the change to Lulia.

- **A click opens it.** Clicking a question, the title or the directions on the sheet (or the Edit button) opens an editor beside it, with that part's fields ready to type in and the question outlined on the sheet. The sheet is drawn smaller to fit beside the editor and on a phone.
- **Number of questions.** A minus and plus at the top. Plus adds a question Lulia writes when the sheet is saved, which can be turned into one the teacher writes; minus takes the last one off. Each question can be removed (with Undo until it is saved), moved up or down, reworded, given a new answer, or have its choices or drawing changed. A sheet keeps at least one question and has at most 40.
- **An edit is a new version** (`tools/sheet_editor.py`, `POST /assignments/{id}/edit`). The old one is kept. Untouched questions are copied through exactly, the key is renumbered with them (a corrected answer travels with its question), totals are worked out again, and the new version takes the old one's place on the Calendar, in the class folder and in its week's pack. No model call, unless Lulia is asked to write questions: those go through the refine and its answer check.
- **Safe to type in.** Question text is printed as HTML and drawn to a PDF on the server, so what a teacher types is stored as plain text (`clean_text`).
- **Honest about checking.** Reworded or hand-written questions clear "key checked": the sheet says it was edited, and the key check before the first print runs again. The editor points out a question whose words changed and whose answer did not, and will not save one with no answer.

Checked in a running app with a made-up teacher: clicked a question, changed it and its answer, removed one, wrote one, saved version 2, and read all four back from the new sheet. One live call on the dev models added four questions to a one-question sheet in 14 seconds for half a cent, all four right, the teacher's own question untouched. Not checked: the live site.

Tests: `tests/test_sheet_editor.py`, `dashboard/tests/sheetEdit.test.mjs` (6).

## Phase 111 — Start a built week over, and higher daily limits (2026-11-30)

Brian, on Next Week: "What if i want to start completely over? do i just hit the build preview again? And If i 'approve' anything or everything in generated pack. what happens then?" Build preview did start over, but the old sheets stayed on the same days of the Calendar, the built week could not be reached again, and a card's Approve set a flag nothing read.

- **Start this week over.** With a week already built, the button asks first. It names the lessons and sheets the new week will replace and lists the ones that stay because they were used, and the first day to replace opens on today, so the days already taught are left alone. The preview covers only the days from there.
- **Swap, don't wipe** (`tools/week_replace.py`). Nothing changes until Approve & replace. Then the old lessons from that day on leave their plan and the old sheets leave the Calendar and Materials (status `discarded`; nothing is deleted, and what left is kept in `plan_data.replaced`). Printed, downloaded, sent, saved to Google, shared or graded sheets stay. If the new week cannot start, the old one is put back. A sheet still being made holds the swap.
- **A way back.** Keep the week I built drops the unapproved preview and shows the pack again; a page that never asked the teacher cannot replace a week.
- **Limits.** Create allows 30 fresh sheets a day (it was 10), and a Next Week pack no longer uses them up. Packs have their own limit of 10 a day. A sheet is one sheet however many students it is printed for.
- **Removed:** the Approve button on each pack card.
- **Fixed:** student slides showed a worksheet's letter on the Calendar and in the class folder, a regenerated set of student slides became a worksheet, and a week whose job could not start was left reading as "being built".

Checked in a running app: the dialog's counts with a printed sheet kept, from Monday and from Wednesday; the banner over a new preview; Keep the week I built; student slides as S. Not checked: an approval with the live job runner (it is stood in for in the tests), and the live site.

Open: an empty sheet still shows as finished in the pack.

Tests: `tests/test_start_over.py`, `dashboard/tests/startOver.test.mjs` (4).

## Phase 110 — A calendar's dates survive a save on Curriculum, and Next Week opens on the coming week (2026-11-30)

Two faults found while reading how Next Week places a Drive calendar's lessons.

- **A save on Curriculum dropped every date.** The pacing map's editor sends a lesson's words and no dates, and the server kept only progress and the Drive source from the stored lesson. After one save of any kind, even a typo in one title, `planned_date` and `planned_dates` were gone and Next Week went back to lesson order. `class_pacing.reconcile_units` now keeps a stored lesson's dates when the draft names none. A lesson whose periods the teacher changed keeps its first date and loses the list of its days, because there is no longer one day per period. A Drive re-sync ("Update from Drive") turns this off: its calendar is the whole word on dates, so a moved lesson moves and a date taken out of the calendar goes.
- **Next Week opened on the week that just ended.** On a Sunday it opened on the Monday before. From Friday at 3 in the afternoon through Sunday it now opens on the coming Monday (`planningWeek`), and shows the newest week the class has stored from there on (Phase 105). A pack for the week that just ended no longer opens by itself then, which Brian chose on 2026-11-30: a weekend visit is for planning ahead. Picking that week's date still opens it.
- **The address remembers the week.** Without that, opening a sheet from last week's pack on a Saturday and going back would have lost the pack, the fault Phase 105 fixed. Whenever Next Week is on a week other than the one it opens on, its address names it (`/next-week?week=2026-11-23`), so the browser's Back, a reload and the return from Google's permission screen come back to it. Back to Next Week on a material names the week it was opened from (`fromNextWeek`, `backLink`), through a refine too. On a school day this also means Back goes to the week the sheet is from, where it used to go to the class's newest week.
- The week helpers are one file now, `dashboard/src/lib/schoolWeek.mjs`, used by Next Week and the Calendar. The Calendar opens as it did.

Not changed: Review Drive pacing on Curriculum still sends no dates, so a lesson it matches keeps its stored ones until Update from Drive on Next Week. Maps that already lost their dates get them back the same way, once the Drive file or its naming changes.

Checked on the built site with a made-up teacher, a stubbed API and the clock set from a Wednesday to the Monday after: which week opens, and every way back to last week's pack (Back to Next Week, the browser's Back, a reload, a refined sheet, another class). Not checked: the live site, a real Drive calendar, and the return from Google's own permission screen. Tests: `tests/test_drive_pacing_calendar.py`, `dashboard/tests/schoolWeek.test.mjs` (5), `dashboard/tests/materialView.test.mjs`.

## Phase 109 — Standards for calendar lessons with no HMH lesson, and question counts set by code (2026-11-30)

Brian, on a pack Next Week had built from his calendar: "1. State of Ohio standards should be available 2. why are there only 2 questions on my work sheet?" HMH lessons (Phases 106-108) answer the first only where a calendar day names a module and a lesson number. His 5th grade calendar rarely does ("Adding fractions · Unlike denominators"), so those days still had no standards, and so did their sheets.

**Why.** A calendar lesson is made with no standards (`calendar_grid.dated_pacing`) and only an HMH match ever filled them; `bind_pacing_day` then set the day, its phases and its sheets to none. A sheet's question count was whatever the planner wrote: 2 was built with 2, 0 with none, and "10-12" raised in the writer.

- **Standards from the lesson's own words** (`tools/lesson_standards.py`, `class_lesson_standards`, alembic 0052). Opening Next Week looks up this week's lessons that have none, with the rest of their units, in one call (`POST /next-week/lesson-standards/match`); the preview does it too if the page has not. The model picks only from the state's clean list for this grade and the grades beside it; other codes are dropped, and "none fit" is kept as an answer, so a lesson is asked about once. It is kept by the lesson's words, so a Drive re-sync keeps it. A skill of another grade takes that grade's code, with its grade shown ("GCF/LCM" in 5th is 6.NS.4).
- **Review and test days** take the codes of the lessons since the last test in their unit, in code.
- **The teacher decides.** Each day says where its standards came from (From HMH, From your calendar, Matched by Lulia, From the lessons before it, Your choice) and has Change, before the preview and on its days (`PUT /next-week/lesson-standards`, `PUT /next-week/{plan}/days/{day}/standards`, no model call). A choice is the lesson's: its days, its sheets, an undo and later weeks take it, and nothing replaces it.
- **Student names.** A Drive lesson's words go to the model only with a class list to hide names; without one, code matches what is clear and leaves the rest for the teacher.
- **Create's matcher was measured first and not used.** On 41 lessons of Brian's calendars it gave "test" 7.RP.2, "write expressions" 5.NF.2, "Fractions" a line-plot standard, and alternate-assessment codes such as 5.NF.1a and 5.MD.4c. The closed list, asked three times over 32 lessons with answers worked out by hand: main tier 93 of 96 and the other three blank, fast tier 94 of 96 with a wrong-grade code. The clean list leaves out a standard's lettered parts, so the matcher reads the state's longer copy (`_with_parts`).
- **Question counts** (`tools/sheet_counts.py`). Pack setup has Questions on each (worksheet, exit ticket, quiz, student slides), kept on the class within the grade band's ceiling; 10, 4, 10 and 8 by default (8, 3, 8 and 6 in K-2). `settle_materials` puts them on every planned sheet, the planner is told them, and the preview shows them ("Worksheet · 12 questions"). Changing one updates an open preview with no model call. A change by message moves a count only when the message is about it. A plan stored before this builds no sheet of one or two, and `hold_question_count` leaves out questions the writer adds past the number.
- **Fixed: filled-in values were saved as the teacher's.** Marking a lesson taught, or any save on Curriculum, wrote HMH's standards into the stored map, where a later HMH reading could not change them. Only the stored map is written back now (`_load_stored`).

Checked live with a made-up Ohio teacher, the wording of Brian's two calendars, the real Ohio standards and the dev models: both classes' next three weeks matched in two calls, later weeks asked nothing, a built preview carried 4.NF.3 and 5.NF.1 and 12 / 8 / 4 questions, a changed standard and a changed count showed on it at once, "make Tuesday more hands-on" left the counts alone, and two sheets built from it had 15 and 4 questions on those codes (checker 100 and 96). Not checked: the live site and Brian's own class.

Open, from the same report: a sheet that comes back with no questions still shows as finished, and the pack's cards still show a score.

Tests: `tests/test_lesson_standards.py` (12), `tests/test_sheet_counts.py` (8), `dashboard/tests/lessonStandards.test.mjs` (4).

## Phase 108 — Student book pages and HMH's own pieces on the calendar, the way the class uses HMH (2026-11-30)

Brian asked whether Lulia could tell him (not do) "assign page 112", found the Student eBook's contents pages in HMH, and said: "I dont want to use HMH interactive environment. always either suggest page numbers from student text book or pdf", and that Lulia should make no sheet for a part HMH already covers. Then: "another teacher might want to use interactive... every teacher is different". So each class says how it uses HMH, and Print is the default.

- **Student book pages from the eBook's contents.** One click of 🟧 Lulia on the open Student eBook (`/content/…/epub/<book>/`) turns its contents pages (`#pagefmN/`, front matter only), keeps the pages that list lessons with page numbers ("Lesson 1 Represent Fraction Sums and Differences 129"), turns the book back to where it was and hands them to Add from HMH. `parseBookContents` gives each lesson its first page and runs it to the page before the next lesson or the Module Review. The book goes to the class it is for (the one class of its grade and subject, else the class it went to before, else the teacher chooses) through `PUT /textbook/classes/{id}/book` into `class_textbook_pages` (alembic 0051): book id and title, module, lesson, title and two page numbers, nothing else.
- **HMH's pieces of each lesson.** When the bookmark reads a lesson for its standards it also reads the lesson's own list of resources: each one's title, HMH's component label and the heading it sits under (`class_textbook_lessons.pieces`). `class_textbook.piece_kind` sorts them by HMH's labels: printable (Practice and Homework Journal, Student Edition, Exit Ticket, Problem of the Day, Reteach, Challenge, Fluency, Are You Ready?), online (Interactive Lesson, Student eBook, Quick Check) and the teacher's (Planning, Answer Keys, the Teacher eBook, lesson plans), which are never suggested.
- **How does this class use HMH? Print / Online / Both**, on Add from HMH and kept on the class (`template_prefs.hmh_use`, `PUT /next-week/class-settings`; Print when unset). A calendar lesson matched to an HMH lesson now carries `book_pages` ("129–132") and the `hmh_pieces` that fit the class (`enrich_units`), and Curriculum, the Calendar and Next Week show "From your HMH book: Student book pp. 129–132 · Problem of the Day … · More Practice/Homework … · Exit Ticket …".
- **No sheet for what HMH covers.** The planner gets each day's textbook lines (`pacing_week.textbook_lines`, `from_textbook`) and is told to build the day around them and not to plan a sheet that repeats one. `day_shape.hmh_covers` decides it in code: no Lulia worksheet when the lesson has book pages or a practice piece the class uses, no exit ticket when HMH's Exit Ticket is there; a quiz on a test day always stays. The day's dialog on Next Week says why.
- **A click in a second HMH tab.** HMH opens the eBook in its own tab, where the click finds Lulia already open from the first tab. The bookmark now asks the open Lulia window for itself until it answers (`PING`), a finished bookmark no longer answers Lulia, and a book that arrives before the class list has loaded waits for it. `LULIA_BOOKMARK_VERSION` 4 asks for one new drag.

No model call and no student data in any of it; the pieces and pages are HMH's labels and numbers, never its text. Checked on Brian's real HMH with Lulia's window stubbed: the Grade 5 Student eBook's contents gave all 98 lessons with their pages in 21 seconds (16 contents pages), and a lesson page gave its 26 resources with their components. End to end on a stand-in HMH and eBook at HMH's address: one click on the home page kept each lesson's printable pieces, one click on the eBook opened from that HMH tab saved four lessons' pages to the 5th grade class in the same Lulia window (three calendar lessons now show them), Online switched the suggestions to HMH's online pieces, and the class's calendar on Curriculum showed "Student book pp. 129–132". Not checked: the real bookmark on his real HMH and eBook, whether every Exit Ticket and Problem of the Day prints (they are treated as printable by HMH's label), and a Next Week built by the planner from these lines. Tests: `tests/test_class_textbook.py`, `tests/test_day_shape.py`, `dashboard/tests/hmhContents.test.mjs`, `dashboard/tests/luliaBookmark.test.mjs`.

## Phase 107 — One click, and the bookmark reads HMH for what the calendars need (2026-11-30)

Brian finds HMH hard to get around ("im terrible at navigating HMH...can make the bookmark do some work in there?") and chose "What my calendar needs" over reading one module or the whole book.

- **One click anywhere in HMH Ed** (even its home page) opens Add from HMH, which asks the server what each class's calendar needs (`GET /textbook/needs`, `class_textbook.needs_for`): the calendar lessons dated from three days ago to four weeks ahead (or, with no dates, the next two units not taught), the modules among them Lulia has no HMH lessons for, and the HMH lessons they use whose standards are not read. Modules already read are not read again; a calendar lesson that names no module, or none of a read module's lessons, is counted and said.
- **The bookmark does the clicking** (`HMH_READER_SOURCE`, `LULIA_BOOKMARK_VERSION` 3): Lulia sends one step at a time, `programs` (HMH's program menu), `program` (choose one; Into Math: Grade 5 is offered only under "Also Available" on a math program's menu, so it looks there), `tile` (a module, or each Science discipline) and `lesson` (the I Can and the standards behind Show Standards), and the bookmark answers each with what the screen shows. It opens only Discover and lesson pages, presses only the program menu, module tiles and Show Standards, asks HMH's server for nothing, and stops when its note is clicked or after 20 minutes. Lulia decides what to read (`programForClass`, `tileLabels`), so that can improve without a new bookmark.
- **Add from HMH** saves each reading to its class as it arrives and shows a card with each class's result and a Stop button; the HMH tab's note says what it is doing.

Checked on Brian's real HMH, starting from its home page, with Lulia's window stubbed: the four steps listed his five programs, opened Into Math: Grade 5, read Module 7's six lessons and Lesson 7.2's standards (5.NBT.6, 5.NF.1, 5.NF.2). End to end on a stand-in HMH at HMH's address: one click read both classes' calendars in 38 seconds, opened only the four lessons the calendars use, matched every calendar lesson, and a second click found nothing left to read. Not checked: the real bookmark on his real HMH, and his real calendars' lesson names. Tests: `tests/test_class_textbook.py`, `dashboard/tests/hmhContents.test.mjs`.

## Phase 106 — HMH lessons from the teacher's own HMH Ed pages (2026-11-29)

Brian's 6th grade teaches from HMH Into Math and Into Science in HMH Ed, through Clever, and his Next Week sheets said "No standards are attached" because his Drive calendar's lessons carry no codes. He asked for a bookmark for his textbook's contents, and chose to read only what HMH shows on the page over asking HMH's server for everything in one go.

- **What HMH shows** (read on his signed-in pages, looking only): a program's Discover page names every module and shows one module's lessons (h1 program, h3 "Module 3 Fraction Division", h4 "Lesson 1" + title, a link `#/allResources/<program>/pCID/<32 hex>`); Science shows a discipline's units and lessons the same way. A lesson's page holds a hidden "Lesson information" panel with the path, the I Can objective and, behind HMH's own Show Standards button, "Ohio • Mathematics • Learning Standards: OH.Math.6.NS.1 …". HMH's own data requests need its sign-in token, which Lulia never touches. HMH keeps each sign-in to its tab.
- **The one 🟧 Lulia bookmark reads HMH too** (`lib/hmhContents.mjs`, `HMH_READER_SOURCE`; `LULIA_BOOKMARK_VERSION` 2 asks for one new drag): on a Discover page it reads the module's lessons; on a lesson page it presses Show Standards (which only shows them) and reads the I Can line and codes. It reads nothing on any other HMH page, sends nothing to HMH, and hands the reading only to the Lulia window it opens.
- **Add from HMH** (`/curriculum/hmh`, linked from Curriculum) saves the reading to the class the program is for (Into Math: Grade 6 → the 6th grade math class; remembered per program), lists the class's HMH lessons by module with their standards and I Can, and opens a lesson in the HMH tab that opened it ("Get its standards in HMH"), where the teacher is signed in. `tools/class_textbook.py`, `routers/textbook.py`, `class_textbook_lessons` (alembic 0050): HMH's codes are kept as the class's catalog writes them, the class's grade as target and others as review; codes the catalog does not know are kept apart and never used.
- **The calendar takes them.** A pacing lesson that names the same module and lesson ("Module 3: Fraction Division" / "L2 · …"), or the same title, gets the HMH lesson's link, standards and I Can where it has none of its own, every time the map loads (`class_pacing._load` → `enrich_units`); a value the teacher entered is never replaced. Next Week's planner is told the HMH lesson's title and I Can (publisher's words, so no class list is needed), and the board's first "I can" is HMH's.

No model call in reading or saving; no student data anywhere. Checked on Brian's real HMH pages (Into Math Grade 6 module and lesson pages, Into Science Life Science) with Lulia's window stubbed, and end to end in a browser with a made-up teacher on a stand-in HMH page at HMH's address built from the real markup. Not checked: the real bookmark clicked on his real HMH tab, and a Next Week built from a matched calendar. Tests: `tests/test_class_textbook.py`, `dashboard/tests/hmhContents.test.mjs`, `dashboard/tests/luliaBookmark.test.mjs`.

## Phase 105 — One practice line on several days, and a week you can come back to (2026-11-29)

Brian asked whether he could pick more than one day for IXL work in Next Week's Practice on your sites. Each line had one day in a dropdown, so IXL fractions on Tuesday and Thursday took two lines, and the week's ten lines ran out after two practices on every day.

- **Day buttons.** A practice line has a button for each planned day (Mon to Fri, the date on hover) in place of the day dropdown; a tap turns a day on or off, and a line keeps at least one day (`PracticeOnSites.jsx`, `dashboard/src/lib/practiceLines.mjs`).
- **Stored as before.** The line is sent as one entry a day (`{day, site, what, ref}`), so the planner, the day cards, the Calendar, Assign in Chrome and Add from IXL's "In Next Week" tag are unchanged. "Update this week's preview" compares the practice in any order, because the server keeps it in day order.
- **Ten lines, not ten days.** `practice_sites.clean_lines` counts a line once whatever its days (`MAX_ENTRIES`, ten lines on five days); the request limits follow.
- **Next Week reopens your week.** Brian opened a material from his pack and had no way back: Next Week kept the preview and the pack only in the page, so leaving lost them (the materials stayed on the Calendar and in the class folder). Coming back now reopens the class's newest week from this week on, and changing the week reopens that week: a preview with its conversation, Undo and practice lines, or the pack once approved, which keeps updating while it is made (`GET /next-week/latest`, `reopened_preview`; the undo copy stays on the server). A preview built after the page opened is never replaced.
- **Student slides open as slides.** Open on a Student slides card showed the sheet underneath, because Lulia keeps student slides as a sheet of questions and makes the slides when they are saved. The material's page now opens on a Slides view drawn from the same parts as the PowerPoint (cover, reading, a slide a question with its drawing and a box to type in, the last slide; no answers, no model call; `student_slides.student_slides_html`, `GET /assignments/{id}/student-slides/preview`), with Export student slides beside it and the sheet one tap away (As a sheet).
- **A way back.** A material opened from Next Week says Back to Next Week (`?from=next-week`, `lib/materialView.mjs`), and Lulia's own note to the writer ("a Chromebook slides activity: …") is no longer shown as the topic.
- **The scrollbar no longer flickers while Lulia thinks.** In Tell Lulia what to change, the turning icon on the last line reached 0 to 2 pixels past the bottom of the box as it turned, so the box's scrollbar went in and out of view (Brian saw it). The icon is clipped to its own square; with a stand-in preview and a change that never answers, the box's overflow stays 0 on every frame, and was 0, 1 and 2 before.

No model call and no migration. Checked in a browser with made-up teachers on a throwaway stack: a built pack and a changed preview both came back on returning, Open on a slides card showed the slides with no answers, and Back to Next Week returned to the pack. Not checked on the live site. Tests: `tests/test_practice_sites.py`, `tests/test_next_week_reopen.py`, `tests/test_student_slides.py`, `dashboard/tests/practiceLines.test.mjs`, `dashboard/tests/materialView.test.mjs`.

## Phase 104 — IXL skills into the gradebook in one click (2026-11-29)

Brian wanted the IXL Score Grid upload made quick ("seems like a lot of clicking and work for the teacher... whole point is to make it easy and quick"), with IXL's own icon so teachers are not confused, and IXL graded the way he grades it: a SmartScore goal, or enough questions ("Sometimes a student just can't get to a SmartScore of 80 even after 100 questions").

- **What IXL's files hold.** His real Score Grid export has one row a skill and one column a student, SmartScores only. The Student Usage print lists questions per skill only for each student's latest session (60 skill rows across 291 sessions). The Skill Score Chart has questions and time, but one skill at a time. The Score Grid page itself already holds every student's SmartScore, questions answered and seconds on every skill (its hover shows them), in the report its React page draws from.
- **🟧 Lulia**, one bookmark for IXL and for Lulia Fill (it replaces 🟧 Lulia Fill; `lib/luliaBookmark.mjs`): on another page it fills an OptionC grades page as Lulia Fill did; clicked on IXL's Score Grid it reads that report (names, skills with their code and permanent ID, the three numbers, the date range; IXL's student ID numbers are left on the page), opens Lulia's **Add from IXL** (`/grades/ixl`) and hands the reading only to that window, once it says it is ready (`dashboard/src/lib/ixlGrid.mjs`).
- **Add from IXL** matches names to the class list in the browser (a full name that is one student on each side; a pick the teacher makes is remembered on that computer; two IXL students with one name are never guessed), ticks the skills most of the class practised, and grades each student by the class's rule: full credit at the SmartScore goal or at the questions goal, otherwise the better of the two shares. A class with no students can take IXL's list. The Score Grid's exported file works too, with SmartScores only.
- **Subjects.** IXL's Score Grid shows one subject at a time, from its own menu, and its address carries the subject and grade (`#subject=2&grades=5`). The bookmark hands over IXL's report itself (reader 4; school student IDs and growth plans stay on IXL's page), so Lulia reads the grid's subject: a reading goes to the class of its grade and subject, a class of another subject cannot take it, and a row of buttons, one per class of that grade, opens the next subject in IXL and ticks off what was added. A subject gets a button only when the teacher reads it or has a class in it (IXL's list is the school's IXL, not what the teacher teaches); a reading with no class offers Make a 5th Science class, or Set the open class to the grade when it is that subject at another grade. Social studies is not in the Score Grid on Brian's account.
- **Which skills.** Brian found the year's list mixed what he assigned with what students chose, and that a filter called Assigned would mislead because IXL keeps a star only while it is on. So stars are tags, not a filter: **★ Starred in IXL for 22** (the bookmark reads who each skill is suggested to) and **In Next Week, Tue** (an IXL practice line for those dates) sort first and come ticked, and a starred skill can be missing only for the students it was starred for. The filters are **This unit** and **Everything practised**. With IXL's Standards view on (Standards/skill plans › Standards, Ohio Learning Standards; IXL remembers it), the bookmark reads each skill's standard from IXL's own alignment, and This unit lists the skills that line up with what the class was on in those dates: the standards Next Week covered in those weeks, else the units the pacing dates there, else the current unit (`ixl_grades.unit_for`; codes compared without lettered parts, `codeKey`). The first-time setup shows Ctrl+Shift+B bringing in Chrome's hidden bookmarks bar before the drag (shared with Lulia Fill, `components/bookmarks/BookmarkDragHint.jsx`), and a reading from an older bookmark says to replace it (`READER_VERSION`).
- **The gradebook** gets one column a skill, marked with IXL's icon; each cell's hover says what it came from ("SmartScore 52 · 110 questions · 45 min (Answered 110 questions)"). Reading the same skill again updates its column; a score the teacher typed is never changed (`tools/ixl_grades.py`, `PUT /gradebook/classes/{id}/ixl`, alembic 0049: `gradebook_columns.source`, `gradebook_marks.detail`, `gradebook_settings.ixl_rule`).

No model is called, and no student's name reaches the server's IXL route. Checked end to end with made-up students on a stand-in Score Grid at IXL's own address. Not checked: Brian's real Score Grid through the bookmark in his personal Chrome profile. Tests: `tests/test_ixl_grades.py`, `dashboard/tests/ixlGrid.test.mjs`.

## Phase 103 — A worksheet Lulia did not make, scanned and graded (2026-11-29)

Brian: "Can you implement the uploading of a non-Lulia worksheet and putting the QR codes or bubbles on them?" He wanted it to keep its own look ("all Lulia is doing is adding QR code or bubbles to it"), and the AI to write the answer key from the questions.

- **Bring your own sheet** in a class folder's Materials: upload a blank copy (a PDF, or a photo of each page, up to 10 pages) and its answer key if there is one (`POST /own-sheets`).
- **Lulia reads it.** One reading call looks at the blank pages and lists every question by its printed number, with the answer, the points, other right answers and whether it needs a picture. The teacher's key wins; otherwise Lulia works the answers out, and a second check by text marks any it doubts. On a made-up two-page fractions sheet the reader listed all 8 questions with right answers in about 12 seconds.
- **The teacher checks two things** (`PUT /own-sheets/{id}`): the key, with Lulia's doubts, questions it was unsure of and questions with no answer marked; and the box where students write their name. On a PDF with text the Name line is found in the text; on a photo Lulia's guess is shown and must be confirmed or redrawn before the sheet prints with codes, because that box is whited out before a scanned copy reaches the AI. A sheet can say it has no place for a name.
- **It prints like any Lulia sheet**, through the same Print dialog: a class set with names or a master with bubbles. Each page keeps its own look at 93% under Lulia's code strip; a page of another size (A4, a photo) is fitted and centred, and the name box is placed to match (`sheet_codes.placement`). A scanned stack groups, grades and lands in the gradebook with trouble notes like a Lulia sheet.
- **It stays the teacher's.** The pages are kept in the private uploads bucket, which the file host does not serve; an own sheet cannot be shared, refined or exported as Word or Google files, and a moved name box makes a new version so a new print blanks the new box.

`tools/own_sheets.py`, `routers/own_sheets.py`, `components/ownSheets/`. No migration: an own sheet is an `assignments` row with `output_template_id = 'own_sheet'` and its pages and name box in `file_paths.own_sheet`. Checked with made-up students on a clean stack, with the real reader on a made-up PDF and a photo of it; every page of the printed class set read back its code. Not checked: a real worksheet from a teacher, real handwriting on one, a sheet whose questions are not numbered. Tests: `tests/test_own_sheets.py`, `dashboard/tests/ownSheets.test.mjs`.

## Phase 102 — Grades for the whole class, what each student had trouble with, and a report comment (2026-11-28)

Brian, after trying the gradebook live: "have maybe an edit grades button for the whole class. Keep the click on individual score for just one student", the student panel was hidden under Lulia's sidebar, the student report could use "a Lulia recommended comment ... teacher could always opt out or edit it", and when Lulia grades a paper it could say what the student had trouble with: "these comments are teacher only".

- **Edit grades for the class.** A column's menu has Edit grades for the class: a points box for every student, Enter to go down the list, Excused and Missing boxes, "Fill the empty boxes with", and one Save that sends only what changed (`PUT /gradebook/classes/{id}/marks/class`). A scanned paper's row is shown, not edited, with a link to Review; the same rules as one cell are checked for every row before any is saved. Clicking one score still edits one student.
- **The student panel opens beside Lulia's sidebar** instead of underneath it (`--lulia-dock`).
- **What the student had trouble with, for the teacher only.** Each scanned paper gets one sentence written by code from its marks and key, no model: "Missed 2 of 5 (questions 3 and 5), all on 6.RP.A.3b. Partly right on question 4. Left question 5 blank." It names a standard only when one stands out on a paper with more than one. It shows in the cell's popover (with the standard's wording) and under each paper in the student panel, and never prints (`tools/trouble_notes.py`, `GET /gradebook/classes/{id}/students/{sid}/report`, `trouble` on `GET /submissions/{id}/review`). A grade's `reason` is never quoted.
- **A report comment, with Lulia's suggestion.** The student panel has a comment box kept for each student and term (`gradebook_comments`), printed on the student report. Suggest a comment drafts two or three sentences from the term's facts: the overall, the kinds of work, strengths and next steps by standard, the trend, missing work and the papers' trouble notes. The student is STUDENT in the one fast call and every other name a class-number token; a reply with he or she in it, with no STUDENT, or far too long is set aside, and without a model the same facts are written as plain sentences. Nothing is saved until the teacher saves, and a class can turn the suggestions off in What counts (`gradebook_settings.suggest_comments`).

Alembic 0048. Checked with made-up students on a clean stack in a browser: the class editor, the popover's note, the panel's notes, a suggested comment saved and printed without the notes. The model's comment was tested with a stand-in model only; the clean stack has no model key, so it wrote the plain comment. Tests: `tests/test_trouble_notes.py`, `tests/test_gradebook.py`, `dashboard/tests/classGrades.test.mjs`.

## Phase 101 — Grades into the school's own gradebook, with no extension (2026-11-28)

Brian, after pausing Lulia for Chrome: "Im going to try and do this with out an extension", and grades should reach a teacher's school gradebook without a district switching anything on. A column of Lulia's gradebook now has **Send to school gradebook** (in the column's menu, in place of Copy scores):

- **Pick the school's gradebook** once a class: PowerTeacher Pro, eSchoolPLUS, Skyward (SMS 2.0 or Qmlativ), Aeries, Infinite Campus, FACTS, Gradelink, OptionC or another.
- **Paste the school's student list once.** Code reads it (a copied table, Last and First in two cells, numbers beside names, a header row, a totals line) and pairs each line with a Lulia student by the same name in any order; a first name with a middle name or initial is marked Check this, and two possible students or none leave the row for the teacher. The teacher confirms the pairs. The school's order and student numbers are kept (`school_gradebook_rows`).
- **A gradebook that imports scores gets a file** joined on the school's student number: PowerTeacher Pro (Student Number, Student Name, Score, as CSV UTF-8), eSchoolPLUS (Student ID, Score, no quotes), Aeries (Stu Id, # Correct) and Skyward's simple import (Last Name, First Name, ID, Score). Only rows with a score go in, so an import leaves the other students' cells alone.
- **Or the gradebook's own exported file, filled in.** The teacher drops in what PowerTeacher Pro's Export Score Template or Skyward's Create File for Score Entry gives them (CSV or .xlsx); Lulia finds the number, name and score columns, writes the scores, and leaves everything else as the gradebook wrote it. A row is matched on the saved student number, or on the very same name; anything else is listed and left alone.
- **A gradebook with no import** (Infinite Campus, FACTS, Gradelink, and OptionC as far as anyone has published) gets the scores in its own order, to type down the column, with that gradebook's steps. A pasted column lands in one box on an ordinary web page, so Copy as a column is offered for spreadsheets, and OptionC's steps say how to test it once.
- **Every send is recorded** (`school_gradebook_sends`): the screen says when the column was last sent and how many scores have changed since.
- **No list to paste, unless a file needs IDs** (released the same evening, after Brian's first try on the live site: "why do i need to do that...i have the students names in lulia?"). The teacher chooses the school's gradebook once and goes straight to sending, from Lulia's own class list in last-name order, the way most gradebooks list a class. The bookmark and a gradebook's own file match by name, and typing needs only the order. Only eSchoolPLUS and Aeries, which have no file of their own to fill and match imports on student ID, ask for the class's IDs once; any other gradebook can add them to have Lulia make the file itself.
- **Fill from Lulia, for OptionC.** Brian asked for every way of pasting to be tried on his real OptionC Assignment Grades page (his own test assignment; nothing was saved). A pasted column landed in one box ("9 8 7"), and a spreadsheet's column in one box cut to five characters; a score and Enter, or Tab, moves to the next student's Points box; typing sends nothing until Save Grades, which reads the boxes' values. So OptionC gets a bookmark the teacher drags to the bookmarks bar once (`dashboard/src/lib/schoolFill.mjs`): Lulia copies each student's name and score, and the bookmark, clicked on the grades page, finds each student's row by name and fills that Points box, shaded yellow. It fills only empty boxes (a different score already there is left and named), asks before filling a page whose assignment is not the one in Lulia, says when the points differ, and never presses Save Grades or touches a tick box or comment. Nothing leaves the page. Tried on his real Testing assignment with practice scores built from the page's own list (5 of 5 filled, the rest untouched, Save Grades not pressed, every box cleared afterwards) and on a made-up page with the same markup. Brian then filled a real assignment with it (20 scores and Save Grades), once he used a Chrome profile his school does not manage: his school's managed profile silently refuses bookmarks that run code. The bookmark is named **🟧 Lulia Fill** on the bar, since Chrome always shows a globe for such a bookmark and no page can add one by itself; the first-time setup shows a small moving picture of the drag onto the bar ("I didnt know had to ask you to guide me through it"), offers Copy the bookmark when dragging fails, and folds to a one-line reminder on that computer after the teacher's first copy. Its note says that where the school allows it, the bookmark can be used in a personal Chrome profile.

Only approved and typed scores leave; a draft, an excuse, a blank and an unpaired student go out empty, with the reason beside each. Nothing here reaches a model, and no name or student number is logged. `tools/school_gradebook.py`, `routers/school_gradebook.py`, `components/gradebook/SchoolSend.jsx`; alembic `0047_school_gradebook` (numbered after the browser branch's 0043 to 0046, from 0042).

The import layouts come from vendor help pages and district guides read on 2026-11-28; PowerTeacher Pro's guide is from 2018, eSchoolPLUS's from 2017, the Skyward simple import is known only from another vendor's page, and Aeries's Stu Id is probably the permanent ID. Checked on a clean test stack with made-up students (both routes walked in Chrome, the files read back); **not checked in any real gradebook**. Tests: `tests/test_school_gradebook.py`.

## Chrome extension 0.9.0 teacher pilot

- Give Lulia a command on the attached teaching tab. It can follow instructional links, open menus, search, filter, scroll and prepare a form. The panel shows the site, class, current action and elapsed time. Teachers can pause, take over a step or stop.
- Lulia previews external changes and compares assignments with the site's saved list. OptionC resumes by checking the gradebook and showing any scores that changed. ClassDojo awards remain teacher-confirmed.
- A reviewed teaching passage can become a class worksheet. A YouTube video opens in the attached tab, where teachers can choose another video, a gradable worksheet or slides with questions. The result opens in the selected Lulia class.
- Browser task history distinguishes active time, teacher wait time, metered model usage, reconciled charges and credits.

## Chrome extension 0.8.0 pilot candidate

- The side panel identifies the attached site and class when teachers switch tabs. The toolbar shortcut and optional Lulia tab group help teachers return to their work.
- **Import IXL Score Grid** opens the selected class's CSV import. Class folders and **Library → Imported reports** open the same saved report.
- OptionC can find approved assignments, preview grade changes, and offer to create a missing assignment. Live entry requires the teacher's OptionC pilot grant and a reviewed batch.
- ClassDojo checklists use approved work. Teachers select recipients and award the points in ClassDojo, then record the award in Lulia. Both providers' outcomes are available in the class folder under **Grades**.

## Chrome extension 0.7.2 release candidate

- Preview each YouTube result in the attached tab. Choose **Find another**, **Make a worksheet**, or **Make slides with questions**. Rejected videos stay excluded for the current search.
- The generation target for a video worksheet or presentation is 3–5 minutes from the teacher’s choice. Pilot timing separates time spent previewing from time spent preparing the selected material.

## Chrome extension 0.7.1 release candidate

- A teacher can find a grade-appropriate YouTube video, open it in the attached tab, and see the exact watch link in the extension. The same result can become a class worksheet or a presentation with discussion questions. **View full results in Lulia** returns to the paired class conversation.
- Video worksheets use the class print look. Completed worksheets can be exported as student-fillable slides using the existing Google Slides and PowerPoint options. The Create preview fits the available space, including when Chrome’s side panel is open.
- Create and the extension reflect the worksheet worker’s progress. Older pending jobs offer a read-only status check. A confirmed failure ends the wait, and a reserve charge for that failed generation is eligible for an idempotent refund.

## Phase 90 — Google Forms, Docs, Slides and Sheets where teachers make things (2026-11-27)

Brian asked why Create could not make Google Slides or Forms ("good for quizzes"), then for Google Sheets, Forms and Docs on Next Week too. Saving to Google already worked (Phase 66), but only from a finished sheet's Export menu, Next Week offered only student slides, and a week's plan could not leave Lulia at all.

- **Create, first screen:** under the box, **Make it for Google** offers Google Form quiz, Google Slides and Google Doc (shown when Google Drive is switched on). The choice goes with the topic; the shelf still comes first, and a Form quiz makes a quiz unless another format is named.
- **Create, typed:** "a Google Form quiz on fractions" or "multiply decimals as a Google Doc" reads the same way. With a sheet on screen, "make this a Google Form" or "put it in Google Docs" answers with one button, never an edit; "Google Slides" makes the teaching slides first. Without a topic Lulia asks for one, and when Google is switched off it says so.
- **Above every finished material on Create and Next Week:** Google Form, Google Doc and Google Slides buttons in plain sight (`GoogleButtons`); a deck has Google Slides, student slides go to Google Slides, an online activity and a fixed shelf copy have none. Google Slides of a sheet makes its slides and saves them in one tap. The button the teacher asked for is highlighted, and the first save asks Google for permission and comes back.
- **Save the week** on Next Week's preview: Google Sheets (the week at a glance: one row a day, then each lesson's steps and the week's standards with their wording) and Google Docs (the lesson plans, day by day), plus the Excel and Word files they are converted from (`GET /next-week/{id}/week.xlsx`, `week.docx`). The same week reopens its Google file; a changed week gets a new one.
- `tools/week_exports.py` builds both files from the stored plan, its materials and the standards table with no model call; `google_exports` keeps `plan_id` and a `fingerprint` (alembic 0042). The save is always the teacher's tap in the browser.
- Tests: `tests/test_google_everywhere.py`, `dashboard/tests/googleChoices.test.mjs`.

## Phase 89 — The Lulia Gradebook (2026-11-26)

Brian asked for a gradebook that a scan's grades go straight into, and approved a mockup (`review_set/gradebook_mockup`). The Grades page now has two tabs, **Review** (checking and approving drafts, as before) and **Gradebook**, with Scan & Grade on both; the class folder's Grades tab shows the same gradebook.

- **By assignment:** students down the side, the newest work on the left. A scanned paper shows as soon as Lulia marks it, dashed as a draft or amber when it needs the teacher, and counts once approved. A sheet whose stack came back without a student's paper shows Missing.
- **A score's box** lists the questions marked down (what the student wrote and the key) with Open paper; a cell with no paper takes a typed score (Enter saves and opens the next student), Excuse, Mark missing or Clear. A scanned paper's marks still change only in Review.
- **Add a grade** for work Lulia did not scan (a lab, an IXL score). A column's menu opens the sheet, **copies its scores in class-number order** for a school's grade system, changes its kind of work, or hides it.
- **What counts:** every point the same (the default) or weights by kind of work (tests, quizzes, classwork, homework, exit tickets); exit tickets do not count unless asked; missing work counts as 0 only if the teacher says so. Quarters are set once for every class and the gradebook opens on the current one.
- **Cards:** class average, papers waiting for you (with a link to Review), missing work (with a filter), and students under 70% with the class's weakest standard.
- **By standard:** Got it, Getting there or Not yet per student and standard, from approved questions tagged with it. A student's page shows their kinds of work, missing work, the standards they were marked down on most, every paper, Make practice on their weakest standard, and prints as a **Student report**.
- The Excel, CSV and Google Sheets gradebook now carry typed scores and the gradebook's own overall.
- `tools/gradebook.py` (no model), `routers/gradebook.py`; tables `gradebook_settings`, `gradebook_terms`, `gradebook_columns`, `gradebook_marks` (alembic 0039).
- Tests: `tests/test_gradebook.py`, `dashboard/tests/gradebook.test.mjs`.

## Phase 88 — Mark days off on the Calendar (2026-11-26)

Brian could not find a way to add a no-school day by hand. One existed, as small grey "Mark day" text under each date in Week view, and Month view had none; a break meant marking each day.

- **Mark days off** beside Upload school calendar, in Week and Month view: From and Through dates, the kind of day (No school, Holiday, Break, PD day, Snow day, Half day, or back to a School day) and a label such as Thanksgiving break. It says how many weekdays it marks; weekends are left alone.
- Each day in Week view has a visible **Mark no school** button, which opens on No school and can run through a later date for a break.
- `POST /manager/school-calendar/range` marks every weekday from start to end in one save (at most a year), changes only the day's type and label, and is the teacher's own calendar.
- Tests: `tests/test_teacher_calendar.py`.

## Phase 87 — A look for grades 7-9 and for 10-12 (2026-11-26)

Brian: "a k-2 class work will look different than 3-5 or 6...then 7-9, and highschool 10-12...All should look somewhat different according to age level." K-2 wore cut paper and grades 3 to 6 the workbook, but grades 7 to 12 all printed the classic sheet. He chose two looks from mockups of four stored sheets (`review_set/looks_7_12`).

- **Field notes** for grades 7-9 (`sheet_looks.look_band` → `g79`): Space Grotesk titles, Inter text, one orange stripe beside the title, outlined question numbers, dotted answer lines.
- **Academic** for grades 10-12 (`g1012`): Source Serif text, a double rule under the title, "1." numbering, small-caps labels, a ruled passage margin.
- Both put a "Grade 8 · Science" line over the title (a course name such as "Chemistry" prints as the class names it) and carry no house art, which reads as young for teenagers. As on grades 3-6 sheets, the student copy moves the vocabulary list and strategy steps to the answer key and keeps the worked example.
- Every sheet-family template, Standard, Full colour and Ink saver, and slide decks (an orange bar and outlined markers; a double rule and serif type) wear them; decks keep their 6-8 and 9-12 sizes. A missing grade or a theme picked on purpose still prints the classic sheet.
- The four stored sheets printed again: grade 7 math 3 pages to 2, grade 10 English 4 to 3, grade 11 chemistry 3 to 2, grade 8 science 3. The name box that is blanked before grading covers the Name line in both looks.
- Tests: `tests/test_sheet_looks.py`, `tests/test_change_look.py`, `tests/test_scan_batches.py`.

## Phase 86 — Full colour for a colour printer (2026-11-26)

Brian asked for worksheets in colour when a teacher has a colour printer. The grade look already prints K-2 pictures in flat colour, but grades 3 to 6 print one ink and every library diagram prints in black ink, so there was no way to print a sheet's drawings in colour.

- A third print look, **Full colour** (`sheet_looks.FULL_COLOUR`), beside **Standard** (the grade look, formerly labelled "Colour") and **Ink saver**: the grade's own page with every library diagram's colour copy and every picture's flat colour, by a stylesheet added after the render (`apply_full_colour`, `apply_print_look`), so layout and page count do not change. Create's Change look chip offers it, and "full colour", "colour printer" or "print it in colour" ask for it.
- Next Week's Pack setup has **Printing** (Standard, Full colour, Ink saver), kept on the class (`template_prefs.print_look`); the week's sheets are built in it (`day_shape.print_look`).
- Fixed: Next Week built every sheet with the theme `modern_clean`, which switched the grade looks off (decision 34), so planned sheets printed the classic page. They now render in the default theme and wear the grade look.
- Tests: `tests/test_full_colour.py`, `tests/test_change_look.py`.

## Phase 85 — Student slides for Chromebooks (2026-11-26)

Phase 84 took Slides out of Pack setup because the week's builder made them as plain worksheets. Brian's slides are something else: a separate Classroom assignment his students work through on their Chromebooks.

- **Student slides** is a Pack setup choice again: once per lesson, beside the worksheet, a sheet with questions of its own, written for typed answers (`day_shape.settle_materials`; the work order carries `delivery: student_slides`).
- `tools/student_slides.py` turns any sheet's stored content into the file with no model call: a cover with a Name box and the directions, the reading passage, one slide a question with its drawing and a box to type the answer in, and a last slide that says to turn it in. It never carries an answer. Drawings show in colour, as teaching slides show them (a library diagram's colour copy, a picture's flat colour); printed sheets keep the ink (the Phase 48 rule). The questions are written by the sheet writer (GPT-6.1 Terra in production) and checked by the Claude Sonnet judge, like every sheet.
- Every sheet's export menu, and the pack card of a student slides sheet, offers **Student slides for Chromebooks (PowerPoint)** (`GET /assignments/{id}/student-slides`) and **Student slides to Google Slides** (`POST /google-exports` kind `student_slides`, kept as a Slides file with the variant `chromebook`), ready for Classroom's "Make a copy for each student".
- Tests: `tests/test_student_slides.py`.

## Phase 84 — A planned day shaped like a real class (2026-11-26)

Brian chose Worksheet, Exit ticket + quiz and Slides and did not see them in the preview. The planner spread the chosen types one a day as it saw fit, and the week's builder made every Slides or Interactive item as a plain worksheet. He also teaches 90-minute math and 40-minute science (every class was planned at the 50-minute default, with no way to change it on Next Week), opens with a warm-up of about 10 minutes, changes activity every 20 to 30 minutes, wants partner work, groups and stations on some days, and needs the learning objective on the board for admin.

- **Class length** in Pack setup, kept on the class (`classes.period_length_minutes`, `PUT /next-week/class-settings`).
- **The day's shape**, held by code (`tools/day_shape.py`): a warm-up first (10 minutes, 5 in a class under 50), no activity longer than 30 minutes after it (asked of the planner), and one or two **learning objectives** written as "I can ..." on every day. A missing warm-up is added from the longest phase, so the day keeps its minutes; a revision keeps the shape on the days it changes (`plan_data.day_shape`).
- **Grouping on some days**: Partner work, Group work and Stations, kept on the class (`template_prefs.week_grouping`); the planner uses them on about half the days, and stations rotate 3 or 4 named tasks.
- **Materials decided by code** from the teacher's choices: a worksheet once per lesson (a pacing lesson over two days shares one, to assign due over those days), an exit ticket every lesson day, a quiz instead on a test day (`day_shape.settle_materials`). Pack setup offers only what the builder makes; Slides and Interactive are no longer built as worksheets.
- **Make slides** after approval on each finished sheet, or for every worksheet at once (`POST /next-week/{plan_id}/slides`, the same deck Create makes).
- **Show on the board**, from a preview day or a Calendar lesson: the date, the learning objectives in large print and the day's agenda with minutes, full screen for the projector.
- Tests: `tests/test_day_shape.py`, `tests/test_week_focus.py`.

## Phase 83 — Practice stays in view and changes after a preview; a lesson keeps its days (2026-11-26)

Brian added IXL, pressed Done and saw it disappear, and asked how a teacher who forgets a practice line fixes the week after the preview is built. He also saw every lesson say "about 14 days", the whole unit's figure, and asked whether the planner knows a lesson can take several days.

- The teacher's sites stay listed under **Practice on your sites** after Done.
- A practice line added or changed after the preview is built no longer throws the preview away: **Update this week's preview** saves the lines onto it (`PUT /next-week/{plan_id}/practice`), with no model call and the days as they were. The same checks apply, against the preview's own days. The Calendar shows the lines once the week is approved.
- A lesson a calendar gives several days is one lesson (`calendar_grid.join_lesson_days`): days next to each other that name the same lesson number ("L2 graph polygons" on Wednesday and Thursday), or a day that repeats the words of the day before, join into a lesson with every date (`planned_dates`, kept by the pacing map). A test day never joins. Next Week fills each school day from those dates (`pacing_week._dated_slots`), Lessons by day says "Day 2 of 2", and the planner is told each day's period of the lesson, also across a weekend (`resolve_pacing`).
- A lesson no longer reads as if it took the unit's days: "planned for 1 day" or "2 days in your calendar", then "In Module 11: Coordinate planes, the pacing guide plans 4 lessons in about 14 days for the whole unit, about 3–4 days a lesson" (`unit_guide.describe`, `per_lesson`). What Lulia learned counts a calendar's school days, not lessons. A map in use is offered these as clearer names (`PLANNER_NAMING` n3).
- Tests: `tests/test_practice_sites.py`, `tests/test_lesson_days.py`.

## Phase 82 — Practice on the teacher's own sites (2026-11-26)

Brian asked whether Pack setup should take IXL, Quill and the like. They are not things Lulia makes, so they are a row of their own: the teacher adds the sites they use and writes what the class practises there on a day.

- **Practice on your sites** in Pack setup: the teacher adds sites from a list of 23 (IXL, Quill, Khan Academy, DeltaMath, Zearn, i-Ready, HMH Ed, Lexia, Reflex, Desmos, Gimkit, Blooket and more) or types any other by name (up to ten of their own, which carry no link); nothing is on it until they do (`teachers.practice_sites`, alembic 0038; `GET`/`PUT /next-week/practice-sites`). A practice line is a planned day, one of those sites and what to practise, typed or picked from a skill the teacher saved from their own IXL or Quill export when the browser assistant is on. Lulia never guesses a skill code, signs in to a site or assigns anything by itself.
- Lines are checked in code (`tools/practice_sites.py`): a planned day, an added site, plain instructional text with no link, and no name from the teacher's class lists (decision 10). The planner is told about them so no sheet repeats them, and they are stored on the plan as `practice`, which a revision keeps.
- The preview's day cards and day dialog show each line, with **Open IXL** and, for teachers with the browser assistant, **Assign in Chrome**; the Calendar shows them under the day's lesson.
- A calendar's lessons no longer repeat their unit ("Module 11 · Coordinate planes · L1" under Module 11: Coordinate planes is "L1"; `unit_guide.tidy_title`). A map already in use is offered the clearer names as "Lulia has clearer unit and lesson names", not as a change in Drive (`PLANNER_NAMING` in the map's Drive version).
- Tests: `tests/test_practice_sites.py`.

## Phase 81 — A unit guide names the calendar's modules, and Next Week recommends the week (2026-11-26)

After Phase 80 went live Brian showed "What Lulia learned" saying his "6th grade pacing guide" gave Lulia nothing. It is a Google Sheet with one row a unit (unit number, name, number of lessons, days, the months it was taught, a note like "Review fraction operations before starting mod 3"), so it had no lesson column. He also asked that "What are we covering?" recommend the unit and lessons, which the teacher can change.

- `tools/unit_guide.py` reads a sheet (or a table in a Doc) whose header names a unit name with a unit number or a lesson count: units in the teacher's order with their lessons, days (an "actual" column first), months and notes. It is stored as `units_guide` on the source, with no model call; a sheet of lessons is still a pacing sheet.
- A unit guide in the same class names the units a dated calendar only numbers ("Module 11" becomes "Module 11: Coordinate planes") and adds the unit's size and notes to each lesson's objective, in the preview, the saved map and the offer (`name_units`). The map's Drive version includes the guide's, so a changed guide offers "Update from Drive". A dated Drive file is preferred over an undated one.
- Next Week's offer shows the lessons the calendar dates for the chosen week, by day and named unit, before the teacher taps **Use these lessons**; a week it dates nothing in shows the next lessons it does date (`drive_pacing_offer(week_start=)`). Once used, each day opens on its dated lesson and can be changed.
- A week a dated map dates nothing in continues after the last lesson it dates earlier, never back at the year's first lessons nobody marked taught (`pacing_week.pacing_options`).
- The planner sees each paced lesson's unit, under the same class-list rule as its title (`pacing_model_days`).
- "What Lulia learned" counts a guide's units. Alembic 0037 reads every linked Drive file again.
- Tests: `tests/test_unit_guide.py`.

## Browser assistant 0.7.0 (2026-11-26, teacher account pilot)

- Production pilot access is granted to an enrolled teaching account. **My browser task costs and credits** opens that teacher’s monthly usage and per-command cost history. The unpacked pilot pairs with the production dashboard using its registered Chrome extension ID.

- The side panel describes what Lulia can do on the attached site, raises the current action or review above the conversation and shows what happened after a site action.
- A later IXL or Quill export can check the same learner and scored item against a saved practice target. IXL class growth reports can compare the previous goals across the roster and show where scores are missing.
- A teacher can skip a proposed video and find another for the same class and topic. The native worksheet’s teacher key includes a supporting video observation or transcript passage per question and a playback link when the evidence has a timestamp.
- **Admin → Costs → Browser task pilot** reports usage and provider cost by command and lets the owner test a monthly allowance against completed materials. Actual billed charges can be matched to individual provider calls. Pilot reporting uses revisions `0034_growth_followup` and `0035_browser_task_usage`.

## Teacher-directed browser tasks (2026-11-25, gated pilot)

- Extension 0.6.0 screens the attached address before reading a page and checks ordinary pages against the selected class grade. A clearly inappropriate source stops the task. An uncertain page or video needs the teacher’s explicit review before Lulia can use it for that class.
- Teachers can choose a class and ask for a YouTube lesson and native Lulia worksheet in one command. Lulia assesses the individual video for the class grade. Questions and the grading key use its transcript or observed teaching content. The saved worksheet includes the video link and is available for teacher-reviewed grading.
- A teacher can give Lulia a command in the dashboard or Chrome side panel. The authenticated API uses OpenAI to plan supported steps. The extension searches the attached teaching site, opens instructional resources and returns a passage after teacher review.
- IXL and Quill CSVs are processed in the browser. Teachers can also enter class totals. A reviewed count, skill, target and reporting period can drive a worksheet or exit ticket in Create, a Next Week note and a recommendation saved to Today. Sparse score columns, repeated exports and changed report filters have regression coverage.
- Classroom supports a preview of a private draft, its course, recipients, due date and student material. Publication needs a separate teacher confirmation and a Google receipt. Alembic revision `0030_classroom_publication` stores publication state.
- A teacher can review an individual IXL or Quill result, save a roster-linked practice target, see provider instructions in Chrome and use that target in Create. Lulia distinguishes a prepared plan from a teacher-confirmed provider action. Optional class history suggests follow-ups from repeated work. Revision `0031_student_practice` stores the plans and history.
- In extension 0.4.1, teachers can open My Diagnostics and Assign Activities in the attached Quill tab using a command or a side-panel button. The teacher selects the recipients and assigns the pack in Quill.
- On supported teaching-site forms, Chrome can submit one confirmed practice assignment and check the next page for the student and activity before Lulia uses the result.
- **Work on this tab** lets a teacher direct a multi-page task on an ordinary teaching site. Chrome checks known site restrictions and visible policy notices, offers the applicable page controls and previews a submission. Revision `0033_site_work_results` keeps the reported outcome and instructional recommendation with the class.
- Teachers can import a whole IXL Score Grid with an optional MAP Growth CSV in one review, edit individual goals, and save a printable class report with practice groups and missing coverage. A saved report can supply class skill counts to Create. Revision `0032_class_growth_reports` stores the reviewed results.
- The pilot is off by default. Local setup, supported site actions and rollout checks are in [the browser assistant guide](docs/LULIA_FOR_CHROME_PLAN.md).

## Phase 80 — A month-grid planner in Drive sets the week (2026-11-26)

Brian's 6th grade math calendar in Drive is his year written day by day: a Google Doc of month tables, each date's box holding that day's lesson ("Mod 4 L1", "Add & subtract decimals") or a day off ("No School", "Thanksgiving Day", "PD"). Lulia stored it as lesson-plan passages, offered no days off and no pacing, and Next Week's "What Lulia learned" still asked him to upload a pacing guide.

- `tools/calendar_grid.py` reads Drive's markdown export of month tables with no model call: the month label, the weekday header, bold date rows (with the month before and after), cells the export breaks across lines, links and escapes. On his file it finds 9 days off and about 57 dated lessons, grouped by the module each box names ("Mod 4", "Module 11", "M2L1").
- A box is a day off only when it says little else (`off_line`), so "Brain break then review" stays a lesson; a half day keeps its lesson. A line that is a test ("test", "Test Mod 3") makes an assessment day; "Quiz quiz trade" and "Go over test" do not.
- A Doc read as a planner (`read_planner`, at least 10 filled days) offers its days off on the usual card, becomes the class's dated pacing (Next Week's "Use my pacing guide" plans each week from the lessons dated in it), and keeps none of its text for sheets. A pacing table inside a Doc now reads like a pacing sheet.
- The planner gets a Drive lesson's own words (`pacing_model_days(drive_text=)`) when the teacher has a class list, with every listed name turned into a token first; without a list it keeps the fixed text, as Phase 74 did.
- "What Lulia learned" lists each linked Drive file and Classroom course with what Lulia took from it, counts them in its headline, and rebuilds itself when a linked file is read or a file uploaded after it was made (`teacher_dna.current_class_dna`; no model call; a summary the teacher edited is kept).
- Tests: `tests/test_drive_planner.py`.

## Phase 79 — School calendars in Drive, found and offered on the Calendar (2026-11-26)

After the Phase 74 release Brian refreshed Drive and saw no days-off card. The live logs showed both "26-27 DeSales Calendar" files read as lesson plans: Phase 74 recognised a calendar only by four dates written like "Sep 7" or "9/7", and the card showed only on the Dashboard and Next Week, not on the Calendar he was looking at.

- A Drive file named a calendar that names any month or date always goes to the school-calendar reader (`looks_like_school_calendar`); the reader decides, and a file it finds no days off in is read as a document as before. Dates with ordinals ("September 7th") now count for unnamed files too.
- A file found to be a calendar keeps no lesson-plan passages (`_drop_grounding`), so a school calendar never shapes a sheet.
- The Calendar page shows each "Add your school's days off" card with **Review days off**, which opens the usual review, and **Not needed**; saving the reviewed days removes the card.
- Alembic 0032 reads every linked Drive file once more with the wider rule.
- Tests: `tests/test_drive_pacing_calendar.py`.

## Phase 78 — Lulia's list keeps up (2026-11-25)

Brian copied his class lists from Classroom, and Lulia's panel still said a class had no class list. The list is read again only when something marks it stale or after five minutes, and saving or copying a class list did not mark it.

- Saving a class list, copying class lists from Classroom and saving course links now mark Lulia's list stale (`lulia_watchers.touch`), and the class list, Settings and the panel read the list again at once, so the item leaves as soon as the list is in.
- A class with no list whose Classroom course is linked says so ("Its Google Classroom course “6th Science” can fill it in.") and its button is **Copy from Classroom**, which copies the list right there (`action.type = copy_class_list`). The first time, Google asks to share class lists and comes back to the same page, where the copy finishes. Without a linked course the item still opens the class list.
- Tests: `tests/test_lulia_class_list_item.py`.

## Phase 77 — Sheets that follow the teacher's own lesson plans (2026-11-25)

The fifth of Brian's five. Lulia kept only headings and codes from a linked Doc, so a sheet made for a class never used the teacher's own plans.

- When a linked Google Doc or PDF is read (a new version), its text goes into the class's own knowledge base (`google_integration_sync.ground_drive_text`: lane `google_drive`, the class, `original_path` `google-drive:<source>`), after every name on the teacher's class lists becomes a STUDENT_ token, so no stored passage carries a name (decision 10). A changed file replaces its old copy; a file that could not be stored is read again at the next check.
- Passages go when their file does: removing it, unlinking it with its folder (`_prune_drive_knowledge`, also after each Drive check), or disconnecting Drive.
- When a sheet is written for the class, the passages nearest the Topic (at most three, only within a set distance: `rag_search.search_teacher_plans`) go into the Content Agent's prompt as THE TEACHER'S OWN LESSON PLANS: their vocabulary, examples and phrasing where they fit the Topic, which they never widen (decision 29). This works on Create, which otherwise reads no knowledge base.
- **Fixed in passing**: `rag_search.search_kb` with no teacher searched every teacher's uploads, and the Assignment crew called it that way, so with knowledge-base coverage on (Next Week, the assignments page) another teacher's materials could reach a sheet's prompt. With no teacher it now searches only the shared open lanes (`SHARED_LANES`), and both crew calls pass the teacher and class.
- Tests: `tests/test_drive_grounding.py`.

## Phase 76 — A reteach from Classroom results (2026-11-25)

The fourth of Brian's five. "Review class performance" gave a count of low grades and nothing to do with it.

- When a Classroom assignment came from a Lulia sheet (its draft receipt names the courseWork, `_lulia_sheet_for`), the card names the sheet and its standards ("3 of 6 returned grades on your Lulia sheet “Comparing fractions” (5.NF.2) are below 70%") and carries the sheet's id. Other coursework keeps the count alone.
- **Make a reteach** on that card (Dashboard and Next Week) runs on the teacher's tap only (`POST /integrations/google/recommendations/{id}/reteach`, `reteach_from_results`), through the same Create path as Lulia's own reteach: an 8-question worksheet, a topic built by code from the stored sheet, its standards kept, class-list names hidden. A second tap opens the reteach already started (`reteach_assignment_id` / `reteach_thread_id` on the card survive the next Classroom check), and the button becomes **Open the reteach**, which opens it on Create (`/create?thread=`).
- Only counts of returned grades are read, as before; no student's name or work.
- Tests: `tests/test_classroom_reteach.py`.

## Phase 75 — Classroom on the Calendar, and no sheet made twice (2026-11-25)

The third of Brian's five. Classroom coursework only showed as "due this week" cards.

- Each Classroom check stores the course's published coursework due from six weeks back to six months ahead: titles, Classroom links and dates only (`google_integration_sync.classroom_due`, `data.calendar`). A link that is not on classroom.google.com is replaced by the course's.
- The Calendar shows it under **Due in Classroom** on its day, with the course's name, and counts it in the month view (`/teacher-calendar/days` adds `classroom` per day, read from what Lulia stored; no Google call).
- On Create, a topic reply names what the class's Classroom courses already have on that topic ("Already in Google Classroom: “Fractions quiz” (due Dec 3)"), so a sheet is not made twice (`classroom_work_like`: two shared words, or one of six letters or more, small words left out).
- Tests: `tests/test_classroom_on_calendar.py`.

## Phase 74 — A Drive pacing guide sets the week, and a Drive calendar its days off (2026-11-25)

The second of Brian's five. A linked pacing sheet only made a "Review pacing updates" card, the pacing import refused any sheet that was not the starter CSV, and a linked school calendar did nothing.

- **Pacing sheets as teachers write them** (`class_pacing.parse_import`): the header may sit below a title row (the first ten rows are searched), columns go by the teacher's own names (Module, Lesson, Days, Standards, Week of, ...; `_HEADER_NAMES`), other columns are ignored, a blank unit cell continues the unit above, a missing objective is the lesson's title, missing days are one, and a lesson titled like a quiz or test is an assessment. Only a unit and a lesson column are needed.
- **Dates decide the week**: a Week/Date column becomes each lesson's `planned_date` (2026-12-01, 12/1, 12/1/26, Dec 1; the year from the school year), and `pacing_week.pacing_options` fills a week with the lessons dated inside it, then the ones after them. A map with no dates keeps its order of untaught lessons.
- **One tap on Next Week**: when a class has a linked Drive pacing sheet, Next Week offers "Use my pacing guide" (`drive_pacing_offer` on `/next-week/focus`, `POST /integrations/google/sources/{id}/pacing/use`). The sheet becomes the class's pacing map, keeping the progress of every lesson that keeps its unit and title, leaving off codes the class's catalog does not know, and remembering the file and version (`map_data.drive_source`), so the offer returns as "Update from Drive" when the sheet changes. A map made another way is never replaced from there. A map from Drive is used without the `class_pacing` switch, which still gates the others.
- **School calendars from Drive**: a linked file that reads like a school calendar (`looks_like_school_calendar`: its name says calendar, or it names days off and dates) is read once a version by the existing school-calendar reader, with class-list names hidden first, and a card "Add your school's days off" links to the Calendar, where the usual review opens with those dates (`GET /integrations/google/sources/{id}/calendar`). Nothing is saved until the teacher confirms there.
- Alembic 0031 reads every linked Drive file once more with these readers.
- Tests: `tests/test_drive_pacing_calendar.py`.

## Phase 73 — Class lists from Google Classroom (2026-11-25)

The first of five changes Brian asked for to make Lulia use his Drive files and Classroom links. A class with no class list cannot sort its scanned papers by student, and his classes had none.

- **Copy class lists**, on the Classroom card in Settings and in each class folder's class list, adds each linked course's students to the Lulia class (`POST /api/v1/integrations/google/classroom/class-lists`, `google_integration_sync.copy_class_lists`). A class holding several courses gets them all once; a homeroom course linked to several classes reaches each.
- No number moves to another child: a name already on the list keeps its number, a retired name comes back on its own number, and a new name takes the next free number after the highest in use (then any gap, 99 at most). Nothing is removed. New names go in family-name order.
- It needs Google's `classroom.rosters.readonly` permission. Lulia asks for it only at the button, like the draft permission: the connection attempt records `roster_requested` (alembic 0030), asking for one extra permission keeps the other one the teacher gave, Google must grant it (`missing_roster_permission`), and reads check it (`roster_required`). After Google, the page finishes the copy by itself.
- Names stay in Lulia's class list and never reach a model (decision 10).
- Tests: `tests/test_google_class_lists.py`.

## Phase 72 — Drive files, not folders (2026-11-25)

Brian linked a folder and Lulia showed 0 files in it. With the `drive.file` permission Google lets an app read only the files a teacher selects, and choosing a folder in Google's chooser selects the folder alone, so a linked folder let Lulia read nothing new. Reading every file in a folder by itself would need Google's restricted "see all your Drive files" permission and its yearly security assessment. Brian chose files only.

- **Choose from Google Drive** chooses files only, as many at once as needed, on the Drive and Shared drives tabs; folders are there to open (`pickGoogleDriveItems(parentId, heading)` no longer offers folders).
- A folder linked before this keeps working. An empty one is marked in amber ("Lulia can't read this folder until you select the files in it") with **Select files in this folder**, which opens it in the chooser under its name; its files then show open under it with ticks, and the button becomes **Select more files in this folder**.
- The server still accepts folders, so nothing already linked breaks.
- Tests: `dashboard/tests/drivePicker.test.mjs`.

## Phase 71 — original report handoff (2026-11-25, superseded by the browser task pilot)

Brian asked why Share a Report can't read a report tab the way the Claude or Codex browser extensions do. A website can't read another site's tab; an installed extension can, when the teacher clicks it. He read the plan (`docs/LULIA_FOR_CHROME_PLAN.md`: the install prompt, the Chrome Web Store's one-time $5 fee and review, school-managed devices, IXL first) and chose to build the IXL Score Grid path in this repo. Screen sharing stays as the way in that needs nothing installed.

- `extension/` is a Manifest V3 extension with `activeTab`, `scripting` and `storage` only: no host permissions, no content scripts, no network calls. Clicking its icon reads the clicked tab once, and only on `ixl.com`, `quill.org` or `brainpop.com` (`handoff.hostProvider`). `reportPage.readReportPage` reads text, not pixels: headings, the filter labels Lulia knows (Class, Date range and a few more, from select boxes, definition lists or "Label: value" lines) and the cells of the largest `<table>` or ARIA grid, with hidden text left out. IXL's turned-on-their-side student names are plain text this way.
- The handoff never reaches Lulia's server. The reading waits in `chrome.storage.session` (memory only) for at most ten minutes, and Share a Report collects it through `externally_connectable`, which Chrome opens only to `lulialessonlab.com` (and localhost for an unpacked copy), asking only the extension IDs Lulia is configured with (`useLuliaForChrome`). There is no `window.postMessage` path. It is handed over once and deleted. With Share a Report open, that tab comes forward; with none open, the extension opens `/dashboard?report=extension`, which opens the panel.
- `extensionReading.mjs` checks the reading again, lays the table out as the tokens the OCR path produces and runs `reportEvidence.readReportFrame`, so the report must still be one Lulia knows, and the Confirm report step, counts, duplicate names, grades and Next Week rules are unchanged. A second click on the same page merges with no question.
- Off by default: `LULIA_REPORT_SHARE_EXTENSION_IDS` (served as `report_share_extension_ids` in `/api/v1/config`) lists the IDs Lulia accepts; production has none until the store assigns one. The provider and mode flags apply to both paths. The unpacked copy has a pinned development ID, `amkphjjhladbnifgbibnckafibhohaln`; `extension/scripts/build-store.mjs` writes the store copy without the key and without localhost.
- Checked end to end in Chrome 157 with the unpacked extension (loaded and pressed through the DevTools pipe) against a local Lulia: one press on the IXL Score Grid fixture showed "IXL Score Grid · Class: Room 12 Math · Date range: Nov 1, 2026 – Nov 21, 2026" to confirm, then "6 student rows read", both with Share a Report open and with no Lulia tab open. Chrome's own `management.getPermissionWarningsByManifest` lists no install warnings for the store copy. Not checked: a real IXL page (the fixture follows IXL's user guide, not its markup), a click by hand, and the Web Store.

Tests: `extension/tests/reportPage.test.mjs`, `extension/tests/handoff.test.mjs` (16, now in CI), `dashboard/tests/extensionReading.test.mjs` (9), `tests/test_google_signin.py` (the config flags).

## Phase 70 — Google's own icons, and a key that matches the app (2026-11-25)

Brian asked for the real Drive and Classroom icons on the Settings cards, and for the Password key to match the app's other icons.

- The Google Drive and Google Classroom cards show Google's own icons, served by Google and unaltered as both brand pages ask: the Drive logo the Drive branding page links (`logo_drive_2026_color_2x_web_64dp.png`) and Classroom's square icon (`www.gstatic.com/classroom/logo_square_48.svg`), at 32px, the smallest size the Classroom page offers. A line under the cards says both are trademarks of Google LLC, which both pages ask for.
- The Password card's stock key is now `dashboard/public/icons/key.svg`, drawn like the newer sidebar icons: a dark brown outline, a brass key with a cream hole and a coral rivet, and a soft offset shadow.

## Phase 69 — One Drive chooser for files and folders (2026-11-25)

On the live site Brian opened a shared drive's folder in **Choose Drive files** and could not select it: that chooser took files only, and folders were for opening. The files inside showed blank previews.

- One **Choose from Google Drive** button replaces the two. Its chooser selects files, whole folders or both, several at once, on the Drive and Shared drives tabs (`pickGoogleDriveItems` kind `any`: folders selectable, planning file types plus folders). Choosing files inside a linked folder still offers that folder's files only.
- The chooser opens as a list (`DocsViewMode.LIST`). With the `drive.file` permission Google shows an app no preview of a file the teacher has not chosen, so the grid was a wall of blank tiles; the help text says why.
- Tests: `dashboard/tests/drivePicker.test.mjs`.

## Phase 68 — Link every Classroom course, and see what Lulia was given (2026-11-25)

Brian connected Drive and Classroom with his school account on the live site. Linking a second Classroom course replaced the first (the database allowed one course per Lulia class), so only one of his three courses stayed linked, and it was linked to the class chosen at the top of the page rather than its own grade. Google's Drive chooser had no shared drives and took one item at a time. He asked to link all his courses, to choose shared drives and more than one item, and to see what he had chosen.

- **Link your courses**: Settings → Google lists every active Classroom course the teacher teaches. Each is ticked against the Lulia class its name suggests (an existing link first, then a class with the same name, then the grade and subject the name states, through `dashboard/src/lib/courseLinks.js` with no model), or against a **New class** named after the course with its grade and subject, which the teacher can change. Two sections of one course share one new class. One **Save links** makes the new classes and sets every course's classes (`PUT /api/v1/integrations/google/classroom/links`, `google_integration_sync.link_courses`: one Classroom call, the teacher's own classes and active courses only, each listed course ends with exactly the classes given).
- A class may hold several courses (one per period) and a course several classes (a homeroom course for every subject): alembic 0029 drops the one-course-per-class index, and linking one course from the draft window no longer removes another. A course's stored name carries its section, so periods read apart.
- **Linked courses** lists each course with its Lulia class, and warns when the course name's grade is not the class's grade.
- **Drive**: the class picker moved into the Drive card (**Choose for class**). **Choose Drive files** and **Choose Drive folders** take several items at once, and Google's chooser has a **Shared drives** tab (`DocsView.setEnableDrives`; the server already read shared drives). **Chosen for Lulia** lists every file and folder by class, with a tick, when it was last checked, and the items just chosen marked.
- Tests: `tests/test_google_course_links.py`, `dashboard/tests/courseLinks.test.mjs`, `dashboard/tests/drivePicker.test.mjs`.

## Phase 67 — Reset emails through SendGrid (2026-11-24)

Brian chose SendGrid over Amazon SES for Phase 65's password reset emails, so password sign-in could go live without SES's production review or a new AWS permission grant.

- `tools/email_sender.py` sends through SendGrid's v3 API when `EMAIL_BACKEND=sendgrid`, with `SENDGRID_API_KEY` and `EMAIL_FROM`. Click, open and subscription tracking are off for every message, so a reset link reaches the teacher as Lulia wrote it. SES stays as the other backend.
- `runtime_config.email_sending_configured` counts SendGrid as set up only with a real key (Terraform's `unset` placeholder does not count), so production still refuses to start with password sign-in on and no way to send.
- SendGrid's domain authentication for lulialessonlab.com (automated security, the account SchoolPilot also uses) is verified. Its three CNAME records (`em6138`, `s1._domainkey`, `s2._domainkey`) are in `infra/terraform/email.tf`. The domain's SPF `-all` and strict DMARC stay: SendGrid signs with the domain's own DKIM key.
- Terraform sets `EMAIL_BACKEND=sendgrid` and stores `SENDGRID_API_KEY`, a restricted key with only Mail Send, through `infra/scripts/set_sendgrid_key.ps1` (reads the clipboard, prints names only, clears it). The SES identity, the API's SES permission and the SES additions to the bootstrap permission files were never applied and are removed.
- Tests: `tests/test_sendgrid_email.py`.

## Phase 66 — Word, Excel and Google files (2026-11-24)

Brian asked for teachers to be able to take their materials into Word and Excel, and into Google Docs, Sheets, Slides and Forms, and said Settings did not need its Canva and "Currently unavailable" cards. (Phase 65 is the password sign-in work on its own branch.)

- **Word.** `GET /assignments/{id}/docx` (student copy, or the key) is built from the stored content and key with python-docx (`tools/assignment_docx.py`), with no model. Drawings are pictures, drawn once in Chromium with the sheet's own look (`tools/visual_images.py`). Packets keep their nights, study guides their sections, quizzes their points and a score line, and task cards end with a recording sheet. A key fix (`key_corrections`) shows on the key and gets its own cached file. Fixed shelf copies, decks and online activities have no Word file.
- **A PowerPoint you can edit.** `GET /assignments/{id}/pptx` now defaults to `style=editable`: the same slides in the same order as the picture deck (`assignment_pptx.deck_outline`, tested against `deck_slides`), as text boxes, with drawings as pictures and speaker notes on the teacher copy. `style=pictures` keeps the exact look.
- **Excel.** `GET /class-folders/{id}/gradebook.xlsx` has approved grades only, from the same rows as the CSV (`gradebook_table`), and `class-list.xlsx` has the class list (`tools/office_sheets.py`). Numbers stay numbers and names stay text.
- **Google, through the Drive connection only.** `POST /google-exports` (`tools/google_exports.py`) uploads the Word, PowerPoint or Excel file and lets Google convert it into a Google Doc, Slides or Sheet. It also makes a Google Form quiz from a sheet: a name question, the passage, choice questions that mark themselves when the key names one choice, short answers that mark themselves against the key's accepted answers (only the fixed answer after a key fix), and longer answers left for the teacher. Drawings go in from short-lived links, which Google can only fetch where the files address is public (production). Every file is a row in `google_exports` (alembic 0026), so a second click opens the same file, and Send to Classroom as draft offers a Form's student link.
- **Connect where it is used.** The More (Word & Google) menu on the Create pane and the material page, Save to Google Sheets in a class folder, and Send to Classroom ask Google for permission on the spot and come back to finish (`connectAndReturn`, `takeResume`). The Classroom draft window links a Classroom course to the class itself.
- **Settings.** Canva is gone. An Account card shows who is signed in. The Google section appears only when the server has Google switched on, lists what is connected, and never says "Currently unavailable".
- **Not checked against real Google.** Everything Google is tested with a stand-in, because the live site has no Drive keys yet. The Word files and editable decks were checked by opening them in Word and PowerPoint. Tests: `tests/test_office_exports.py`.

## Phase 65 — Email and password sign-in, with reset by email (2026-11-24)

Brian asked for teachers to sign in with an email and password as well as Google, with a way to reset a forgotten password by email.

- **Both ways in:** production offers Google and email and password when `PASSWORD_SIGNIN_ENABLED` is on (Terraform `var.password_signin`, default on). Production refuses to start with it on and no SES. The Super Admin console stays Google-only: the shared admin password and super admin rights for a password-only account follow `admin_password_login_enabled`, which the new switch never reopens.
- **Forgot password:** "Forgot password?" on the sign-in page asks for an email and always gives the same answer. If the address has an active account, it gets a link that works once for 60 minutes (at most three an hour). The token travels in the URL fragment and only its SHA-256 is stored (`password_resets`). The email never quotes the account's name.
- **Reset and change:** `/reset-password` checks the link, then sets the new password and signs the teacher in. Settings has a Password section: change it with the current one, or for a Google-only account, email a link to add one. A reset or change ends every older session (`teachers.sessions_valid_after`, checked in `require_teacher`).
- **Google and passwords together:** a reset proves the address (`email_verified_at`), so Google keeps that password when it links. A password nobody proved is still removed when Google signs in with the same address, and its sessions end.
- **Weak passwords** get plain words: under 8 characters, over 72 bytes, the email address, or a common password.
- **Email:** `tools/email_sender.py` sends through Amazon SES (`infra/terraform/email.tf`: the domain identity and three DKIM records). The domain's SPF `-all` and strict DMARC stay; SES's DKIM signature passes DMARC. Local runs write the email, link included, to the API log.
- **Infra:** the API role and the permission boundary may send only as `noreply@lulialessonlab.com`; `lulia-dev` may manage that one SES identity. `docker-compose.yml` sets `SIGNIN_ORIGINS` for the local dashboard. Alembic 0027 is additive.
- Not done: Brian's grant, the Terraform apply and Deploy, and SES production access for the shared account. Until AWS grants it, reset emails reach only addresses verified in SES.
- Tests: `tests/test_password_signin.py` (34).


## Phase 64 — Tab fills the units box (2026-11-24)

Brian asked that the grey text in the "Your units" box be typed in with Tab, as in an AI chat box. That text was a fixed example taken from his own 5th grade math modules, so every class showed it, science included.

- **The grey text fits the class:** it is now the state's units for the class's grade that the class does not have yet (`state_units` with `in_class` on `GET .../curriculum/catalog`). Tab in the empty box, or the "Tab" hint under it, types the list. A second Tab moves on as usual, and a class with no suggestion shows a plain instruction.
- **A state unit keeps its own standards:** a listed line named like one of the state's units ("Geometry", "Unit 4: Number and Operations - Fractions") gets that unit's standards with no model call. Only the other lines go to the model, and a list of state units alone makes no call.
- Checked in a browser on a clean stack with Ohio's standards: 6th grade science offered its three units, and after two were saved only "Matter and Motion" remained. 5th grade math offered its five domains, and a mixed list sent only "Module 2: Two-digit division" to the model (5.NBT.6, $0.00025).
- Tests: `tests/test_custom_units.py`.


## Phase 63 — Teachers' own units (2026-11-23)

Brian teaches 5th grade math in Modules that do not line up with Ohio's five domains, and asked how teachers could set up their own units.

- **Add units in their own words:** Curriculum offers one unit or a pasted list (`POST .../curriculum/own-units/draft`, `tools/custom_units.py`). One cheap call suggests standards from a closed list of the class's grade and the grades beside it, invented codes are dropped, and nothing is stored until the teacher saves. If the model fails, the units still appear and the teacher can search.
- **Real classrooms:** a unit can mix domains, borrow from another grade with a label (Brian's GCF and LCM are 6.NS.4), and share a standard with another unit. A shared standard has one taught mark, counts once in the class total, and each unit shows where else it appears.
- **Safe to change:** any unit can be renamed, edited, moved or deleted. An edited generated unit becomes the teacher's, Full Year never replaces a teacher's unit, and deleting a unit keeps sheets and taught marks. "Teaching this now" sets the current unit.
- **Across the app:** the new units appear in Next Week, the standard panel and Make a sheet. The current unit is now found by its id, because teachers can give two units the same name.
- **Checked standards now bind in Next Week:** in the first real test the Pedagogy Brief excluded 6.NS.4 and 5.NF.3 although the teacher had checked them. A week with checked standards no longer gives the brief a Topic to narrow them with, the planner is told they outrank it, and the preview names any checked standard no day teaches.
- **Privacy:** typed units go through `roster_privacy` before the model call, and a student's name cannot be saved in a unit because units reach the planner.
- Checked in a browser with the real model on a clean stack with Ohio's standards, using Brian's modules: division matched 5.NBT.6, expressions 5.OA.1-2, volume 5.MD.3-5, and fractions the 5.NF standards plus a labelled 6.NS.4. A week on Module 6 then taught all four checked standards, and a real sheet for 6.NS.4 passed the checker ($0.077).
- Not checked: Approve & build through the job runner on the test stack. One day's material was built directly instead.
- Tests: `tests/test_custom_units.py`, `tests/test_week_focus.py`.


## Phase 62 — Next Week covers what the teacher chose (2026-11-23)

Brian was teaching Cellular to Multicellular, and his Next Week preview was about soil on a schoolyard slope. He had no way to choose the unit or tell Lulia what he wanted instead.

- **Why it ignored his unit:** the planner only read curriculum rows dated to the week, and generated units have no dates. It was told there was no curriculum and chose its own topic.
- **What are we covering?** Next Week opens on the current unit with the standards not yet taught selected. The teacher can change the unit or standards and add a note (`GET /next-week/focus`, `tools/week_focus.py`). A class with no curriculum picks from its state's topics or describes the week. Code checks the choice and holds every day to it.
- **Tell Lulia what to change:** a general or specific message revises the preview (`POST /next-week/{id}/revise`, `tools/plan_reviser.py`). The model returns only the days it changed, every other day is copied through, named days limit the change, each day keeps its minutes, and Undo restores the week. Nothing is built until the teacher approves.
- **Materials follow the lesson:** each day has a plain topic that becomes its sheet's Topic. A day the teacher changed, or a plan with a note, is made fresh instead of being swapped for a shelf sheet.
- **Clearer days:** each card shows its standards and format, and opens the full lesson.
- **A live outage risk fixed:** the preview ran on the server's event loop. One 81-second preview stopped the API answering health checks and ECS replaced it. Preview, revise and the older `/plans/suggest` now run on worker threads. During a real preview, 228 health checks all passed, the slowest in 0.016 seconds.
- **Privacy:** notes and messages go through `roster_privacy` before any model call, and stored days never keep a student token.
- Checked with the real model in a browser on a clean stack with Ohio's standards: a focused week with a note, a one-day change that left the other four days identical, undo, and a whole-week change (84 seconds). A real sheet built from the revised Wednesday stayed on its topic and passed the checker ($0.049). The two changes cost $0.030.
- Not checked: pressing Approve & build through the job runner on this stack. One day's material was built directly instead.
- Tests: `tests/test_week_focus.py`.


## Phase 61 — A panel for each standard, and taught means taught (2026-11-23)

Brian clicked a standard on the Curriculum page and nothing happened. The rows only showed a code, and their circles turned green by themselves as soon as a sheet was made, so a class could move to the next unit before anything was taught.

- **The panel:** each standard now shows its wording in the list. Clicking it opens what it says, the sheets made for it in this class, Make a sheet and Mark as taught (`GET /classes/{id}/intelligence/curriculum/standards`, `tools/class_standards.py`). A refined sheet replaces its earlier version in the list, and a prepared draft is not listed until kept.
- **Taught means taught:** only the teacher's tap writes `class_standards_taught` (alembic `0021_standards_taught`, `PUT .../curriculum/standards/taught`). Progress, the standards still to teach and the class's position read it. Nothing was backfilled, because a sheet made is not a lesson taught. A unit moves on when all of its standards are taught, and Undo reopens it.
- **Make a sheet** opens Create on that standard (action `from_standard`). The code is pinned, the standard's first sentence is the Topic, and the shelf still comes first.
- A unit with no standards no longer moves on by itself.
- Checked in a browser on a clean stack with Ohio's standards: the circle, the panel, Mark as taught, Undo and Make a sheet. One real sheet made from 6.LS.2 (5 questions, approved by the checker, $0.049) appeared in the panel and left progress unchanged.
- Tests: `tests/test_class_standards.py`.


## Phase 60 — Curriculum units from a state's own topics (2026-11-23)

Brian chose One Unit for 6th grade science in Ohio on the live site, pressed Generate, and nothing appeared. He also asked to choose which Ohio unit to build.

- **Why nothing appeared:** the unit was built and saved, but the page shows a curriculum only when `class_intelligence.has_curriculum` is set, and a new class has no such row, so the update changed nothing. `mark_has_curriculum` now creates or updates it in the transaction that saves the units. Uploaded pacing guides had the same fault and use the same fix.
- **Real standards only** (`tools/curriculum_units.py`, no model): Ohio grade 6 science went to the model as 395 rows, including computer science, grades 6-8 literacy, alternate-assessment ladders, headings and placeholder codes. It is now Ohio's 13 standards. Grade 5 and 6 math are 26 and 29.
- **Unit picker:** One Unit lists the state's own topics for the class's grade and subject (6th science: Rocks, Minerals and Soil; Matter and Motion; Cellular to Multicellular), with the teacher's state filled in and units already added marked. `GET /classes/{id}/intelligence/curriculum/units`.
- **Building:** one unit keeps exactly its topic's standards, and the model only describes it. A full year is planned by the model and `settle_year` holds it to every real standard exactly once. If the model fails, the state's topics are the units. A grade band that spans several courses, as high school does, is built one unit at a time.
- **Rebuilding:** a full year replaces generated units, one unit replaces only the unit it repeats and keeps its place and status, and an uploaded pacing guide is never removed. A unit hidden by the old fault is replaced the next time that class generates.
- **Progress and errors:** the dialog says what it is doing and shows a plain message when something fails. Generation runs on a worker thread, so it no longer holds up other teachers' requests, and its model calls are recorded against the teacher.
- Checked with the real model on Brian's four classes (grade 5 and 6 math and science): every standard placed exactly once, 6.5 to 9.8 seconds, $0.0154 for five calls. Clicked through in a browser on a clean stack with Ohio's standards.
- Not checked: uploading a real pacing guide through the Library, and the quality of ELA, social studies and high school unit lists, which were only read through. Other states are not loaded in production.
- Tests: `tests/test_curriculum_units.py`.


## Phase 59 — Google sign-in and a Super Admin for individual teachers (2026-11-22)

Brian asked for Google sign-in through his SchoolPilot account and a Super Admin for sign-ups, modelled on SchoolPilot's but suited to Lulia. Lulia gets its own Google Cloud project under that account, so teachers never see SchoolPilot's name. Setup steps: `docs/GOOGLE_SIGNIN_SETUP.md`. A Super Admin account is the owner, not a teacher (Brian, 2026-11-22): `admin_metrics.teachers_only` leaves it out of the teacher and classroom numbers and lists, while its AI spending stays in the money totals. His own classes will use a separate school account.

- **Continue with Google** (`routers/google_signin.py`, `tools/google_signin.py`): the server-side OpenID Connect flow with state, nonce, PKCE, a browser-bound cookie and a one-time code in the URL fragment. It asks only for name, email and profile. Production offers only Google once real keys are set.
- **Who gets in** (`tools/signup_access.py`, `signup_requests`, `platform_settings`): anyone can sign up and start right away (Brian: "a regular production level sign in and sign up"). The Super Admin can switch to approval, and then a new person waits with no account until approved or invited. Identity is Google's permanent `sub`; linking to a verified email removes any old password.
- **Super Admin:** Today (who is waiting, real activity, first sheets, AI spend, problems), Sign-ups, Teachers (search, last active, sheets, AI cost, suspend and restore), Costs from `llm_usage`, Errors grouped by kind, Health and Audit. Only `SUPER_ADMIN_EMAILS` can enter, through a Google sign-in under 12 hours old, and a company address must match Google's `hd`. Billing, Moderation, Announcements and Features are out of the menu until they are needed.
- **`/privacy` and `/terms`**, written from what Lulia actually does. They need Brian's review and a public support address.
- **Security fixes in what was already live:** the teacher detail route sent password hashes and Canva tokens to the browser; Suspend changed a label nothing checked (`teachers.account_status` is now enforced on every request); admin login was one password with no attempt limit, and it revealed which addresses were admins; the impersonate button issued a token nothing accepted, so it is gone; "active teachers" counted new sign-ups. The Classroom callback trusted a teacher id in the URL: its state is now signed and single-use, and the connection stays off in production.
- Schema: alembic `0020_signups_and_access`.
- Sign-in and sign-up have attempt limits, and the release smoke test no longer tries to register. Checked on a clean stack (730+ tests) and in a browser on desktop and phone with made-up accounts: approve, decline, invite, the open switch, suspend and restore, a suspended teacher being signed out, and the Google redirect's parameters and refusals.
- Google's token step uses a stand-in in the automated tests, so the first real sign-in is checked on the live site after release.
- Tests: `tests/test_google_signin.py`.


## Phase 58 — Lulia on AWS (2026-11-22)

Brian asked whether SchoolPilot's deploy flow suited Lulia, then chose its design without its 7,000-line script or SOC 2 tooling. Brian approved the build on free credits, and Lulia now runs at `https://lulialessonlab.com`, with sign-ups closed to everyone except him. Plan and runbook: `docs/AWS_DEPLOYMENT_PLAN.md`.

- **The flow:** pull request, automatic tests, press Deploy in GitHub, build, database snapshot, database update, gradual rollout, smoke test, automatic rollback of the services on failure (`.github/workflows/ci.yml`, `deploy.yml`, `infra/scripts/deploy.py`, `smoke.py`). GitHub signs in with a short-lived role and stores no AWS keys.
- **What it builds** (`infra/terraform`): Lulia's own network, ECS Fargate for the API, website and job runner, RDS PostgreSQL 16, Redis with TLS, private S3 buckets, CloudFront for public files behind a gate that blocks scans, coded sheets and answer keys, alarms and a $250 budget alert. The main address moves only when `cutover_dns` is set.
- **Production guards** (`tools/runtime_config.py`): the API refuses to start with unsafe settings, hides its docs and never migrates on boot. Sign-ups are closed except `SIGNUP_ALLOWED_EMAILS`. The rate limiter can no longer be fooled by a forged `X-Forwarded-For`.
- **Permissions** (`infra/bootstrap`): policies Brian applies himself. `lulia-dev` can build only `lulia-*` resources and cannot change another product's network, and every role sits inside a permissions boundary.
- **Shared data** (`scripts/prod_seed.py`, `infra/scripts/run_seed.py`): standards for the chosen states plus the national set, open textbooks, published activities and feature flags, and never a teacher, class, student, sheet or grade. Ohio plus national is a 562 MB bundle and a 1.3 GB database, against 16 GB locally.
- **A blank database now matches the working one:** a comparison found 21 columns only the working database had, including the standards search columns and share links. Alembic `0019_fresh_database_parity` adds them and changes nothing where they exist. `scripts/init.sql` gained four missing tables.
- Checked locally: a clean stack (676 passed, 32 skipped), the dashboard build, Terraform validate, the file gate (10 served, 12 blocked), a secret scan, the seed on a blank database twice, and the API and job runner in production mode.
- Built on the real account: 144 resources created, none changed or removed. The main address moved from Coming Soon to the app at Brian's word. The shared data loaded (62,102 standards, 42,022 textbook chunks), and the first release passed its smoke test. A check inside production passed the database, standards search, cache, all five buckets, the file gate, PDF printing, the worksheet shelf, all three AI tiers and the job runner (12 functions).
- Not checked yet: a real teacher making, printing, scanning and grading a sheet in production.

## Phase 57 — Lulia alongside the teacher (2026-11-22)

Stage 5 of the plan, built from the mockup Brian approved. Lulia opens with something true about the teacher's classes, and the next step is one tap away. Lulia reads and suggests; printing, filing and changing a grade always take the teacher's tap.

- **Morning note** at the top of the Dashboard: up to five lines written by code, in the teacher's timezone (`teachers.timezone`, set by the browser).
- **Waiting for you** (`lulia_items`, `tools/lulia_watchers.py`, no model): a stack waiting and who is missing from it, a mistake a class shares, tomorrow's lesson with no sheet or not printed, next week not planned, a class with no list. Watchers run after a scan, a print or an approval and on the first open of the day. Not now brings an item back tomorrow, and a key stops anything dealt with from being raised again.
- **Shared mistakes** are counted from approved papers only: at least 5 papers, and 3 students and a quarter of the class with the same wrong answer (2/4 and 1/2 count as one). One cheap model call, once per item, names the likely mistake from the question, the key and the wrong answer.
- **Make a reteach** runs the Create path on tap from stored fields, never free text, and shows the sheet to look at, print or discard. A lesson with no sheet offers a fitting shelf sheet, or makes one.
- **Lulia panel** on every page replaces the chat bubble: the list, an ask box and the settings switch. `tools/chat_assistant.py` and `routers/chat.py` are gone.
- **Ask box** (`tools/lulia_ask.py`): a working tool loop over six read-only tools, each bound to the teacher in code. It has no tool that writes. Student names become class-number tokens before any model call and come back only in the reply (`tools/roster_privacy.py`). It runs off the event loop, with a daily per-teacher limit on model calls (`LULIA_ASK_DAILY_CAP`, 40).
- **Prepared drafts**: a settings switch, off by default, lets Lulia prepare reteach drafts, at most `LULIA_PREPARE_WEEKLY_CAP` (3) a week. A prepared draft has status `prepared`: it is not listed, not charged, not counted as taught and not in the no-repeat history until the teacher keeps or prints it (`assignment_crew.record_made`).
- Schema: alembic `0018_lulia_alongside`.
- Checked in the app with a made-up teacher and made-up classwork: the note, the list, Not now and back, the ask box with a live model, a real reteach made, previewed and printed, and one real prepared draft that stayed uncounted until kept. The durable (Inngest) route for a prepared draft is covered by code and tests, because the running Inngest service calls the main checkout.
- Tests: `tests/test_lulia_alongside.py` (18). Full suite 636 passed, 4 skipped.

## Phase 56 — A folder for each class (2026-11-22)

Stage 4 of the plan to make Lulia work alongside the teacher. Brian: "need to have class folders."

- **Classes is in the menu.** `/classes` is a grid of folders with each class's sheets, students and papers waiting. `/classes/[id]` is one class's folder. The address decides the class: opening a folder moves the tab bar to it, and picking another class in the tab bar opens that class's folder.
- **Five tabs.** This week (the calendar's lessons and materials), Materials (sheets, slides and activities filed in the class or printed for it, with Print), Scans (each stack, opening its results), Grades (per sheet, with each paper one click away) and Students (the class list, moved here from the Scan page).
- **Not in a class yet.** A tray on `/classes` files a loose sheet in one choice. A sheet already filed in another class is refused, because printing for a second class is how a sheet joins it.
- **A gradebook file.** `GET /class-folders/{id}/gradebook.csv` has one row per student and one column per sheet, approved papers only, the newest paper when a student has two. It opens in Excel or Google Sheets, so a teacher with no Classroom can still move grades to the school's system. A cell that starts like a formula is made plain text.
- `routers/class_folder.py` reads existing tables: no migration and no model call.
- Checked in the app with a test teacher: the folder grid, every tab, switching class from the tab bar, the gradebook file and a stack's results opened from Scans.
- Tests: `tests/test_class_folders.py` (7). Full suite 620 passed, 4 skipped.

## Phase 55 — Draft grades and teacher review (2026-11-22)

Stage 3 of the plan to make Lulia work alongside the teacher. Brian: every grade waits for the teacher's approval, and the reasons are for the teacher, who can change any mark.

- **A grade is a draft** (`tools/grade_review.py`). A paper is Needs you, Ready to approve or Approved (`submissions.approved_at`). Mastery is written only on approval, in one transaction, and follows any later change. Reteach reads approved papers only. Manual marks are the teacher's own and count at once.
- **The review screen** (`/grades/[id]`): the scanned page, name removed, beside each question with what Lulia read, the key, the mark and why. The teacher can change a mark, correct what Lulia read (it is marked again by rule), approve and move to the next paper, or reopen one. Lulia's first score is kept.
- **Grades** is now Needs you, Ready to approve, Approved and All, and every row opens its paper. "Approve the N" takes only papers with nothing flagged, on Grades and after a scan (`POST /scan-batches/{id}/approve-clean`).
- **A wrong key is fixed once.** `POST /assignments/{id}/key-fix` stores the right answer (`assignments.key_corrections`) and marks every waiting paper again from what was already read, with no model. A mark the teacher set is left alone, and approved papers wait until reopened. Later scans use the fix.
- **Nothing is lost.** A re-scan never removes an approved or hand-corrected paper, only one paper per student and sheet can count, and an answer nothing could mark blocks approval until the teacher marks it.
- Routes: `GET /submissions/{id}/review`, `PATCH /grades/{id}` (range-checked; replaces the old query-string `PUT`), `POST /submissions/{id}/approve` and `/reopen`, `POST /submissions/approve`. `/submissions/needs-review` works again. A paper can only be recorded against the teacher's own student.
- Schema: alembic `0017_approve_grades`: papers already marked graded count as approved, and mastery rows of unapproved papers are removed (approval writes them again).
- Checked in the app with a test teacher and a stubbed reader: changed a mark, approved, moved to the next paper, and the stored mastery followed.
- Tests: `tests/test_grade_review.py` (13). Full suite 613 passed, 4 skipped.

## Phase 54 — Every print asks which class, and the code decides (2026-11-22)

Stage 2 of the plan to make Lulia work alongside the teacher. A photocopied stack used to be matched to whichever class was open in the app, so a 5th grade stack scanned while 6th grade was selected put grades on the wrong students.

- **One Print dialog** (`components/PrintDialog.jsx`) on the Create pane, the assignment page, the Scan page and the Library. It asks which class (the sheet's class first), one copy per student or one master to photocopy, spares and both sides, and remembers the last choice. A class with no list says how many students and gets numbers with no names. `POST /assignments/{id}/print` and `GET /assignments/{id}/print-options`.
- **The code carries the class.** A master for a class gets its own code (`issue_code` with a class, cached per class). Printing an unfiled sheet files it there; a second class is recorded by its code. Answer keys and decks never carry a code; a sheet with no usable key prints plain and says why. Shelf copies can now be coded from their stored page.
- **The class comes only from the code.** The Scan page no longer sends the open class. Old master copies with no class are held, with no model call, for a one-tap "Which class?" (`POST /scan-batches/{id}/resolve-class`); a teacher with one class is never asked. A mixed stack sorts itself and reports each class and who is missing from it.
- **`submissions.class_id`** (alembic `0016_class_on_every_paper`, backfilled from the student, then the code, then the sheet). Class totals on Grades, the manager, the dashboard and analytics now follow the paper.
- **Never the wrong child.** A stack scanned all fronts then all backs is held instead of pairing backs to the wrong students (`needs_pairing`). A faint tens bubble is unknown, so #17 cannot file as #7, and bubbles are measured against their row, so a dark photocopy still reads. Changing a name on the class list asks "same student or new student?", and a new child no longer inherits the old record.
- **Privacy and safety.** PDFs with student names moved to the private scans bucket. A picture-only page, whose Name line cannot be found, is refused a code. Class ownership is checked on generate, upload and use, and the demo-class default is gone. A second click cannot start a stack twice, and a stack that stopped partway is marked failed so it can be retried.
- Checked in the app with a test teacher: printing for 5th grade while 6th grade was open filed the sheet in 5th grade. Not yet tried on a real scanner.
- Tests: `tests/test_print_for_class.py` (16). Full suite 600 passed, 4 skipped.

## Phase 53 — A grader you can trust (2026-11-22)

Stage 1 of the plan to make Lulia work alongside the teacher. Brian asked which model grades and to try GPT-6.2 Terra and Sol. The answer changed the job: the handwriting went to GPT-6.1 Terra, 197 of 217 stored questions went to GPT-6 Luna without the question, and the other 20 went to plain code, which is where the worst errors were (copying 2/4 on a "simplest form" question scored Correct, and so did 0.004 against a key of 0.003). GPT-6.2 Terra does not exist; the test compares `gpt-6.1-terra` with `gpt-6.2-sol`.

- **Answer rules** (`tools/answer_rules.py`, no database or model). Numbers are exact fractions with no tolerance: fractions, mixed numbers, negatives, decimals, percents, known units. The form a question asks for (simplest form, mixed number, improper fraction, decimal, percent, fraction, units) is read from its words, and a form named only in the problem or missing from its own key is not a request. Asked-for form missing: no credit. Right value in a form nobody asked for (key 1/2, student 2/4): credit and a flag, by Brian's choice. A multiple-choice answer must be a real letter or the choice's text ("Because it is warm" no longer counts as B). A blank, a skipped question or an unclear read is flagged, never a silent zero. A mixed number read as a fraction ("1 1/2" as "11/2") is flagged.
- **The judge** (`tools/answer_matcher.py`, rewritten). What the rules cannot prove goes to one call per copy with the whole question, key and scoring notes. The model picks full, partial or none and writes one sentence for the teacher; code turns that into points. Student text is marked as data, and the student's name is taken out. An answer nothing could decide scores 0 and is flagged. `ANTHROPIC_GRADE_MODEL` sets the model (default: the fast tier).
- **A reason on every answer.** `grades` gains `reason` (for the teacher, never the student), `decided_by` (rules, model, none, teacher), `ai_points` and `read_confidence`; `submissions` gains `grader` (the models used). Schema: alembic `0015_grade_reasons` (+ `init.sql`), which also adds `submissions.class_id`, `approved_at` and `approved_by` for the next stages.
- **One key shape** (`grading_key`). Generated rubrics, shelf lists (joined on their own numbers) and accommodation copies read the same way. Shelf copies were being graded against a blank key. A sheet with no usable key is stored for the teacher with no model call.
- **The reader** copies answers as written and is told never to correct or solve them. One odd value now loses one answer instead of the whole page. A failed read writes no mastery. `OCR_IMAGE_DETAIL` sets the image detail on OpenAI (a refused value falls back to `auto`).
- **Retired** `POST /submissions/upload`, which sent the Name line to the model (decision 10). It now answers 410 and points to scan batches. Manual scores stay within what a question is worth.
- **The model test.** `scripts/grader_testkit.py` makes ten one-page 5th and 6th grade sheets, a list of what to write (80 answers: right, wrong, equal forms, blanks) and the truth. `scripts/grader_bakeoff.py` runs each reader setup and each judge and reports silent wrong grades first; it writes nothing to the database.
- Measured: simulated handwriting only, so this shows the test works and does not choose a model. All four 150 dpi reader setups read 80 of 80 and all three judges marked 13 of 13 ($0.16 for the run). At list price a one-page copy cost $0.0038 on Terra and $0.0076 on Sol. Real handwriting is Brian's to run.
- Tests: `tests/test_answer_rules.py` (new), `tests/test_scan_batches.py` updated.

## Phase 52 — Lulia Scan stage 1: a scanned stack grades itself (2026-11-21)

Plan: `docs/LULIA_SCAN_PLAN.md` (a two-camera grader for about $200 of parts; software first, because a school copier's scan-to-PDF already works once sheets carry codes).

- **Scan codes** (`tools/sheet_codes.py`). `GET /assignments/{id}/coded-pdf` stamps the student PDF with PyMuPDF: every page at 93% under a strip that holds a QR code (`LL1.<code>.<page>.<pages>`, version 1-M, 0.68 in), three corner marks, and either the student's label (a personal copy, with `class_id`: one copy per student, `duplex` pads odd copies) or a two-row class-number bubble grid (the master to photocopy). The code is an opaque token in `sheet_codes`; it never holds a name. The Name line's position is measured from the rendered PDF and stored with the code. Exit tickets and decks are refused.
- **Class list.** New `students` table (class number, optional name; a class can run on numbers alone) and `GET` / `PUT /classes/{id}/students`. A number keeps its student through a rename; a dropped number is retired, not deleted.
- **Reading a stack** (`tools/scan_ingest.py`), no model until the last step: PDF or photos to one grey image a page; the code read with `zxing-cpp` (whole page, then each corner enlarged); the page placed from the code's corners and refined on the corner marks; redrawn upright at 150 dpi; class-number bubbles read at known positions (unclear reads as unknown, never a guess); the strip and the Name line painted white; pages grouped into one copy per student (`group_pages`: a personal code wherever its pages lie, a master's later pages follow the page 1 before them). A code another teacher printed is treated as unknown.
- **Batches** (`routers/scan_batches.py`): `POST /scan-batches`, `/files` (multipart), `/complete` (background job), `GET` for status with counts, per-student scores, pages not matched and who is missing from the class list; `PUT /submissions/{id}/student` when a class number could not be read.
- **Grading.** `grade_scan_pages` sends all of one student's pages to the reader in one call (`process_pages_with_vision`), with the right media type (it was hard-coded to JPEG) and PDFs drawn page by page. `student_id` is now a real roster id, so scanned work updates mastery. The key's `points` and `acceptable_alternatives` are honoured for every submission method. A copy with a missing page, an unknown student, or nothing read is `needs_review`, never `graded`.
- **Privacy.** Before this, the whole page went to the vision model with the handwritten name on it and only a prompt line asking it to look away. Now the name is not in the image.
- **Scan devices** (for the machine in later stages): `POST /scan-devices` gives a six-digit code good for 15 minutes; `POST /scan-devices/pair` trades it once for a token kept only as a hash. A device sends `X-Lulia-Device` and can create a batch, add files to its own batches, complete them and read counts; it is not a teacher session.
- **Dashboard.** `/grading/scan` is now "Scan a stack": class list editor, print the master or the class set, upload the scan, then counts, who is missing, what needs review and a "Whose paper is this?" picker.
- Schema: alembic `0013_lulia_scan` (+ `init.sql`): `students`, `sheet_codes`, `scan_batches`, `scan_files`, `scan_pages`, `scan_devices`. It follows the calendar's `0012_calendar_items`. `requirements.txt`: `segno`, `zxing-cpp`.
- Measured: 26 of 26 codes read after simulated blur, fade, noise and skew at 150 dpi (0 of 26 before the code was enlarged and the second read added). One live run on a stored grade 1 sheet, two master copies of three pages, one upside down: both students matched by their bubbles and all 16 answers graded as written (typed digits, not real handwriting).
- Not done: a real copier or phone scan, real handwriting, the machine itself. (Presigned uploads and re-scans were open here and are closed in the follow-up below.)
- Tests: `tests/test_scan_batches.py` (22). Full suite 421 passed, 3 skipped.

**Follow-up the same day: three gaps closed, and one found.**

- **A re-scan replaces.** When a student's copy of a sheet is scanned again, the new submission takes the place of the earlier one (`scan_ingest.earlier_scans` / `replace_scan`): its grades and mastery rows go, and its pages stay in their batch marked `replaced`. A page missing from the new scan is taken from the earlier one's stored (already blanked) pages, so scanning only the page that was missing completes the copy. A copy the teacher corrected by hand is never removed by a scan: both are kept and the new one is sent for review. Reading a batch again clears what its last run stored. `student_mastery.submission_id` (alembic `0014_mastery_submission` + `init.sql`) ties mastery rows to their submission; `_update_mastery` writes it for every method.
- **Exit tickets carry codes.** A coded exit ticket prints one ticket to a page (`sheet_codes.one_ticket` takes the second copy out of the stored page; no template change), so one code never covers two students. It costs a full sheet a student instead of half. Only decks are refused now.
- **Direct uploads.** `POST /scan-batches/{id}/uploads` signs a place to PUT one file straight into storage; `complete` checks storage and leaves out a file that never arrived, is empty or is over 80 MB (`storage.size`). `presigned_put` now signs for the public address, as `presigned_get` does (a URL signed for the in-network MinIO name could not be used from a browser; this also applies to video uploads). The page uses it and falls back to the multipart route, which stays for devices and tests.
- **Found and fixed: the Name line in the workbook look.** There the name is written under its label, and the blanked box stopped about 6 pt above the rule, so the lower part of a handwritten name could have reached the reader. `find_name_rect` now reaches past a rule drawn under the label; tested for worksheet and exit ticket in all three looks. Coded PDFs stamped before this keep their old box until they are stamped again.
- Tests: `tests/test_scan_batches.py` (31).

**Direction change, same day: a retail scanner, not a custom machine.** Brian chose a duplex sheet-fed scanner for the pilot; stages 2 to 5 of the plan are shelved and `docs/LULIA_SCAN_PLAN.md` ends with the new milestones. Two checks his plan asks for are built: a batch opened with an `assignment_id` holds pages whose code is another sheet's (`wrong_assignment`, not graded; the scan page has a "What is in this stack?" picker), and a file sent twice into one batch is read once (content hash at ingest, `duplicate_files` in the summary). Exit tickets now appear in the page's print list. **Spare copies**: a class set can end with up to 20 spares (`spares` on `GET /assignments/{id}/coded-pdf`, 3 by default on the page) for students who lose theirs. A spare has no name; it carries a bubble code of its own tied to the class (`issue_code` with a class and no student), so whoever fills in their number is graded even when no class is chosen at scan time. Tests: `tests/test_scan_batches.py` (33).

## Phase 51 — Change look, with an ink saver (2026-11-20)

Brian looked at the same stored sheets in five looks and asked for the chip and the ink saver.

- **Change look chip** on the Create page, under a finished sheet. It opens a small menu of the looks in `sheet_looks.TEACHER_LOOKS`: Colour (the look for the grade) and Ink saver.
- **Ink saver** is the grade's own page with every fill and colour taken out (`sheet_looks.apply_ink_saver`, a stylesheet added after the render). Drawings keep their shading as grey, pictures print in one colour, and the header art is left off. The layout and the page count are the colour sheet's own.
- **No model call.** `assignment_refiner.change_look` renders the stored content again and stores a new row (`version` + 1, `source_assignment_id` = the original, `design_theme` = the look). The content, the answer key and the checker's report are copied through unchanged, and the original row is not touched.
- **Create turn** `action: "look"` with `look`, and typed requests ("black and white version", "save ink", "back to colour") take the same route (`create_orchestrator.look_from_text`), never the model edit path.
- A refine of an ink saver sheet stays ink saver. A deck made from one is a normal colour deck, and a deck, a fixed shelf copy or an online Label the Diagram activity (Phase 49) has no chip.
- The three colour themes (`modern_clean`, `playful_primary`, `nature_earth`) are not offered: they render the classic sheet, which prints the teacher's worked example on a K-2 student copy and ran a grade 4 sheet to 3 pages instead of 2.
- Tests: `tests/test_change_look.py` (14). Full suite 386 passed, 3 skipped.

## Phase 50 — A calendar for the teacher's week (2026-11-20)
- Why: Brian looked at the launch app and asked for a calendar: "ideally it would their weekly lesson plan and whatever they would like to put in it". The Phase 26 calendar was hidden in launch mode, showed a month of assignment chips and allowed one sticky note a day; the lesson a teacher approved in Next Week was not on it at all. He approved a mockup of the week view first (`docs/mockups/calendar_week_mockup.html`)
- **The week view** (`dashboard/src/app/calendar/page.jsx`, rewritten). Monday to Friday, one column a day, opening on this week (next week once it is the weekend). Each school day shows the lesson from the approved Next Week plan (title, the first three steps with minutes, standard codes; "Whole lesson" opens every step), the materials made for that day (each opens its assignment), the day type (a chip to click; "Mark day" when it is an ordinary school day; no-school days are hatched), and the teacher's own items. Arrows move a week at a time; Month shows the same days small (lesson title, a dot per material or item) and a day opens its week. One column per day on a phone
- **The teacher's own items**: notes, reminders, meetings and events, any number a day, with an optional start and end time and details. New table `calendar_items` (alembic `0012_calendar_items`, mirrored in `scripts/init.sql`). They belong to the teacher, not to a class, so a staff meeting shows on every class's calendar. The old one-note-a-day field (`school_calendar.notes`) is moved into the table as notes by the migration and cleared
- **API** (`routers/teacher_calendar.py`, prefix `/teacher-calendar`; not `routers/calendar.py`, which is the curriculum calendar). `GET /days?start=&end=&class_id=` returns every day in the range with `school`, `lesson`, `materials`, `items` (62 days at most; without a class the lesson and materials are empty). `POST /items`, `PUT /items/{id}`, `DELETE /items/{id}`. All behind `require_teacher`; a class or an item that is someone else's is a 403. Day types still go through `PUT /manager/school-calendar/{date}`. No model call anywhere
- **Where a lesson lands.** `lessons_by_date` puts a plan day on `week_start_date` + the weekday's index, the same rule `planning_crew` uses for the materials' `assigned_date`, so a lesson and its sheets are always on the same day. A unit plan's `weeks` follow each other seven days apart; a newer approved plan for the same day replaces an older one
- **Which materials show.** Rows dated to the day, plus what was made from them later (a refined version, a slide deck: those rows have no date of their own). Of one sheet's versions in the same format only the newest shows
- **Launch mode.** Calendar is in the launch nav after Next Week (`Sidebar.jsx`) and `/calendar` left `FULL_ONLY_PREFIXES` (`routeModes.js`). The dashboard's Today's Schedule links to it instead of `/planner`. `DayDetailModal.jsx` is gone (the calendar was its only user); the school-calendar upload and its review modal are unchanged
- Checked in a browser on a dev copy of the dashboard against seeded data: the week with all four kinds of content, add / edit / delete an item, change a day type, the whole-lesson view, the month view, a phone-width page
- Not done: Google Calendar sync (parked until AWS). Items do not repeat (no "every Tuesday"). Weekends are not shown, so an item cannot be put on one. The sticky note's handwriting font (Caveat) is requested in `globals.css` but the app's web fonts do not load in the dev build (the `@import` sits after the `@tailwind` lines, which is not this change), so notes fall back to the system cursive
- Tests: `tests/test_teacher_calendar.py` (20: lessons from a plan, item add / edit / delete, the four kinds of content on a day, validation, tenant isolation)

## Phase 49 — Label the Diagram: an online activity with dropdowns (2026-11-19)
- Why: Brian turned down a drag-the-labels version of the library diagrams, because "kids usually have trouble with dragging". He suggested "drop down options with multiple choice answers".
- **The activity** (`label_diagram`, "Label the Diagram" on the Interactive page):
  - The student sees a library drawing in colour with numbered callouts.
  - Each number has a dropdown of four words: the right one and three other parts of the same drawing.
  - Choosing for a number lights it up on the drawing, and clicking a number on the drawing opens its dropdown.
  - "Check my answers" turns the right numbers green and the wrong ones red, with the right word under each miss. That one check is what is submitted.
  - The existing submit route grades it like every other activity.
- **Layout:** a wide drawing (the cell, the water cycle) goes full width above the dropdowns, which sit in a grid. A tall one (the flowering plant) sits beside them. On a phone the drawing stacks on top and stays in view while the student scrolls the dropdowns.
- **No model call anywhere** (`tools/diagram_activity.py`):
  - The teacher picks a drawing and its parts on the Interactive page (`GET /interactive/diagrams`, `POST /interactive/diagram-activity`).
  - A typed topic also works ("plant cell: nucleus, vacuole, chloroplast"; `/assistant/generate-from-prompt` with `template_id = label_diagram`).
  - "Use existing assignment" also works when the sheet has a library diagram. That path keeps the sheet's labels and numbering, so the page and the paper agree.
  - A request the library cannot draw gets the list of drawings there are.
- **Fair choices:** `dropdown_choices` puts the labels in a ring in a hashed order, and each label's wrong choices are the labels that follow it. So every label is a wrong choice equally often, and the right answer moves round the four slots. On the 8-part cell, every word is a wrong choice 3 times and the answer sits in each slot twice. The same labels always give the same choices.
- **Numbers start in reading order:** the left side top to bottom, then the right side.
- **The drawing** is `visual_renderer.render_diagram_numbers`: the library drawing with numbered callouts only, with `data-n` on each leader and mark. It is drawn when the page is built and never stored in `content_json`. A sheet's render is unchanged.
- **Refine:** none. A model rewrite would break the link between labels and parts, so `refine_activity` refuses this type and the dashboard shows no refine chips for it. Its answers are not edited either.
- **Checked by hand** against a test API and the dashboard from this branch:
  - An 8-part plant cell activity made from the picker; a water cycle activity made through the API.
  - Both played through as a student; the submission was stored as 7 of 8 (87.5%).
  - The picker, the error for an unknown topic, and the phone layout.
- **Found, not fixed:** activity pages are served from storage (`localhost:9000` locally), but the API's CORS list (`CORS_ORIGINS`, default 3000 and 3001) does not include that address. So no activity of any type can store a student's score locally. The same will hold on AWS unless the activities' public address is in `CORS_ORIGINS`.
- **On the Create page, so launch mode reaches it.** The Interactive page is full-product only (`LULIA_PRODUCT_MODE=full`), so the activity is offered from Create too (`create_orchestrator._diagram_activity_turn`, action `diagram_activity`):
  - A topic that names a library drawing ("parts of a plant cell") gets a "Label the plant cell online" button beside the sheet buttons, and a sentence saying so. Nothing is made until it is pressed.
  - A typed request ("label the water cycle online", "a labeling activity for the plant cell: nucleus, vacuole") makes it at once. It is read without a model (`looks_like_label_online`: a labelling word, an on-screen word, no sheet format named), and it asks no grade or subject.
  - A sheet whose diagram is a library drawing gets a "Label it online" chip. `GET /assignments/{id}` returns `label_online`, and the activity keeps the sheet's labels and numbering.
  - A request the library cannot draw gets one button per drawing.
  - The activity is its own artifact in the thread. Its row keeps the page's address (`file_paths.activity_url`, written by `diagram_activity.deploy`), and the pane shows the live page with Copy student link and Open. There is no print, no key tab and no chips. The trust line reads "Answers are the drawing's own labels".
  - An edit or "make slides" with the activity on screen gets a note saying how to ask for other parts. Nothing is refined.
  - Checked in launch mode against a test API: all four routes on 5th grade science, the activity played in the pane, the edit refused. The test rows and pages were removed afterwards.
- Tests: `tests/test_diagram_activity.py` (44: 27, plus 17 for Create).

## Phase 48 — Science diagrams from a drawn library (2026-11-19)
- Why: a grade 3-6 science sheet that asks a student to label a plant cell or the water cycle printed a word-bank task with no drawing. Nothing in the repo could draw one, and the rule from Phase 41 holds: nothing is generated at render time
- **Drawings are made once, offline.** `scripts/build_diagram_library.py`:
  - `draft` calls the OpenAI Images API for plain black line art with no text in it, and records every call's tokens and cost in a ledger.
  - `keep` cleans the chosen draft into ink on a transparent page.
  - `grid` and `check` draw the hand-placed part anchors over the drawing, so a person can look before anything is committed.
  - `colour` makes the colour copy.
  - `spend` totals the ledger.
- **Four drawings**, all from sunburst at high quality, with part anchors placed by hand in `src/lms_agents/assets/diagrams/manifest.json`:
  - a plant cell with 14 parts (textbook organelles at Brian's request: nucleus with envelope and nucleolus, rough and smooth ER, Golgi with vesicles, chloroplasts, mitochondrion, ribosomes, vacuole)
  - a flowering plant (10 parts)
  - the water cycle (8)
  - the Earth's layers (4)
- **Lookup** (`tools/diagram_library.py`): a subject and its part aliases ("ER", "golgi body") are looked up in the manifest, and the PNG is checked against its sha256 and embedded as a data URI. `plan()` gives up, and the word-bank task prints as before, for:
  - an unknown subject
  - a label that is not a part
  - two labels that name one part
  - a missing or changed file
- **Labels are drawn by code** (`visual_renderer._render_library_diagram`):
  - Each label is a numbered callout: a dot on the part and a leader with a white halo.
  - The student copy has a blank per number and an alphabetical word bank; the key prints each label as the content JSON spells it.
  - Callouts are numbered in label order, so "step 2" in a question is `labels[1]`.
  - Long names ("rough endoplasmic reticulum") wrap onto two lines, and callouts are spread so they never overlap.
  - `answered_on_drawing` is true, so no extra write-on line goes under the drawing.
  - `_visual_for` hides the labels for the `diagram` alias too.
- **Colour.** The Images edit endpoint colours the kept drawing, and on the four drawings 96-100% of lines stayed within 3 px of where they were. So the anchors fit the colour copy too.
  - A copy is kept only when at least 95% of its lines stay put. It is stored as a 64-colour palette PNG (40-106 KB).
  - The renderer draws two layers: `.diagram-ink` is shown, and `.diagram-colour` is hidden by an SVG attribute.
  - Sheets print the ink for the copier; slide decks switch to colour.
- **Slides.** A library drawing sits full width under the text so the numbers can be read from the back of the room. A student practice slide shows numbers and a word bank, while the teacher deck and the teach slides show the labels. This fixed an older leak: practice slides used to print a labelled diagram's labels, which are the answers.
- **Models compared** (gpt-image-2.6):
  - sunburst high: about $0.043-0.054 an image, 24-31 s a call. It drew cleaner lines and followed the prompt more closely (leaves in pairs, sepals, organelles).
  - flare: about $0.036 at medium and $0.042 at high, 6-8 s a call. Its detailed cell was rougher, with marks in the mitochondria that read like letters.
  - No draft from either model had text in it.
  - Both models drew the Earth wedge cutaway with the core off the Earth's centre in three tries, so the Earth is a flat cross-section of concentric layers instead.
  - Colour copies cost about $0.057 each.
  - Total: $1.17.
- **Brian's look** (2026-11-19, after a grade 5 water cycle sheet and a grade 6 plant cell sheet and slides): "Everything visually is looking better." He turned down a drag-the-labels Google Slides version because kids usually have trouble dragging, so student tasks stay fill-in. He suggested dropdowns with multiple-choice answers for some.
- Open:
  - The Content Agent prompt does not list the library yet, so a generated sheet only uses a drawing when it happens to name a library subject and its parts. A stored grade 5 sheet asked for labels "A", "B", "C" and fell back.
  - A tall drawing plus its question can leave half a page of white before it.
  - The interactive Hotspot Labeling activity still asks Gemini for its diagram at run time.
- Tests: `tests/test_diagram_library.py` (20). `tests/test_chat_first_phase4.py`'s fallback case now uses "animal cell", because "plant cell" draws the library picture.

## Phase 47 — OpenAI as a second provider for every text call (2026-11-18)
- Why: Brian's ChatGPT Pro plan comes with $200 of OpenAI API credit a month (claimed in ChatGPT under Settings → Billing, for one API organization; unused credit does not roll over). Spending it on Lulia's model calls instead of paying Anthropic saves money while it lasts
- `LLM_PROVIDER=openai` makes `claude_client.get_client()` return `tools/openai_backend.OpenAIMessagesClient`, whose `messages.create` takes the same Anthropic-shaped arguments and returns an Anthropic-shaped message, sent through OpenAI's Responses API. No call site changed its request or its parsing. The default stays `anthropic`
- Models: a `haiku` id maps to `OPENAI_FAST_MODEL` (default `gpt-6-luna`, $0.10 / $0.50 per MTok, the same as Haiku 5.5), any other `claude-*` id to `OPENAI_MAIN_MODEL` (default `gpt-6.2-sol`, $2 / $10, the same as Sonnet 5.5). Per-agent variables may name an OpenAI model directly
- Translation: system blocks become `instructions` (the static rules first, so OpenAI's automatic prefix cache applies) with a `prompt_cache_key` from the cacheable block; image blocks become `input_image`; tools become function tools and function calls come back as `tool_use` blocks; usage reports cache reads apart from input as Anthropic does; a truncated answer reports `stop_reason = "max_tokens"`; `store=False`
- Reasoning: effort `none` where the model allows it (Luna, Terra), else `low` (Sol, Astra), with `OPENAI_REASONING_HEADROOM` extra output tokens; a model that refuses an effort, sampling parameters or the cache key is retried once without it and the adjustment is remembered
- 28 call sites gated on `ANTHROPIC_API_KEY` now gate on `claude_client.llm_api_key()`, the active provider's key. `alignment_providers`' named Anthropic provider asks for Anthropic explicitly. `/admin` health shows the provider and both keys
- `config/pricing`: OpenAI prices (checked on developers.openai.com on 2026-11-18) and cached-input prices; prefixes match by the longest key. `llm_usage` costs an OpenAI cache read at its listed price
- `scripts/openai_smoke.py` makes one fast and one main call; `scripts/ab_model_trial.py` records and prices OpenAI calls
- A model id may name its provider for one step: `anthropic:claude-sonnet-5-5` runs on Claude and `openai:gpt-6.1-terra` on OpenAI whatever `LLM_PROVIDER` says (`claude_client.split_provider`; each side hands the call to the other's shared client)
- The first key's OpenAI project allowed only `gpt-5.5` ($5 / $30); a new key with the GPT-6 models was saved on 2026-11-18. On `gpt-5.5` one grade 4 sheet took 68 s, one round, judge 98, $0.34
- The judge on the 36 stored review sheets: Sonnet passes 23, Sol passes 4 (same verdict on 17). Sol fails all 132 broken copies, but many of its blocking defects on sound sheets are grade-level simplifications read as errors ("clover does not eat the Sun", "every food chain starts with producers"); a few are real defects Sonnet let through (a printed "analog clock showing 3:00", "12 = 60 minutes")
- Six fresh sheets per setup (the K-5 side-by-side requests, Ohio; cost from `llm_usage`): Claude (Sonnet + Haiku) median 55 s, $0.148 a sheet on average, its own judge approved 5 of 6; Sol + Luna median 60 s, $0.089, its own judge approved 6 of 6; Terra writing with a Sol judge and Luna median 62 s, $0.057, 5 of 6 first time and 6 of 6 after a rewrite
- Each judge then scored all 18: Sonnet passes Claude's 5 of 6, Terra's 5 of 6 and Sol's 4 of 6; Sol passes Claude's 3 of 6, Terra's 4 of 6 and Sol's 6 of 6. Sonnet's objections to the OpenAI sheets were real (a clock with nothing left to draw, a food web missing the arrow the questions use, "look at the pictures" with no dots drawn), and Sol missed them on its own sheets. Each judge favours its own family
- Chosen for `.env.development` (2026-11-18): `LLM_PROVIDER=openai`, `OPENAI_MAIN_MODEL=gpt-6.1-terra`, `OPENAI_FAST_MODEL=gpt-6-luna`, `ANTHROPIC_QA_MODEL=anthropic:claude-sonnet-5-5`. Checked end to end on a grade 5 fractions sheet: 80 s, one round, judge 100, $0.072 ($0.048 on OpenAI, $0.024 on Anthropic)
- Not measured on OpenAI: slides (`deck_generator`), refine escalation, OCR, planning, curriculum and chat, which now run on Terra; six sheets a setup is a small sample, and the judge's verdict moves between runs on borderline sheets
- Tests: `tests/test_openai_backend.py` (13); `tests/test_topic_fit.py` pins the provider in its no-key case; full suite 385 passed, 3 skipped under both providers

## Phase 46 — Grade 6 wears the workbook look (2026-11-11)
- Why: Brian teaches 5th and 6th grade and is the first person to test Lulia in a real classroom. His 5th grade sheets printed in the workbook look and his 6th grade sheets in the plain classic sheet. Asked "Give grade 6 the 3-5 workbook look?", he answered "Yes, use workbook"
- `sheet_looks.look_band(grade)` is the band whose look a grade wears: its own for K-2 and 3-5, and 3-5 for grade 6. `look_for` reads it, so every sheet-family template for a grade 6 work order renders in `workbook` (the tab reads "6"). `band_of` is unchanged: grade 6 is still in the 6-8 band for everything else
- Slide decks: `slide_html_builder.look_band_for(grade)` and a `look_band` argument on `slide_css` / `slide_document`. A grade 6 deck keeps its 6-8 type sizes and wears the workbook look; `deck_documents` and `render_slide_deck` pass it
- Grades 7 to 12, a missing grade and a theme picked on purpose still render the classic sheet
- Checked on a hand-written 6th grade ratios sheet and its slides (no model call): workbook header, Lexend, the teal ink on both
- Tests: 2 new in `tests/test_sheet_looks.py` (28) and grade 6 cases in the selection test

## Phase 45 — The checker tells a sound sheet from one a teacher would send back (2026-11-11)
- Why: two review runs made 32 fresh sheets through the Create page and the QA judge approved none. 30 of the 32 were written twice, so a teacher waited about 110 seconds and a sheet cost about $0.25, and the verdict said nothing: a sheet with a wrong line in its key scored 78 and a sheet with nothing wrong but "no mascot" scored 72
- **What decided approval.** The loop already shipped on `qa_verdict_passes` (score at or over `QA_APPROVE_SCORE`, no blocking check failed), but the stored `approved` flag was the model's own word, and the model said false whenever it listed anything. Two of the three sheets that scored exactly 80 had in fact shipped on the first pass (they are the fast, cheap ones); the third reached 80 on its rewrite. Nothing wrote the rule's decision back
- **What the judge took points off for.** It chose the score by feel: 14 of 32 landed on 72, and scores ran 50 to 80 whatever was wrong. It was handed the whole Pedagogy Brief and told to audit the sheet against it, so `pedagogy_compliance` failed on 31 of 32 sheets, mostly for things nothing in the content JSON can hold: a mascot, pictographic icons, colour-coded step markers, an anchor chart, teacher notes, a family note, "the standard code and difficulty in the key", font sizes and answer boxes. It was also handed the whole rubric, and failed `answer_key_correctness` on 14 sheets, nearly always over `grading_notes`, `scoring_notes` or `acceptable_alternatives`, which no template prints and no teacher sees
- **The brief contradicted itself.** It was written for the 10 questions the Create page asks for, with a 3/4/3 split and quotas ("at least 2 draw-the-hands items"), and then its own `max_problems_per_page` cut the sheet to 8. The K-2 pack's `scaffolds_required` are `word_bank`, `sentence_starters`, `visual_anchor_chart_reference`, `model_example_first_item_completed`, `color_coded_step_markers`: one of the five has a box on a sheet
- **The rewrite could not fix what it was sent back for, and broke other things.** It was handed only the title and the questions of the first attempt, so a reading sheet's second round wrote a new passage under questions that cited the old paragraphs; nothing held it to the questions the judge named; and most of what it was sent back for (rubric notes, a mascot) is not the writer's to change
- **Defects the judge never saw, because it read the JSON and not the page.** A question's separate `options` list is not printed by any sheet template: "Which sentence states the main idea?" reached the page with no sentences to choose from (3 of 32 sheets). The page numbers a passage's paragraphs, and the judge reported "the passage has no paragraph numbers" three times
- **The judge now reads the page and reports defects** (`crews/assignment_crew.py`). `printed_view` is what it is shown: the student copy and the key as the templates print them. It reports `defects`, each with a kind from a closed list (wrong_answer, false_statement, off_topic, cannot_answer, answer_given_away, picture_mismatch, above_grade, else polish) and a severity. It no longer sees the brief (only `topic_scope`), the rubric's notes, `solution_work` or difficulty labels, and is told how the page is made so it does not ask for a mascot or report by-design drawing behaviour
- **Code decides.** `normalize_defects`: a defect blocks only when the judge says "blocking" and the kind can; a wrong answer must name the right one (and not the one the key already has); a defect that argues itself out of it ("No error found here") is a note. `score_from_defects`: 100 for a clean sheet, 2 off per note up to 12, 25 off for the first blocking defect, so one alone is under the bar. `qa_verdict_passes` gives the decision and that is what `qa_report.approved` now stores. `QA_APPROVE_SCORE` is still 80; it was not lowered
- **Fixed rules, whatever the judge says** (`QA_FIXED_CHECKS`): the question count; a pack-banned term in wording a student reads, read from the pack and sparing the teacher's own Topic words; a question that cites a paragraph the passage does not have; a drawing that shows the answer to the sum it illustrates (one row of 7 stars under "4 stars and 3 more", base-ten blocks of 54 under 34 + 20, a number line with the result marked, a number bond with nothing left blank). The bracketed-image, missing-visual and Topic-range rules stay; "the chart" in a story about a chart is no longer a missing visual
- **The brief asks only for what a sheet can hold** (`tools/pedagogy_director.py`). The director is told what a sheet is made of and to set no quotas; `fit_brief_to_sheet` cuts `scaffolds_required` to the five boxes a template prints; `cap_question_count` takes the ceiling from the pack before the brief is written, so the brief is written for the sheet that will exist; `format_brief_for_prompt(audience=)` gives the writer the brief without font sizes and the mascot, and the judge the Topic's boundary only
- **A rewrite repairs what was named.** The whole previous sheet goes back to the writer; `carry_through` restores every question, the passage and the boxes the verdict did not name; `better_attempt` keeps an attempt that passes over a higher score that does not. An unreadable verdict is asked for once more before it costs a rewrite
- **The writer can do what it is now held to.** `counting_objects` takes `groups` ([4, 3] draws 4 things, a gap, 3 things), so an addition story can show its two amounts; `fold_unprinted_options` moves a question's choices into boxes to circle (or into the stem) when a sheet is written
- **Measured on the 32 stored sheets** (`scripts/rescore_stored_sheets.py`, one judge call each, no regeneration): 19 pass (18 and 19 on two runs of the final judge; 3 sheets changed sides between them). Before: 0 stored as approved, 2 shipped on the first pass. The 12 that fail both runs fail for something a teacher would see: 34 + 20 on "adding within 20", 14 stars on "counting to 10", solids on "2D shapes", idioms and proverbs on "similes and metaphors", ending sounds on "beginning sounds", a word box that prints the answer, questions about a map that is not on the page, a number line with the answer marked, sums drawn as one row
- **Broken copies:** 30 of 30 fail (8 with a question from another subject, 7 with a wrong key answer, 7 with a caption that states the answer, 6 with a needed picture removed, 1 with numbers outside the Topic's range, 1 citing a paragraph that is not there). A 31st copy, a food-chain question with its chart removed, passed because the stem alone answers it
- **Four fresh sheets on this code:** all approved, three on the first pass: 45, 45, 72 and 86 seconds; $0.12, $0.14, $0.15 and $0.20. A judge call is now about 5,700 tokens in and 840 out ($0.02, 6 s) against 11,000 and 2,100 ($0.043, 15 s). A sheet approved first time costs about $0.14 and 45 to 70 seconds; one sent back, about $0.21 and 90 seconds. At the pass rates above that is about a third off the wait and the cost, not the half hoped for: the brief is now the largest item on a sheet (about $0.07 and 25 s)
- What it still cannot catch: a key answer that is wrong where the judge makes the same mistake, or where the explanation is wrong the same way (it works each question itself, but it is one model reading another's work); a subtly false statement in a passage; anything about how the page looks (it reads content, not a rendered page); whether a sheet is too easy or too thin for the class. Its verdict moves from run to run on borderline sheets: 3 of 32 changed sides between two identical runs, and one real defect (a key that cites the wrong paragraph) was caught in one run and missed in the next. It was measured mostly on sheets written before this change; only four fresh sheets were made
- Not fixed here: a brief that does not parse is still dropped without a retry and the sheet is written without it (1 of 6 briefs made today); the sheet templates still do not print a question's `options` themselves; the refine path does not use the new verdict
- Tests: `tests/test_qa_checker.py` (31); `tests/test_topic_boundary.py`, `tests/test_topic_fit.py` and `tests/test_qa_loop_fixes.py` pass unchanged

## Phase 44 — A sheet stays on what the teacher asked for (2026-11-10)
- Why: in a six-sheet side-by-side test made through the Create page, two sheets left the request. "Beginning sounds" came back with five questions on ending and middle sounds, and "adding within 20" with 34 + 5. A teacher who has to read every sheet for that has been saved nothing
- **The cause was one step above the writer.** The Pedagogy Director wrote its brief without ever seeing the teacher's Topic, and was told the standards were authoritative even when the app had matched them. So the brief asked for each matched standard's whole content: "tag each item initial / medial / final" for RF.K.2.d, "2 to 3 items with tens rods" for 1.NBT.C.4 ("add within 100"). The Content Agent is told every field of the brief is authoritative, and the QA judge marked sheets down for missing those items, so the rewrite round pushed further off the topic. The Phase 33 rule (matched codes serve the topic, never bind it) held in the writer's and the judge's prompts but not in the brief's
- **The brief is written for the Topic** (`tools/pedagogy_director.py`). The work order's Topic is in the brief prompt; standards are labelled authoritative only when the teacher selected them, and "matched to the Topic by the app: where one is broader than the Topic, only the part that IS the Topic applies" otherwise. A new `topic_scope` field ({topic, includes, excludes}) makes the boundary explicit, and `format_brief_for_prompt` prints it first, above the grade's content scope
- **The writer and the judge put the Topic over the brief** (`crews/assignment_crew.py`). The Content Agent is told the brief decides how a sheet is written, never what it is about, and to keep inside the Topic's own limits read literally (a number range, a position or part, a named skill). The judge names every question that leaves those limits and never reports a requirement as unmet when meeting it would put content outside the Topic
- **A fixed rule for number ranges.** `_detect_topic_range_violations`: when a math Topic names its range ("within 20") and a question's own numbers leave it, the sheet is rejected with the question named, whatever the judge said, like the bracketed-image and missing-visual rules. Decimals, ordinals and clock times are not counted
- **Measured:** the same two requests made again through the Create page. All eight kindergarten questions ask for the first sound; no sum on the 1st grade sheet is above 20, and the judge's own note reads "no two-digit or tens-and-ones content". One run each, so this is evidence, not proof
- Not fixed here: the judge still approves nothing (0 of the 8 sheets made today), so most sheets are written twice; the standards matcher still offers "add within 100" for "adding within 20" (it now only tags, it no longer steers); a refine does not yet read the Topic's boundary
- Tests: `tests/test_topic_boundary.py` (7)

## Phase 43 — Small print fixes from the fourth printing (2026-11-10)
- Why: with the layout fixes, the looks and the K-2 drawings all on main, the 24 stored review sheets were printed a fourth time (79 student pages; 99 at first). Three flaws on those pages needed no model call to fix
- **Labels beside a shape are no longer cut off.** A `polygon` was drawn on a fixed 160 px canvas and its side labels were centred on a point just outside each side, so "3 units" beside a rectangle lost its first or last letters, and the label under a wide rectangle landed inside it (outward was measured from the canvas centre, not the shape's). Labels now go outward from the shape's own centre, a side facing left or right has its label read away from it, and the drawing is as large as the shape plus its labels. A flat rectangle no longer leaves an empty band under it
- **Long labels beside fraction bars fit.** The label column was a fixed 48 px, which cut "Priya 5/6" short. It is now as wide as its longest label (up to 190 px); the bars keep their length and the drawing grows. A single bar's `label` is the visual's caption and is printed once, under the bar, not a second time beside it
- **A clock that holds its answer gets no write-on line.** `answers_on_picture` now asks `visual_renderer.answered_on_drawing`: a picture choice, or a clock with an answer box, choices to circle or match, or a hand left off for the student to draw. An eight-question telling-time sheet written by hand in the stored shape printed in 3 pages in the K-2 look
- **The header picture follows the subject.** A row of `sheet_art.TOPIC_ART` may name the subjects it belongs to: "sound" and "light" are science, "shape" and "solid" are math. A kindergarten reading sheet on "beginning sounds" had been given the guitar from the science row; it now gets the two children reading. A row with subjects is skipped only when the sheet's subject is known and is another one
- Not fixed here, seen on the same printing: a row of picture choices prints as words when any one of its words has no picture (mop, tub, baker, mail carrier); stored sheets that asked for a clock or a map as a `labeled_diagram` still print a description box; grades 3-5 have no labelled diagrams and no maps
- Tests: 3 new in `tests/test_sheet_layout.py` (31), 3 new assertions in `tests/test_sheet_looks.py`

## Phase 42 — The same pictures in flat colour, for the K-2 look (2026-11-10)
- Why: the cut-paper look for K-2 pages needed a decision on pictures of things. Brian saw one kindergarten row both ways, in colour and as a copier prints it, and chose flat-colour drawings over the one-colour drawings on paper discs
- Every one of the 400 pictures is now bundled twice from the same pinned Fluent commit: `assets/pictures/<name>.svg` (High Contrast, one colour, unchanged) and `assets/pictures/flat/<name>.svg` (Flat, the same drawing in colour; 1.1 MB more). `manifest.json` records both source paths (`from`, `flat_from`); the build script refuses a picture unless both styles pass, so there is never a row with some pictures in colour and some not
- Drawn as two layers. `picture_library.picture_svg` emits `<g class="pic-ink">` (the one-colour drawing in the sheet's ink) and `<g class="pic-flat" display="none">` (flat colour). Only the ink layer shows unless a stylesheet says otherwise, so the classic sheet, the workbook look and every stored sheet print as before. A look switches a page to colour with `.pic-flat { display: inline } .pic-ink { display: none }`; nothing about the look is passed into `render_visual`. Both layers are wherever a picture is drawn: `picture_choice` cards, `pictures` rows, `counting_objects` icons. A picture whose flat file is missing is the ink drawing alone with no layer class, so hiding `.pic-ink` can never leave an empty box
- The rule that turns colour on belongs to the look: `body.look-cut_paper .pic-flat { display: inline; }` and `body.look-cut_paper .pic-ink { display: none; }` in `tools/sheet_looks.py` (Phase 39). The cut-paper look sets no `--pic-tile`: colour drawings sit straight on the page
- File check. `normalize_svg(text, colours=True)` holds a flat file to the same rules (plain shapes only; script, style, image, use, text, masks, references refused) and keeps its colours as `#rrggbb` instead of turning them into ink. Three Flat drawings needed more than that: the violin's four gradient fills become their first stop's colour or, where the gradient fades to nothing, are left out; the teacher's drop-shadow filter is taken off; the swan sits on a 32 by 33 page and is fitted into its one-colour twin's 32 by 32 box when drawn. A one-colour file is never flattened this way
- Cost: the markup of one picture grows from about 3.4 KB to about 6.3 KB (a three-picture row from 10 KB to 19 KB). The hidden layer is not drawn and is not in the PDF
- On a black-and-white copier flat colour prints as greys, and the yellow drawings (banana, lemon, chick, hand, light bulb) go pale. That is the trade Brian chose for K-2 pages; the one-colour layer stays the default everywhere else
- All 400 flat drawings were looked at on a contact sheet, in colour and in grey, before they were committed
- Tests: `tests/test_picture_library.py` is now 25: every flat file re-checked, the colour mode of the file check and its three flattenings, both layers on every picture and every visual, nothing switched on by default, and the missing-file fallback
- Seen together (2026-11-10, after main's Phases 38 and 39 were merged into the drawings branch). Three stored sheets rendered through `render_python_view(work_order=)` and the PDF path, no model call: a kindergarten beginning-sounds sheet prints its 11 pictures in flat colour inside the cut-paper cards (0 ink layers showing, 11 flat); a kindergarten shapes sheet prints 19 shapes in the four paper colours, 16 of them with faces; a grade 2 telling-time sheet prints its clocks in the look's brown ink. The same sounds sheet as grade 3 shows the one-ink drawings on the workbook's pale tiles, and with no grade the classic sheet as before. Each view renders the same twice
- Joined to the page layout. A `pictures` row is now measured for the two-across rule like clocks and shapes (`_MEASURED_VISUALS` in `template_renderer.py`): up to four pictures fit half the page, five keep the full width. One "what is this?" question used to send a picture sheet back to one column: the kindergarten sounds sheet goes from 3 pages to 2. The tile behind a picture in a `pictures` row takes the look's corner radius (`.pic-tile { rx: var(--pic-tile-radius, 0) }`), so it matches the rounded tile in a card
- `test_looks_switch_on_the_drawing_hooks` (Phase 39's test) said the hook names never appear on a classic sheet, which held only while main had no drawings. It now says no stylesheet rule turns a hook on there, and checks the hooks are in the markup of a K-2 page
- Seen on those sheets and left alone: the grade 2 telling-time sheet is 4 pages in the K-2 look, two questions to a page, because two of its questions hold three clocks with minute labels (517 px, wider than half a page) and each question still gets a write-on line under a clock that has its own answer box; the header art for "beginning sounds" is a guitar; two rows of the sounds sheet print as words (gum, fin, fan, kid: the unlisted-word problem of Phase 41)
- Tests after the merge: `tests/test_picture_library.py` 27 (a picture row joins two across by its width; the K-2 look shows colour and every other sheet shows ink)

## Phase 41 — Pictures of things: a bundled picture library (2026-11-09)
- Why: after Phase 40 a `picture_choice` of nouns still printed words. In the review set 96 of 175 picture options were single nouns (egg, firefighter, cup) and 17 were actions. Brian chose the source: Fluent UI Emoji, High Contrast style (MIT: no credit line on a sheet, no share-alike), over OpenMoji's outlines (CC BY-SA 4.0) and over generated images (cost per sheet, not reproducible, nobody looks at each picture)
- The library: 400 one-colour drawings under `src/lms_agents/assets/pictures/` in nine groups (animals 83, food 62, things 101, clothes 14, vehicles 22, nature and places 40, people 29, body 12, actions and feelings 37), 1.3 MB, with `manifest.json` (the pinned Fluent commit and the source path of every picture), the MIT licence text and a README. 430 candidates were downloaded and every one was looked at on a contact sheet; about 30 were left out because they do not read at card size (the plain sun, a stop sign with no word, sunglasses that look like glasses) and a few are filed under what the drawing shows (the "bug" emoji is a caterpillar; the beetle is the bug)
- A closed vocabulary. `tools/picture_library.py` resolves exact words only (plus a plain plural and the listed other words: hen / chicken, crocodile / alligator); nothing is guessed, so a picture never stands for a word it was not chosen for. The Content Agent prompt lists the names by group (with the new picture rules the cached block grew from 6,322 to 8,579 tokens, read back at a tenth of the input price), so the model can only ask for a picture that exists; a word outside the list prints as a label card
- Safe files. `picture_library.normalize_svg` keeps only plain shape elements, turns dark fills into `currentColor` (the sheet's ink colour) and light ones into `#fff`, drops a clip the size of the page, and refuses anything else: script, style, image, use, text, foreignObject, gradients, masks, event attributes, urls, a doctype. `scripts/build_picture_library.py` downloads from the pinned commit through that check (the one candidate with a mask was refused). The app never runs it: at render time a picture is a file, so there is no network, no generation, and a stored sheet re-renders the same
- `picture_choice`: a plain word on the list is drawn with its word under it. Plain words are all or nothing: if any option of a row has no picture the whole row prints as words, because a row where "cat" had a picture and "big" did not would mark which words are things. `"words": false` hides the words (beginning sounds, rhymes); the key then names each picture. A picture beside shapes or clocks carries no word. `{"picture": "cat"}` is always drawn
- New `pictures` visual: one picture or a row, for "what is this?", sorting and counting mixed things; names print only on the key unless `words` is true, and a caption that names the one picture shown is dropped from the student copy. `counting_objects` takes any library picture as its `icon` (six apples instead of six circles)
- Settled in code when a sheet is written, not left to the model: `visual_renderer.tidy_picture_choices` (called by the Content Agent step) hides the words on a question that asks which picture has a sound, and drops `letters` tags the answer does not use; `unlisted_picture_options` finds picture questions with a word that has no picture, and the QA step adds them to the revision notes without rejecting the sheet or touching its score, so the rewrite round swaps in listed words. Renderers never call either, so a stored sheet re-renders the same
- `shapes` no longer has a `kite`: to a K-2 child a kite is the toy, which the library draws
- Look hooks for the page looks of Phase 39 (cut paper for K-2, workbook for 3-5), which restyle a sheet from their stylesheet alone and pass nothing into `render_visual`. All are off by default, so the classic sheet draws as before: `--shape-fill` (a shape's fill, falling back to `--t-bg`); a `<g class="shape-item shape-c0..c3">` around each drawn shape (its position modulo 4, for neighbouring paper colours); a small face inside every flat shape, emitted hidden as `<g class="shape-face" display="none">`; and a tile behind each library picture (`.pc-tile` in a card, `rect.pic-tile` in a `pictures` row, both with `pic-c0..c3`) whose fill is `var(--pic-tile, transparent)`. The names are listed under LOOK HOOKS in `visual_renderer.py`
- Review set, stored content, no edits: 23 of the 61 `picture_choice` questions now draw every option (0 before Phase 40), and 93 of 175 options are drawings (77 library pictures, 16 shapes). The rest are words that were never pictures, scenes, actions, or rows where one option has no picture
- Live: three kindergarten "beginning sounds" sheets through Create on the worktree's code ($0.25, $0.23 and $0.22; 96 to 106 s). Every question used `picture_choice` or `pictures`, and 17 of the 24 picture rows drew pictures. The first sheet left the words under the pictures and added `letters` tags on a sounds sheet; the tidy step and a prompt example settle both, and the second and third sheets had neither
- Not solved: on those three sheets 7 of the 24 rows (1, 3 and 3) used a three-letter word that has no picture (mop, gum, fin, fan, kid, jug) and printed as words, each time as the answer of its question. The kindergarten pack asks for CVC words and the library has only 55 three-letter ones. Listing those in the prompt (`picture_library.short_words`), telling the model to change the target sound instead, and reporting the misses to the rewrite round did not stop it; on the third sheet the rewrite round introduced them. It needs either a small repair call that swaps in listed words before the sheet is checked, or the missing words added to the library
- Not covered: Fluent has no drawing for mop, jam, stump, mail carrier, bus driver, crossing guard, hop, jump. Those stay words until someone draws or generates them once and adds them through the build script
- Tests: `tests/test_picture_library.py` (22, no browser, no network); `tests/test_k2_drawings.py` is now 24: every bundled file re-checked, the file check's refusals, the vocabulary rules, all-or-nothing rows, words on and off, the tidy step, six templates student versus key, slides, and that the prompt lists exactly the pictures that exist

## Phase 40 — K-2 drawings: clocks, shapes and clean picture choices (2026-11-09)
- Why: the 24-sheet review set showed that kindergarten to grade 2 get no pictures. 61 `picture_choice` questions on 10 sheets printed a box holding the word "picture" over a text label ("Which shape is a circle?" offered the words circle, square, triangle), long labels ran out of their boxes, and the telling-time sheet wrote every clock as a `labeled_diagram` whose printed description named the time
- `clock` (new visual type, `tools/visual_renderer.py`): an analog face drawn from `time` ("7:20", or `hour` + `minute`): numbers 1-12, minute ticks, a short thick hour hand and a long thin minute hand, so the hands differ without colour on a black-and-white copy. `minute_labels` prints 00, 5, ... 55 around the face, `answer_box` adds a box for writing the time, `clocks` draws up to six side by side (lettered A, B, C unless labelled), and `hands` of `hour` / `minute` / `none` leaves hands off for "draw the hands" questions. `choices` prints short texts in boxes under the clocks: times or a.m. / p.m. to circle for one clock, the digital times to match by drawing lines for several (rotated so that no time sits under its own clock, even when the model lists them in order; a lone choice equal to a fully drawn clock's time is dropped). A time that cannot be read draws a blank face, never a wrong one
- `shapes` (new visual type): a row of named drawings, 19 flat shapes (circle, oval, square, rectangle, triangle, right_triangle, rhombus, trapezoid, parallelogram, pentagon to decagon, star, heart, semicircle, quarter_circle) and 6 solids (cube, rectangular_prism, sphere, cylinder, cone, pyramid; hidden edges dashed). Each entry takes `rotation`, `size` and `label`; `letters` letters the row; "?" draws an empty box for the next shape in a pattern; up to 24 wrap into rows for counting. `shape_name()` reads "Half circle", "triangles", "diamond". The old `shape` alias still draws a measured `polygon` when it has `sides` or `vertices` and a named shape otherwise
- `picture_choice` rebuilt as HTML cards instead of one SVG. An option is a word, a drawn shape (`{"shape": "circle"}`, or a plain word that is a shape name) or a clock (`{"clock": "3:30"}`). A word prints as that word alone in a box (the word "picture" is gone) and wraps inside its card at any length; cards widen for long labels. `letters` tags the choices A, B, C. The model's own `sizes` / `rotations` lists by position are honoured. The cards flex and are never a fixed pixel width: a row of drawings shrinks to fit a narrow column (two questions across a page, a packet box) before it wraps, and no card is wider than its share of the row, so every card of a question stays the same size. `visual_renderer.natural_width(visual)` reports how wide a drawing is before anything shrinks it, for layout code that decides whether a question fits half a page
- Student copy versus key: `visual_renderer.for_answer_key` marks a visual `reveal`, and only then are the hands a student had to draw shown (in the accent colour), a clock's time printed and each drawn shape named. `template_renderer._visual_for` and the teacher deck use it; task cards now render student versus key too. A caption that would hand over the answer is dropped from the student copy: a clock with both hands whose caption names its time and no other time, or a single shape whose caption names it. A list of choices in a caption stays
- Prompts: the Content Agent schema block teaches `clock` and `shapes`, shape and clock options for `picture_choice`, when to use them (telling time; naming, sorting, counting shapes; flat or solid; patterns), that `labeled_diagram` draws no picture, and that every word in a visual is printed on the student copy and may not state the answer. The QA judge's by-design list covers the new types. The refiner and the deck checks accept them through `VISUAL_HANDLERS`
- Slides: `clock` and `shapes` fill the visual column; choice cards are enlarged by CSS instead of stretching one drawing; captions on slides are large enough to carry a list of choices
- Re-rendered from stored content at no model cost: review sheet 02 (2D shapes) and 09 (telling time) with their visuals hand-edited to the new types show real shapes and clocks; unedited sheets fall back to clean label cards
- Live: "telling time to the nearest five minutes, 2nd grade math" through Create (worktree code, its own Inngest dev server) came back in 105 s for $0.255 with `clock` on all 8 questions, chosen by the model: single clocks with `answer_box` and `minute_labels`, three-clock rows to circle, and a blank face for "draw the hands". The checker scored it 70 and was right about one thing: a "match each clock to its digital time" question printed no digital times, which is what `choices` now provides (added after that run; not yet seen in a live sheet)
- Not done in this phase: pictures of things (cat, sun, firefighter). 96 of the review set's 175 picture options were single nouns and 17 were actions; they printed as words until Phase 41 bundled a picture library
- Numbering: this work was written on its branch as Phases 38, 39 and 39b. The page layout and the looks reached main first under 38 and 39, so the drawings are 40, 41 and 42
- Tests: `tests/test_k2_drawings.py` (23, no browser, no network): hand angles, hidden hands and times, choice boxes, every shape at any rotation, the label fallback, flexing cards and widths, six templates student versus key, slides, prompt and refiner wiring

## Phase 39 — A look for each grade band (2026-11-09)
- **Why.** Every grade printed in one skin: kindergarten in the same 11 pt type, teal band and standards chips as fifth grade, with no art. Brian asked for sheets and slides that "look good and less AI", looked at three mocked-up directions (`review_set/mockups`) and chose cut paper for K-2 and workbook for 3-5. The K-2 pedagogy pack had asked for large rounded type, a picture on every question and a mascot since Phase 22; the deterministic renderer read none of it
- **Two looks, chosen by grade** (`tools/sheet_looks.py`). `cut_paper` (K-2): a scalloped trim, Baloo 2 headings, Andika body at 17 pt (literacy letterforms), every question a card with a corner number tab, the direction in a speech bubble. `workbook` (3-5): Lexend, black plus one teal ink, a grade-and-subject tab, numbered circles and thin rules, helps as tinted strips. Both are themes internally (`THEMES["cut_paper"]`, `THEMES["workbook"]`), so the drawn visuals and the Mermaid diagrams follow the palette. A look applies to the sheet family when the theme is the default; a theme picked on purpose, grades 6-12 and a missing grade keep the classic sheet. `SHEET_LOOKS=0` turns them off
- **The grade reaches the renderer.** `render_template(..., meta=)` takes grade, subject and topic; `render_python_view(..., work_order=)` passes the work order from the crew's format step, the accommodation versions and the refine path, and a deck reads its own `deck.meta`. The state is a ContextVar, since durable steps render on worker threads. A stored sheet still re-renders byte for byte, given its work order
- **House art in the header** (`tools/sheet_art.py`). The shelf's 136 illustrations, never used by generated sheets, are cut out of their cream squares by `scripts/build_sheet_art.py` into `src/lms_agents/assets/sheet_art/*.webp` (4.4 MB, PIL only, no model). A sheet's picture is chosen without a model: a table of common K-5 topics, then a distinctive word of a picture's own name, then a friendly default for the subject; the workbook look prints it in its one ink. The picture is embedded as a data URI, so a stored sheet prints with no network. No art folder, no picture: the header simply has none
- **A cleaner student copy.** In a look the worksheet's student copy keeps the task: vocabulary lists and strategy steps stay on the answer key, and for K-2 so does the worked example. An organizer that asks questions is a task and stays; the self-check stays; packet covers and study guides keep their helps. Standards codes leave the top of the page (they remain in the footer)
- **Layout follows the look.** K-2 stems of up to 75 characters still sit two across (large type), a K-2 exit ticket prints one to a page, the quiz score moves into the header, packet nights get a compact header with the day
- **Slides.** A deck wears its band's look (`sheet_looks.slide_css`, `slide_fonts`, `slide_theme`): paper strips and cards on a warm ground for K-2, a teal edge and tinted panels for 3-5; its diagrams are drawn in the look's palette. Fixed in passing: the worked-example chip was escaped twice ("LET&#X27;S"), and a three-leaf concept map no longer counts as a wide chain
- **Measured on the review set**, the same 24 stored sheets printed again: 81 student pages (99 at first, 83 after Phase 38); the K picture worksheets are 2 pages and both packets 6
- **Not done here.** Picture questions still draw their placeholder boxes on main: real pictures, clocks and shapes are on `claude/quizzical-dijkstra-3070a6`. The model does not choose the header picture yet, so most math sheets get the subject's default. Grades 6-12 keep the classic sheet
- **Hooks for the K-2 drawings.** The drawings branch marks its shapes and pictures with hooks that are off by default (`--shape-fill`, `.shape-c0` to `.shape-c3`, `g.shape-face`, `--pic-tile`, and each picture's two layers `.pic-ink` / `.pic-flat`). The looks switch them on from the stylesheet: cut paper gives flat shapes a paper colour by position and shows their faces, workbook gives them tints of its ink and puts pictures on a pale tile. No look id is passed to `render_visual`. K-2 pictures print in flat colour, Brian's choice (2026-11-10): cut paper shows a picture's `.pic-flat` layer and hides its one-ink `.pic-ink` layer, with no tile behind it; the classic sheet and the workbook look keep the one-ink drawing
- Tests: `tests/test_sheet_looks.py` (26, incl. real PDFs); two older tests now state their invariant with the work order in hand

## Phase 38 — Sheets that print properly (2026-11-09)
- **Where it came from.** A review set for Brian to judge on paper: 24 fresh sheets (K-5, four subjects, worksheet / exit ticket / quiz / task cards / packet / study guide) and 4 slide decks through the real Create path, exported to `review_set/` (local, not committed) with print files, a scoring sheet and a run report. All 24 finished (median wait 110 s, $0.25 a sheet); the checker approved none of them (scores 50 to 80, eleven exactly 72) and rewrote every one once. Looking at all 99 student pages showed layout faults on nearly every sheet; this phase fixes those, and the stored content was printed again at no model cost to measure it
- **Paper margins on every page.** Sheet-family documents carry `_SHEET_PRINT_CSS`: `@page { size: letter; margin: 0.45in 0.5in }`, the band inside the margins with rounded corners, a white page. Before, `@page { margin: 0 }` plus padding on `.page` gave only the first page a margin, so on 68 pages the first line sat 0.07in from the paper's edge, and every page printed a cream tint with a darker block under the content. The other templates keep their own rules
- **No page of footer alone.** `_keep()` wraps the last question (or the last row), the self-check and the footer in one unbreakable block; quizzes, study guides and packet nights do the same. Chromium ignores `break-before: avoid` here, so the block is the mechanism. Headings carry `break-after: avoid`
- **A line only where something is written.** No write-on line under a question answered on its own pictures (`answers_on_picture`). A graphic organizer gets lines only when it asks questions (`organizer_wants_lines`): most are a strategy card or a reference chart, and one sheet had lines under its teacher note
- **Two across.** A worksheet whose questions are all compact (`two_column`: six or more, stems of 90 characters or fewer, visuals that read at half width) prints them in rows of two (`.q-row`, one block per row). Reading questions, tables and diagrams keep the full width. Visuals as wide as what they hold (`clock`, `shapes`, drawn by the K-2 drawings work) go two across only when `visual_renderer.natural_width` measures the drawing at 430 px or less; without that function they keep the full width. Question spacing is slightly tighter everywhere
- **Packets hold to a page a night.** The cover prints the week, the standards and the helps in two columns (`.cover-cols`) and is one page again. A night with an odd number of questions gives its last one the whole row with the picture beside the words (`.question.wide`); on the last night the empty cell holds the self-check and the signature (`.closing-cell`). Pictures in work boxes are capped at 2.1in tall
- **Slide diagrams fit.** A Mermaid diagram in a slide column now fits both ways (a tall chain was cropped at the slide's edge), and one wider than 2.6 to 1 goes under the text at the slide's full width (`_body`, `.body.stack`), where its labels can be read
- **Measured on the same 24 sheets.** Student pages 99 to 83, answer key pages 87 to 82, nearly empty pages 11 to 0, pages starting at the paper's edge 68 to 0. The K-1 picture worksheets went from 4 pages to 2; the two packets from 10 and 8 pages to 7 and 6
- **Not fixed here, found by the same review.** `picture_choice` draws no picture (a box with the word "picture"), `labeled_diagram` never draws (no clocks, no maps), pictures that give the answer away, a topic that drifts past its limit, and a checker whose score does not discriminate
- Tests: `tests/test_sheet_layout.py` (28, incl. real PDFs measured with PyMuPDF)

## Fix — topic drift when the state has no standard at the grade (2026-11-09)
- Repro: a class-less Ohio teacher asked for "the water cycle, 5th grade science". Ohio has nothing on it at grade 5, so the matcher returned the grade's rows that merely contained "water" or "cycle" (a comet model, the sun's heat on a cup of water, sun-Earth cycles); Create passed them as `standards_ids`, the crew treated them as teacher-selected ("every question MUST align") and the sheet came back as "Comets, Sunlight, and Water"
- `tools/standards_match`: a code is returned only when it carries the topic (`topic_fits`: both words of a two-word topic, half of a longer one, or two of its words side by side; words count at a word start, so "cycle" is not in "recycle" but is in "cycling"; list-item codes never fit). The SQL ranking is unchanged. Without a fit: Haiku judges the pool and may answer `[]` (verdicts memoized per prompt, junk codes dropped), then one grade down, one up, then national codes (Common Core and NGSS-coded rows of any state set, `national_only`), else no codes. `match_topic` returns `fallback` and `fallback_note()` words it ("I found no Ohio 5th grade standard on the water cycle, so the sheet carries no standard code."); `GET /standards/match` returns both. Grade and subject words ("5th", "science") are no longer search stems
- Create: the topic and make replies carry the note; the make payload sends `standards_origin = "matched"` and `standards_note`, and an empty match stands instead of being re-run
- Crew: `standards_origin = "matched"` → `standards_source = topic_match:create` (non-binding, QA's standards check non-blocking); an empty matched list, or the crew's own match finding nothing, no longer falls through to the grade-level pull of 20 standards. The Content Agent's system line, topic block and standards label put the TOPIC over matched codes ("STANDARDS: none …" when there are none, with the teacher's note); the QA judge's standards check asks whether questions stay on the topic instead of whether each maps to a code
- Live: the repro turn now answers with no codes and the note; the sheet came back as "Water Cycle Investigation: The Jar on the Windowsill", all 10 questions on the water cycle, for $0.28 (QA 72 for answer-key point totals and visual specs; standards check passed). Across ~55 K-5 topics in OH / TX / CA / FL the floor dropped partial matches (Florida's "computation cycle" beside the water cycle) and found Ohio's own grade for weather (2), forces (2), the American Revolution (4) and the three branches (4)
- Tests: `tests/test_topic_fit.py` (13, no network); `tests/test_standards_match.py` unchanged and passing
## Phase 37 — Diagram visuals drawn by Mermaid (2026-11-09)
- Four new structured visual types for any subject: `cycle_diagram` (stages that repeat: water, life, rock cycles), `flow_chart` (steps, cause and effect; `edges` for branching such as food webs), `timeline` (dated events) and `concept_map` (a hub with details, one optional level of children). The model writes only the words; `tools/mermaid_renderer.py` turns the visual into Mermaid text deterministically (labels escaped, at most 12 nodes) and draws it to inline SVG with the Mermaid browser build in headless Chromium, in the app's palette (Retro Earth by default; timelines at a 22 px font so they stay readable once fitted to the page)
- `blanks` make a diagram a task: the student copy shows fill-in lines, the answer key shows the labels (`template_renderer._visual_for` sets `reveal` on the key; every other caller gets the student-safe version). The teacher slide deck reveals them too
- Drawn once: `render_template` and the deck builder warm every diagram of a sheet (student and key variants) in one browser session, and the SVGs are cached in memory and on disk by (Mermaid version, theme, code), so a stored sheet re-renders without a browser. Playwright runs on a worker thread because the Inngest steps that render are async. When Chromium or the build is unavailable the visual degrades to plain HTML with the same content, and the renderer backs off for five minutes instead of retrying every sheet
- The Mermaid build (12.3.0, MIT, 5.5 MB) is not committed: the Docker image fetches it from the npm registry at build time into `/opt/mermaid`, checked against the pinned tarball sha512 and file sha256; elsewhere it is fetched and verified once into `MERMAID_CACHE_DIR`. Knobs: `MERMAID_ENABLED`, `MERMAID_CACHE_DIR`, `MERMAID_JS_PATH`, `MERMAID_TIMELINE_FONT`
- The Content Agent schema block teaches the four types and when to use them (science cycles and food webs, social studies timelines and cause and effect, ELA main idea and story sequence), and that a question points to a blank by its neighbors rather than its position; the EVIDENCE SHAPE names them for science and social studies. The refiner and the slide builder accept them as big visuals
- Live: "the water cycle, 5th grade science" through Create produced a sheet whose model chose a concept map and a flow chart with blanks on its own; both drew inside the Inngest step with no fallback ($0.30). The same run showed a separate, older problem: Ohio has no 5th grade water cycle standard, so the matcher's nearest codes (a comet model, the sun's heat) pulled the sheet off topic
- Tests: `tests/test_mermaid_diagrams.py` (13, incl. real drawings in Chromium)

## Phase 36 — Chat-first Phase 4: coverage and trust inside K-5 (2026-11-08)
- **Shapes beyond math.** The content JSON gains an optional `passage` {title, text, source} and `scaffolds.cer_frame` {question, claim_starter, evidence_starter, reasoning_starter, exemplar}. `template_renderer.shape_brief()` now takes subject, grade and codes: RL / RI standards (or the reading comprehension template) get a READING SHAPE (an original passage at the grade's length, mirroring the ELA packs' `passage_length_words`, questions in text order naming their paragraph), science and social studies get an EVIDENCE SHAPE (real-valued `data_table` visuals, a CER frame when a standard asks students to explain or argue). The passage renders as a numbered-paragraph box on the worksheet, quiz, exit ticket (one copy per page then), study guide, task cards, the packet cover and as "Read" slides in a deck (a slide per ~110 words, at most four); the CER frame renders after the questions with its exemplar only on the key; `labeled_diagram` becomes a labeling task on the student copy (numbered lines + word bank) with the labels in place on the key. A refine copies the passage through unless the request is about it
- **Shelf refine.** Shelf sheets from batches with a source file (366 of 1,062 today) now store that source as content JSON when used (`worksheet_library.content_json_from_source`: items → questions with options, match pairs, hints; pure art skipped; missing answers become "(open response)"), plus a work order and `renderer = shelf`, so "Use" then "make 3 easier" works on them; `GET /prebuilt-worksheets/{id}` returns `has_source` and the converted `content_json`. A fixed copy from an older batch gets "Make a fresh one shaped like this": the make carries a `shape_reference` (title + question list) and the Content Agent prompt gets a SHAPE REFERENCE section to match the structure with fresh content
- **Trust.** Every artifact in the Create pane shows a trust line (`tools/trust.trust_summary`: "Quality 84 · key checked by the judge", "Answer key checked · 1 to look at", "From the Worksheet Library", "Key not checked yet"). Print on a sheet nobody has checked runs `POST /assignments/{id}/check-key` first (Haiku over every answer, verdict kept in `qa_report.key_check`) and warns when answers look wrong. "Report a problem" (`POST /assignments/{id}/report`) files a `support_tickets` row (category `content`) with the sheet's identifiers
- **Free-launch cap (decision 4).** `tools/launch_limits`: while `LULIA_BILLING_ENABLED` is off, `CREATE_DAILY_FRESH_CAP` (default 10) fresh drafts a day per teacher, counted from `assignments` (not shelf copies, edits or decks; failed drafts not charged). Enforced in the shared `enqueue_generation`: Create replies with a friendly message, `POST /assignments/generate` returns 429
- **Metrics.** `assignment_events` (alembic 0011 + init.sql) records use / pdf / pptx / send / report / key_check; `GET /admin/create-metrics?days=` (`tools/create_metrics`) computes teachers active, fresh vs shelf vs edits vs decks, shelf-hit rate, refine turns per artifact, cost per fresh sheet / edit / deck from `llm_usage`, median time from first thread to first print, 7-day return, reports, key checks and teachers at the cap; new admin page `/admin/create`
- Fixed in the walk-through: in a class-less thread a grade or subject said in the message now wins over what the thread remembers ("main idea, 4th grade ELA" in a math thread matched math codes); a fixed shelf copy has no stored questions, so its shape is read from the sheet's own HTML (`.qtext` stems and item blocks) and sets the fresh sheet's count; the brief's pack format id (`g35_ela_reading_comp_passage`) no longer replaces the stored template id unless a renderer exists for it (`_renderable_template`); the Create pane previews a shelf copy from its stored file and prints its own PDF
- Live: a 4th-grade "main idea and details" turn produced RI.4.2 and the ELA shelf cards; "Use" on an older sheet, then an edit, offered a fresh one shaped like it, which came back as a 10-question sheet with a 359-word, 7-paragraph passage and paragraph-referenced questions for $0.29 (QA 72); the trust line, report (ticket + event) and admin metrics all read from real rows
- Tests: `tests/test_chat_first_phase4.py` (17)

## Phase 35 — Chat-first Phase 3b: slides from the same JSON, Google-free (2026-11-08)
- "Make slides for this" on any finished sheet builds a lecture + practice deck as a new version of that sheet (`output_template_id` = `slide_deck`, `source_assignment_id` = the sheet). Sonnet writes only the teaching part, `content_json.deck`: an "I can" objective, 3-5 teach slides (titles ≤ 6 words, 2-4 bullets ≤ 12 words, depth in speaker notes), a worked example with the sheet's kind of visual, per-question practice notes and a closing question. The practice slides come from the sheet's questions deterministically, one per question with its visual and an answer box, so the deck teaches exactly what the sheet practices (`tools/deck_generator.py`). Deterministic checks gate the deck (counts, word ceilings with a little slack, visual types, no bracketed image text); one retry with the failed checks, then `applied: false`
- `slide_html_builder.deck_slides` renders every slide (title, objective with words to know, teach, worked example, practice, closing; the teacher deck adds the answers on practice slides, speaker notes and answer-key slides) on the question-slide CSS, now shared through `_slide_css`. `template_renderer.render_slide_deck` stacks them as a 16:9 document (one slide per page through the existing `GET /assignments/{id}/pdf`) and, for the teacher, as Letter notes pages with each slide above its notes
- `GET /assignments/{id}/pptx?variant=student|teacher` (`tools/assignment_pptx.py`): the slides are rasterized with Playwright and packed by `deck_assembler.images_to_pptx` (which now takes speaker notes), cached per version in the generated bucket and served by presigned URL
- Create: a "Make slides for this" chip (hidden on decks), typed requests ("make slides", "turn this into a presentation", "powerpoint version") and a Haiku `slides` intent all route to the deck; a deck shows "Teacher notes" instead of "With key", a PowerPoint button and no refine chips, because a deck is remade from its sheet (refining a deck is refused with that message). Detail page: PowerPoint button, refine panel hidden for decks
- Fixed in passing: `gemini_client.generate_json_with_fallback` scanned `{` before `[`, so an array response returned only its first object and the parked Google Slides path served an empty skeleton; it now takes whichever bracket opens first
- Tests: `tests/test_chat_first_phase3b.py` (11, incl. a 16:9 PDF and a PPTX with notes through Playwright)

## Phase 34 — Chat-first Phase 3a: packets and study guides from the same JSON (2026-11-08)
- `homework_packet` is a real multi-page artifact: a cover page (the week at a glance with each night's codes, the standards in plain words, the parent note, word bank and scaffolds), then one page per night, Monday–Thursday plus a Friday Review, each with the band, the name bar, a day header carrying the night's standards in plain language and the questions as a two-column grid of work boxes (a night with four visuals still prints on one page); the parent signature closes the last night. Nights are dealt deterministically (`template_renderer.packet_day_plan`: 20 → 4 a night, 22 → 5, 5, 4, 4, 4, 3 → three one-question nights). The key is one document grouped by night with per-night and grand totals. Pages break for print; the PDF of a 20-question packet is 6 pages
- `study_guide` groups by standard: each section shows the code with its plain-language sentence, the vocabulary and worked example(s) for that standard from `scaffolds` (new optional `scaffolds.worked_examples[{standard_code, problem, steps, answer}]`; vocabulary entries may carry a `standard_code`), then "Try it" practice; the key adds answers and explanations; a self-check closes the guide
- Plain-language standards live in the content JSON as `standards_glossary` ({code: sentence}): the Content Agent may write it (optional schema field), the crew fills any gap from the matched standards' descriptions, and a refine completes it model > original sheet > standards table (`standards_match.lookup_standard_descriptions`, matched on the code key so prefixed and bare spellings agree). Renderers never touch the database
- "Turn this into a homework packet" / "Study guide version" are Phase 1 template switches with a shape: the renderer's `shape_brief` (nights plan, one worked example per standard, vocabulary, glossary, titles) goes into the refine prompt and the Content Agent prompt alike, so a generated packet and a switched-to packet match. The switch runs on Sonnet; a study guide that arrives without vocabulary or worked examples fails its checks and retries; the summary reads "Added 14; now a Homework Packet with 20 questions over 5 nights."
- Exit ticket, quiz and task cards join the Retro Earth sheet look (band, name bar, coral numbers, visuals rendered): exit tickets print two to a page with a cut line only when a deterministic height estimate says both fit (`ticket_fits_twice`), otherwise one per page and never clipped; the quiz has a score box in the name bar and point values that agree with its key (`render_python_view` folds rubric points into the student view too); task cards come with a recording-sheet page
- Create: the refine chips hide the format already on screen and gain "Study guide version"; the pane reads "Homework Packet · v2 · 20 questions · 5 nights". Fixed in the walk-through: an edit now applies to the sheet selected on screen (the page sends `artifact_id` with the turn), not silently to the thread's latest; a remembered thread that no longer belongs to the signed-in teacher starts a fresh page instead of a "Thread not found" banner
- Tests: `tests/test_chat_first_phase3a.py` (15, incl. a Playwright PDF page count); `tests/test_chat_first_phase2.py` +1 (edit targets the selected sheet)

## Phase 33 — Chat-first Phase 2: the Create page (2026-11-08)
- `/create` replaces Print & Go as the front door (sidebar entry, dashboard Quick Action; `/print-go` redirects). Thread on the left, the sheet on the right, the last 20 threads in a rail; mobile stacks them
- `POST /api/v1/create/turns` (`routers/create.py` + `tools/create_orchestrator.py`): each turn decides find / make / refine / use_shelf / clarify / save_class from buttons, clear patterns, or one Haiku intent call. A topic turn matches up to 4 standards (`standards_match.match_topic` with the class grade, subject, state and the teacher's frameworks) and shows up to 3 Worksheet Library sheets for those codes (Preview / Use, best code first), plus "Make a fresh worksheet" and the other formats. Nothing is generated until asked, except when the shelf is empty and the teacher asked for a sheet in so many words
- Make goes through the existing durable generation (`routers/assignments.enqueue_generation`, now shared with `POST /assignments/generate`); the Inngest steps write `assignments.stage` (brief / writing / checking / rendering, NULL when done) and the page polls every 2 s to show the stage, not a spinner. Edits on a finished sheet go through the Phase 1 refine; shelf "Use" copies the sheet as an assignment
- Class-less teachers: `/create` is a class-optional route (sidebar shown, no bounce to `/environments`, no "create your first class" banner); the first reply asks grade and subject and offers "Save grade N subject as a class" (creates the class and makes it active)
- `create_threads` table + alembic 0010 (messages, derived context, artifact ids); `GET /create/threads`, `GET/DELETE /create/threads/{id}`, `POST /create/threads/{id}/send` (file a sheet under a class and a day), `GET /create/stages`
- Fixed in passing: `standards_match` filtered `subject ILIKE '%Mathematics%'` against a table whose values are Math / ELA / Science / Social Studies, so any class or work order with a long subject name got no codes (Print & Go, the Curriculum Agent); `standards_subject()` maps to the table's vocabulary. `GET /assignments/{id}` returns `stage`
- Tests: `tests/test_chat_first_phase2.py` (20, incl. a live topic turn through the API)

## Phase 32 — Chat-first Phase 1: refine by message (2026-11-07)
- `POST /assignments/{id}/refine {message, target_template?, accommodation_profile?, question_count?}` patches the stored `content_json` and re-renders it as a NEW row (`source_assignment_id` = the original, `version` + 1). The original is never touched and nothing is regenerated (`tools/assignment_refiner.py`)
- Haiku 5.5 edits by default; Sonnet when the request adds questions with visuals, rewrites everything, touches more than a third of the items, or on the one retry (`ANTHROPIC_REFINE_MODEL` / `ANTHROPIC_REFINE_ESCALATION_MODEL`)
- Deterministic post-checks, no LLM: numbering, question count, visual types, difficulty labels, bracketed image text, implied visuals on changed items, and a copy-through rule that restores every untouched question byte for byte from the original (the model's copy is not trusted; in the live run Haiku added an empty `solution_work` to a question nobody asked about)
- Haiku checks only the answers that changed; a wrong answer fails the refine. One retry with the failed checks in the prompt, then `applied: false` with a note and the sheet unchanged
- Intents v1: easier/harder for named or all items, add/remove/replace/reword, change the count, word bank / worked example / self-check, a named context, Spanish, ELL / IEP / 504 / gifted versions (accommodation profiles through the new `accommodation_engine.modification_instructions`), template switch worksheet ↔ exit ticket ↔ quiz ↔ task cards ↔ homework packet ↔ study guide (exit ticket trims to 5, packet extends to 20)
- Answer key rebuilt deterministically (carried for untouched items, rewritten for changed ones, total recomputed); both views re-rendered through the Python templates (`assignment_crew.render_python_view`, now shared with the crew's format step)
- `_store_assignment` takes `version`, `source_assignment_id`, `pack_id`; a refine in a plan replaces the plan's material like a revision does
- Detail page: "Refine this sheet" panel (one-tap chips + free text) that lands on the new version with its summary; "Refined from the previous version" link
- Tests: `tests/test_chat_first_phase1.py` (20, including a live API round trip: Haiku edit + key check in about 7 s for about $0.0014)

## Phase 31 — Chat-first Phase 0: re-renderable, printable artifacts (2026-11-07)
- `assignments` keeps the whole Content Agent JSON (`content_json`), the submitted work order (`work_order`), the pedagogy `pack_id`, the `renderer` used and a `version` (alembic 0009 + init.sql)
- Fixed the dropped topic: `WorkOrder` accepts `topic` / `original_prompt` (and folds Print & Go's `topic_hint`), so generation is about what the teacher typed
- `WORKSHEET_RENDERER` defaults to the deterministic Python templates; the worksheet template now carries the shelf's Retro Earth look (title band, name bar, coral question circles); `retro_earth` is the default theme
- `GET /assignments/{id}/pdf?variant=student|teacher` renders a real PDF with Playwright, cached per version in the generated bucket, served by presigned URL; `GET /assignments/{id}/preview` returns the stored HTML
- Assignment detail page previews the stored copy (student / with key), prints, and downloads PDF or HTML
- `llm_usage` table + `tools/llm_usage.py`: one row per Claude call (tokens, cache hits, cost, latency) written by the shared client; prompt caching on the Content Agent's static rules and the Pedagogy Director's pack
- Chat sidebar: `find_assignment` is tenant-scoped, `get_class_analytics` checks ownership, `chat_sessions` finally has DDL
- Plan: `docs/CHAT_FIRST_PLAN.md`

## Phase 16 — Local Polish (2026-04-07)
- Added demo data seed script (scripts/seed_demo_data.py)
- Added critical path test suite (tests/test_critical_paths.py)
- Created project documentation (ARCHITECTURE.md, DEVELOPMENT.md, PRE_AWS_CHECKLIST.md)
- Fixed CORS for tablet Safari
- Added tablet responsive breakpoints

## Phase 15 — Stripe Billing + Credit System (2026-04-07)
- Stripe SDK integration with test mode products
- 5-tier subscription system (Free/Basic/Plus/Premium/Max)
- Atomic credit charging with race condition prevention
- Stripe webhook handler for subscription lifecycle
- Credit packs (50/150/500/1500) via Stripe checkout
- Teacher billing dashboard with credit tracking

## Phase 14.5 — Full Super Admin Dashboard (2026-04-07)
- Content moderation queue
- Support ticket system
- Feature flags (9 seeded)
- Announcements system
- Billing placeholder views

## Phase 14 — Chat Sidebar + Onboarding + Sharing (2026-04-07)
- AI chat assistant with function calling
- Teacher onboarding wizard
- Assignment sharing with remix system
- Community page

## Phase 13 — Assignment Manager (2026-04-07)
- By Class / By Week views
- Unified grading inbox
- Quick actions (duplicate, reschedule, archive)
- Class management page

## Phase 12 — Design Studio (2026-04-07)
- Drag-and-drop template builder
- AI Fill engine (Claude fills canvas components)
- 19 design components
- Custom template CRUD

## Phase 11.5 — Lulings (2026-04-07)
- 50 custom Flux-generated avatars
- 6 character categories
- LulingSelector component
- Replicate integration

## Phase 11 — Live Game Mode (2026-04-07)
- 8 game shells (Classic Quiz, Speed Race, etc.)
- WebSocket game server
- Redis session management
- Game PIN system with student join flow

## Phase 10 — Interactive Assessment (2026-04-06)
- 15 React activity templates
- Self-contained HTML activities on MinIO
- Student access via codes (no auth)
- Submission tracking

## Phase 9.1 — TTS Provider Refactor (2026-04-06)
- AWS Polly as default (cheaper)
- ElevenLabs as premium tier
- Provider-aware caching

## Phase 9 — Video Pipeline (2026-04-06)
- ElevenLabs TTS + voice cloning
- Slide renderer (1920x1080 Pillow)
- ffmpeg video assembly
- 4 preset voices + custom

## Phase 8 — Analytics Crew (2026-04-06)
- Class/student analytics
- Standards heatmap
- AI-generated insights
- Adaptive planner feedback loop

## Phase 7 — Scan & Grade Crew (2026-04-06)
- Claude vision OCR
- 5 grading methods (auto, scan, upload, manual, digital)
- Handwriting confidence scoring
- Student mastery tracking

## Phase 6.5 — MVP Super Admin (2026-04-06)
- Admin authentication + audit log
- Teacher management + impersonation
- System health + cost tracking

## Phase 6 — Google Classroom Integration (2026-04-06)
- OAuth 2.0 with encrypted token storage
- Classroom API (courses, push assignments)
- Gemini Slides + Google Forms
- Calendar sync

## Phase 5 — Accommodation System (2026-04-06)
- IEP/504/ELL/Gifted profiles
- Same-template dignity principle
- 5 default profiles

## Phase 4 — Lesson Plan + Weekly Planner (2026-04-06)
- Planner agent with curriculum calendar awareness
- Subject-aware template selection
- Accept/Modify/Start Over workflow

## Phase 3c — Design Themes (2026-04-06)
- 22 templates total
- 4 design themes via CSS variables
- Theme switching

## Phase 3b — Puzzle Generators + Generation History (2026-04-06)
- 5 puzzle generators (word search, crossword, etc.)
- No-repeat system with fingerprinting

## Phase 3a — Template Library v1 (2026-04-06)
- 10 professional templates
- Template renderer engine

## Phase 2d — Dashboard MVP (2026-04-04)
- Next.js 14 with Tailwind CSS
- 5 pages (home, new assignment, list, detail, library)

## Phase 2c — Assignment Generation Crew (2026-04-04)
- 5-agent chain (Curriculum → Content → Rubric → QA → Format)
- QA rejection loop with retries

## Phase 2b — Curriculum Dual Pipeline (2026-04-04)
- Claude Haiku pacing extraction
- Calendar + RAG KB dual feed

## Phase 2a — RAG Knowledge Base (2026-04-04)
- Bedrock Titan V2 embedding
- Document ingestion (PDF, DOCX, URL)
- pgvector cosine similarity search

## Phase 1b — Standards System (2026-04-04)
- Common Standards Project API integration
- Three-tier priority (Custom > State > National)
- Ohio + Common Core loaded

## Phase 1a — Development Environment (2026-04-03)
- Docker Compose with 5 services
- PostgreSQL + pgvector
- MinIO for S3
- FastAPI skeleton with 39 stubbed routes
