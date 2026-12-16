import assert from 'node:assert/strict';
import test from 'node:test';
import { insightEvidence, scopedInsight } from '../src/lib/gradingInsight.mjs';
const scope = { class_id: 'math' };
test('selected work never falls back to another quiz or to unfiled results', () => {
  const insight = { assignment_id: 'quiz' };
  const data = { ...scope, insight };
  assert.equal(scopedInsight(data, 'math'), insight);
  assert.equal(scopedInsight(data, 'math', 'quiz'), insight);
  assert.equal(scopedInsight(data, 'math', 'old'), null);
  assert.equal(scopedInsight(data, 'science', 'quiz'), null);
  assert.equal(scopedInsight({ ...scope, insight: null }, 'math'), null);
});

test('partial credit uses the number marked on this question and distinguishes pending papers', () => {
  const scores = { counted: 23, marked: 22, lost_points: 8, shared_count: 5, waiting: 1 };
  const first = '8 of 22 approved papers earned less than full credit.';
  assert.equal(insightEvidence(scores), first + ' Of those, 5 had the same answer. 1 more paper is awaiting approval.');
  assert.equal(insightEvidence({ ...scores, shared_count: 0, waiting: 0 }), first);
  assert.match(insightEvidence({ ...scores, waiting: 2 }), /2 more papers are awaiting approval/);
});
