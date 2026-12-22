import assert from 'node:assert/strict';
import test from 'node:test';
import {
  WRONG, columnPreview, fileNote, headingPreview, importBody, importProblems, ireadyLines, optioncDestination, pointsFor, shareOf,
  startingColumns, startingPairs, takenBy, weeklyGoal, withGoal,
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

// i-Ready's lesson file (Phase 206): a column a week counted against a goal, and one for each assigned lesson.
// The same cases as tests/test_iready_import.py.
test('a week counted against a goal is full marks at the goal and no more', () => {
  assert.equal(shareOf('3', 2, true), 1);
  assert.equal(pointsFor('3', 2, 10, true), 10);
  assert.equal(pointsFor('1', 2, 10, true), 5);
  assert.equal(pointsFor('0', 2, 10, true), 0);
  assert.equal(pointsFor('1', 3, 10, true), 3.3);
  assert.equal(pointsFor('3', 2, 10), 15);                 // any other column keeps extra credit
  assert.equal(shareOf('150%', null, true), 1);
});

const ready = {
  layout: 'iready', site: 'i-Ready',
  iready: { goal: 2, weeks: 2, lessons: 7, listed: 1, undated: 0, subjects: ['Math'], other_subjects: [], class_subject: null },
  columns: [
    { id: 'w1', part: 'week', heading: 'Math lessons passed, week of 2026-12-14', title: 'Math lessons passed, week of Dec 14',
      kind: 'number', out_of: 2, sure: true, plain: true, cap: true, worth: 10, default: true,
      values: { p1: '1', p2: '3', p3: '0' }, date: '2026-12-18', match: null },
    { id: 'w2', part: 'week', heading: 'Math lessons passed, week of 2026-12-07', title: 'Math lessons passed, week of Dec 7',
      kind: 'number', out_of: 2, sure: true, plain: true, cap: true, worth: 10, default: true,
      values: { p1: '2', p2: '1' }, date: '2026-12-11', match: 'c:wk' },
    { id: 'l1', part: 'lesson', heading: 'Ratio Tables', title: 'Ratio Tables', kind: 'number', out_of: 100, sure: true,
      plain: true, default: false, values: { p1: '90', p2: '75' }, date: '2026-12-16', match: 'c:old' },
    { id: 'l2', part: 'lesson', heading: 'Small Group Lesson', title: 'Small Group Lesson', kind: 'number', out_of: 100,
      sure: true, plain: true, default: false, values: { p1: '80' }, date: '2026-12-09', match: null },
  ],
  people: [{ key: 'p1', name: 'Reed, Jordan', student_id: 's1' }, { key: 'p2', name: 'Flint, Maya', student_id: 's2' },
    { key: 'p3', name: 'Low, Noah', student_id: 's4' }],
  fillable: [{ key: 'c:old', title: 'i-Ready Ratio Tables', points_possible: 100, imported: true },
    { key: 'c:wk', title: 'i-Ready Math lessons passed, week of Dec 7', points_possible: 20, imported: true }],
};

test('an i-Ready week starts from its goal, and a column already in the gradebook starts ticked', () => {
  const choices = startingColumns(ready);
  assert.deepEqual(choices[0], { id: 'w1', on: true, title: 'i-Ready Math lessons passed, week of Dec 14', outOf: '2', worth: '10', fill: '' });
  assert.deepEqual([choices[1].fill, choices[1].worth], ['c:wk', '20']);   // the points the week had before
  assert.equal(choices[2].on, true);                       // not assigned to most, but the teacher imported it before
  assert.equal(choices[3].on, false);                      // a small group's lesson: the teacher ticks it
  const pairs = startingPairs(ready);
  assert.deepEqual(columnPreview(ready.columns[0], choices[0], pairs), { scores: 3, words: 0, over: 0, low: 0, high: 1 });

  const three = withGoal(ready, choices, 3);
  assert.deepEqual(three.map((c) => c.outOf), ['3', '3', '100', '100']);   // every week, and no lesson
  assert.equal(pointsFor(ready.columns[0].values.p2, three[0].outOf, three[0].worth, true), 10);

  const body = importBody({ reading: ready, choices, pairs, site: 'i-Ready', category: 'classwork', day: '2026-12-22', markMissing: false });
  assert.deepEqual([body.columns[0].cap, body.columns[0].out_of, body.columns[0].points_possible, body.columns[0].due_date], [true, 2, 10, '2026-12-18']);
  assert.equal('cap' in body.columns[2], false);
  assert.deepEqual(importProblems(ready, choices, pairs), []);
});

test('the weekly goal is a whole number of lessons', () => {
  assert.equal(weeklyGoal('2'), 2);
  assert.equal(weeklyGoal(' 5 '), 5);
  for (const bad of ['', '0', '2.5', 'two', '21', '-1']) assert.equal(weeklyGoal(bad), null);
});

test('an i-Ready file says what is in it, and any other file says nothing', () => {
  assert.deepEqual(ireadyLines(ready), [
    "6 of the 7 lessons in this file are on students' own paths. They count in the weeks and are not listed one by one.",
    "The 1 lesson you assigned is listed under the weeks, with each student's best score. One assigned to fewer than half the class starts unticked.",
  ]);
  const mixed = { ...ready, iready: { ...ready.iready, undated: 2, other_subjects: ['Reading'], class_subject: 'Mathematics' } };
  assert.equal(ireadyLines(mixed)[2], 'The Reading lessons start unticked, because this class is Mathematics.');
  assert.equal(ireadyLines(mixed)[3], '2 rows have no completion date and are left out.');
  assert.deepEqual(ireadyLines(reading), []);
  assert.equal(fileNote({ site: 'i-Ready', raw: '3', out_of: 2, cap: true, read: '2026-12-22' }), 'From i-Ready: 3 of a goal of 2 (imported 2026-12-22)');
  assert.equal(fileNote({ site: 'i-Ready', raw: '90', out_of: 100, read: '2026-12-22' }), 'From i-Ready: 90 (imported 2026-12-22)');
});

test('the headings a teacher is shown are the ones that are sent', () => {
  const report = { tables: [
    { sure: true, headings: [{ text: 'Last Name', role: 'last name' }, { text: '(name)' }, { text: '' }, { text: '(words)' }] },
    { sure: false, headings: [] },
  ] };
  assert.deepEqual(headingPreview(report), [{ cells: ['Last Name', '(name)', '(blank)', '(words)'], sure: true, hidden: 2 }]);
  assert.deepEqual(headingPreview(null), []);
  assert.deepEqual(WRONG.map(([key]) => key), ['column', 'left_out', 'names', 'refused', 'other']);   // score_file.WRONG
});
