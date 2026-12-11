import assert from 'node:assert/strict';
import test from 'node:test';
import { leadSentence, orderedQuestions, summaryAddress, waitingSentence } from '../src/lib/classSummary.mjs';

const question = (n, earned, possible, needs_look) => ({ n, earned, possible, needs_look, marked: 10 });

test('the lead describes only scored questions and the points actually lost', () => {
  assert.match(leadSentence([], 70), /no question scores/);
  assert.match(leadSentence([question(1, 8, 10, false)], 75), /at least 75%/);
  const six = question(6, 4, 10, true);
  assert.equal(leadSentence([six], 70), 'Question 6 cost the class the most points.');
  assert.equal(leadSentence([six, question(8, 5, 20, true)], 70, true), 'So far, questions 8 and 6 cost the class the most points.');
});

test('hardest first, then by question number for ties, with remaining questions in sheet order', () => {
  const input = [question(5, 5, 10, true), question(4, 10, 10, false), question(3, 2, 10, true),
    question(1, 8, 10, false), question(2, 5, 10, true)];
  const { look, rest } = orderedQuestions(input);
  assert.deepEqual(look.map((q) => q.n), [3, 2, 5]);
  assert.deepEqual(rest.map((q) => q.n), [1, 4]);
  assert.equal(input[0].n, 5);
});

test('the waiting message uses approved papers only and handles one remaining paper', () => {
  assert.equal(waitingSentence(13, { needs: 3, ready: 4 }), 'This counts the 13 papers you approved. 7 are still waiting.');
  assert.equal(waitingSentence(1, { needs: 0, ready: 1 }), 'This counts the 1 paper you approved. 1 is still waiting.');
  assert.equal(waitingSentence(3, { needs: 0, ready: 0 }), '');
});

test('the gradebook opens the sheet on the All tab', () => {
  assert.equal(summaryAddress('a1'), '/grades?view=review&filter=all&summary=a1');
});
