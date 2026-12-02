import assert from 'node:assert/strict';
import test from 'node:test';
import { canGrade, fileLine, headline, pagesWords, papersToGrade, scanTip } from '../src/lib/scanCheck.mjs';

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
