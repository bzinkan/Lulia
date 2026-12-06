import assert from 'node:assert/strict';
import test from 'node:test';
import {
  UNIT_COLOURS, colourOf, daysOffSummary, dueLine, fitLine, fixLabel, localToday, longerThanPlanned, moveUnit, reviewPlaces,
  namesText, shortDate, spanText, stepUnit, stripWeeks, taughtText, teachLabel, teachLeftText, teachText, unitDayRange,
  unitStatus, waitingUnits, weekdayDate,
} from '../src/lib/yearPlan.mjs';
import { classAddress } from '../src/lib/classRoutes.mjs';

const SCIENCE = '22222222-2222-2222-2222-222222222222';

const year = {
  today: '2026-12-04', monday: '2026-11-30',
  settings: { finish: '2027-04-09', last_day: '2027-05-27', review_days: 5, late_ok: false },
  review: { from: '2027-04-05', to: '2027-04-09', days: 5, late: false },
  fit: { from: '2026-12-07', to_finish: 72, planned: 65, spare: 7, over: 0, late_ok: false },
  units: [
    { id: 'sun', key: 'k0', name: 'The Solar System', written: true, days: 24, planned_days: 24, state: 'now',
      lessons: [{ title: 'The sun and its planets', state: 'now' }, { title: 'Comparing the planets', state: 'ahead' }] },
    { id: 'k1', key: 'k1', name: 'Forces and Motion', written: false, days: 20, after_test: false, state: 'next' },
    { id: 'k2', key: 'k2', name: 'Light and Sound', written: false, days: 24, after_test: false, state: 'later' },
    { id: 'k3', key: 'k3', name: 'Ecosystems project', written: false, days: 10, after_test: true, state: 'later' },
  ],
};

test('dates read the way the mockup writes them', () => {
  assert.equal(shortDate('2027-01-15'), 'Jan 15');
  assert.equal(weekdayDate('2027-01-08'), 'Fri Jan 8');
  assert.equal(spanText('2027-01-15', '2027-02-12'), 'Jan 15 – Feb 12');
  assert.equal(spanText('2027-04-05', '2027-04-09'), 'Apr 5 – 9');
  assert.equal(spanText('2027-04-05', '2027-04-05'), 'Apr 5');
  assert.equal(localToday(new Date(2026, 11, 4, 21, 30)), '2026-12-04');
});

test('the line at the top says on track, behind with why, or past the finish by choice', () => {
  assert.deepEqual(fitLine(year), { tone: 'ok', lead: 'On track.', text: '65 days planned for the 72 school days from Dec 7 to Apr 9, so 7 days to spare.' });
  assert.equal(fitLine({ ...year, fit: { ...year.fit, spare: 0, planned: 72, from: null } }).text,
    '72 days planned for the 72 school days before Apr 9, with none to spare.');

  const behind = {
    ...year, fit: { ...year.fit, over: 2, spare: 0 }, review: { ...year.review, to: '2027-04-13', late: true },
    units: [{ ...year.units[0], days: 30, state: 'now' }, ...year.units.slice(1)],
  };
  assert.deepEqual(fitLine(behind), {
    tone: 'ask', lead: 'Behind by 2 days.',
    text: 'The Solar System runs 6 days longer than planned. The review would end Apr 13, after your finish date of Apr 9.',
  });
  const chosen = { ...behind, fit: { ...behind.fit, late_ok: true } };
  assert.deepEqual(fitLine(chosen), { tone: 'quiet', text: 'The review runs to Apr 13, 2 school days past Apr 9. You chose this.' });
  assert.equal(fitLine({ ...year, today: '2027-04-20' }).text, 'Your test date is behind you. The rest of the year runs to May 27.');
});

