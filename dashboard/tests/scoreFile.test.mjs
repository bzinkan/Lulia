import assert from 'node:assert/strict';
import test from 'node:test';
import {
  columnPreview, fileNote, importBody, importProblems, optioncDestination, pointsFor, shareOf, startingColumns, startingPairs, takenBy,
} from '../src/lib/scoreFile.mjs';

// The same cases as tests/test_score_file.py: the page and the server read a score the same way.
test('a score is read the way the server reads it', () => {
  assert.equal(shareOf('85%', null), 0.85);
  assert.equal(shareOf('8 / 10', 100), 0.8);
  assert.equal(shareOf('8 out of 10', null), 0.8);
  assert.equal(shareOf('17', 20), 0.85);
  assert.equal(shareOf('17 pts', 20), 0.85);
  assert.equal(shareOf('17', null), null);
  for (const words of ['', 'Not started', '-', 'B+', '12:30', '0/0']) assert.equal(shareOf(words, 100), null);
  assert.equal(pointsFor('85%', null, 10), 8.5);
  assert.equal(pointsFor('72.5%', null, 10), 7.3);
  assert.equal(pointsFor('9/10', null, 100), 90);
  assert.equal(pointsFor('110%', null, 10), 11);
});

const reading = {
  site: 'i-Ready',
  columns: [
    { id: 'a1', heading: 'Lesson 4 Quiz', title: 'Lesson 4 Quiz', kind: 'percent', out_of: 100, sure: true, plain: false,
      default: true, values: { p1: '90%', p2: '75%', p3: 'Not started', p4: '50%' }, date: '2026-11-21', match: 'c:old' },
    { id: 'c3', heading: 'Points', title: 'Points', kind: 'number', out_of: 100, sure: false, plain: true,
      default: false, values: { p1: '8', p2: '12' }, date: null, match: null },
  ],
  people: [
    { key: 'p1', name: 'Jordan Reed', student_id: 's1', how: 'same' },
    { key: 'p2', name: 'Maya F.', student_id: null, how: null },
    { key: 'p3', name: 'Avery Stone', student_id: 's3', how: 'same' },
    { key: 'p4', name: 'Someone Else', student_id: null, how: null },
  ],
  fillable: [{ key: 'c:old', title: 'i-Ready Lesson 4 Quiz', imported: true, points_possible: 10 }],
};

test('the teacher starts from the server reading', () => {
  const [four, points] = startingColumns(reading);
  assert.deepEqual(four, { id: 'a1', on: true, title: 'i-Ready Lesson 4 Quiz', outOf: '100', worth: '10', fill: 'c:old' });
  assert.deepEqual(points, { id: 'c3', on: false, title: 'i-Ready Points', outOf: '100', worth: '100', fill: '' });
  assert.deepEqual(startingPairs(reading), { p1: 's1', p2: '', p3: 's3', p4: '' });
});

test('a student is never offered twice', () => {
  const pairs = { p1: 's1', p2: 's2', p3: '' };
  assert.deepEqual([...takenBy(pairs, 'p2')], ['s1']);
});

test('the preview counts scores for paired students only', () => {
  const pairs = startingPairs(reading);
  const preview = columnPreview(reading.columns[0], { outOf: '100' }, pairs);
  assert.deepEqual(preview, { scores: 1, words: 1, over: 0, low: 0.9, high: 0.9 });
  const points = columnPreview(reading.columns[1], { outOf: '10' }, { ...pairs, p2: 's2' });
  assert.equal(points.over, 1);                       // 12 out of 10
});

test('the import carries IDs and scores, never a name', () => {
  const choices = startingColumns(reading);
  const pairs = { ...startingPairs(reading), p2: 's2' };
  choices[1] = { ...choices[1], on: true, outOf: '20', worth: '20' };
  const body = importBody({ reading, choices, pairs, site: ' i-Ready ', category: 'quiz', day: '2026-11-28', markMissing: true });
  assert.equal(body.site, 'i-Ready');
  assert.equal(body.mark_missing, true);
  assert.deepEqual(body.columns[0], {
    heading: 'Lesson 4 Quiz', title: 'i-Ready Lesson 4 Quiz', category: 'quiz', points_possible: 10, out_of: 100,
    due_date: '2026-11-21', column_key: 'c:old',
    cells: [{ student_id: 's1', raw: '90%' }, { student_id: 's2', raw: '75%' }, { student_id: 's3', raw: 'Not started' }],
  });
  assert.equal(body.columns[1].out_of, 20);
  assert.equal(body.columns[1].due_date, '2026-11-28');
  assert.ok(!JSON.stringify(body).includes('Jordan'));
});

