import assert from 'node:assert/strict';
import test from 'node:test';
import {
  cardStatus, countWords, dayRange, editedWords, filterCards, filtersFor, mainPrint, materialName, materialNote, printFirst,
  printLabel, sections,
} from '../src/lib/classMaterials.mjs';
import { kindLabel, kindOf, KINDS } from '../src/lib/materialKinds.mjs';

const TODAY = '2026-12-03';                       // a Thursday: the week is Nov 30 to Dec 4
const m = (more) => ({
  assignment_id: 'a', kind: 'worksheet', label: 'Worksheet', title: 'Subtracting Fractions with Unlike Denominators',
  day: '2026-12-03', day_number: null, printable: true, printed_at: null, papers: 0, approved: 0, versions: 1,
  edited: null, ...more,
});
const card = (more) => ({
  title: 'Subtracting Fractions with Unlike Denominators', days: ['2026-12-03'], day: '2026-12-03', made: '2026-12-01',
  materials: [m()], ...more,
});

test('a warm-up and a worksheet are named in words, never one letter', () => {
  assert.equal(kindLabel(kindOf('warm_up')), 'Warm-up');
  assert.equal(kindLabel(kindOf('worksheet')), 'Worksheet');
  assert.notEqual(KINDS.warm_up.colour, KINDS.worksheet.colour);
  assert.equal(kindOf('worksheet', 'student_slides'), 'student_slides');
  assert.equal(kindOf('worksheet', null, 'reteach'), 'reteach');
  assert.equal(kindOf('worksheet', null, 'something else'), 'worksheet');
  assert.equal(kindOf('slide_deck'), 'slides');
  assert.equal(kindOf('quiz'), 'quiz_test');
  assert.equal(kindOf('task_cards', null, null, true), 'game');
  assert.equal(kindOf('label_diagram'), 'activity');
  assert.equal(kindLabel(kindOf('mystery_thing'), 'mystery_thing'), 'Mystery thing');
});

test('a warm-up says which lesson it reviews', () => {
  const warm = m({ kind: 'warm_up', label: 'Warm-up', title: 'Adding Fractions Warm-Up', reviews: 'Adding fractions', reviews_day: '2026-12-02' });
  assert.equal(materialNote(warm, card(), 24, TODAY), "Reviews Wednesday's lesson · not printed yet");
  assert.equal(materialNote({ ...warm, reviews_day: '2026-11-20' }, card(), 24, TODAY), 'Reviews the Nov 20 lesson · not printed yet');
  assert.equal(materialNote({ ...warm, reviews_day: null }, card(), 24, TODAY), 'Reviews Adding fractions · not printed yet');
  const first = { ...warm, reviews_day: null, reviews: 'Earlier skills students need before: Subtracting fractions' };
  assert.equal(materialNote(first, card(), 24, TODAY), 'Reviews the skills this lesson builds on · not printed yet');
});

test('a material says what happened to it, and its own title only when the lesson does not', () => {
  assert.equal(materialNote(m({ printed_at: '2026-12-02', papers: 20, approved: 20 }), card(), 24, TODAY), '20 of 24 approved');
  const exit = m({ kind: 'exit_ticket', label: 'Exit ticket', title: 'Exit Ticket: Subtracting Fractions with Unlike Denominators' });
  assert.equal(materialNote(exit, card(), 24, TODAY), 'not printed yet');
  const short = m({ kind: 'exit_ticket', label: 'Exit ticket', title: 'Exit Ticket: Subtracting Fractions', topic: 'Subtracting Fractions' });
  assert.equal(materialNote(short, card(), 24, TODAY), 'not printed yet');         // its topic is in the lesson's name
  const reteach = m({ kind: 'reteach', label: 'Reteach', title: 'Reteach: Common Denominators' });
  assert.equal(materialNote(reteach, card(), 24, TODAY), 'Reteach: Common Denominators · not printed yet');
  const guide = m({ kind: 'teacher_guide', label: 'Teacher guide', printable: false, title: 'Teacher Guide: Subtracting Fractions with Unlike Denominators' });
  assert.equal(materialNote(guide, card(), 24, TODAY), 'For you, to teach from');
  const slides = m({ kind: 'student_slides', label: 'Student slides', printable: false, papers: 22, approved: 3 });
  assert.equal(materialNote(slides, card(), 24, TODAY), 'Students type their answers · 22 of 24 turned in, 3 approved');
  assert.equal(materialNote(m({ versions: 3, edited: TODAY }), card(), 0, TODAY), 'not printed yet · You edited it today');
  assert.equal(editedWords('2026-12-02', TODAY), 'You edited it yesterday');
  assert.equal(editedWords('2026-11-24', TODAY), 'You edited it Tue Nov 24');
});

test('two of a kind in a lesson of several days say their day', () => {
  const two = card({
    days: ['2026-11-30', '2026-12-01'],
    materials: [m({ assignment_id: 'w', day: '2026-11-30', day_number: 1 }),
      m({ assignment_id: 'e1', kind: 'exit_ticket', label: 'Exit ticket', day: '2026-11-30', day_number: 1 }),
      m({ assignment_id: 'e2', kind: 'exit_ticket', label: 'Exit ticket', day: '2026-12-01', day_number: 2 })],
  });
  assert.deepEqual(two.materials.map((x) => materialName(x, two)), ['Worksheet', 'Exit ticket · Day 1', 'Exit ticket · Day 2']);
  assert.equal(dayRange(two), 'Mon Nov 30 – Tue Dec 1');
  assert.equal(dayRange(card()), 'Thu Dec 3');
});

