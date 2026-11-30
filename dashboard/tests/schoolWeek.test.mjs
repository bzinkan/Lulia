import assert from 'node:assert/strict';
import test from 'node:test';
import { currentSchoolWeek, iso, mondayOf, planningWeek, reopenFrom } from '../src/lib/schoolWeek.mjs';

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

test('a page on the week it opened on still finds the week a teacher left', () => {
  // The reopened week is the newest one from here on (Phase 105), so a pack for the week
  // that just ended comes back on Friday evening, Saturday and Sunday too.
  for (const [day, hour] of [[25, 12], [27, 16], [28, 12], [29, 12]]) {
    const now = at(day, hour);
    assert.equal(iso(reopenFrom(planningWeek(now), now)), '2026-11-23', `November ${day}`);
  }
  assert.equal(iso(reopenFrom(planningWeek(at(30)), at(30))), '2026-11-30');
  // A week the teacher went to looks from itself, so another class opens on that week.
  assert.equal(iso(reopenFrom(new Date(2026, 11, 7), at(29))), '2026-12-07');
  assert.equal(iso(reopenFrom(new Date(2026, 10, 16), at(29))), '2026-11-16');
});

test('the Calendar still opens on this week on Friday and on the next at the weekend', () => {
  assert.equal(iso(currentSchoolWeek(at(27, 16))), '2026-11-23');
  assert.equal(iso(currentSchoolWeek(at(28))), '2026-11-30');
  assert.equal(iso(currentSchoolWeek(at(29))), '2026-11-30');
  assert.equal(iso(mondayOf(at(29))), '2026-11-23');
});
