import assert from 'node:assert/strict';
import test from 'node:test';
import { dayInWeek, dayNames, daysBefore, daysFrom, firstDay, planStart, replacedText, replacing, weekDates, weekdaysBefore } from '../src/lib/startOver.mjs';

const MON = '2026-11-30';
const built = { built: true, days: [
  { date: '2026-11-30', lesson: 'A', remove: [{ title: 'a1' }, { title: 'a2' }], keep: [] },
  { date: '2026-12-01', lesson: 'B', remove: [{ title: 'b1' }], keep: [{ title: 'b2', why: 'you printed it' }] },
  { date: '2026-12-02', lesson: null, remove: [{ title: 'c1' }], keep: [] },
] };

test('a week under way opens on today, so the days already taught stay', () => {
  assert.deepEqual(weekDates(MON), ['2026-11-30', '2026-12-01', '2026-12-02', '2026-12-03', '2026-12-04']);
  assert.equal(firstDay(MON, '2026-12-02'), '2026-12-02');
  assert.equal(firstDay(MON, '2026-11-27'), MON);          // a week still to come
  assert.equal(firstDay(MON, '2026-12-05'), MON);          // a week that is over
  assert.deepEqual(weekdaysBefore(MON, '2026-12-02'), ['2026-11-30', '2026-12-01']);
  assert.deepEqual(weekdaysBefore(MON, MON), []);
});

test('days are named the way a teacher says them', () => {
  assert.equal(dayNames([]), '');
  assert.equal(dayNames(['2026-11-30']), 'Monday');
  assert.equal(dayNames(['2026-11-30', '2026-12-01', '2026-12-02']), 'Monday, Tuesday and Wednesday');
});

test('what a new week replaces is counted from its first day', () => {
  assert.deepEqual(replacing(built, MON), { lessons: 2, sheets: 4, keep: [{ title: 'b2', why: 'you printed it' }] });
  assert.deepEqual(replacing(built, '2026-12-02'), { lessons: 0, sheets: 1, keep: [] });
  assert.equal(replacing(built, '2026-12-03'), null);
  assert.equal(replacing(null, MON), null);
  assert.deepEqual(daysBefore(built, '2026-12-02'), ['2026-11-30', '2026-12-01']);
  assert.equal(replacedText({ lessons: 1, sheets: 11 }), '1 lesson and 11 sheets');
  assert.equal(replacedText({ lessons: 0, sheets: 1 }), '1 sheet');
});

test('a preview replaces from the day chosen, else from its own first day', () => {
  const days = [{ day: 'thu', date: '2026-12-03' }, { day: 'Wednesday', date: '' }];
  assert.equal(planStart({ replace_from: '2026-12-01' }, days, MON), '2026-12-01');
  assert.equal(planStart({}, days, MON), '2026-12-02');
  assert.equal(planStart({}, [], MON), MON);
});

// Phase 138: the teaching days count from the week's first day, not from its Monday.
test('three teaching days from Wednesday are Wednesday to Friday', () => {
  const week = weekDates(MON);
  assert.deepEqual(daysFrom(week, '2026-12-02', 3), { available: 3, count: 3, span: 5, days: ['2026-12-02', '2026-12-03', '2026-12-04'] });
  assert.deepEqual(daysFrom(week, '2026-12-02', 5), { available: 3, count: 3, span: 5, days: ['2026-12-02', '2026-12-03', '2026-12-04'] });
  assert.deepEqual(daysFrom(week, '2026-12-02', 2), { available: 3, count: 2, span: 4, days: ['2026-12-02', '2026-12-03'] });
  assert.deepEqual(daysFrom(week, MON, 3), { available: 5, count: 3, span: 3, days: ['2026-11-30', '2026-12-01', '2026-12-02'] });
  assert.deepEqual(daysFrom(week, '2026-12-04', 5).days, ['2026-12-04']);
});

test('a calendar with a day off counts school days from the first day', () => {
  const calendar = ['2026-12-04', '2026-11-30', '2026-12-01', '2026-12-03'];      // no school on Wednesday
  assert.deepEqual(daysFrom(calendar, '2026-12-02', 5), { available: 2, count: 2, span: 4, days: ['2026-12-03', '2026-12-04'] });
  assert.deepEqual(daysFrom(calendar, '2026-12-01', 2), { available: 3, count: 2, span: 3, days: ['2026-12-01', '2026-12-03'] });
  assert.deepEqual(daysFrom([], MON, 5), { available: 0, count: 0, span: 0, days: [] });
  assert.deepEqual(daysFrom(['2026-11-30'], '2026-12-02', 5), { available: 0, count: 0, span: 1, days: [] });
});

test('a first day outside the week is its Monday', () => {
  assert.equal(dayInWeek(MON, '2026-12-03'), '2026-12-03');
  assert.equal(dayInWeek(MON, '2026-12-05'), MON);
  assert.equal(dayInWeek(MON, '2026-11-27'), MON);
  assert.equal(dayInWeek(MON, null), MON);
});
