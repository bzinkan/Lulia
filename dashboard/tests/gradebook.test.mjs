import assert from 'node:assert/strict';
import test from 'node:test';
import {
  asideScore, cellText, columnType, copyScores, googleFileName, gradesView, isLow, markedLine, overallTone, scoreStep, teacherMarkWords,
  weakestStandards,
} from '../src/lib/gradebook.mjs';

const quiz = { key: 's:q', kind: 'sheet', category: 'quiz', possible: 20 };
const added = { key: 'c:x', kind: 'added', category: 'classwork', possible: 100 };

test('a cell shows points or a percent, and says excused or missing in words', () => {
  assert.equal(cellText({ state: 'approved', earned: 18, possible: 20 }, quiz), '18/20');
  assert.equal(cellText({ state: 'approved', earned: 18, possible: 20 }, quiz, 'percent'), '90%');
  assert.equal(cellText({ state: 'ready', earned: 7.5, possible: 20 }, quiz), '7.5/20');
  assert.equal(cellText({ state: 'typed', earned: 90 }, added), '90/100');
  assert.equal(cellText({ state: 'excused' }, quiz), 'Ex');
  assert.equal(cellText({ state: 'missing', auto: true }, quiz), 'Missing');
  assert.equal(cellText({ state: 'empty' }, quiz), '–');
  assert.equal(cellText(undefined, quiz), '–');
});

test('only counted scores can be low, and the overall has three tones', () => {
  assert.equal(isLow({ state: 'approved', earned: 13, possible: 20 }, quiz), true);
  assert.equal(isLow({ state: 'ready', earned: 1, possible: 20 }, quiz), false);
  assert.deepEqual([overallTone(95), overallTone(80), overallTone(61), overallTone(null)], ['hi', 'mid', 'lo', 'none']);
  assert.deepEqual(columnType(added), ['Typed in', '#94A3B8']);
  assert.equal(columnType({ ...added, source: { provider: 'file', site: 'i-Ready' } })[0], 'Imported');
  assert.equal(columnType(quiz)[0], 'Quiz');
});

test('copied scores follow class numbers and leave drafts and missing work empty', () => {
  const students = [
    { class_number: 3, cells: { 's:q': { state: 'excused' } } },
    { class_number: 1, cells: { 's:q': { state: 'approved', earned: 18 } } },
    { class_number: 2, cells: { 's:q': { state: 'ready', earned: 12 } } },
    { class_number: 4, cells: { 's:q': { state: 'missing' } } },
    { class_number: 5, former: true, cells: { 's:q': { state: 'approved', earned: 20 } } },
  ];
  assert.equal(copyScores(students, quiz), '18\n\nEX\n');
});

test('a student\'s weakest standards need two questions behind them', () => {
  const cells = {
    '6.RP.A.1': { total: 5, correct: 5, percent: 100, level: 'got' },
    '6.RP.A.3b': { total: 9, correct: 2, percent: 22.2, level: 'not' },
    '6.RP.A.3a': { total: 8, correct: 3, percent: 37.5, level: 'not' },
    '6.RP.A.2': { total: 1, correct: 0, percent: 0, level: 'not' },
  };
  assert.deepEqual(weakestStandards(cells).map((s) => [s.code, s.wrong, s.total]), [['6.RP.A.3b', 7, 9], ['6.RP.A.3a', 5, 8]]);
});

