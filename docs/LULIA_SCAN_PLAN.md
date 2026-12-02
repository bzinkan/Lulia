# Lulia Scan: a cheaper duplex worksheet grader

> **Direction changed on 2026-11-21 (Brian).** The pilot uses a retail document scanner, not a custom machine.
> The software below (Stage 1) is the product; the machine (stages 2 to 5, "The machine", the parts estimate)
> is shelved and kept here as a record. Do not buy parts or start a `lulia-scan` hardware repo. The route now
> is in "The retail-scanner route" at the end of this file.

## Context

Brian has a build guide for a general worksheet grader (R5): a 30-sheet feeder, two cameras, a seven-tray
sorting tower, a Pi 5 and an Arduino Mega, $975-$1,950 in parts and about 40 inches tall. He wants a cheaper
machine that only has to work with Lulia: two cameras (front and back), a code on each sheet that says which
assignment and which student, and the Lulia app as the only screen. His choices on 2026-11-21: auto-feed a
stack of 30, no physical sorting, student identified either by a personal printed copy or by number bubbles
on a photocopied master, and the goal is a product Lulia sells.

## Feedback (read this first)

1. **The code on the sheet is what makes it cheap.** R5 needs trays because it does not know what a sheet
   is. A Lulia sheet says so itself, so the tower, six gates, two of four motors, 13 of 16 sensors and the
   Mega all go. Parts fall from $975-$1,950 to about **$190-$230** for a prototype.
2. **Most of the value is software, and it works without the machine.** Today Lulia prints nothing that
   identifies a sheet, has no roster table, grades one image at a time, and the teacher pastes an assignment
   id into a box. Codes + roster + batch grading are needed by any scanner, and once they exist a school
   copier's "scan stack to PDF" or a phone already grades a class set. So software is built first.
3. **The feeder is the risk, not the cameras.** Pulling exactly one sheet from a stack of handled, curled,
   stapled-then-unstapled classroom paper is the hard part of every scanner. A $200 retail duplex scanner
   does it well. A Lulia machine has to earn its place against "use the copier" on measured misfeeds, so
   there is a go / no-go gate before any money goes into selling it.
4. **Selling hardware is a different business.** FCC testing, a listed power supply, pinch-point guards,
   returns and support. The plan keeps that decision for the end, after a classroom pilot, and keeps the
   design sellable (low voltage only, pre-certified radio module, no exposed moving parts).
5. **One real gap this fixes:** today the whole page, handwritten name included, goes to the vision model.
   With alignment marks the name bar can be blanked in code before any model sees the page.

## The machine

**Paper path (side view):** inclined about 55 degrees, short edge first, straight through.

```
 hopper (30 sheets) -> pickup roller + separator pad -> double-feed check
   -> capture bay (sheet stops against the stationary exit nip)
        camera A looks at the front (open side, no glass, no glare)
        camera B looks at the back through a clear polycarbonate bed
   -> exit nip releases -> one output tray
```

- **Size:** about 12 W x 16 D x 20 H inches (R5: 42 x 16 x 40).
- **Cameras:** two fixed-focus USB camera modules, about 80 degree lens, 7 inches from the sheet. 8 MP for
  the prototype; test 5 MP too (the vision model downsizes pages anyway).
- **Light:** two LED strips per side behind diffusers at steep angles, matte black interior, fixed exposure.
- **Motion:** two small gearmotors (pickup, exit nip) on one DRV8833 driver. The stopped exit nip is the
  gate, so no servo.
- **Sensors:** hopper-has-paper, sheet-at-stop, exit-clear, and an IR light-through-paper pair for double
  feeds (two sheets pass less light; calibrated on the first sheet). Software adds two more double-feed
  checks: front and back codes must agree, and the sheet count must match the class set.
- **Brain:** Raspberry Pi Zero 2 W driving motors and sensors from its own pins. No Arduino. It reads the
  codes locally (fast feedback, works if Wi-Fi drops) and uploads page images to Lulia.
