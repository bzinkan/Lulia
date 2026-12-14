import assert from 'node:assert/strict';
import test from 'node:test';
import { readerActions, allowsReaderAction } from '../../dashboard/src/lib/readerActions.mjs';

test('seven ordered menus and 24 supported classroom choices', () => {
  const expected = {
  "video": [
    "worksheet",
    "slide_deck",
    "quiz_test"
  ],
  "article": [
    "comprehension",
    "worksheet",
    "slide_deck",
    "key_terms"
  ],
  "pdf": [
    "worksheet",
    "study_guide",
    "quiz_test",
    "slide_deck"
  ],
  "lesson": [
    "lesson_plan",
    "worksheet",
    "slide_deck",
    "exit_ticket"
  ],
  "selection": [
    "explain",
    "simplify",
    "questions",
    "differentiate"
  ],
  "report": [
    "import_scores",
    "support",
    "reteach"
  ],
  "gradebook": [
    "import_grades",
    "fill_grades"
  ]
};
  assert.deepEqual(Object.keys(readerActions), Object.keys(expected));
  for (const [kind, actions] of Object.entries(expected)) {
    assert.deepEqual(readerActions[kind].map(row => row[0]), actions);
    assert.equal(new Set(actions).size, actions.length);
    for (const action of actions) assert.equal(allowsReaderAction(kind, action), true);
  }
  assert.equal(Object.values(readerActions).flat().length, 24);
  assert.equal(allowsReaderAction('article','fill_grades'), false);
  assert.equal(allowsReaderAction('__proto__','worksheet'), false);
});
