import assert from 'node:assert/strict';
import test from 'node:test';
import {
  NOT_LULIA, PAGE_KINDS, canGrade, fileLine, gradeBlock, headline, kindSheets, pagesWords, papersToGrade, readingLine, scanTip,
  sheetGroups, showNotLulia, startingClass, startingKind, uncodedLine, whyNotYet,
} from '../src/lib/scanCheck.mjs';

const sheet = (more) => ({ assignment_id: 'a', title: 'Fractions', pages: 4, papers: 20, complete: 20, missing_from_all: [], classes: ['5 Math'], ...more });
const check = (more) => ({ pages: 80, papers: 20, complete: 20, sheets: [sheet()], problems: [], sides: { offers: [], chosen: null, waiting: 0 }, ...more });

test('a complete stack says so', () => {
  assert.deepEqual(headline(check()), { tone: 'good', title: '20 papers, all 4 pages each', detail: 'Ready to grade.' });
  assert.equal(headline(check({ papers: 1, complete: 1, sheets: [sheet({ pages: 1, papers: 1 })] })).title, '1 paper, every page');
  assert.equal(canGrade(check()), true);
});

test('one side of a class set asks for the other side', () => {
  const half = check({ pages: 40, complete: 0, sheets: [sheet({ complete: 0, missing_from_all: [2, 4] })] });
  const line = headline(half);
  assert.equal(line.tone, 'wait');
  assert.equal(line.title, '20 papers found, but pages 2 and 4 are not in these files');
  assert.match(line.detail, /other side/);
  assert.equal(canGrade(half), true);            // the teacher may still grade what is here
});

test('one side with some papers lying face down still asks for the other side', () => {
  const mixed = check({ pages: 40, complete: 0, sheets: [sheet({ complete: 0, missing_from_all: [2], missing_per_paper: 'mixed' })] });
  assert.equal(headline(mixed).title, '20 papers found, and every one is missing pages');
  assert.match(headline(mixed).detail, /other side/);
});

test('a few missing pages are counted', () => {
  const some = check({ complete: 19 });
  assert.equal(headline(some).title, '19 of 20 papers are complete');
  assert.match(headline(some).detail, /1 paper is missing a page/);
});

test('nothing matched says why, and cannot be graded', () => {
  const none = check({ papers: 0, complete: 0, sheets: [], problems: [{ note: 'There is no Lulia code on this page.', count: 80 }] });
  assert.equal(headline(none).tone, 'bad');
  assert.equal(headline(none).detail, 'There is no Lulia code on this page.');
  assert.equal(canGrade(none), false);
});

test('copies with no names wait for one answer', () => {
  const asks = check({ sides: { offers: ['reverse', 'same'], chosen: null, waiting: 40 } });
  assert.equal(headline(asks).tone, 'wait');
  assert.equal(canGrade(asks), false);
  assert.equal(canGrade(check({ error: 'Try again.' })), false);
  assert.equal(canGrade(null), false);
});

test('one sheet of several can be graded alone', () => {
  const two = check({ papers: 21, sheets: [sheet(), sheet({ assignment_id: 'b', papers: 1 })] });
  assert.equal(papersToGrade(two, ''), 21);
  assert.equal(papersToGrade(two, 'b'), 1);
  assert.equal(canGrade(two, 'gone'), false);
});

test('a file says what is in it', () => {
  assert.equal(fileLine({ pages: 40, read: 40, blank: 0 }), '40 pages · every code read');
  assert.equal(fileLine({ pages: 40, read: 36, blank: 2 }), '40 pages · 2 blank · 2 with no code');
  assert.equal(fileLine({ pages: 0, read: 0, blank: 0, error: 'x' }), 'Could not be opened');
  assert.match(fileLine({ pages: 40, read: 40, blank: 0, duplicate: true }), /same file/);
  assert.equal(pagesWords([3]), 'page 3');
  assert.equal(pagesWords([1, 2, 4]), 'pages 1, 2 and 4');
});

