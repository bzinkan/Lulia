import test from 'node:test';
import assert from 'node:assert/strict';
import { practiceChoices, worksheetSizes } from '../src/lib/practicePreferences.mjs';

test('a single-use choice retains false, omits unset fields and observes the grade ceiling', () => {
  const choices = worksheetSizes('K');
  assert.deepEqual(choices, [4, 5, 6, 8]);
  assert.equal(worksheetSizes('4').at(-1), 16);
  assert.equal(worksheetSizes('11').at(-1), 24);
  assert.equal(practiceChoices({ level: 'unknown', question_count: 10, worked_example: '' }, { choices }), undefined);
  const once = { level: 'challenge', question_count: 6, worked_example: false };
  assert.deepEqual(practiceChoices(once, { choices }), once);
  assert.deepEqual(practiceChoices(once, { choices, studentSupport: 'reading' }), { level: 'challenge', question_count: 6 });
  assert.deepEqual(practiceChoices(once, { choices, worksheet: false }), { level: 'challenge' });
});
