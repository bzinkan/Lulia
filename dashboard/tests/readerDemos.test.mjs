import assert from 'node:assert/strict';
import { test } from 'node:test';
import {
  assignments, classes, clips, demoGroups, fillRows, initialFill, lessons, passages,
  previewFill, reviewReport, skills, supportGroup,
} from '../src/lib/readerDemos.mjs';

test('six activities offer distinct sample outputs for each material choice', () => {
  assert.deepEqual(demoGroups.flatMap(group => group.items.map(([key]) => key)),
    ['video', 'reading', 'lesson', 'scores', 'reteach', 'optionc']);
  for (const options of [clips, passages, lessons, skills]) {
    const questions = options.flatMap(item => item.questions || [item.question]);
    assert.equal(new Set(questions.map(([question]) => question)).size, questions.length);
    assert.ok(questions.every(([question, answer]) => question && answer));
  }
});

test('import matches the chosen assignment and class, including zero and skipping blanks', () => {
  const rows = reviewReport(0, classes[0]);
  assert.deepEqual(rows.map(({ score, reason }) => [score, reason]),
    [[9, ''], [0, ''], [null, 'Blank'], [8, 'No match']]);
  assert.ok(reviewReport(0, classes[1]).every(row => row.reason));
  const counts = assignments.map((_, index) =>
    reviewReport(index, classes[0]).filter(row => !row.reason).length);
  assert.deepEqual(counts, [2, 3]);
});

test('support excludes missing scores and the exact cutoff', () => {
  assert.deepEqual(supportGroup(50), []);
  assert.deepEqual(supportGroup(70), ['Sam']);
  assert.deepEqual(supportGroup(75), ['Ari', 'Sam']);
  assert.deepEqual(supportGroup(100), ['Ari', 'Sam', 'Kit']);
});

test('a fill requires matching totals and both confirmations', () => {
  const ready = { total: 10, classConfirmed: true, assignmentConfirmed: true, selected: initialFill };
  assert.deepEqual(previewFill(ready).map(row => row.current), [null]);
  for (const patch of [{ total: 20 }, { classConfirmed: false }, { assignmentConfirmed: false }, { selected: [] }]) {
    assert.deepEqual(previewFill({ ...ready, ...patch }), []);
  }
});

test('only individual selections can replace scores, including with zero, and flags stay untouched', () => {
  const ready = { total: 10, classConfirmed: true, assignmentConfirmed: true };
  assert.deepEqual(previewFill({ ...ready, selected: ['Sam'] }).map(row => row.proposed), [0]);
  const selected = fillRows.map(row => row.student);
  assert.deepEqual(previewFill({ ...ready, selected }).map(row => row.student), ['Ari', 'Sam', 'Lee']);
  assert.deepEqual(initialFill, ['Ari']);
});
