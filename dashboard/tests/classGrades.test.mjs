import assert from 'node:assert/strict';
import test from 'node:test';
import { classMarkChanges, fillClassScores, startingRow } from '../src/lib/classGrades.mjs';

test('each row starts from its cell, and a scanned paper is locked', () => {
  assert.deepEqual(startingRow({ state: 'typed', earned: 9 }), { locked: false, points: '9', excused: false, missing: false });
  assert.deepEqual(startingRow({ state: 'typed', earned: 7.5 }), { locked: false, points: '7.5', excused: false, missing: false });
  assert.equal(startingRow({ state: 'excused' }).excused, true);
  assert.equal(startingRow({ state: 'missing', auto: false }).missing, true);   // the teacher marked it
  assert.equal(startingRow({ state: 'missing', auto: true }).missing, false);   // not in the stack: nothing typed yet
  assert.equal(startingRow({ state: 'approved', earned: 8 }).locked, true);
  assert.equal(startingRow(undefined).points, '');
});

test('only what changed is sent, and emptying a box clears it', () => {
  const start = { a: startingRow({ state: 'typed', earned: 9 }), b: startingRow({ state: 'empty' }), c: startingRow({ state: 'excused' }),
    d: startingRow({ state: 'empty' }), e: startingRow({ state: 'approved', earned: 5 }) };
  const rows = { a: { ...start.a, points: '' }, b: { ...start.b, points: '8' }, c: { ...start.c },
    d: { ...start.d, missing: true }, e: { ...start.e } };
  assert.deepEqual(classMarkChanges(start, rows), [
    { student_id: 'a', status: 'clear' }, { student_id: 'b', status: 'score', points: 8 }, { student_id: 'd', status: 'missing' }]);
  assert.deepEqual(classMarkChanges(start, start), []);
  assert.deepEqual(classMarkChanges(start, { ...start, a: { ...start.a, points: '9.0' } }), []);   // the same score, written differently
});

test('applying one score to everyone replaces paper scores and missing or excused marks', () => {
  const start = { approved: startingRow({ state: 'approved', earned: 18 }), draft: startingRow({ state: 'draft' }),
    typed: startingRow({ state: 'typed', earned: 30 }), excused: startingRow({ state: 'excused' }),
    missing: startingRow({ state: 'missing', auto: false }), empty: startingRow() };
  const filled = fillClassScores(start, 37, { everyone: true });
  assert.deepEqual(classMarkChanges(start, filled), Object.keys(start).map((student_id) => ({ student_id, status: 'score', points: 37 })));
  assert.deepEqual(classMarkChanges(start, { ...filled, approved: { ...filled.approved, points: '' } }),
    Object.keys(start).slice(1).map((student_id) => ({ student_id, status: 'score', points: 37 })));
  assert.deepEqual(classMarkChanges(start, fillClassScores(start, 0)), [{ student_id: 'empty', status: 'score', points: 0 }]);
});
