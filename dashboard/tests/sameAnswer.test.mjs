import assert from 'node:assert/strict';
import test from 'node:test';
import { groupMarkOptions, questionReviewHref, undoMessage } from '../src/lib/sameAnswer.mjs';

test('question review is available for a sheet with two waiting papers in its class', () => {
  assert.equal(questionReviewHref('sheet', 'class', 1), null);
  assert.equal(questionReviewHref('sheet', null, 2), null);
  assert.equal(questionReviewHref('sheet', 'class', 2), '/grades/questions/sheet?class=class');
});

test('mark options preserve a fractional draft and use Half on whole and half points', () => {
  assert.deepEqual(groupMarkOptions(3, 0.67), [
    { points: 0, label: 'None', suggested: false },
    { points: 1.5, label: 'Half', suggested: false },
    { points: 3, label: 'Full', suggested: false },
    { points: 0.67, label: 'Keep 0.67', suggested: true },
  ]);
  assert.equal(groupMarkOptions(1.5, 0).some((option) => option.label === 'Half'), false);
});

test('Undo reports restored and later-changed papers', () => {
  assert.equal(undoMessage({ restored: 1, skipped: 0 }), '1 paper was restored.');
  assert.equal(undoMessage({ restored: 1, skipped: 2 }), '1 paper restored. 2 papers kept their current marks.');
});
