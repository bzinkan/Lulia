import assert from 'node:assert/strict';
import test from 'node:test';
import {
  allAsPlanned, answersOf, dayList, dayNumbers, moveText, outcomeChoices, plannedLessons, recapSummary, recapTitle, resultText,
  unfinished, weekSlots,
} from '../src/lib/weekRecap.mjs';

const SUB = { lesson_id: 'sub', title: 'Subtracting fractions', days: ['2026-12-03', '2026-12-04'], later: 0, outcome: 'more', more_days: 1 };
const ADD = { lesson_id: 'add', title: 'Adding fractions', days: ['2026-12-01', '2026-12-02'], later: 0, outcome: 'done', more_days: 1 };

test('the card asks about the week the teacher is in or has just left', () => {
  assert.equal(recapTitle('2026-11-30', '2026-12-07', '2026-12-02', false), 'How is this week going?');
  assert.equal(recapTitle('2026-11-30', '2026-12-07', '2026-12-04', true), 'How did this week go?');
  assert.equal(recapTitle('2026-11-30', '2026-12-07', '2026-12-07', true), 'How did last week go?');
  assert.equal(recapTitle('2026-12-14', '2027-01-04', '2027-01-04', true), 'How did the week of Dec 14 go?');
});

test('a lesson with days to come is on track or finished early, never left out', () => {
  assert.deepEqual(outcomeChoices(SUB).map(c => c.label), ['Finished', 'Needs another day', "Didn't get to it", 'Leave it out']);
  assert.deepEqual(outcomeChoices({ ...SUB, later: 1 }).map(c => c.label), ['On track', 'Needs another day', "Didn't get to it", 'Finished early']);
  assert.equal(outcomeChoices(SUB, '2026-12-04')[0].label, 'On track');         // Friday is not over yet
  assert.equal(outcomeChoices(ADD, '2026-12-04')[0].label, 'Finished');
  assert.deepEqual(answersOf([ADD, SUB]), [{ lesson_id: 'add', outcome: 'done' }, { lesson_id: 'sub', outcome: 'more', days: 1 }]);
  assert.deepEqual(unfinished([ADD, SUB]).map(l => l.lesson_id), ['sub']);
  assert.equal(allAsPlanned([ADD]), true);
  assert.equal(allAsPlanned([ADD, SUB]), false);
});

test('days, moves and results read the way a teacher says them', () => {
  assert.equal(dayList(['2026-12-07']), 'Mon, Dec 7');
  assert.equal(dayList(['2026-12-08', '2026-12-09']), 'Tue, Dec 8 and Wed, Dec 9');
  assert.equal(dayList(['2026-12-07', '2026-12-08', '2026-12-09']), 'Mon, Dec 7 to Wed, Dec 9');
  assert.equal(moveText({ title: 'Test', to: ['2026-12-16'] }), 'Test: Wed, Dec 16');
  assert.equal(moveText({ title: 'Test', to: [] }), 'Test: no day now');
  assert.equal(resultText({ date: '2026-12-04', label: 'Exit ticket', papers: 20, waiting: 2, average: 71 }), 'Exit ticket, Fri: 71% on 20 papers, 2 to approve');
  assert.equal(resultText({ date: '2026-12-04', label: 'Exit ticket', papers: 0, waiting: 3, average: null }), 'Exit ticket, Fri: 3 to approve');
});

test('the answered card says what the answers did', () => {
  const moves = [{ lesson_id: 'sub', title: 'Subtracting fractions', to: ['2026-12-07'] },
    { lesson_id: 'x', title: 'Add mixed numbers', to: ['2026-12-08', '2026-12-09'] }];
  assert.equal(recapSummary({ lessons: [ADD], moves: [], move_later: true }), 'Everything went as planned.');
  assert.equal(recapSummary({ lessons: [ADD], moves: [], move_later: true }, false), 'Everything is on track.');
  assert.equal(recapSummary({ lessons: [ADD, SUB], moves, move_later: true }),
    'Subtracting fractions gets another day on Mon, Dec 7. 1 later lesson moved back.');
  assert.equal(recapSummary({ lessons: [{ ...SUB, outcome: 'not_taught' }], moves, move_later: true }),
    'Subtracting fractions is on Mon, Dec 7. 1 later lesson moved back.');
  assert.equal(recapSummary({ lessons: [SUB], moves: [], move_later: false }), "Subtracting fractions isn't finished, and you are fitting it in.");
  assert.equal(recapSummary({ lessons: [{ ...SUB, outcome: 'drop' }], moves: [], move_later: true }), 'Subtracting fractions is left out.');
});

test('a day counts the lesson’s days before the week and the ones chosen in it', () => {
  const lessons = new Map([
    ['sub', { id: 'sub', periods: 3, base_periods: 2, days_before: 2 }],
    ['mix', { id: 'mix', periods: 2, base_periods: 2, days_before: 0 }],
    ['one', { id: 'one', periods: 1, base_periods: 1, days_before: 0 }],
  ]);
  const slots = [['2026-12-07', 'sub'], ['2026-12-08', 'mix'], ['2026-12-09', 'mix'], ['2026-12-10', 'one'], ['2026-12-11', null]]
    .map(([date, lesson_id]) => ({ date, lesson_id }));
  assert.deepEqual(dayNumbers(slots, lessons), {
    '2026-12-07': { number: 3, total: 3, extra: true },
    '2026-12-08': { number: 1, total: 2, extra: false },
    '2026-12-09': { number: 2, total: 2, extra: false },
    '2026-12-10': { number: 1, total: 1, extra: false },
  });
  // Picked again by hand, with nothing answered: day 3 of 3, never day 1.
  const again = new Map([['sub', { id: 'sub', periods: 2, base_periods: 2, days_before: 2 }]]);
  assert.deepEqual(dayNumbers([{ date: '2026-12-07', lesson_id: 'sub' }], again)['2026-12-07'], { number: 3, total: 3, extra: true });
});

test('a reopened week shows the lessons it was planned with, until last week’s answers move them', () => {
  const pacing = { days: [{ date: 'd1', lesson_id: 'a' }, { date: 'd2', lesson_id: 'b' }, { date: 'd3', lesson_id: 'c' }], lessons: [{ id: 'a' }, { id: 'b' }, { id: 'c' }] };
  const plan = { focus: { pacing_days: { mon: { date: 'd1', lesson_id: 'c' }, tue: { date: 'd2', lesson_id: 'gone' } } } };
  const ids = (choices, p) => weekSlots(pacing, 3, choices, p).map(slot => slot.lesson_id);
  assert.deepEqual(ids({}, null), ['a', 'b', 'c']);
  assert.deepEqual(ids({}, plan), ['c', 'b', 'c']);                    // a lesson the map no longer has falls back to the calendar
  assert.deepEqual(ids({ d1: null }, plan), [null, 'b', 'c']);
  assert.deepEqual(ids({}, { ...plan, before_recap: true }), ['a', 'b', 'c']);
  assert.deepEqual(plannedLessons({ plan_data: plan }), { d1: 'c', d2: 'gone' });
  assert.equal(weekSlots(pacing, 2, {}, null).length, 2);
});
