import assert from 'node:assert/strict';
import test from 'node:test';
import { markToSave } from '../src/lib/reviewMarks.mjs';

const waiting = { decided_by: 'none', teacher_override: false, points_earned: 0 };
const marked = { decided_by: 'rules', teacher_override: false, points_earned: 1 };

test('None on a question waiting at 0 is the teacher\'s mark', () => {
  assert.equal(markToSave('0', waiting, { pressed: true }), 0);     // this did nothing before
  assert.equal(markToSave('0', waiting), 0);                        // typing the 0 that is shown counts too
  assert.equal(markToSave('1', waiting, { pressed: true }), 1);
});

test('a button always saves, and a typed number only when it changes', () => {
  assert.equal(markToSave('1', marked, { pressed: true }), 1);
  assert.equal(markToSave('1', marked), null);
  assert.equal(markToSave('0.5', marked), 0.5);
  assert.equal(markToSave('', waiting), null);
  assert.equal(markToSave('abc', waiting, { pressed: true }), null);
  assert.equal(markToSave('0', { ...waiting, teacher_override: true }), null);   // already the teacher's
});