test('a cell the teacher decided says so, and names the paper it set aside (Phase 149)', () => {
  const sheet = { key: 's:a', kind: 'sheet', category: 'classwork', possible: 18 };
  const aside = { submission_id: 'p', earned: 0, possible: 18 };
  assert.equal(teacherMarkWords({ state: 'missing', auto: true }, sheet), 'Not in the scanned stack.');
  assert.equal(teacherMarkWords({ state: 'missing', auto: false }, sheet), 'You marked it missing.');
  assert.equal(teacherMarkWords({ state: 'missing', auto: false, set_aside: aside }, sheet),
    'You marked it missing, so the paper Lulia graded (0/18) is set aside and does not count.');
  assert.equal(teacherMarkWords({ state: 'typed', earned: 15 }, sheet), 'You typed this score.');
  assert.equal(teacherMarkWords({ state: 'typed', earned: 15, set_aside: { ...aside, earned: 11 } }, sheet),
    'You typed this score. It counts in place of the paper Lulia graded (11/18).');
  assert.equal(teacherMarkWords({ state: 'approved', earned: 11 }, sheet), null);
  assert.equal(asideScore({ set_aside: { earned: 8.5, possible: null } }, { possible: 19 }), '8.5/19');
  assert.equal(asideScore({ set_aside: { earned: null } }, sheet), '');
  assert.equal(asideScore({ state: 'typed' }, sheet), '');
});

test("a student's own Google file is named by its kind, and a Classroom sheet is not a scanned stack (Phase 149)", () => {
  assert.equal(googleFileName('https://docs.google.com/presentation/d/abc/edit'), 'slides');
  assert.equal(googleFileName('https://docs.google.com/document/d/abc/edit'), 'doc');
  assert.equal(googleFileName('https://docs.google.com/spreadsheets/d/abc/edit'), 'sheet');
  assert.equal(googleFileName('https://docs.google.com/forms/d/abc/viewform'), 'form');
  assert.equal(googleFileName('https://drive.google.com/file/d/abc/view'), 'file');
  assert.equal(googleFileName(null), 'file');
  assert.equal(teacherMarkWords({ state: 'missing', auto: true }, { classroom: true }), 'Not turned in on Classroom.');
});

test('Missing, Excuse and Clear close the box and say what was kept', () => {
  const ava = { name: 'Ava' };
  assert.equal(markedLine('missing', ava, { ...quiz, title: 'Ratios Quiz' }, { state: 'empty' }), 'Ava is marked missing for Ratios Quiz.');
  assert.equal(markedLine('excused', ava, { title: 'IXL' }, { state: 'missing', auto: true }), 'Ava is excused from IXL.');
  assert.equal(markedLine('clear', ava, { title: 'IXL' }, { state: 'excused' }), 'Ava is no longer excused from IXL.');
  assert.equal(markedLine('clear', ava, { title: 'Quiz' }, { state: 'missing', auto: false, set_aside: { earned: 0 } }),
    "Ava's paper counts again for Quiz.");
  assert.equal(markedLine('clear', ava, { title: 'Quiz' }, { state: 'typed', earned: 8 }), "Cleared Ava's mark for Quiz.");
  assert.equal(markedLine('score', ava, { title: 'Quiz' }, {}), null);
});

test('Save with nothing new moves to the next student, and saves only a real change', () => {
  const paper = { state: 'approved', earned: 15.56, possible: 20 };
  assert.equal(scoreStep('', paper), 'next');
  assert.equal(scoreStep('   ', { state: 'empty' }), 'next');
  assert.equal(scoreStep('18', paper), 'save');
  assert.equal(scoreStep('0', { state: 'missing' }), 'save');
  assert.equal(scoreStep('8', { state: 'typed', earned: 8 }), 'next');
  assert.equal(scoreStep('8.0', { state: 'typed', earned: 8 }), 'next');
  assert.equal(scoreStep('9', { state: 'typed', earned: 8 }), 'save');
  assert.equal(scoreStep('abc', paper), 'invalid');
  assert.equal(scoreStep('-2', paper), 'invalid');
});

test('Grades opens on the gradebook unless the address asks for Review', () => {
  const at = (q) => gradesView(new URLSearchParams(q));
  assert.equal(at(''), 'gradebook');
  assert.equal(at('?view=gradebook'), 'gradebook');
  assert.equal(at('?view=review'), 'review');
  assert.equal(at('?filter=review'), 'review');
  assert.equal(at('?filter=ready'), 'review');
  assert.equal(at('?filter=nonsense'), 'gradebook');
  assert.equal(at('?view=gradebook&filter=review'), 'gradebook');
  assert.equal(gradesView(null), 'gradebook');
});