- **Power:** one listed 12 V 2 A brick; 5 V buck for the Pi. Nothing above 12 V inside.
- **Speed target:** about 4 seconds a sheet, 30 sheets in 2 minutes.
- **No screen, one button, one light.** Everything else is the Lulia app (web now, phone app later).

**Prototype parts estimate:** cameras $50-70, Pi Zero 2 W + card + hub $30, motors + driver $20, rollers,
shafts, bearings, separator pad $25, sensors $10, lights $10, power $15, polycarbonate, PETG, fasteners $35.
Total about $190-$230.

## The sheet

- **Code on every printed page face:** a small QR code plus three corner marks, stamped onto the finished
  PDF with PyMuPDF (already in the api image) so no template layout changes and it lands on every page.
  Payload is an opaque token (`LL2.<code>.<page>.<pages>`; `LL1` before Phase 133), never a name. A blank back has no code and is
  dropped.
- **Personal copies:** "Print class set" makes one PDF with a copy per student, each with its own code and
  the student's name printed beside it in ordinary text (drawn by code, never sent to a model).
- **Master copy:** one code for the assignment plus a two-digit class-number bubble grid in the stamped
  strip, read by code at known positions. A pilot can run on class numbers alone, with no student names.
- **Reserve space:** a fixed-height scan strip at the top of page 1 when "scan codes" is on, so the stamp
  never covers content.

## Software in the Lulia repo

New:
- `students` table (class_id, class_number, display_name optional) and a small roster editor. None exists
  today (`submissions.student_id` has no foreign key).
- `sheet_codes` table (code, assignment_id, version, variant, student_id nullable) and `tools/sheet_codes.py`
  (issue codes, build the QR with `segno`, stamp a PDF).
- `scan_batches` + `scan_pages` tables and `routers/scan_batches.py`: create batch, presigned uploads
  (`storage.presigned_put` exists and is unused), complete, status.
- `scan_devices` table and pairing: the app shows a 6-digit code, the machine trades it for a token that can
  only upload to that teacher's batches. `require_teacher` stays as is for people.
- `tools/scan_ingest.py` (worker job): split PDFs, decode codes (`zxing-cpp`), straighten by the corner
  marks, blank the name bar, read number bubbles, group pages by student, queue grading.

Changed:
- `tools/assignment_pdf.py` (`ensure_pdf`): `coded` and `class_set` variants, cached like the others.
- `crews/grading_crew.py` (`grade_scan_submission`) and `tools/ocr_processor.py`
  (`process_image_with_vision`): accept several pages, correct media type, pass `student_id` so mastery
  updates. `tools/answer_matcher.py`: honour the key's `points` and `acceptable_alternatives`.
- `dashboard/src/app/grading/scan/page.jsx` and `/grades`: "Scan a stack" panel with pick assignment, live
  count ("22 of 26 read"), who is missing, what needs review, machine status (empty, jam, double feed).
  It also takes a copier PDF or phone photos, so it is useful before the machine exists.

Separate repo `lulia-scan` (not in the app repo): CAD and print files, parts list, Pi service
(state machine FEED -> HELD -> CAPTURE x2 -> CHECK -> RELEASE -> upload, fault handling, pairing).

## Stages and gates

| Stage | What | Cost | Gate to pass |
|---|---|---|---|
| 0 | Stamp codes on stored sheets, print, photocopy, scan on the school copier | $0 | 100% of codes read from 60 pages, including copies of copies |
| 1 | Roster, codes, class-set PDF, batch ingest, multi-page grading, Scan a stack panel | $0 | A copier PDF of a class set grades itself; tests pass |
| 2 | Hand-fed capture rig: two cameras, lights, calibration | about $90 | Grades match copier scans on the same 60 sheets |
| 3 | Feeder and frame on the rig | about $120 | 1,000 real sheets: under 1 misfeed per 200, no undetected double |
| 4 | Two weeks in Brian's classroom | $0 | Faster than the copier route, and he keeps using it |
| 5 | Sell or not: unit cost, FCC and safety testing, support, versus recommending a retail scanner | decision | Brian decides with the numbers from 3 and 4 |