test('a black-and-white scan gets a tip for next time, and grading is not held up', () => {
  const file = (more) => ({ pages: 40, read: 40, blank: 0, ...more });
  assert.equal(scanTip(check({ files: [file(), file()] })), null);
  assert.match(scanTip(check({ files: [file({ black_white: true }), file({ black_white: true })] })), /^These files were scanned in black and white.*grayscale at 300 dpi/);
  assert.match(scanTip(check({ files: [file({ black_white: true }), file()] })), /^Some of these files/);
  assert.match(scanTip(check({ files: [file({ low_dpi: true })] })), /^This file was scanned at a low resolution/);
  assert.equal(scanTip(check({ files: [file({ black_white: true, duplicate: true })] })), null);
  assert.equal(fileLine(file({ black_white: true })), '40 pages · every code read · black and white');
  assert.equal(canGrade(check({ files: [file({ black_white: true })] })), true);
});

// Pages with no Lulia code (Phase 181).
const uncoded = (more) => ({ pages: 6, placed: 0, papers: 0, error: null, chosen: null, ...more });
const chosen = { assignment_id: 'q', title: 'Simple solutions quiz', class_id: 'c5', class_name: '5th Grade Science' };

test('pages with no code ask what they are, and cannot be graded yet', () => {
  const loose = check({ pages: 6, papers: 0, complete: 0, sheets: [], uncoded: uncoded() });
  const line = headline(loose);
  assert.equal(line.tone, 'wait');
  assert.equal(line.title, '6 pages with no Lulia code');
  assert.match(line.detail, /Say what they are/);
  assert.equal(line.card, true);               // the card asks it, so the page shows the card alone
  assert.equal(canGrade(loose), false);
  assert.equal(uncodedLine(uncoded()).title, '6 pages have no Lulia code');
  assert.match(uncodedLine(uncoded()).detail, /whose each paper is/);
  assert.equal(uncodedLine(uncoded({ pages: 1 })).title, '1 page has no Lulia code');
  assert.equal(uncodedLine(uncoded({ pages: 0 })), null);
  assert.equal(uncodedLine(null), null);
});

test('pages lined up with the chosen sheet are papers to grade, and the rest are counted', () => {
  const all = uncoded({ placed: 6, papers: 3, chosen });
  assert.equal(uncodedLine(all).detail, 'Every page lined up with “Simple solutions quiz” for 5th Grade Science, 3 papers.');
  assert.match(uncodedLine(uncoded({ placed: 6, papers: 3, earlier: 1, chosen })).detail,
    /3 papers\. 1 paper was printed before the sheet was changed, so it is marked against the version on it\.$/);
  const some = uncoded({ placed: 4, papers: 2, chosen });
  assert.equal(uncodedLine(some).detail, '4 of 6 pages lined up with “Simple solutions quiz” for 5th Grade Science, 2 papers. The others are listed below with why.');
  const stack = check({ pages: 6, papers: 3, complete: 3, sheets: [sheet({ title: 'Simple solutions quiz', pages: 2, papers: 3 })], uncoded: all });
  assert.equal(headline(stack).tone, 'good');
  assert.equal(canGrade(stack), true);
  assert.equal(fileLine({ pages: 6, read: 6, blank: 0, lined: 6 }), '6 pages · 6 lined up with the sheet');
  assert.equal(fileLine({ pages: 6, read: 4, blank: 0, lined: 4 }), '6 pages · 4 lined up with the sheet · 2 not read');
});

test('a sheet that could not be opened says so', () => {
  const broken = uncoded({ chosen, error: 'This sheet’s pages could not be read. Upload it again.' });
  assert.equal(uncodedLine(broken).detail, 'This sheet’s pages could not be read. Upload it again.');
  const line = headline(check({ pages: 6, papers: 0, complete: 0, sheets: [], uncoded: broken }));
  assert.equal(line.tone, 'bad');
  assert.equal(line.title, 'This sheet’s pages could not be read. Upload it again.');
});

