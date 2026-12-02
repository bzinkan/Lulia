import assert from 'node:assert/strict';
import test from 'node:test';
import { currentSchoolWeek, firstPlanningDay, iso, mondayOf, planningDay, planningWeek, schoolDay, weekNamed } from '../src/lib/schoolWeek.mjs';

// Local times, as in a teacher's browser. Monday 23 November 2026 to Monday 30 November 2026.
const at = (day, hour = 12) => new Date(2026, 10, day, hour);
const opens = (day, hour) => iso(planningWeek(at(day, hour)));

test('Next Week opens on this week on a school day', () => {
  for (const day of [23, 24, 25, 26]) assert.equal(opens(day, 20), '2026-11-23');
  assert.equal(opens(23, 0), '2026-11-23');
  assert.equal(opens(27, 14), '2026-11-23', 'Friday before the school day ends');
});

test('Next Week opens on the coming Monday from Friday afternoon through Sunday', () => {
  for (const [day, hour] of [[27, 15], [27, 23], [28, 0], [28, 12], [29, 0], [29, 12], [29, 23], [30, 0]]) {
    assert.equal(opens(day, hour), '2026-11-30', `November ${day} at ${hour}:00`);
  }
});

test('the coming Monday is right across a month, a year and a clock change', () => {
  assert.equal(iso(planningWeek(new Date(2026, 11, 31, 16))), '2026-12-28', 'a Thursday');
  assert.equal(iso(planningWeek(new Date(2027, 0, 1, 16))), '2027-01-04', 'a Friday afternoon');
  assert.equal(iso(planningWeek(new Date(2027, 0, 31))), '2027-02-01', 'a Sunday');
  assert.equal(iso(planningWeek(new Date(2027, 2, 12, 16))), '2027-03-15', 'the Friday before the clocks change');
  assert.equal(iso(planningWeek(new Date(2027, 2, 14, 1))), '2027-03-15', 'the Sunday they change');
});

test('an address names a week by any of its days, and nothing else names one', () => {
  assert.equal(iso(weekNamed('2026-11-23')), '2026-11-23');
  assert.equal(iso(weekNamed('2026-11-25')), '2026-11-23');
  assert.equal(iso(weekNamed('2026-11-29')), '2026-11-23', 'a Sunday is the end of its week');
  for (const value of [null, undefined, '', 'next', '2026-11', '2026-02-30', '2026-13-01', '2026-11-23T00:00:00', ' 2026-11-23']) {
    assert.equal(weekNamed(value), null, String(value));
  }
});

test('the Calendar still opens on this week on Friday and on the next at the weekend', () => {
  assert.equal(iso(currentSchoolWeek(at(27, 16))), '2026-11-23');
  assert.equal(iso(currentSchoolWeek(at(28))), '2026-11-30');
  assert.equal(iso(currentSchoolWeek(at(29))), '2026-11-30');
  assert.equal(iso(mondayOf(at(29))), '2026-11-23');
});

// Phase 137: a teacher planning on Tuesday evening (1 December 2026) plans Wednesday to Friday.
test('the first day to plan is today until its classes are over, then the next school day', () => {
  const first = (day, hour) => iso(planningDay(new Date(2026, 11, day, hour)));
  assert.equal(first(1, 8), '2026-12-01', 'Tuesday morning');
  assert.equal(first(1, 20), '2026-12-02', 'Tuesday evening');
  assert.equal(first(3, 15), '2026-12-04', 'Thursday at 3');
  assert.equal(first(4, 14), '2026-12-04', 'Friday before the school day ends');
  assert.equal(first(4, 15), '2026-12-07', 'Friday afternoon is the coming Monday');
  assert.equal(first(5, 12), '2026-12-07', 'Saturday');
  assert.equal(first(6, 23), '2026-12-07', 'Sunday night');
  assert.equal(iso(planningDay(new Date(2026, 10, 30, 22))), '2026-12-01', 'across a month');
});

test('a week opens on its first day still to plan, and any other week on its Monday', () => {
  const tuesdayEvening = new Date(2026, 11, 1, 20);
  assert.equal(iso(firstPlanningDay(new Date(2026, 10, 30), tuesdayEvening)), '2026-12-02');
  assert.equal(iso(firstPlanningDay(new Date(2026, 11, 7), tuesdayEvening)), '2026-12-07', 'next week');
  assert.equal(iso(firstPlanningDay(new Date(2026, 10, 23), tuesdayEvening)), '2026-11-23', 'last week');
  assert.equal(iso(firstPlanningDay(new Date(2026, 10, 30), new Date(2026, 10, 30, 7))), '2026-11-30', 'Monday morning');
  assert.equal(iso(firstPlanningDay(new Date(2026, 11, 7), new Date(2026, 11, 4, 16))), '2026-12-07', 'Friday afternoon');
});

test('a Saturday or Sunday picked as the first day is the Monday after it', () => {
  assert.equal(iso(schoolDay(new Date(2026, 11, 2))), '2026-12-02');
  assert.equal(iso(schoolDay(new Date(2026, 11, 5))), '2026-12-07');
  assert.equal(iso(schoolDay(new Date(2026, 11, 6))), '2026-12-07');
  assert.equal(iso(schoolDay(new Date(2026, 11, 31))), '2026-12-31');
  assert.equal(iso(schoolDay(new Date(2027, 0, 2))), '2027-01-04', 'across a year');
});
