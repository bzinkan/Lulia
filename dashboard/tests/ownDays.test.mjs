import assert from 'node:assert/strict';
import test from 'node:test';
import {
  dateOf, dayName, keepEffect, keepQuestion, namesText, ownDaysRequest, remainingDates,
} from '../src/lib/ownDays.mjs';

// Brian's 6th grade science week of Dec 7, 2026.
const WEEK = { weekDate: '2026-12-07', dates: ['2026-12-07', '2026-12-08', '2026-12-09', '2026-12-10', '2026-12-11'] };
const THU_FRI = { dates: ['2026-12-10', '2026-12-11'], rest: false };

test("Brian's own message keeps Thursday and Friday and asks for nothing else", () => {
  const said = 'I will come up with the project, just leave 12-10 and 12-11 blank. '
    + 'Make sure investigation lessons to December 14 and 15';
  assert.deepEqual(ownDaysRequest(said, WEEK), THU_FRI);
});

test('the plain ways of asking for days of your own are read with no model', () => {
  for (const said of [
    'leave Thursday and Friday blank',
    'Leave thursday & friday open',
    'keep thursday and friday for my own project',
    'no lessons on Thursday and Friday',
    'No Lulia sheets for Thursday and Friday, please',
    "I'm doing my own project on Thursday and Friday",
    'leave Dec 10 and Dec 11 open',
    'leave thursday, dec 10 and friday blank please',
    'leave 2026-12-10 and 12/11 blank',
  ]) {
    assert.deepEqual(ownDaysRequest(said, WEEK), THU_FRI, said);
  }
  assert.deepEqual(ownDaysRequest('nothing on fri', WEEK), { dates: ['2026-12-11'], rest: false });
  assert.deepEqual(ownDaysRequest('skip Wednesday', WEEK), { dates: ['2026-12-09'], rest: false });
});

test('a change to a day is not a day of your own, and a second ask goes on to Lulia', () => {
  for (const said of ["skip friday's exit ticket", 'make Thursday more hands-on', 'keep friday as it is',
    'drop the quiz on Friday', 'what is planned for Thursday?']) {
    assert.equal(ownDaysRequest(said, WEEK), null, said);
  }
  assert.deepEqual(ownDaysRequest('leave Thursday blank and make Monday harder', WEEK),
    { dates: ['2026-12-10'], rest: true });
});

test('a day outside the week, or one Lulia is not planning, is said so and kept for nothing', () => {
  assert.deepEqual(ownDaysRequest('leave 1/4 blank', WEEK), { reason: 'outside' });
  assert.deepEqual(ownDaysRequest('leave Friday blank', { ...WEEK, dates: WEEK.dates.slice(0, 3) }), { reason: 'closed' });
});

test('a date is read in the year nearest the week on screen', () => {
  assert.equal(dateOf('Dec 10', '2026-12-07'), '2026-12-10');
  assert.equal(dateOf('1/4', '2026-12-28'), '2027-01-04');
  assert.equal(dateOf('dec 31', '2027-01-04'), '2026-12-31');
  assert.equal(dateOf('thursday', '2026-12-07'), '2026-12-10');
  assert.equal(dateOf('feb 30', '2026-12-07'), null);
});

test('the card says which days in words', () => {
  assert.equal(dayName('2026-12-10'), 'Thursday, Dec 10');
  assert.equal(namesText(['2026-12-11', '2026-12-10']), 'Thursday, Dec 10 and Friday, Dec 11');
  assert.equal(keepQuestion(['2026-12-10', '2026-12-11']), 'Keep Thursday, Dec 10 and Friday, Dec 11 as your own?');
  assert.match(keepEffect(['2026-12-10']), /no lesson or sheet on it .*planned for it move/);
  assert.deepEqual(remainingDates(WEEK.dates, ['2026-12-10', '2026-12-11']), ['2026-12-07', '2026-12-08', '2026-12-09']);
});
