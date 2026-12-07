import assert from 'node:assert/strict';
import test from 'node:test';
import { KEY_TERMS_CHIPS, isBlank, keyTermsChips, termCountLine } from '../src/lib/keyTerms.mjs';
import { KINDS } from '../src/lib/materialKinds.mjs';
import { materialNote } from '../src/lib/classMaterials.mjs';

test('the first change offered is the blanks, or the definitions back', () => {
  const texts = (a) => keyTermsChips(a).map((c) => c.text);
  assert.deepEqual(texts({ content_json: { groups: [] } }), ['Leave the definitions blank for students', ...KEY_TERMS_CHIPS]);
  assert.deepEqual(texts({ content_json: { layout: { definitions: 'blank' } } })[0], 'Put the definitions back');
  // Create's pane has no content, only the one field its summary carries
  assert.equal(isBlank({ definitions: 'blank' }), true);
  assert.equal(texts({ definitions: 'blank' })[0], 'Put the definitions back');
  for (const none of [null, undefined, {}, { definitions: null }]) assert.equal(isBlank(none), false);
});

test('a list says how many words it has', () => {
  assert.equal(termCountLine(30), '30 words');
  assert.equal(termCountLine(1), '1 word');
  for (const none of [0, null, undefined, 'x', -2]) assert.equal(termCountLine(none), null);
});

test('key terms are a kind of their own, named in words', () => {
  assert.equal(KINDS.key_terms.label, 'Key terms');
  const m = { kind: 'key_terms', label: 'Key terms', title: 'Force and Motion — Key Terms', printable: false, versions: 1 };
  assert.equal(materialNote(m, { title: 'Force and Motion', materials: [m] }, 24, '2026-12-07'), 'For students to keep');
});
