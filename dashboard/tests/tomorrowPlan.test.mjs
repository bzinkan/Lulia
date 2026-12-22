import test from 'node:test';
import assert from 'node:assert/strict';
import { planningChoices, tomorrowPreview, responseComparison } from '../src/lib/tomorrowPlan.mjs';
import { NOTE_LIMIT } from '../src/lib/integrationHandoff.mjs';

const skill = { name: 'private label', planning_evidence: 'snapshot', needs_look: true, old_key: 0,
  limited: false, questions: [1, 2], follow_up: 2 };
const data = { class_id: 'mine', assignment_id: 'original', skills: [skill] };
const insight = { assignment_id: 'original', question_number: 2, planning_evidence: 'snapshot',
  planning_focus: 'Compare fractions', question_text: 'private question', focus: 'unverified explanation', marked: 17 };
const response = { class_id: 'mine', insight };

test('planning does not promote limited skill practice, old scores or incomplete evidence', () => {
  assert.deepEqual(planningChoices(data), [skill]);
  for (const change of [{ limited: true }, { old_key: 1 }, { questions: [2] }, { needs_look: false },
    { planning_evidence: null }, { follow_up: 3 }]) {
    assert.deepEqual(planningChoices({ skills: [{ ...skill, ...change }] }), []);
  }
});

test('tomorrow uses only the verified skill, with time for a model, practice and independent work', () => {
  const preview = tomorrowPreview(data, skill, response);
  assert.match(preview.note, /Compare fractions/);
  assert.match(preview.note, /independent exit ticket/);
  assert.doesNotMatch(preview.note, /private|unverified|17|snapshot|original/);
  assert.equal(preview.steps.length, 3);
  const long = { ...response, insight: { ...insight, planning_focus: 'x'.repeat(180) } };
  assert.ok(tomorrowPreview(data, skill, long).note.length <= NOTE_LIMIT);
});

test('recheck rejects another class, skill, question, old scores or unavailable focus', () => {
  assert.equal(tomorrowPreview(data, skill, { ...response, class_id: 'other' }), null);
  for (const change of [{ assignment_id: 'other' }, { question_number: 1 }, { planning_evidence: 'stale' }, { planning_focus: '' }]) {
    assert.equal(tomorrowPreview(data, skill, { ...response, insight: { ...insight, ...change } }), null);
  }
  assert.equal(tomorrowPreview(data, skill, { ...response, insight: null }), null);
});

test('charts use each assessment’s response count without implying matched students', () => {
  const before = { papers: 6, questions: 2, full_credit: 0, marked: 11 };
  const after = { papers: 8, questions: 3, full_credit: 17, marked: 24 };
  const rows = responseComparison({ before, after });
  assert.deepEqual(rows.map(r => r.percent), [0, 71]);
  assert.equal(rows[1].papers, 8);
  assert.equal(responseComparison({ before, after: { ...after, full_credit: 24 } })[1].percent, 100);
  assert.equal(responseComparison({ before }), null);
  for (const change of [{ marked: 0 }, { full_credit: -1 }, { full_credit: 25 }, { questions: 1 },
    { marked: 13 }, { papers: 4 }, { papers: 7 }, { questions: '3' }, { old_key: 1 }]) {
    assert.equal(responseComparison({ before, after: { ...after, ...change } }), null);
  }
});

test('a coverage conflict suppresses the chart and blocks a stale planning snapshot', () => {
  const before = { papers: 6, questions: 2, full_credit: 5, marked: 11 };
  const after = { papers: 7, questions: 2, full_credit: 10, marked: 14 };
  const gaps = [{ side: 'before', reason: 'old_key', n: 1, count: 1 }];
  assert.equal(responseComparison({ before, after, gaps }), null);
  assert.deepEqual(planningChoices({ skills: [{ ...skill, evidence_gaps: gaps }] }), []);
  for (const complete_on_both of [0, 5]) {
    assert.deepEqual(responseComparison({ before, after, complete_on_both }).map(r => r.percent), [45, 71]);
  }
  for (const complete_on_both of [6, -1, null, 2.5, '3']) {
    assert.equal(responseComparison({ before, after, complete_on_both }), null);
  }
});