test('a fix says what it does', () => {
  assert.equal(fixLabel({ kind: 'unit', name: 'Light and Sound', from: 24, to: 22 }, year), 'Take 2 days from Light and Sound (24 → 22)');
  assert.equal(fixLabel({ kind: 'review', from: 5, to: 3 }, year), 'Shorten the review to 3 days');
  assert.equal(fixLabel({ kind: 'late' }, year), 'Let it run past Apr 9');
});

test('the units not written yet go back in order, and move only on their side of the test', () => {
  const units = waitingUnits(year);
  assert.deepEqual(units.map(u => [u.key, u.days, u.after_test]), [['k1', 20, false], ['k2', 24, false], ['k3', 10, true]]);
  assert.deepEqual(moveUnit(units, 'k2', -1).map(u => u.key), ['k2', 'k1', 'k3']);
  assert.deepEqual(moveUnit(units, 'k2', 1).map(u => u.key), ['k1', 'k2', 'k3']);     // the after-test unit stays after
  assert.deepEqual(moveUnit(units, 'k3', -1).map(u => u.key), ['k1', 'k2', 'k3']);
  assert.deepEqual(stepUnit(units, 'k1', -1).map(u => u.days), [19, 24, 10]);
  assert.equal(stepUnit([{ key: 'a', days: 3 }], 'a', -1)[0].days, 3);
  assert.equal(units[0].days, 20);                                                     // the list given is not changed
});

test('each unit has its own colour and a line under its name', () => {
  const colours = colourOf(year.units);
  assert.equal(colours.sun, UNIT_COLOURS[0]);
  assert.equal(colours.k3, UNIT_COLOURS[3]);
  assert.equal(unitStatus(year.units[0]), 'You are here: lesson 1 of 2, The sun and its planets');
  assert.equal(unitStatus(year.units[1]), 'Its lessons are written when Next Week reaches it, or now.');
  assert.equal(unitStatus(year.units[2]), 'Its lessons come later.');
  assert.equal(unitStatus({ ...year.units[1], beyond: true }), 'Past the last day of school');
  assert.equal(unitStatus({ written: true, state: 'ahead', days: 22, planned_days: 20, lessons: [{}, {}, {}] }),
    '3 lessons written · 2 days longer than planned');
  assert.deepEqual(longerThanPlanned([{ name: 'A', written: true, days: 26, planned_days: 24 }, { name: 'B', written: false, days: 30, planned_days: 20 }]),
    [{ name: 'A', days: 2 }]);
});

test('the strip comes in weeks with the month where a new one begins', () => {
  const cells = [];
  for (const monday of ['2026-11-30', '2026-12-07', '2026-12-28', '2027-01-04']) {
    const [y, m, d] = monday.split('-').map(Number);
    for (let i = 0; i < 5; i += 1) {
      const day = new Date(Date.UTC(y, m - 1, d + i));
      cells.push({ date: day.toISOString().slice(0, 10), kind: 'unit' });
    }
  }
  assert.deepEqual(stripWeeks(cells).map(w => [w.monday, w.month, w.days.length]), [
    ['2026-11-30', 'Dec', 5], ['2026-12-07', '', 5], ['2026-12-28', 'Jan', 5], ['2027-01-04', '', 5]]);
});

test('days off are counted up to the last day, and a due unit is said plainly', () => {
  const off = [{ date: '2026-12-21', label: 'Winter break' }, { date: '2026-12-22', label: 'Winter break' },
    { date: '2027-01-18', label: 'MLK Day' }, { date: '2027-06-01', label: 'Summer' }];
  assert.deepEqual(daysOffSummary(off, '2027-05-27'), { count: 3, names: ['Winter break', 'MLK Day'] });
  assert.equal(dueLine({ key: 'k1', name: 'Forces and Motion', days: 20 }),
    'This week reaches Forces and Motion, the next unit of your year plan. Lulia writes its lessons first (about 20 days).');
  assert.equal(dueLine(null), '');
});

