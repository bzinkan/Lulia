import assert from 'node:assert/strict';
import test from 'node:test';
import { cellText, columnType, copyScores, isLow, overallTone, weakestStandards } from '../src/lib/gradebook.mjs';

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