**Status (2026-11-21):** Stage 0 passed on screen (26 of 26 codes read after a simulated bad photocopy; the
real copier test is Brian's to run). Stage 1 is built as Phase 52 on branch `claude/lulia-scan-stage1`,
with one change from the list above: the scan code is the only thing stamped (no template change; the page
prints at 93%). Added after the first build: a file can go straight to storage through a signed address
(the multipart route stays for devices), a re-scan replaces the student's earlier copy and borrows a page it
lacks from it, and an exit ticket can carry a code when it prints one to a page.

## Verification

- Stage 0: script in the api container stamps three stored assignments; decode rate counted with `zxing-cpp`.
- Stage 1: `pytest tests/test_scan_batches.py` (code round trip, pairing token scope, tenant isolation, page
  grouping, name-bar blanking, bubble reading on rendered fixtures); then one end-to-end run: print a class
  set, fill in five sheets by hand, scan on the copier, upload, check grades and mastery rows.
- Stages 2-3: logged bench runs (sheet count, misfeeds, doubles caught, code read rate, seconds a sheet).

## Not in this plan

Physical sorting, a touchscreen, printing from the machine, Google Classroom roster sync (parked until AWS),
and drag-style student tasks. No student names are needed for the pilot.

## The retail-scanner route (2026-11-21)

Brian's implementation plan (a Word file of his, `Lulia_Scan_Implementation_Plan.docx`, not in the repo)
replaces the custom machine with a duplex sheet-fed scanner for the pilot. It names the Canon R10 (20-sheet
feeder), the Epson ES-400 II (50 sheets, TWAIN) and the Canon R30 as candidates; any scanner or copier that
makes a readable PDF works for the first milestone. Reason: the feeder was the risk of the custom build
(feedback 3 above), and a retail scanner already solves it.

Milestones, in his order:

| # | Build | Acceptance check | State |
|---|---|---|---|
| 1 | Coded PDF pilot: print a class set, scan real sheets | A 30-sheet batch is matched by its codes; a missing or unreadable page is flagged | Real paper and handwriting tried 2026-12-01 (Phase 133): 80 of 80 pages matched after the cut-off code was rebuilt; single-answer marks sound, two-part marks inconsistent |
| 2 | Windows uploader (pairs through `scan-devices`, sends finished PDFs to a batch) and two downloads: the original PDF, a graded PDF per student | A wrong-assignment page is held; an upload retry gives one result; both downloads open | The two checks are built (below); the helper and the downloads are not |
| 3 | Uncoded worksheets: rubric setup, packet grouping, roster suggestions, review | One-sheet duplex and multi-sheet sets grade; an unclear name stays unassigned | Not started |
| 4 | Guided two-pass scanning for one-sided scanners (pair fronts and backs, reverse order, mismatch handling) | A reversed stack and a blank back stay aligned; a missing side pauses the batch | Built in Phase 133 |
| 5 | A button in Lulia starts the scan on a verified TWAIN scanner | The batch moves from scanning to draft grades without leaving Lulia | Not started |

Built for milestone 2 on 2026-11-21: a batch opened with an `assignment_id` holds pages whose code belongs to
another sheet (`wrong_assignment`, not graded), and a file sent twice into one batch is read once (by content
hash, at ingest).

Cautions:

- **Milestone 3 is the weak one.** A handwritten name cannot go to a model (decision 10), and local software
  reads children's handwriting badly, so a name-based roster suggestion will often be wrong or empty. Divider
  cards or class-number bubbles are the dependable way to say whose packet it is. Do not promise it for the pilot.
- **File size.** 30 duplex sheets at 300 dpi grayscale may approach `MAX_FILE_BYTES` (80 MB). Measure one real
  scan before the demo.
- **There is no hosted instance.** A demo runs on Brian's machine until the AWS work is done.
- The Windows helper is a desktop program: it belongs in its own repo, like the hardware files would have.
