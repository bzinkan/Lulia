import assert from 'node:assert/strict';
import test from 'node:test';
import { blanks, byUnit, choicesToSave, datesLabel, hmhName, keepPicks, lessonOnDay, livePicks, ownKinds, ownWords, partsForDay, readPicks, settled, toReview } from '../src/lib/hmhMatch.mjs';

const matches = {
  lessons: [
    { lesson_id: 'a', title: 'Adding fractions', keys: ['6.2'], source: 'suggested' },
    { lesson_id: 'b', title: 'Games day', keys: [], source: 'suggested' },
    { lesson_id: 'c', title: 'Borrowing', keys: [], source: null },
    { lesson_id: 'd', title: 'L1', keys: ['6.1'], source: 'number' },
    { lesson_id: 'e', title: 'Fractions', keys: ['6.4'], source: 'teacher' },
  ],
  hmh: [],
};

test('only suggestions and lessons with no answer are reviewed', () => {
  assert.deepEqual(toReview(matches).map((l) => l.lesson_id), ['a', 'b', 'c']);
  assert.deepEqual(settled(matches).map((l) => l.lesson_id), ['d', 'e']);
});

test('Use these saves the suggestions as they stand and what was changed, and leaves an untouched blank open', () => {
  assert.deepEqual(choicesToSave(matches, {}), [{ lesson_id: 'a', keys: ['6.2'] }], 'Lulia found none is not the teacher saying none');
  assert.deepEqual(choicesToSave(matches, { a: ['6.2', '6.4'], c: ['7.4'] }),
    [{ lesson_id: 'a', keys: ['6.2', '6.4'] }, { lesson_id: 'c', keys: ['7.4'] }]);
  assert.deepEqual(blanks(matches, {}).map((l) => l.lesson_id), ['b', 'c']);
  assert.deepEqual(choicesToSave(matches, { b: [] }), [{ lesson_id: 'a', keys: ['6.2'] }, { lesson_id: 'b', keys: [] }]);
});

test('names, dates and modules read plainly', () => {
  assert.equal(datesLabel(['2026-12-01', '2026-12-02'], 2), 'Tue, Dec 1 – Wed, Dec 2 · 2 days');
  assert.equal(datesLabel(['2026-12-07']), 'Mon, Dec 7');
  assert.equal(datesLabel([]), '');
  const lesson = { key: '6.2', unit_label: 'Module 6', unit_name: 'Fractions', lesson_label: 'Lesson 2', title: 'Represent Addition', book_pages: '133–136' };
  assert.equal(hmhName(lesson), 'Module 6 · Lesson 2: Represent Addition (pp. 133–136)');
  assert.deepEqual(byUnit([lesson, { ...lesson, key: '6.4' }]).map((g) => [g.name, g.lessons.length]), [['Module 6: Fractions', 2]]);
});

test('a day of a lesson of several days shows its own HMH lesson, split as the server splits it', () => {
  assert.deepEqual([1, 2].map((d) => partsForDay(['a', 'b'], d, 2)), [['a'], ['b']]);
  assert.deepEqual([1, 2].map((d) => partsForDay(['a', 'b', 'c'], d, 2)), [['a'], ['b', 'c']]);
  assert.deepEqual([1, 2, 3].map((d) => partsForDay(['a', 'b'], d, 3)), [['a'], ['a'], ['b']]);
  const lesson = { title: 'Adding', book_pages: '129–132, 133–136',
    textbook: { parts: [{ book_pages: '129–132', hmh_url: 'x', hmh_pieces: [] }, { book_pages: '133–136', hmh_url: 'y', hmh_pieces: [] }] } };
  assert.equal(lessonOnDay(lesson, 2, 2).book_pages, '133–136');
  assert.equal(lessonOnDay(lesson, 1, 1).book_pages, '129–132, 133–136');
  assert.equal(lessonOnDay({ title: 'x' }, 1, 2).title, 'x');
});

function memory() {
  const kept = new Map();
  return { getItem: (k) => kept.get(k) ?? null, setItem: (k, v) => kept.set(k, v), removeItem: (k) => kept.delete(k), size: () => kept.size };
}

test('choices not saved yet stay with their class until they are saved', () => {
  const storage = memory();
  keepPicks(storage, 'math', { c: ['7.4'], b: [] });
  keepPicks(storage, 'science', { z: ['1.1'] });
  assert.deepEqual(readPicks(storage, 'math'), { c: ['7.4'], b: [] });
  assert.deepEqual(readPicks(storage, 'science'), { z: ['1.1'] });
  keepPicks(storage, 'math', {});
  assert.deepEqual(readPicks(storage, 'math'), {});
  assert.equal(storage.size(), 1, 'nothing is left behind');
});

test('a kept choice that means nothing any more is left out, and broken storage is no choice', () => {
  const now = { ...matches, hmh: [{ key: '7.4' }, { key: '6.2' }] };
  assert.deepEqual(livePicks(now, { c: ['7.4'], b: [], d: ['6.2'], gone: ['6.2'], a: ['9.9'] }), { c: ['7.4'], b: [] });
  for (const broken of ['not json', '[]', 'null', '{"c": "7.4"}', '{"c": [1]}']) {
    assert.deepEqual(readPicks({ getItem: () => broken }, 'math'), {});
  }
  assert.deepEqual(readPicks({ getItem: () => { throw new Error('blocked'); } }, 'math'), {});
  keepPicks({ setItem: () => { throw new Error('blocked'); } }, 'math', { c: [] });
});

test('the sheets Lulia makes in place of the textbook are named in the order of a lesson', () => {
  assert.deepEqual(ownKinds(['exit_ticket', 'warm_up', 'warm_up', 'poster']), ['warm_up', 'exit_ticket']);
  assert.equal(ownWords(['exit_ticket', 'reteach', 'warm_up']), 'a warm-up, a reteach sheet and an exit ticket');
  assert.equal(ownWords(['exit_ticket']), 'an exit ticket');
  assert.equal(ownWords(undefined), '');
  const part = { book_pages: null, hmh_pieces: [], hmh_url: null };
  const lesson = { hmh_own: ['warm_up', 'worksheet', 'challenge'], textbook: { parts: [
    { ...part, hmh_own: ['warm_up', 'worksheet'] }, { ...part, hmh_own: ['worksheet', 'challenge'] }] } };
  assert.deepEqual(lessonOnDay(lesson, 2, 2).hmh_own, ['worksheet', 'challenge']);
  assert.deepEqual(lessonOnDay({ textbook: { parts: [part, part] } }, 1, 2).hmh_own, [], 'a week kept before this choice');
});
