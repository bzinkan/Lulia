import assert from 'node:assert/strict';
import test from 'node:test';
import { evidenceMessage, skillActions, skillAdvice } from '../src/lib/assessmentResults.mjs';
import { interventionTurn, makeTurn } from '../src/lib/makeChoices.mjs';

const classId = '85755382-4db8-423b-bf13-00ee2047dd99';
const sheet = '25c92ea9-b4eb-469f-94cc-bcfc8854fc88';
const skill = { name: 'Compare fractions', questions: [2, 4], needs_look: true, follow_up: 4 };

test('skill interpretation puts obsolete scoring and limited evidence before suggestions', () => {
  assert.match(skillAdvice({ ...skill, old_key: 1, limited: true }), /earlier answer key/);
  assert.match(skillAdvice({ ...skill, limited: true }), /few papers/);
  assert.match(skillAdvice({ ...skill, limited: true, questions: [2] }), /one question/);
  assert.match(skillAdvice(skill), /new example/);
});

test('practice and a fresh check preserve the reviewed question without answers or automatic generation', () => {
  const actions = skillActions(classId, sheet, skill);
  const turns = actions.map(action => {
    const params = new URL(action.href, 'https://localhost').searchParams;
    assert.equal(makeTurn(params), null);
    assert.deepEqual([...params.keys()], ['class', 'intervention', 'q', 'make']);
    const turn = interventionTurn(params);
    assert.equal(turn.intervention_question, 4);
    assert.equal(turn.summary_id, sheet);
    assert.equal(turn.class_id, classId);
    return turn.template_id;
  });
  assert.deepEqual(turns, ['worksheet', 'exit_ticket']);
  for (const change of [{ old_key: 1 }, { follow_up: 1 }, { follow_up: null }]) {
    assert.deepEqual(skillActions(classId, sheet, { ...skill, ...change }), []);
  }
  assert.deepEqual(skillActions('invalid', sheet, skill), []);
});

test('coverage identifies thin evidence, scoring conflicts and missing skill tags without copying private data', () => {
  const gaps = [
    { reason: 'too_few', n: 2, marked: 4, required: 5 },
    { reason: 'different_points', n: 4, count: 1 },
  ];
  const message = skillAdvice({ ...skill, evidence_gaps: gaps });
  assert.match(message, /Question 2.*4 of 5.*1 more paper\./);
  assert.match(message, /Question 4.*maximum points/);
  assert.match(evidenceMessage({ reason: 'too_few', n: 3, marked: 0, required: 5 }), /5 more papers/);
  for (const [reason, expected] of [
    ['old_key', /earlier answer key/], ['unverified_key', /without a saved answer key/],
    ['missing_key', /no answer key/], ['one_question', /second question/],
    ['skill_mismatch', /original skill and standard/], ['duplicate', /same paper/],
    ['no_marks', /approve papers/], ['no_original', /original question/],
    ['malformed', /Review the approved/],
  ]) {
    const rendered = evidenceMessage({ reason, n: 3, text: 'private response' });
    assert.match(rendered, expected);
    assert.doesNotMatch(rendered, /private/);
  }
});