test('the year view is kept in the address when the class changes', () => {
  assert.equal(classAddress('/curriculum', '?view=year', SCIENCE), '/curriculum?view=year');
});

test('a unit already taught says what it does, and its review waits late in the year (Phase 166)', () => {
  const units = [
    { key: 'k0', name: 'The Solar System', written: true },
    { key: 'k1', name: 'Rocks, Minerals and Soil', written: false, after_test: false, codes: ['6.ESS.1', '6.ESS.2'] },
    { key: 'k2', name: 'Cellular to Multicellular', written: false, after_test: false },
    { key: 'k3', name: 'Matter and Motion', written: false, after_test: false },
    { key: 'k4', name: 'Field work', written: false, after_test: true },
  ];
  assert.deepEqual(reviewPlaces(units, 'k1'), {
    options: [
      { id: 'after:k2', label: 'After Cellular to Multicellular' }, { id: 'after:k3', label: 'After Matter and Motion' },
      { id: 'after_test', label: 'After the test' },
    ],
    initial: 'after:k3',
  });
  assert.deepEqual(reviewPlaces(units.slice(0, 2), 'k1', false), { options: [{ id: 'next', label: 'Next' }], initial: 'next' });
  assert.equal(taughtText(units[1]), 'Its 2 standards are marked taught, and it leaves the units still to come, so the units after it move up.');
  assert.equal(taughtText({ codes: [] }), 'It leaves the units still to come, so the units after it move up.');
  // A review may be one day; a unit has three at least.
  assert.deepEqual(unitDayRange({ review: true }), { min: 1, max: 10 });
  assert.deepEqual(unitDayRange({}), { min: 3, max: 60 });
  const waiting = waitingUnits({ units: [{ key: 'r', days: 2, after_test: false, review_of: 'Rocks, Minerals and Soil' }] });
  assert.deepEqual(waiting, [{ key: 'r', days: 2, after_test: false, review: true }]);
  assert.deepEqual(stepUnit(waiting, 'r', -1).map(u => u.days), [1]);
  assert.deepEqual(stepUnit(stepUnit(waiting, 'r', -1), 'r', -1).map(u => u.days), [1]);
  assert.equal(unitStatus({ written: false, review_of: 'Rocks, Minerals and Soil', state: 'later' }),
    'A review of Rocks, Minerals and Soil, taught earlier. Lulia writes its lessons when its turn comes.');
});

test('Teach it now says which units it goes ahead of and what Lulia writes (Phase 168)', () => {
  assert.equal(namesText([]), '');
  assert.equal(namesText(['A']), 'A');
  assert.equal(namesText(['A', 'B', 'C']), 'A, B and C');
  const cells = {
    name: 'Cellular to Multicellular',
    teach: { can: true, passes: ['Matter and Motion'], waiting: [], after: null, left: ['6.LS.4'], taught: ['6.LS.1', '6.LS.2', '6.LS.3'], days: 5, max_days: 21 },
  };
  assert.equal(teachLabel(cells), 'Teach it now');
  assert.equal(teachText(cells), 'It goes ahead of Matter and Motion. Matter and Motion keeps its lessons and follows it.');
  assert.equal(teachLeftText(cells), '6.LS.1, 6.LS.2 and 6.LS.3 are marked taught, so Lulia writes lessons for 6.LS.4 only.');
  assert.equal(teachLeftText({ teach: { left: ['6.LS.4'], taught: [] } }), 'Lulia writes its lessons.');
  assert.equal(unitStatus({ written: true, state: 'ahead', lessons: [{ title: 'Structure and function' }] }), '1 lesson written');
  // In the middle of a unit, it is taught next, after that unit.
  const next = { teach: { can: true, passes: [], waiting: ['Forces'], after: 'The Solar System' } };
  assert.equal(teachLabel(next), 'Teach it next');
  assert.equal(teachText(next), 'It comes right after The Solar System, which the class is on now. It goes ahead of Forces.');
});

