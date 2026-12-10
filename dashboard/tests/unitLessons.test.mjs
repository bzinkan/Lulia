import assert from 'node:assert/strict';
import test from 'node:test';
import { clampDays, comingNote, hmhChoices, hmhGrade, keptPlace, lessonRows, lessonsReady, placeChoices, totalDays } from '../src/lib/unitLessons.mjs';
import { unitStatus } from '../src/lib/yearPlan.mjs';

test('the lesson rows follow How many lessons? and keep what was typed', () => {
  const two = lessonRows([], 2, 3);
  assert.deepEqual(two, [{ title: '', days: 3 }, { title: '', days: 3 }]);
  const typed = [{ title: 'The Earth-Sun-Moon System', days: 3 }, { title: 'Seasons', days: 2 }];
  assert.deepEqual(lessonRows(typed, 3, 2), [...typed, { title: '', days: 2 }]);
  assert.deepEqual(lessonRows(typed, 1), [typed[0]]);
  assert.equal(lessonRows(typed, 99).length, 20);
  assert.equal(lessonRows(typed, -1).length, 0);
  assert.equal(lessonsReady(typed), true);
  assert.equal(lessonsReady([...typed, { title: '  ', days: 2 }]), false);
  assert.equal(totalDays(typed), 5);
  assert.deepEqual([clampDays(0), clampDays(4.4), clampDays(40)], [1, 4, 10]);
});

const LESSONS = [
  { key: 'a', label: 'Lesson 1', title: 'The Earth-Sun-Moon System', place: 'other', grades: ['8'] },
  { key: 'b', label: 'Lesson 2', title: 'Seasons', place: 'other', grades: ['8', '7'] },
];

test('an HMH unit from another grade says which grade before it is added', () => {
  assert.deepEqual(hmhGrade({ lessons: LESSONS }, '6', 'Ohio'), {
    grades: ['7', '8'], other: true, text: 'Ohio teaches this unit in 7th grade and 8th grade. Your class is 6th grade. You can still add it.',
  });
  const mixed = hmhGrade({ lessons: [...LESSONS, { key: 'c', title: 'Tides', place: 'own', grades: ['6'] }] }, '6', 'Ohio');
  assert.equal(mixed.text, 'Ohio teaches 2 of its 3 lessons in 7th grade and 8th grade. Your class is 6th grade. You can still add it.');
  assert.equal(hmhGrade({ lessons: [{ key: 'c', place: 'own', grades: ['6'] }] }, '6', 'Ohio'), null);
  const open = hmhGrade({ lessons: [{ key: 'c', place: 'open', grades: [] }] }, '6', 'Ohio');
  assert.equal(open.other, false);
  assert.match(open.text, /hasn’t matched/);
});

test('the HMH units on offer are the ones with lessons, named as the HMH tab names them', () => {
  const shelf = { units: [
    { key: 'k1', program: 'Into Science', group: 'Earth', label: 'Unit 2', name: 'Patterns in the Solar System', lessons: LESSONS },
    { key: 'k2', program: 'Into Science', group: '', label: 'Unit 3', name: '', lessons: [] },
  ] };
  const choices = hmhChoices(shelf);
  assert.equal(choices.length, 1);
  assert.deepEqual({ ...choices[0], unit: undefined }, {
    key: 'k1', program: 'Into Science', group: 'Earth', title: 'Patterns in the Solar System', under: 'Unit 2', count: 2, unit: undefined,
  });
  assert.deepEqual(hmhChoices(null), []);
});

test('a unit still to come says whose lessons it has', () => {
  const mine = { mine: true, from_hmh: false, lessons: [{ title: 'Seasons' }, { title: 'Tides' }] };
  assert.equal(comingNote(mine), 'Your 2 lessons join the plan when this unit comes up.');
  assert.equal(comingNote({ ...mine, from_hmh: true, lessons: [{ title: 'Seasons' }] }), 'Its 1 HMH lesson joins the plan when this unit comes up.');
  assert.equal(comingNote({ mine: false, lessons: [] }), 'Lulia writes its lessons when Next Week reaches it, or now.');
  assert.equal(unitStatus({ written: false, state: 'later', ...mine }), 'Your 2 lessons. They join your plan when this unit comes up.');
  assert.equal(unitStatus({ written: false, state: 'later', mine: true, from_hmh: true, lessons: [{ title: 'Seasons' }] }),
    '1 HMH lesson. It joins your plan when this unit comes up.');
});

test('Now waits for a unit\'s lessons and a place that cannot be chosen gives way to the default', () => {
  const places = [{ id: 'now', label: 'Now, before Forces and Motion' }, { id: 'next', label: 'Next, after Forces and Motion' },
    { id: 'after:a', label: 'After Light and Sound' }];
  assert.deepEqual(placeChoices(places, true), places);
  const waiting = placeChoices(places, false);
  assert.deepEqual(waiting[0], { ...places[0], disabled: true, why: 'Type its lessons to teach it now.' });
  assert.deepEqual(waiting.slice(1), places.slice(1));
  // A built week's reason, from the server, is kept as it is.
  const built = [{ id: 'now', label: 'Now, before Forces and Motion', disabled: true, why: 'Forces and Motion is in a week you built.' }];
  assert.deepEqual(placeChoices(built, true), built);
  assert.equal(keptPlace(placeChoices(places, true), 'now', 'after:a'), 'now');
  assert.equal(keptPlace(waiting, 'now', 'after:a'), 'after:a');
  assert.equal(keptPlace(waiting, 'now', 'gone'), 'next');
  assert.equal(keptPlace([], '', null), '');
});
