import assert from 'node:assert/strict';
import test from 'node:test';
import { markToSave, reviewTotal } from '../src/lib/reviewMarks.mjs';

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

test('the review total follows the saved gradebook score and its points possible', () => {
  const paper = { earned: 18, possible: 37, percentage: 48.6 };
  assert.deepEqual(reviewTotal({ ...paper, gradebook: { status: 'score', points: 37 } }),
    { earned: 37, possible: 37, percentage: 100 });
  assert.deepEqual(reviewTotal({ ...paper, gradebook: { status: 'score', points: 19.5, possible: 20 } }),
    { earned: 19.5, possible: 20, percentage: 97.5 });
  assert.deepEqual(reviewTotal({ ...paper, gradebook: { status: 'score', points: 0 } }),
    { earned: 0, possible: 37, percentage: 0 });
  assert.deepEqual(reviewTotal({ ...paper, gradebook: { status: null } }), paper);
});
