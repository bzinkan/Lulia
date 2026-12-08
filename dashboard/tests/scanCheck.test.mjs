import assert from 'node:assert/strict';
import test from 'node:test';
import {
  canGrade, fileLine, headline, pagesWords, papersToGrade, scanTip, sheetGroups, startingClass, uncodedLine,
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

test('pages with no code ask which sheet they are, and cannot be graded yet', () => {
  const loose = check({ pages: 6, papers: 0, complete: 0, sheets: [], uncoded: uncoded() });
  const line = headline(loose);
  assert.equal(line.tone, 'wait');
  assert.equal(line.title, '6 pages with no Lulia code');
  assert.match(line.detail, /which sheet/);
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
  assert.match(uncodedLine(uncoded()).detail, /have Lulia make the sheet from these pages/);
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
  assert.equal(line.detail, 'Lulia made “Simple solutions quiz” from these pages, with nobody’s writing on it. Before any page is read, check its answer key and show where students write their name.');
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
});

test('a stack that could not be made into a sheet says why, and the card still asks', () => {
  const why = 'Lulia needs at least 6 copies of each page to make the worksheet from them.';
  const failed = uncoded({ error: why });
  assert.equal(uncodedLine(failed).detail, why);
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
