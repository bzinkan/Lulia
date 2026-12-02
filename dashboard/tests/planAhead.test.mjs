import assert from 'node:assert/strict';
import test from 'node:test';
import {
  LESSON_COLOURS, breaksLine, chipsFor, dayOf, endsLesson, isWaiting, lessonColour, startsRow, stepDays, suggestionLine,
  summaryLine, weekState,
} from '../src/lib/planAhead.mjs';

const board = {
  weeks: [{ monday: '2026-12-07' }, { monday: '2026-12-14' }, { monday: '2027-01-04' }],
  teaching_days: 15, through: '2027-01-08',
  lessons: [{ lesson_id: 'a', days: [{ date: '2026-12-07' }, { date: '2026-12-08' }] }, { lesson_id: 'b', days: [] }],
  breaks: [{ after: 1, from: '2026-12-21', to: '2027-01-01', label: 'Winter break' }],
};

test('a lesson keeps one colour from its id', () => {
  assert.equal(lessonColour('L1'), lessonColour('L1'));
  assert.ok(LESSON_COLOURS.includes(lessonColour('anything')));
});

test('the plan is summed up in a line, with the weeks off it skips', () => {
  assert.equal(summaryLine(board), '15 teaching days · 2 lessons · through Fri, Jan 8.');
  assert.equal(breaksLine(board), 'Winter break (Dec 21 – Jan 1) is skipped.');
  assert.equal(breaksLine({ breaks: [] }), '');
});

test('a day shows its sheets in the order they are made', () => {
  assert.deepEqual(chipsFor(['warm_up', 'nope', 'exit_ticket']).map(c => c.letter), ['U', 'E']);
});

test('a lesson is named where it starts a row and stepped where it ends', () => {
  const days = [{ lesson_id: 'a' }, { lesson_id: 'a' }, { off: 'Holiday' }, { lesson_id: 'a' }, { lesson_id: 'b' }];
  assert.deepEqual(days.map((_, i) => startsRow(days, i)), [true, false, false, false, true]);
  assert.equal(endsLesson(board, '2026-12-08', 'a'), true);
  assert.equal(endsLesson(board, '2026-12-07', 'a'), false);
  assert.equal(dayOf({ number: 2, of: 3 }), 'Day 2 of 3');
  assert.equal(dayOf({ number: 2 }), 'Day 2');
});

test('each week says where it stands', () => {
  const settings = { auto: true, through: '2027-01-08', last: null };
  assert.equal(weekState({ monday: '2026-12-07', state: 'made' }, settings, 0).text, 'Pack made');
  assert.equal(weekState({ monday: '2026-12-14', state: null }, settings, 1).text, 'Sheets made after the check-in before it');
  assert.equal(weekState({ monday: '2026-12-14', state: null }, { auto: false }, 1).text, 'Lessons only for now');
  const failed = { ...settings, last: { week: '2026-12-14', status: 'failed', message: 'No lessons.' } };
  assert.deepEqual(weekState({ monday: '2026-12-14', state: null }, failed, 1), {
    text: "Lulia couldn't make this week", tone: 'bad', message: 'No lessons.' });
  const started = { ...settings, last: { week: '2026-12-14', status: 'started' } };
  assert.equal(weekState({ monday: '2026-12-14', state: null }, started, 1).tone, 'busy');
  assert.equal(isWaiting({ settings: started, weeks: [] }), true);
  assert.equal(isWaiting({ settings, weeks: [{ state: 'making' }] }), true);
  assert.equal(isWaiting({ settings, weeks: [{ state: 'made' }] }), false);
});

test('suggested lessons add up against the days there are', () => {
  const lessons = [{ days: 2, standards: ['6.LS.1'] }, { days: 3, standards: ['6.LS.1', '6.LS.2'] }];
  assert.equal(suggestionLine(lessons, 10), '5 days for 2 standards. 5 days of these weeks are left to plan.');
  assert.equal(suggestionLine(lessons, 4, ['6.LS.3']),
    '5 days for 2 standards. That runs 1 day past these weeks; the rest follow on. Not taught yet: 6.LS.3.');
  assert.deepEqual(stepDays(lessons, 0, -1).map(l => l.days), [1, 3]);
  assert.deepEqual(stepDays(lessons, 0, -5).map(l => l.days), [1, 3]);
  assert.deepEqual(stepDays(lessons, 1, 9).map(l => l.days), [2, 5]);
});
