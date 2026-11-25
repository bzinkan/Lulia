import test from 'node:test';
import assert from 'node:assert/strict';
import { draftReducer, emptyDrafts, gradeForReview, growthForReview, reviewedText } from '../src/components/report-share/reviewDrafts.mjs';

const grade = { id: 'r1:0', label: 'Fictional Reader', heading: 'Score', status: 'observed', type: 'percent', value: 70, maximum: 100, draft: 7 };
const growth = { id: 'r1', label: grade.label, skill: 'ratios', skillLabel: 'Ratios', evidence: { ...grade, sourceHeading: 'Skill A' }, plan: 'Practice ratios.' };

test('changing a grading setting invalidates grades but preserves the edited growth plan and its review', () => {
  let drafts = draftReducer(emptyDrafts, { type: 'editGrowth', key: growthForReview(growth, emptyDrafts).key, value: 'Use counters today.' });
  const plan = growthForReview(growth, drafts);
  drafts = draftReducer(drafts, { type: 'verifyGrowth', key: plan.key, value: plan.signature });
  drafts = draftReducer(drafts, { type: 'editGrade', key: grade.id, value: '8' });
  const edited = gradeForReview(grade, drafts, 10);
  drafts = draftReducer(drafts, { type: 'verifyGrade', key: grade.id, value: edited.signature });
  assert.equal(gradeForReview(grade, drafts, 10).reviewed, true);
  drafts = draftReducer(drafts, { type: 'recalculateGrades' });
  assert.equal(gradeForReview(grade, drafts, 10).points, 7);
  assert.equal(gradeForReview(grade, drafts, 10).reviewed, false);
  const recovered = growthForReview(growth, drafts);
  assert.equal(recovered.reviewed, true);
  assert.equal(recovered.text, 'Use counters today.');
});

test('only currently verified eligible rows appear in draft exports', () => {
  const row = gradeForReview(grade, emptyDrafts, 10);
  const drafts = draftReducer(emptyDrafts, { type: 'verifyGrade', key: grade.id, value: row.signature });
  const accepted = gradeForReview(grade, drafts, 10);
  const conflict = gradeForReview({ ...grade, status: 'conflict', draft: null }, drafts, 10);
  const duplicate = gradeForReview({ ...grade, status: 'ambiguous', draft: null }, drafts, 10);
  const changed = gradeForReview({ ...grade, value: 72 }, drafts, 10);
  assert.equal(reviewedText('grades', [conflict, duplicate, changed]), '');
  const output = reviewedText('grades', [accepted, conflict]);
  assert.match(output, /Draft grades/);
  assert.match(output, /Fictional Reader/);
  assert.match(output, /7 \/ 10/);
  assert.equal(output.split('Fictional Reader').length - 1, 1);
  for (const value of ['', '-1', '11', 'NaN']) {
    const edited = draftReducer(drafts, { type: 'editGrade', key: grade.id, value });
    assert.equal(gradeForReview(grade, edited, 10).eligible, false);
  }
});

test('growth drafts are scoped to the learner and source skill; any edited draft requires fresh verification', () => {
  const initial = growthForReview(growth, emptyDrafts);
  let drafts = draftReducer(emptyDrafts, { type: 'verifyGrowth', key: initial.key, value: initial.signature });
  assert.match(reviewedText('growth', [growthForReview(growth, drafts)]), /Practice ratios/);
  assert.equal(growthForReview({ ...growth, metric: '75% correct' }, drafts).reviewed, false);
  drafts = draftReducer(drafts, { type: 'editGrowth', key: initial.key, value: 'Edited locally' });
  assert.equal(reviewedText('growth', [growthForReview(growth, drafts)]), '');
  const remapped = growthForReview({ ...growth, skill: 'decimals', plan: 'Practice decimals.' }, drafts);
  assert.equal(remapped.text, 'Practice decimals.');
  assert.equal(remapped.reviewed, false);
});
