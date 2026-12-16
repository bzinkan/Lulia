import assert from 'node:assert/strict';
import test from 'node:test';
import { applyKeyCheck, assessmentReview } from '../src/lib/assessmentReview.mjs';

const plan = {
  purpose: 'unit_test', question_count: 2, total_points: 3, notes: ['Try two short sessions.'],
  skills: [{ name: 'Evidence', question_count: 1, points: 2 }, { name: 'Sources', question_count: 1, points: 1 }],
};
const sheet = {
  assignment_id: 'test-1', output_template_id: 'quiz_test', work_order: { assessment_plan: plan },
  trust: { key_checked: true, key_problems: 1, check_these: [{ what: 'Missing evidence' }] },
  qa_report: {
    approved: true, score: 100,
    assessment: { teacher_scored: [2], issues: ['Missing evidence'], advisories: ['Try two short sessions.', 'Check the position of the correct answers.'],
      coverage: [{ name: 'Sources', questions: [1, 2], question_count: 2, points: 3 }] },
  },
};

test('an optimistic score never overrides a flagged key, and duplicate review notes appear once', () => {
  const result = assessmentReview(sheet);
  assert.equal(result.blocked, true);
  assert.equal(result.needsReview, true);
  assert.deepEqual(result.issues, ['Missing evidence']);
  assert.deepEqual(result.teacherScored, [2]);
  assert.deepEqual(result.advisories, ['Try two short sessions.', 'Check the position of the correct answers.']);
  assert.equal(result.coverage[0].actual, undefined);
  assert.equal(result.coverage[0].points, 2);
  assert.deepEqual(result.coverage[1].actual.questions, [1, 2]);
});

test('a clean recheck only releases the requested assignment and replaces the previous review', () => {
  const response = { trust: { key_checked: true, release_blocked: false }, qa_report: { approved: true } };
  assert.equal(applyKeyCheck(sheet, 'test-2', response), sheet);
  assert.equal(applyKeyCheck(null, 'test-1', response), null);
  assert.equal(applyKeyCheck(sheet, 'test-1', {}), sheet);
  const result = assessmentReview(applyKeyCheck(sheet, 'test-1', response));
  assert.equal(result.blocked, false);
  assert.equal(result.needsReview, false);
  assert.deepEqual(result.issues, []);
  assert.deepEqual(result.teacherScored, []);
  assert.deepEqual(result.advisories, plan.notes);
  assert.equal(result.plan, plan);
});

test('server release takes precedence, uploads keep review notes, worksheets remain available', () => {
  const explicit = assessmentReview({ ...sheet, trust: { ...sheet.trust, release_blocked: false } });
  assert.equal(explicit.blocked, false);
  assert.equal(explicit.needsReview, true);
  const uploaded = assessmentReview({ ...sheet, qa_report: { approved: false, from_file: { key_from: 'file' } } });
  assert.equal(uploaded.blocked, false);
  assert.equal(uploaded.needsReview, true);
  assert.equal(uploaded.plan, null);
  assert.equal(assessmentReview({ ...sheet, output_template_id: 'worksheet' }).blocked, false);
  const failed = { output_template_id: 'quiz_test', qa_report: { approved: false } };
  assert.equal(assessmentReview(failed).blocked, true);
  assert.equal(assessmentReview({ ...failed, qa_report: { approved: true }, trust: { release_blocked: true } }).blocked, true);
  assert.equal(assessmentReview(null).blocked, false);
});
