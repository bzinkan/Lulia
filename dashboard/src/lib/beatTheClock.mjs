// The class plays as one team. A saved round keeps only the time left and
// the teacher's decisions. The monotonic deadline exists only while playing.
export const CLOCK_MS = 5 * 60 * 1000;

export function clockGoal(count) {
  return Math.ceil(count * 3 / 4);
}

export function formatClock(ms) {
  const seconds = Math.ceil(Math.max(0, ms) / 1000);
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;
}

export function clockStarted(state) {
  return state.remaining_ms < CLOCK_MS || state.log.length > 0 || state.revealed;
}

export function clockFinished(state, questions) {
  return state.remaining_ms === 0 || state.log.length >= questions.length;
}

export function clockScore(state) {
  return state.log.filter(entry => entry.correct).length;
}

// Mirror the API. An answer can only apply to the next question in this game.
export function cleanClock(raw, questions) {
  const remaining_ms = Number.isInteger(raw?.remaining_ms)
    ? Math.min(CLOCK_MS, Math.max(0, raw.remaining_ms)) : CLOCK_MS;
  const log = [];
  for (const entry of Array.isArray(raw?.log) ? raw.log.slice(0, 400) : []) {
    if (log.length === questions.length) break;
    if (entry?.q === questions[log.length].id && typeof entry.correct === 'boolean') {
      log.push({ q: entry.q, correct: entry.correct });
    }
  }
  const revealed = remaining_ms > 0 && log.length < questions.length && raw?.revealed === true;
  return { remaining_ms, log, revealed };
}

export function clockRemaining(round, now) {
  if (round.deadline == null) return round.remaining_ms;
  return Math.max(0, Math.min(round.remaining_ms, Math.ceil(round.deadline - now)));
}

// Check the actual deadline on every tap as well as on ticks. A delayed
// browser timer cannot give extra points, and Undo never refunds time.
export function moveClock(round, questions, action, now, questionId) {
  if (action === 'replay') {
    return { ...cleanClock(null, questions), deadline: now + CLOCK_MS };
  }
  const remaining_ms = clockRemaining(round, now);
  if (!remaining_ms) {
    return round.deadline == null ? round : { ...round, remaining_ms, deadline: null, revealed: false };
  }
  if (action === 'undo' && round.log.length) {
    return { ...round, remaining_ms, log: round.log.slice(0, -1), revealed: false };
  }
  if (clockFinished(round, questions)) return round;
  if (round.deadline == null) {
    return action === 'start' ? { ...round, deadline: now + remaining_ms } : round;
  }
  if (action === 'pause') return { ...round, remaining_ms, deadline: null };
  if (action === 'save') return { ...round, remaining_ms };
  if (questions[round.log.length].id !== questionId) return round;
  if (action === 'reveal') return { ...round, remaining_ms, revealed: true };
  if (action !== 'skip' && !(action === 'correct' && round.revealed)) return round;
  const log = [...round.log, { q: questionId, correct: action === 'correct' }];
  const deadline = log.length === questions.length ? null : round.deadline;
  return { remaining_ms, log, revealed: false, deadline };
}
