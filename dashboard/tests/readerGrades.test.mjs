import assert from 'node:assert/strict';
import test from 'node:test';
import { importProblems, possibleDuplicate, readerScoreSummary, suggestReaderClass } from '../src/lib/scoreFile.mjs';

const classes = [
  { class_id: 'a', name: '6th Grade Science' },
  { class_id: 'b', name: 'Math 7' },
];

test('Reader suggests only the one class matching the report label, including equivalent grade and subject words', () => {
  assert.equal(suggestReaderClass(classes, '  6TH  grade Science '), 'a');
  assert.equal(suggestReaderClass(classes, 'Science 6'), 'a');
  assert.equal(suggestReaderClass(classes, 'Grade 7 Mathematics'), 'b');
});

test('Reader never picks the first class, a partial label, or one of two equally plausible classes', () => {
  for (const label of ['', undefined, 'Science', 'Science 6 · Period 2', 'Science 6 – Quarter 1', 'Science 6…']) {
    assert.equal(suggestReaderClass([classes[0]], label), '');
  }
  assert.equal(suggestReaderClass([...classes, { class_id: 'c', name: 'Science 6' }], 'Science 6'), '');
  for (const name of ['Gradebook', 'Select a class', 'Class grades', 'All Classes', 'Math…']) {
    assert.equal(suggestReaderClass([{ class_id: 'c', name }], name), '');
  }
});

const reading = {
  reader_table: true,
  columns: [
    { id: 'a', title: 'Area', values: { p1: '0', p3: '9', p4: '6', p5: 'Excused', p6: '8' } },
    { id: 'b', title: 'Volume', values: { p1: '9/10' } },
  ],
  people: Array.from({ length: 6 }, (_, i) => ({ key: 'p' + (i + 1) })),
  fillable: [{ key: 'existing', title: 'Area', marks: { s3: { typed: true }, s6: { typed: false } } }],
};
const pairs = { p1: 's1', p2: 's2', p3: 's3', p4: '', p5: 's5', p6: 's6' };
const choices = [
  { id: 'a', title: 'Area', on: true, fill: 'existing', outOf: '10', worth: '10' },
  { id: 'b', title: 'Volume', on: false, fill: '', outOf: '10', worth: '10' },
];

test('the live summary counts zeroes, skips unmatched students, blank and excused scores, and keeps teacher marks', () => {
  assert.deepEqual(readerScoreSummary(reading, choices, pairs), { scores: 2, skipped: 3, kept: 1 });
  assert.deepEqual(readerScoreSummary(reading, [{ ...choices[0], fill: '' }], pairs),
    { scores: 3, skipped: 3, kept: 0 });
  assert.deepEqual(readerScoreSummary(reading, [], pairs), { scores: 0, skipped: 0, kept: 0 });
});

test('Reader warning identifies an existing assignment title without guessing a destination or changing the selection', () => {
  const fresh = { ...choices[0], fill: '', title: '  area ' };
  assert.equal(possibleDuplicate(reading, fresh), true);
  assert.equal(fresh.fill, '');
  assert.equal(possibleDuplicate(reading, choices[0]), false);
  assert.equal(possibleDuplicate(reading, choices[1]), false);
});

test('Reader reports validation problems in assignment terms and keeps the file import wording unchanged', () => {
  assert.deepEqual(importProblems(reading, [], pairs), ['Choose at least one assignment to import.']);
  assert.deepEqual(importProblems({ ...reading, reader_table: false }, [], pairs), ['Tick at least one column to import.']);
});