test('a sheet for today or a day ahead that is not printed gets the main Print button', () => {
  assert.equal(printFirst(m(), TODAY), true);
  assert.equal(printLabel(m(), TODAY), 'Print');
  assert.equal(printLabel(m({ day: '2026-12-04' }), TODAY), 'Print for Friday');
  assert.equal(printLabel(m({ day: '2026-12-15' }), TODAY), 'Print for Dec 15');
  assert.equal(printFirst(m({ day: '2026-12-02' }), TODAY), false);            // yesterday's
  assert.equal(printFirst(m({ printed_at: '2026-12-02' }), TODAY), false);
  assert.equal(printFirst(m({ day: null }), TODAY), false);
  assert.equal(printFirst(m({ printable: false }), TODAY), false);
  const friday = card({ days: ['2026-12-04'], materials: [m({ assignment_id: 'g', kind: 'teacher_guide', printable: false, day: '2026-12-04' }),
    m({ assignment_id: 'u', kind: 'warm_up', day: '2026-12-04', printed_at: '2026-12-02' }),
    m({ assignment_id: 'w', day: '2026-12-04' }), m({ assignment_id: 'e', kind: 'exit_ticket', day: '2026-12-04' })] });
  assert.equal(mainPrint(friday, TODAY), 'w');                                  // one stands out, the first not printed
  assert.equal(mainPrint(card({ days: ['2026-11-24'], materials: [m({ day: '2026-11-24' })] }), TODAY), null);
});

test('a card says what is left: papers to approve, sheets to print, or all approved', () => {
  assert.deepEqual(cardStatus(card({ materials: [m({ papers: 20, approved: 17 })] }), TODAY), { text: '3 to approve', tone: 'waiting' });
  assert.deepEqual(cardStatus(card(), TODAY), { text: 'Not printed yet', tone: 'print' });
  assert.deepEqual(cardStatus(card({ materials: [m(), m({ assignment_id: 'b', printed_at: '2026-12-02' })] }), TODAY), { text: '1 to print', tone: 'print' });
  assert.equal(cardStatus(card({ days: ['2026-11-24'] }), TODAY), null);            // an old lesson never printed
  assert.equal(cardStatus(card({ days: [], day: null }), TODAY), null);             // made on Create, with no day
  assert.deepEqual(cardStatus(card({ materials: [m({ papers: 20, approved: 20 })] }), TODAY), { text: 'All approved', tone: 'done' });
});

test('lessons are sorted into this week, coming up, earlier weeks and not on the calendar', () => {
  const at = (days, title) => card({ days, day: days[0] || null, title });
  const all = [at(['2026-12-04'], 'Fri'), at(['2026-11-30', '2026-12-01'], 'Mon'), at(['2026-12-09'], 'Next'),
    at(['2026-11-24'], 'Old Tue'), at(['2026-11-20'], 'Older'), at(['2026-11-27', '2026-11-30'], 'Fri to Mon'),
    { ...at([], 'Own'), made: '2026-11-25' }, { ...at([], 'Newer own'), made: '2026-12-02' }];
  const out = sections(all, TODAY);
  assert.equal(out.week.range, 'Nov 30 – Dec 4');
  assert.deepEqual(out.week.cards.map((c) => c.title), ['Fri to Mon', 'Mon', 'Fri']);
  assert.deepEqual(out.ahead.map((c) => c.title), ['Next']);
  assert.equal(out.nextWeek.open, false);                                       // Dec 9 is next week
  assert.deepEqual(out.earlier.map((w) => [w.label, w.cards.map((c) => c.title)]), [
    ['Week of Nov 23', ['Old Tue']], ['Week of Nov 16', ['Older']],
  ]);
  assert.deepEqual(out.undated.map((c) => c.title), ['Newer own', 'Own']);
  assert.equal(sections(all.filter((c) => c.title !== 'Next'), TODAY).nextWeek.open, true);
  assert.equal(sections([{ ...at([], 'Own'), made: '2026-11-25' }], TODAY).nextWeek.open, false);   // a class with no calendar
  assert.equal(countWords(out.week.cards), '3 lessons · 3 materials');
});

test('the filters are the kinds a class has, and a search keeps a lesson or its matching materials', () => {
  const lesson = card({
    materials: [m({ assignment_id: 'u', kind: 'warm_up', label: 'Warm-up', title: 'Adding Fractions Warm-Up', reviews: 'Adding fractions' }),
      m({ assignment_id: 'w' }), m({ assignment_id: 'e', kind: 'exit_ticket', label: 'Exit ticket', printed_at: '2026-12-02' })],
  });
  const other = card({ title: 'Decimals', days: ['2026-11-24'], materials: [m({ assignment_id: 'd', kind: 'slides', label: 'Slides', printable: false })] });
  assert.deepEqual(filtersFor([lesson, other]).map((f) => [f.id, f.count]), [['warm_up', 1], ['worksheet', 1], ['exit_ticket', 1], ['slides', 1]]);
  assert.deepEqual(filterCards([lesson, other], 'warm_up', '').map((c) => c.materials.map((x) => x.assignment_id)), [['u']]);
  assert.deepEqual(filterCards([lesson, other], 'all', 'thursday').map((c) => c.materials.length), [3]);
  assert.deepEqual(filterCards([lesson, other], 'all', 'not printed').map((c) => c.materials.map((x) => x.assignment_id)), [['u', 'w']]);
  assert.deepEqual(filterCards([lesson, other], 'all', 'decimals').map((c) => c.title), ['Decimals']);
  assert.deepEqual(filterCards([lesson, other], 'all', '12/3 exit').map((c) => c.materials.map((x) => x.assignment_id)), [['e']]);
  assert.deepEqual(filterCards([lesson, other], 'all', 'quiz'), []);
  assert.equal(filterCards([lesson], 'all', '')[0], lesson);
});
