import assert from 'node:assert/strict';
import test from 'node:test';
import { classMarkChanges, startingRow } from '../src/lib/classGrades.mjs';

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