// A worksheet Lulia did not make, and names read from the paper (Phase 189).
test('the card says who finds the student: Lulia where names are read, else the teacher', () => {
  assert.match(uncodedLine(uncoded()).detail, /^Lulia can grade them whether or not it made the sheet\. Say what they are below\./);
  // A teacher scanned papers to have them graded: the card never asks them to "make" a sheet.
  assert.doesNotMatch(uncodedLine(uncoded()).detail, /make the sheet|make a sheet/i);
  assert.match(uncodedLine(uncoded()).detail, /then you say whose each paper is\.$/);
  const reads = uncodedLine(uncoded({ reads_names: true })).detail;
  assert.match(reads, /reads the name on each paper to find the student, asking you about any it is not sure of\.$/);
  assert.doesNotMatch(reads, /you say whose/);
  const lined = uncoded({ placed: 6, papers: 3, chosen });
  assert.doesNotMatch(uncodedLine(lined).detail, /reads the name/);
  assert.match(uncodedLine({ ...lined, reads_names: true }).detail,
    /3 papers\. When they are graded, Lulia reads the name on each paper and asks you about any it is not sure of\.$/);
});

test('a sheet made from the stack waits for its key and its name box before any page is read', () => {
  const made = uncoded({ chosen: { ...chosen, own: true, made: true, setup: 'Show Lulia every place students write their name.' } });
  const line = uncodedLine(made);
  assert.equal(line.setup, true);
  assert.equal(line.detail, 'Step 2 of 3. Lulia took the blank “Simple solutions quiz” from your copies, with nobody’s writing on it, and wrote an answer key. Before any page is read, check its answer key and show where students write their name.');
  const own = uncodedLine(uncoded({ chosen: { ...chosen, own: true, setup: 'Check the answer key.' } }));
  assert.match(own.detail, /^“Simple solutions quiz” is your own worksheet\. Before any page is read/);
  const stack = check({ pages: 6, papers: 0, complete: 0, sheets: [], uncoded: made });
  assert.deepEqual([headline(stack).tone, headline(stack).card], ['wait', true]);
  assert.match(headline(stack).detail, /answer key.*write their name/);
  assert.equal(canGrade(stack), false);
  // Once the teacher has looked, the same sheet is a sheet like any other.
  const ready = uncoded({ placed: 6, papers: 3, chosen: { ...chosen, own: true, made: true, setup: null } });
  assert.equal(uncodedLine(ready).setup, undefined);
  assert.match(uncodedLine(ready).detail, /^Every page lined up with/);
  // ... and the card says the last step is the Grade button, which only a worksheet taken from the stack needs told.
  assert.match(uncodedLine(ready).detail, /3 papers\. Step 3 of 3: press Grade below\.$/);
  assert.doesNotMatch(uncodedLine(uncoded({ placed: 6, papers: 3, chosen })).detail, /Step 3/);
});

// "What are these pages?": the card asks what a teacher knows, and a grey button says why (2026-12-08; Brian saw two
// grey buttons and one called "Make the sheet from these pages", and asked why grading his quiz was not working).
test('the question has two answers, and opens on one only when it must', () => {
  assert.deepEqual(Object.keys(PAGE_KINDS), ['lulia', 'other']);
  assert.equal(PAGE_KINDS.other[0], 'Not a Lulia sheet');
  const lulia = { assignment_id: 'w', title: 'Warm-up', ready: true };
  const own = { assignment_id: 'q', title: 'Quiz 6', own: true, ready: true };
  assert.equal(startingKind({ sheets: null }), '');                       // still loading
  assert.equal(startingKind({ sheets: [lulia, own] }), '');                // the teacher says
  assert.equal(startingKind({ sheets: [own] }), 'other');                  // nothing made in Lulia to pick
  assert.equal(startingKind({ sheets: [] }), 'other');
  assert.equal(startingKind({ chosen, sheets: [lulia] }), 'lulia');        // changing a choice opens on it
  assert.equal(startingKind({ chosen: { ...chosen, own: true }, sheets: [lulia] }), 'other');
  assert.equal(startingKind({ chosen: { ...chosen, made: true }, sheets: [lulia] }), 'other');
  assert.deepEqual(kindSheets([lulia, own], 'lulia'), [lulia]);
  assert.deepEqual(kindSheets([lulia, own], 'other'), [own]);
  assert.deepEqual(kindSheets(null, 'other'), []);
});

