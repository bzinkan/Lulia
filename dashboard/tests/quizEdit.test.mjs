import assert from 'node:assert/strict';
import test from 'node:test';
import { addRow, changed, moveRow, payload, problem, quizFormat, reviewCriteria, startRows } from '../src/lib/sheetEdit.mjs';

const words = { title: 'Water', instructions: 'Explain.' };
const criteria = [{ criterion: 'Names evaporation', points: 1 }, { criterion: 'Explains the role of heat', points: 2 }];
const start = () => startRows([
  { from: 1, question_text: 'What happens to the water?', answer: 'Heat causes evaporation.', points: 3, criteria },
  { from: 2, question_text: 'What is frozen water called?', answer: 'Ice.' },
]);

test('new questions use a planned skill and format and carry the teacher’s scoring guide', () => {
  const quiz = { skills: ['Water', 'Ice'], formats: ['open_response', 'multi_select'] };
  const [row] = addRow([], 'mine', quiz);
  Object.assign(row, { text: 'Explain why the ice melted.', answer: 'It absorbed heat.' });
  assert.match(problem(row), /skill/);
  row.skill = 'Ice';
  assert.match(problem(row), /description/);
  row.criteria = criteria;
  assert.equal(problem(row), null);
  assert.deepEqual(payload([row], words).questions[0].criteria, criteria);
  Object.assign(row, quizFormat('multi_select', row));
  assert.match(problem(row), /choices/);
  row.choices = 'Heat\nWater\nAir';
  const sent = payload([row], words).questions[0];
  assert.equal(sent.question_type, 'multi_select');
  assert.equal(sent.skill, 'Ice');
  assert.equal(sent.criteria, undefined);
});

test('only edited quiz criteria travel with a question when its number changes', () => {
  const rows = start();
  assert.equal(changed(rows[0]), false);
  assert.equal(payload(rows, words).questions[0].criteria, undefined);
  rows[0] = { ...rows[0], criteria: [{ ...criteria[0], points: 2 }, { ...criteria[1], points: 1 }] };
  assert.equal(changed(rows[0]), true);
  assert.equal(problem(rows[0]), null);
  const moved = payload(moveRow(rows, 'q1', 1), words).questions;
  assert.deepEqual(moved[1].criteria, rows[0].criteria);
  assert.equal(moved[0].criteria, undefined);
});

test('reusing scoring criteria requires review against the current wording and key', () => {
  const [row] = start();
  row.answer = 'Heat changes liquid water to vapor.';
  assert.match(problem(row), /still fit/);
  row.confirmed = reviewCriteria(row);
  assert.equal(problem(row), null);
  assert.equal(payload([row], words).questions[0].criteria_confirmed, true);
  row.text = 'Describe the process in detail.';
  assert.match(problem(row), /still fit/);
});

test('criteria score distinct evidence and match the total', () => {
  const [row] = start();
  for (const bad of [[], [{ criterion: 'Names the process', points: 1 }], [{ criterion: 'Names the process', points: 2.5 }]]) {
    assert.match(problem({ ...row, criteria: bad }), /adding up to 3/);
  }
  assert.match(problem({ ...row, criteria: [criteria[0], { criterion: 'names EVAPORATION ', points: 2 }] }), /distinct/);
});
