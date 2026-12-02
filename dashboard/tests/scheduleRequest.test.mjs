import assert from 'node:assert/strict';
import test from 'node:test';
import { scheduleRequest, previewDayLimit } from '../src/lib/scheduleRequest.mjs';
import { weekDates } from '../src/lib/startOver.mjs';

const weekDate = '2026-11-30';
const dates = weekDates(weekDate);
const current = { weekDate, firstDay: weekDate, teachingDays: 3, dates };

test('chat proposes Wednesday through Friday from a Monday through Wednesday preview', () => {
  const expected = { firstDay: '2026-12-02', teachingDays: 3, dates: dates.slice(2) };
  for (const message of ['Start Wednesday and plan three days', 'Start on Wed for 3 teaching days',
    'Could you start the week on Wednesday?', 'Begin on 2026-12-02', 'Move the start to Wednesday', 'Start Wednesday, and plan three days', 'Could we do Wednesday to Friday?']) {
    assert.deepEqual(scheduleRequest(message, current), expected, message);
  }
});

test('chat changes the number of teaching days without moving the first day', () => {
  for (const message of ['Please make it two days', 'Use only two days', 'Make this a two-day week']) {
    assert.deepEqual(scheduleRequest(message, current), {
      firstDay: weekDate, teachingDays: 2, dates: dates.slice(0, 2),
    }, message);
  }
});

test('a proposal skips school closures and sends the last weekday index to the existing preview route', () => {
  const schoolDates = dates.filter(date => date !== '2026-12-01');
  const result = scheduleRequest('Start Monday and plan 4 days', { ...current, dates: schoolDates });
  assert.deepEqual(result.dates, schoolDates);
  assert.equal(previewDayLimit(weekDate, result.dates), 5);
  assert.equal(previewDayLimit(weekDate, schoolDates.slice(0, 2)), 3);
});

test('closed, outside-week, and overlong requests leave the dates alone and require help', () => {
  assert.equal(scheduleRequest('Start Wednesday', { ...current, dates: dates.filter(date => date !== '2026-12-02') }).reason, 'closed');
  assert.equal(scheduleRequest('Start on 2026-12-09', current).reason, 'outside');
  assert.equal(scheduleRequest('Start Thursday for 3 days', current).reason, 'too-many');
  assert.equal(scheduleRequest('Start Wednesday and plan seven days', current).reason, 'too-many');
  assert.equal(scheduleRequest('Start next Wednesday', current).reason, 'unsupported');
});

test('moving a lesson, skipping a day, and mixed scheduling requests receive clear fallback results', () => {
  for (const message of ['Move Wednesday’s lesson to Thursday', 'Skip Monday', 'Change the schedule',
    'Start Wednesday and make the worksheet shorter', 'Move Wednesday to Thursday', 'Teach Wednesday and Friday', 'Skip Monday due to PD', 'No school Monday, please plan around it']) {
    assert.equal(scheduleRequest(message, current).reason, 'unsupported', message);
  }
});

test('lesson openings, worksheet edits, and activity timings still go through preview revision', () => {
  for (const message of ["Start Wednesday's lesson with a demo", 'Start Wednesday with a microscope lab',
    'Move the exit ticket to Wednesday', 'Change Wednesday to a lab', 'Start the lesson on Wednesday with a demo',
    'Give students three days to finish the project', 'Schedule ten minutes for practice', 'Remove Monday’s exit ticket', 'Start the week with a demonstration', 'Change the week to focus on decimals']) {
    assert.equal(scheduleRequest(message, current), null, message);
  }
});
