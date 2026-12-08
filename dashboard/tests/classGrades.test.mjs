import assert from 'node:assert/strict';
import test from 'node:test';
import { boxForKey, classMarkChanges, fillClassScores, startingRow } from '../src/lib/classGrades.mjs';

test('Tab and Enter go down the Points column, never across to the tick boxes', () => {
  const rows = { a: startingRow(), b: startingRow({ state: 'approved', earned: 5 }), c: startingRow({ state: 'excused' }),
    d: startingRow({ state: 'typed', earned: 9 }), e: startingRow() };
  const from = (student, key, more = {}) => boxForKey({ key, col: 'points', student, order: ['a', 'b', 'c', 'd', 'e'], rows, ...more });
  // Past the scanned paper (b) and the excused student (c), who have no score to type.
  assert.deepEqual(from('a', 'Tab'), { student: 'd', col: 'points' });
  assert.deepEqual(from('a', 'Enter'), { student: 'd', col: 'points' });
  assert.deepEqual(from('a', 'ArrowDown'), { student: 'd', col: 'points' });
  assert.deepEqual(from('d', 'Tab', { shift: true }), { student: 'a', col: 'points' });
  assert.deepEqual(from('e', 'ArrowUp'), { student: 'd', col: 'points' });
  // At either end the key is the browser's: Tab leaves the list for Save, Shift+Tab for the buttons above.
  assert.equal(from('e', 'Tab'), null);
  assert.equal(from('a', 'Tab', { shift: true }), null);
  assert.equal(from('a', '7'), null);
  assert.equal(from('nobody', 'Tab'), null);
});

test('the arrow keys reach the tick boxes, so they are still worked from the keyboard', () => {
  const rows = { a: startingRow(), b: startingRow({ state: 'approved', earned: 5 }), c: startingRow({ state: 'excused' }) };
  const from = (student, col, key, more = {}) => boxForKey({ key, col, student, order: ['a', 'b', 'c'], rows, ...more });
  assert.deepEqual(from('a', 'points', 'ArrowRight'), { student: 'a', col: 'excused' });
  assert.equal(from('a', 'points', 'ArrowRight', { atEnd: false }), null);   // still moving through the score
  assert.equal(from('a', 'points', 'ArrowLeft'), null);
  assert.deepEqual(from('a', 'excused', 'ArrowRight'), { student: 'a', col: 'missing' });
  assert.equal(from('a', 'missing', 'ArrowRight'), null);
  assert.deepEqual(from('a', 'missing', 'ArrowLeft'), { student: 'a', col: 'excused' });
  assert.deepEqual(from('a', 'excused', 'ArrowLeft'), { student: 'a', col: 'points' });
  // An excused student's tick boxes are reached from the row above, and their score box is not.
  assert.deepEqual(from('a', 'excused', 'ArrowDown'), { student: 'c', col: 'excused' });
  assert.equal(from('c', 'excused', 'ArrowLeft'), null);
  assert.equal(from('a', 'excused', 'Tab'), null);   // from a tick box Tab is the browser's: the next score box
});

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
