import test from 'node:test';
import assert from 'node:assert/strict';
import {
  CLOCK_MS, cleanClock, clockFinished, clockGoal, clockRemaining, clockScore, clockStarted, formatClock, moveClock,
} from '../src/lib/beatTheClock.mjs';

const questions = ['a', 'b', 'c', 'd'].map(id => ({ id }));
const fresh = () => cleanClock(null, questions);
const act = (state, action, time, id) => moveClock(state, questions, action, time, id);

test('a five-minute class round needs three of four answers, rounding up with odd-sized sets', () => {
  assert.deepEqual(fresh(), { remaining_ms: 300000, log: [], revealed: false });
  assert.equal(clockStarted(fresh()), false);
  assert.equal(clockFinished(fresh(), questions), false);
  assert.deepEqual([4, 5, 6, 7, 8, 12].map(clockGoal), [3, 4, 5, 6, 6, 9]);
  assert.deepEqual([CLOCK_MS, 299001, 299000, 60000, 1, 0].map(formatClock), ['5:00', '5:00', '4:59', '1:00', '0:01', '0:00']);
});

test('pause and reopen keep the shown answer and elapsed time, without persisting a running deadline', () => {
  let state = act(fresh(), 'start', 5000);
  state = act(state, 'reveal', 10000, 'a');
  assert.equal(clockStarted(state), true);
  state = act(state, 'pause', 12000);
  assert.equal(clockRemaining(state, 90000), 293000);
  const restored = cleanClock(state, questions);
  assert.deepEqual(restored, { remaining_ms: 293000, revealed: true, log: [] });
  assert.equal(act(restored, 'correct', 90000, 'a'), restored, 'no points while paused');
  const resumed = act(restored, 'start', 90000);
  assert.equal(clockRemaining(resumed, 93000), 290000);
  assert.equal(clockScore(act(resumed, 'correct', 93000, 'a')), 1);
});

test('only the current question can score, once and after revealing, while a pass still moves on', () => {
  const start = act(fresh(), 'start', 0);
  assert.equal(act(start, 'correct', 1, 'a'), start);
  assert.equal(act(start, 'reveal', 2, 'b'), start);
  let state = act(start, 'reveal', 5, 'a');
  state = act(state, 'correct', 9, 'a');
  assert.equal(act(state, 'correct', 12, 'a'), state);
  assert.equal(act(state, 'skip', 12, 'a'), state);
  state = act(state, 'skip', 15, 'b');
  assert.equal(clockScore(state), 1);
  assert.deepEqual(state.log, [{ q: 'a', correct: true }, { q: 'b', correct: false }]);
  state = act(state, 'undo', 20);
  assert.equal(state.remaining_ms, CLOCK_MS - 20);
  assert.equal(state.revealed, false);
  assert.deepEqual(state.log, [{ q: 'a', correct: true }]);
});

test('a delayed tick, missed by the browser, cannot award points past the deadline', () => {
  let state = act(fresh(), 'start', 500);
  state = act(state, 'save', 17501);
  assert.equal(state.remaining_ms, CLOCK_MS - 17001);
  assert.equal(state.deadline, CLOCK_MS + 500);
  state = act(state, 'reveal', CLOCK_MS + 499, 'a');
  assert.equal(state.remaining_ms, 1);
  state = act(state, 'correct', CLOCK_MS + 500, 'a');
  assert.equal(clockScore(state), 0);
  assert.equal(state.remaining_ms, 0);
  assert.equal(clockFinished(state, questions), true);
  assert.equal(state.revealed, false);
  assert.equal(act(state, 'start', 900000), state);
  assert.equal(act(state, 'undo', 900000), state);
  assert.equal(cleanClock(state, questions).remaining_ms, 0);
  assert.equal(act(state, 'replay', 900000).deadline, 1200000);
});

test('a finished class round can be replayed or corrected without carrying over points or elapsed time', () => {
  let state = act(fresh(), 'start', 0);
  for (const [i, q] of questions.entries()) {
    state = act(state, 'reveal', 1000 * i, q.id);
    state = act(state, i === 2 ? 'skip' : 'correct', 1000 * i + 500, q.id);
  }
  assert.equal(clockFinished(state, questions), true);
  assert.equal(clockScore(state), 3);
  assert.equal(state.deadline, null);
  assert.equal(clockRemaining(state, 500000), CLOCK_MS - 3500);
  const undone = act(state, 'undo', 500000);
  assert.equal(clockFinished(undone, questions), false);
  assert.equal(undone.remaining_ms, CLOCK_MS - 3500);
  assert.equal(undone.deadline, null);
  assert.equal(clockScore(undone), 2);
  const replay = act(state, 'replay', 500000);
  assert.deepEqual(cleanClock(replay, questions), fresh());
  assert.equal(clockRemaining(replay, 500500), CLOCK_MS - 500);
});

test('saved state is limited to the ordered decisions for this game and valid milliseconds', () => {
  const state = cleanClock({
    remaining_ms: CLOCK_MS * 2, revealed: 'yes', teams: ['Extra'], deadline: 99,
    log: [null, { q: 'c', correct: true }, { q: 'a', correct: 1 },
      { q: 'a', correct: true, extra: 'discard' }, { q: 'a', correct: false }, { q: 'b', correct: false }],
  }, questions);
  assert.deepEqual(state, { remaining_ms: CLOCK_MS, revealed: false, log: [{ q: 'a', correct: true }, { q: 'b', correct: false }] });
  assert.deepEqual(cleanClock({ remaining_ms: true, log: 'oops' }, questions), fresh());
  assert.deepEqual(cleanClock({ remaining_ms: -10, revealed: true }, questions), { remaining_ms: 0, revealed: false, log: [] });
});