// A teacher who already knows the stack is not Lulia sheets says so, and Lulia does not hunt for its codes
// (2026-12-08; Brian, watching "Reading the codes" on a publisher's quiz).
test('saying the stack is not Lulia sheets answers the card, and the tick shows where it can matter', () => {
  const lulia = { assignment_id: 'w', title: 'Warm-up', ready: true };
  // The card opens on Not a Lulia sheet, even for a teacher with Lulia sheets and before the list has loaded.
  assert.equal(startingKind({ sheets: [lulia], said: true }), 'other');
  assert.equal(startingKind({ sheets: null, said: true }), 'other');
  assert.equal(startingKind({ sheets: [lulia], said: false }), '');
  assert.equal(startingKind({ chosen, sheets: [lulia], said: true }), 'lulia');     // a sheet chosen since wins
  // The tick: before any file, while a file is sent or the codes are read, and whenever it is on.
  assert.equal(showNotLulia({ said: false, files: 0, sending: '', codeReading: false }), true);
  assert.equal(showNotLulia({ said: false, files: 1, sending: 'Sending quiz.pdf', codeReading: false }), true);
  assert.equal(showNotLulia({ said: false, files: 1, sending: '', codeReading: true }), true);
  assert.equal(showNotLulia({ said: true, files: 1, sending: '', codeReading: false }), true);
  // Once a stack has been read in full with nothing said, the card's own question asks it.
  assert.equal(showNotLulia({ said: false, files: 1, sending: '', codeReading: false }), false);
  assert.equal(NOT_LULIA.label, 'These are not Lulia sheets');
  assert.match(NOT_LULIA.about, /skips the search for its codes/);
});

test('the line beside the spinner says what Lulia is doing', () => {
  assert.equal(readingLine({ lining: false, said: false }), 'Reading the codes.');
  assert.match(readingLine({ lining: false, said: true }), /^Counting the pages. Lulia is not searching them for its codes/);
  // Lining pages up with a chosen sheet is said whatever the teacher said about codes.
  assert.equal(readingLine({ lining: true, said: true }), 'Reading the codes, and lining up the pages with no code.');
});

test('the main button says why it cannot be pressed yet', () => {
  const two = [{ class_id: 'c5' }, { class_id: 'c6' }];
  const one = [{ class_id: 'c5' }];
  assert.equal(whyNotYet({ kind: '', classes: two }), 'Say what these pages are first.');
  assert.equal(whyNotYet({ kind: 'lulia', sheetId: '', classId: 'c5', classes: two }), 'Choose the sheet first.');
  assert.equal(whyNotYet({ kind: 'lulia', sheetId: 'w', sheet: { ready: true }, classId: '', classes: two }), 'Choose the class first.');
  assert.equal(whyNotYet({ kind: 'lulia', sheetId: 'w', sheet: { ready: true }, classId: 'c5', classes: two }), null);
  const twoUp = 'This sheet prints two to a page without codes, so one page holds two students.';
  assert.equal(whyNotYet({ kind: 'lulia', sheetId: 'w', sheet: { ready: false, reason: twoUp }, classId: 'c5', classes: two }), twoUp);
  // A worksheet Lulia has not seen needs only the class, and with one class not even that.
  assert.equal(whyNotYet({ kind: 'other', sheetId: '', classId: '', classes: two }), 'Choose the class first.');
  assert.equal(whyNotYet({ kind: 'other', sheetId: '', classId: '', classes: one }), null);
  assert.equal(whyNotYet({ kind: 'other', sheetId: '', classId: 'c6', classes: two }), null);
  assert.equal(whyNotYet({ kind: 'other', sheetId: 'q', sheet: { ready: true }, classId: '', classes: one }), 'Choose the class first.');
  assert.match(whyNotYet({ kind: 'other', sheetId: '', classId: '', classes: [] }), /^You have no class in Lulia yet\./);
});

