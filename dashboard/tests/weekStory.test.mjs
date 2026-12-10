import assert from 'node:assert/strict';
import test from 'node:test';
import { dayStory, storyHeading } from '../src/lib/weekStory.mjs';

test('a day’s story is its step and question, and a day without a question has none', () => {
  assert.deepEqual(dayStory({ story: { step: 'Compare', question: ' How are the two tissues alike? ' } }),
    { step: 'Compare', question: 'How are the two tissues alike?' });
  assert.deepEqual(dayStory({ story: { question: 'Where does one cell end?' } }), { step: '', question: 'Where does one cell end?' });
  assert.equal(dayStory({ story: { step: 'Observe', question: '  ' } }), null);
  assert.equal(dayStory({ title: 'Cells' }), null);
  assert.equal(dayStory(null), null);
});

test('the heading names the step when there is one', () => {
  assert.equal(storyHeading({ step: 'Test & revise', question: 'Can the lining heal?' }), 'Today’s question · Test & revise');
  assert.equal(storyHeading({ step: '', question: 'Why?' }), 'Today’s question');
});
