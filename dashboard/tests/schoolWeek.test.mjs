import assert from 'node:assert/strict';
import test from 'node:test';
import {
  currentSchoolWeek, firstPlanningDay, iso, leadState, mondayOf, planningDay, planningWeek, schoolDay, weekJumps, weekNamed,
  weekRange, weekTitle, weekToLeadTo, weekWord,
} from '../src/lib/schoolWeek.mjs';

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

// Phase 138: a teacher planning on Tuesday evening (1 December 2026) plans Wednesday to Friday.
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

// The week header on Next Week: which week is on screen, in words. Monday 7 to Friday 11 December 2026.
const december = (day, hour = 12) => new Date(2026, 11, day, hour);

test('a week is written as its school days, across a month and a year', () => {
  assert.equal(weekRange(new Date(2026, 11, 7)), 'Dec 7 – 11');
  assert.equal(weekRange(new Date(2026, 10, 30)), 'Nov 30 – Dec 4');
  assert.equal(weekRange(new Date(2026, 11, 28)), 'Dec 28 – Jan 1');
});

test('this week, next week and last week are counted from the calendar week today is in', () => {
  for (const day of [7, 9, 11, 12, 13]) {
    assert.equal(weekWord(new Date(2026, 11, 7), december(day)), 'This week', `December ${day}`);
    assert.equal(weekWord(new Date(2026, 11, 14), december(day)), 'Next week', `December ${day}`);
    assert.equal(weekWord(new Date(2026, 10, 30), december(day)), 'Last week', `December ${day}`);
    assert.equal(weekWord(new Date(2026, 11, 21), december(day)), '', `December ${day}`);
  }
  assert.equal(weekWord(new Date(2026, 11, 16), december(9)), 'Next week', 'any day of a week names it');
  assert.equal(weekWord(new Date(2027, 2, 15), new Date(2027, 2, 12, 16)), 'Next week', 'across a clock change');
  assert.equal(weekWord(new Date(2027, 0, 4), new Date(2026, 11, 31)), 'Next week', 'across a year');
});

test('the header says the week whole, and a week with no word of its own by its days', () => {
  assert.equal(weekTitle(new Date(2026, 11, 7), december(9)), 'This week · Dec 7 – 11');
  assert.equal(weekTitle(new Date(2026, 11, 14), december(9)), 'Next week · Dec 14 – 18');
  assert.equal(weekTitle(new Date(2026, 11, 14), december(12)), 'Next week · Dec 14 – 18', 'on a Saturday');
  assert.equal(weekTitle(new Date(2026, 10, 30), december(9)), 'Last week · Nov 30 – Dec 4');
  assert.equal(weekTitle(new Date(2027, 0, 4), december(9)), 'Week of Jan 4 – 8');
});

test('this week and next week are one tap away, without the week on screen', () => {
  const jumps = (shown, now) => weekJumps(shown, now).map(jump => `${jump.label} ${iso(jump.monday)}`);
  assert.deepEqual(jumps(new Date(2026, 11, 7), december(9)), ['Next week 2026-12-14']);
  assert.deepEqual(jumps(new Date(2026, 11, 14), december(9)), ['This week 2026-12-07']);
  assert.deepEqual(jumps(new Date(2026, 11, 21), december(9)), ['This week 2026-12-07', 'Next week 2026-12-14']);
  assert.deepEqual(jumps(new Date(2026, 11, 14), december(13)), ['This week 2026-12-07'], 'on a Sunday');
});

test('Next Week leads on to the coming week from Thursday, or once this week is built', () => {
  const lead = (shown, day, built = false, hour = 12) => {
    const monday = weekToLeadTo(shown, { built, now: december(day, hour) });
    return monday && iso(monday);
  };
  const thisWeek = new Date(2026, 11, 7);
  for (const day of [7, 8, 9]) assert.equal(lead(thisWeek, day), null, `December ${day}, nothing built`);
  assert.equal(lead(thisWeek, 10), '2026-12-14', 'Thursday');
  assert.equal(lead(thisWeek, 11), '2026-12-14', 'Friday');
  assert.equal(lead(thisWeek, 11, false, 16), '2026-12-14', 'Friday afternoon, back on this week');
  assert.equal(lead(thisWeek, 7, true), '2026-12-14', 'Monday of a built week');
  assert.equal(lead(new Date(2026, 11, 14), 10, true), null, 'next week is on screen already');
  assert.equal(lead(new Date(2026, 10, 30), 10, true), null, 'an earlier week');
  assert.equal(lead(thisWeek, 12, true), null, 'Saturday: the page opens on the coming week');
  assert.equal(lead(thisWeek, 13, true), null, 'Sunday');
});

test('the lead says nothing of a week with no school, with only the teacher’s own days, or with lessons built', () => {
  const open = { school: null, own_day: null, lesson: null, planned: null };
  const off = { ...open, school: { is_school_day: false, label: 'Winter break' } };
  const half = { ...open, school: { is_school_day: true, label: 'Half day' } };
  const own = { ...open, own_day: { label: 'Science fair' } };
  assert.equal(leadState(null), 'unknown', 'a week that could not be read is not a week with nothing in it');
  assert.equal(leadState([open, open, open, open, open]), 'open');
  assert.equal(leadState([off, off, half, open, open]), 'open', 'a half day is a school day');
  assert.equal(leadState([off, off, off, off, off]), null);
  assert.equal(leadState([off, off, off, own, own]), null);
  assert.equal(leadState([open, { ...open, planned: { title: 'Rates' } }, open, open, open]), 'planned');
  assert.equal(leadState([{ ...open, lesson: { title: 'Rates' } }, open, open, open, open]), null);
  assert.equal(leadState([]), null);
});
