import assert from 'node:assert/strict';
import test from 'node:test';
import { linesFromEntries, newLine, practiceKey, practicePayload, toggleDay } from '../src/lib/practiceLines.mjs';

const WEEK = ['mon', 'tue', 'wed', 'thu', 'fri'];
const DAYS = [{ key: 'tue', label: 'Tue, Dec 1' }, { key: 'wed', label: 'Wed, Dec 2' }];

test('a new line starts on the first planned day', () => {
  assert.deepEqual(newLine(DAYS, 'ixl'), { days: ['tue'], site: 'ixl', what: '', ref: null });
  assert.deepEqual(newLine([], 'ixl').days, []);
});

test('tapping a day turns it on or off, in week order, and the last day stays on', () => {
  let line = newLine([{ key: 'thu', label: 'Thu' }], 'ixl');
  line = toggleDay(line, 'tue', WEEK);
  assert.deepEqual(line.days, ['tue', 'thu']);
  line = toggleDay(line, 'thu', WEEK);
  assert.deepEqual(line.days, ['tue']);
  assert.equal(toggleDay(line, 'tue', WEEK), line, 'a line keeps at least one day');
  // A day left over from another week does not count as the line's day.
  assert.deepEqual(toggleDay({ days: ['mon', 'tue'] }, 'tue', ['tue', 'wed']).days, ['mon', 'tue']);
});

test('a line is sent as one entry a planned day, and a line with no words is left out', () => {
  const lines = [
    { days: ['tue', 'thu', 'mon'], site: 'ixl', what: ' Fractions ', ref: 'H.1' },
    { days: ['wed'], site: 'quill', what: '', ref: null },
    { days: ['thu'], site: 'ixl', what: 'Fractions', ref: 'H.1' },
  ];
  assert.deepEqual(practicePayload(lines, ['tue', 'wed', 'thu']), [
    { day: 'tue', site: 'ixl', what: 'Fractions', ref: 'H.1' },
    { day: 'thu', site: 'ixl', what: 'Fractions', ref: 'H.1' },
  ]);
});

test('a reopened week gives back one line per practice, with all its days, and sends the same entries', () => {
  const stored = [
    { day: 'tue', site: 'ixl', site_name: 'IXL', what: 'Fractions', ref: 'H.1' },
    { day: 'wed', site: 'quill', site_name: 'Quill', what: 'Commas' },
    { day: 'thu', site: 'ixl', site_name: 'IXL', what: 'Fractions', ref: 'H.1' },
  ];
  const lines = linesFromEntries(stored);
  assert.deepEqual(lines, [
    { days: ['tue', 'thu'], site: 'ixl', what: 'Fractions', ref: 'H.1' },
    { days: ['wed'], site: 'quill', what: 'Commas', ref: null },
  ]);
  assert.equal(practiceKey(practicePayload(lines, WEEK)), practiceKey(stored), 'nothing looks changed after reopening');
  assert.deepEqual(linesFromEntries(null), []);
});

test('the same practice in another order is not a change', () => {
  const sent = practicePayload([
    { days: ['tue', 'thu'], site: 'ixl', what: 'Fractions' },
    { days: ['wed'], site: 'quill', what: 'Commas' },
  ], WEEK);
  const stored = [...sent].sort((a, b) => WEEK.indexOf(a.day) - WEEK.indexOf(b.day));
  assert.notDeepEqual(sent.map(e => e.day), stored.map(e => e.day));
  assert.equal(practiceKey(sent), practiceKey(stored));
  assert.notEqual(practiceKey(sent), practiceKey(stored.slice(1)));
});