test('what stops an import is said in words', () => {
  const choices = startingColumns(reading).map((c) => ({ ...c, on: false }));
  assert.deepEqual(importProblems(reading, choices, {}), ['Tick at least one column to import.']);
  const twice = startingColumns(reading).map((c) => ({ ...c, on: true, fill: 'c:old' }));
  assert.ok(importProblems(reading, twice, {}).includes('Two columns would fill the same gradebook column.'));
  const noOutOf = startingColumns(reading).map((c) => ({ ...c, on: c.id === 'c3', outOf: '' }));
  assert.deepEqual(importProblems(reading, noOutOf, {}), ['Say what i-Ready Points is out of.']);
  assert.ok(importProblems(reading, startingColumns(reading), { p1: 's1', p2: 's1' })
    .includes('Two lines of the file are paired with the same student.'));
});

test('an imported cell says what the file said', () => {
  assert.equal(fileNote({ site: 'Quizlet', raw: '8/10', read: '2026-11-28' }), 'From Quizlet: 8/10 (imported 2026-11-28)');
  assert.equal(fileNote({ site: null, raw: '' }), 'From a file: no score');
});

test('Reader updates carry exactly the chosen grade column revision and leave its denominator intact', () => {
  const reviewed = { ...reading, reader_table:true,
    fillable: [{ ...reading.fillable[0], review_token:'r1', marks:{s1:{points:8}} }] };
  const choices = startingColumns(reviewed);
  const pairs = startingPairs(reviewed);
  const body = importBody({reading:reviewed, choices, pairs, category:'quiz', markMissing:false});
  assert.equal(body.columns[0].review_token,'r1');
  assert.equal(body.columns[0].marks, undefined);
  choices[0].worth='11';
  assert.ok(importProblems(reviewed,choices,pairs).some(message => /possible/.test(message)));
});

const optionc = {
  ...reading, optionc_export: true, site: 'OptionC',
  columns: [
    { ...reading.columns[0], title: 'Area', heading: '[2026-11-21] Area', kind: 'number', out_of: 12,
      plain: true, worth: 12, category: 'homework', values: { p1: '0', p3: '' } },
    { ...reading.columns[1], default: true, category: 'custom', values: { p1: '8', p2: '10' }, out_of: 10, worth: 10 },
  ],
  fillable: [{ ...reading.fillable[0], title: 'My Area Quiz', category: 'quiz', review_token: 'r2' }],
};

test('OptionC keeps existing gradebook details, respects teacher choices and leaves missing cells alone', () => {
  const choices = startingColumns(optionc);
  const pairs = startingPairs(optionc);
  assert.equal(choices[0].title, 'My Area Quiz');
  assert.equal(choices[0].worth, '10');
  assert.equal(choices[1].title, 'Points');
  assert.equal(choices[1].category, 'classwork');
  choices[1].category = 'test';
  const args = { reading: optionc, choices, pairs, site: optionc.site, day: '2026-11-29', markMissing: true };
  const body = importBody(args);
  assert.equal(body.mark_missing, false);
  assert.deepEqual(body.columns[0], {
    heading: '[2026-11-21] Area', title: 'My Area Quiz', category: 'quiz', points_possible: 10, out_of: 12,
    due_date: '2026-11-21', column_key: 'c:old', review_token: 'r2', cells: [{ student_id: 's1', raw: '0' }],
  });
  assert.equal(body.columns[1].category, 'test');
  assert.equal(body.columns[1].due_date, '2026-11-29');
  assert.deepEqual(body.columns[1].cells, [{ student_id: 's1', raw: '8' }]);

  Object.assign(choices[0], optioncDestination(optionc.columns[0], null));
  const fresh = importBody(args).columns[0];
  assert.equal(fresh.title, 'Area');
  assert.equal(fresh.category, 'homework');
  assert.equal(fresh.points_possible, 12);
  assert.equal(fresh.column_key, null);
  assert.equal(fresh.review_token, undefined);
});

test('OptionC requires a matched numeric score in each selected assignment, including earned zeroes', () => {
  const choices = startingColumns(optionc);
  const pairs = startingPairs(optionc);
  assert.deepEqual(importProblems(optionc, choices, pairs), []);
  assert.ok(importProblems(optionc, choices, { ...pairs, p1: '' }).some(message => message.includes('My Area Quiz')));
  choices[0].on = false;
  assert.deepEqual(importProblems(optionc, choices, { ...pairs, p1: '', p2: 's2' }), []);
});