test('a grey Grade button says why, unless the page already has', () => {
  const loose = check({ pages: 6, papers: 0, complete: 0, sheets: [], uncoded: uncoded() });
  assert.equal(gradeBlock(loose), 'Nothing to grade yet. Start with the pages with no code, above.');
  const setup = check({ pages: 6, papers: 0, complete: 0, sheets: [], uncoded: uncoded({ chosen: { ...chosen, own: true, made: true, setup: 'Check the answer key.' } }) });
  assert.equal(gradeBlock(setup), 'Nothing to grade yet. Check the answer key and the name first, above.');
  assert.equal(gradeBlock(check({ sides: { offers: ['reverse'], chosen: null, waiting: 20 } })), 'Answer the question above first.');
  assert.equal(gradeBlock(check()), null);                                  // it can be pressed
  assert.equal(gradeBlock(null), null);
  assert.equal(gradeBlock(check({ error: 'These files could not be read.' })), null);     // the headline says it
  assert.equal(gradeBlock(check({ pages: 4, papers: 0, complete: 0, sheets: [] })), null);  // so does "None of these pages…"
  // Coded papers beside the loose pages can be graded now, so the button is not grey.
  assert.equal(gradeBlock(check({ uncoded: uncoded() })), null);
});

test('a stack that could not be made into a sheet says why, and the card still asks', () => {
  const why = 'Lulia needs at least 6 copies of each page to make the worksheet from them.';
  const failed = uncoded({ error: why });
  assert.equal(uncodedLine(failed).detail, why);
  assert.equal(uncodedLine(failed).failed, true);            // shown as what went wrong, not as grey small print
  assert.equal(uncodedLine(uncoded()).failed, undefined);
  const line = headline(check({ pages: 6, papers: 0, complete: 0, sheets: [], uncoded: failed }));
  assert.deepEqual([line.tone, line.card], ['wait', true]);       // the card shows why, with the choices under it
});

test('the sheet picker puts the class first, and the class follows the sheet', () => {
  const sheets = [
    { assignment_id: 'a', title: 'A', in_class: true }, { assignment_id: 'b', title: 'B', in_class: false },
  ];
  assert.deepEqual(sheetGroups(sheets).map((g) => [g.label, g.sheets.map((s) => s.assignment_id)]), [['This class', ['a']], ['Other sheets', ['b']]]);
  assert.deepEqual(sheetGroups([sheets[1]]).map((g) => g.label), ['Your sheets']);
  assert.deepEqual(sheetGroups([]), []);
  const classes = [{ class_id: 'c5' }, { class_id: 'c6' }];
  assert.equal(startingClass({ chosen, sheet: { class_id: 'c6' }, openClassId: 'c6', classes }), 'c5');
  assert.equal(startingClass({ sheet: { class_id: 'c6' }, openClassId: 'c5', classes }), 'c6');
  assert.equal(startingClass({ sheet: { class_id: null }, openClassId: 'c5', classes }), 'c5');
  assert.equal(startingClass({ sheet: { class_id: 'gone' }, openClassId: null, classes }), '');
  assert.equal(startingClass({ classes: [{ class_id: 'only' }] }), 'only');
});
