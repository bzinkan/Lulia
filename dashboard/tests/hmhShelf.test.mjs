import assert from 'node:assert/strict';
import test from 'node:test';
import {
  byProgram, currentUnitKey, daysText, fitLine, gradeName, lastRead, lessonNote, receiptText, searchUnits, sharedLabels, standardsSaid, summaryLine,
  todayHere, unitHeading, unitName, unitTaught, unitsIn, unmatched,
} from '../src/lib/hmhShelf.mjs';

const lesson = (title, extra = {}) => ({ key: title, label: 'Lesson 1', title, i_can: null, target_standards: [], review_standards: [], days: [], pieces: [], ...extra });
const unit = (key, group, label, lessons, name = 'Cells') => ({ key, program: 'Into Science: Grades 6-8', group, label, name, lessons });
const units = [
  unit('life', 'Discipline 1: Life Science', 'Unit 1', [
    lesson('Cell Structure', { i_can: 'I can model a cell.', target_standards: [{ code: '6.LS.1', taught: true }], days: [{ date: '2026-12-02', title: 'Cells all around' }] }),
    lesson('Cell Function', { target_standards: [{ code: '6.LS.1', taught: true }, { code: '6.LS.2', taught: false }] })]),
  unit('earth', 'Discipline 2: Earth Science', 'Unit 1', [lesson('Weathering', { days: [{ date: '2026-11-10', title: 'Rocks' }] })], 'Earth’s surface'),
];

test('a class’s HMH list is said in one line, with nothing about a zero', () => {
  assert.equal(summaryLine({ lessons: 98, standards_read: 20, with_pages: 98, on_calendar: 12 }), '98 lessons · 20 with standards · 98 with student book pages · 12 in your plan');
  assert.equal(summaryLine({ lessons: 1, standards_read: 0, with_pages: 0, on_calendar: 0 }), '1 lesson');
  assert.equal(summaryLine({ lessons: 0 }), '');
  assert.equal(summaryLine(null), '');
  assert.match(lastRead('2026-11-30T21:12:00Z', { month: 'short', day: 'numeric', timeZone: 'UTC' }), /^Nov 30$/);
  assert.deepEqual([lastRead(null), lastRead('not a date')], ['', '']);
});

test('two disciplines with the same unit number stay apart', () => {
  const [program] = byProgram(units);
  assert.deepEqual([program.name, program.groups.map((g) => [g.name, g.units.map((u) => u.key)])],
    ['Into Science: Grades 6-8', [['Discipline 1: Life Science', ['life']], ['Discipline 2: Earth Science', ['earth']]]]);
  assert.deepEqual([unitName(units[0]), unitName({ label: '', name: '' })], ['Unit 1: Cells', 'Lessons']);
  assert.deepEqual(byProgram([]), []);
});

test('the unit to open is the one the calendar comes to next, else the last one taught', () => {
  assert.equal(currentUnitKey(units, '2026-11-30'), 'life');
  assert.equal(currentUnitKey(units, '2026-11-01'), 'earth');
  assert.equal(currentUnitKey(units, '2026-12-20'), 'life', 'all taught: the newest of them');
  const undated = (key, done) => unit(key, '', 'Unit 2', [lesson('No days', { days: [{ date: null, title: 'L1', done }] })]);
  assert.equal(currentUnitKey([undated('x', true), undated('y', false), undated('z', false)], '2026-11-30'), 'y', 'a plan with no dates: the first not taught');
  assert.equal(currentUnitKey([undated('x', true)], '2026-11-30'), null);
  assert.equal(todayHere(new Date(2026, 10, 5, 23, 59)), '2026-11-05', 'the teacher’s own day');
});

test('search reads titles, I Can lines, codes, disciplines and the calendar’s words, and needs every word', () => {
  const found = (q) => searchUnits(units, q).flatMap((u) => u.lessons.map((l) => l.title));
  assert.deepEqual(found('6.ls.2'), ['Cell Function']);
  assert.deepEqual(found('model'), ['Cell Structure']);
  assert.deepEqual(found('all around'), ['Cell Structure']);
  assert.deepEqual(found('earth'), ['Weathering']);
  assert.deepEqual(found('cell weathering'), [], 'one lesson must hold both words');
  assert.deepEqual(found('  '), ['Cell Structure', 'Cell Function', 'Weathering']);
  assert.deepEqual(found('(.*'), [], 'typed as it is, never a pattern');
});

test('days read plainly, the coming ones first', () => {
  const on = (...dates) => dates.map((date) => ({ date, title: 'x' }));
  assert.equal(daysText(on('2026-12-01', '2026-12-02'), '2026-11-30'), 'Tue, Dec 1 and Wed, Dec 2');
  assert.equal(daysText(on('2026-11-24', '2026-12-01'), '2026-11-30'), 'Tue, Dec 1 (1 other day)');
  assert.equal(daysText(on('2026-11-24'), '2026-11-30'), 'Taught Tue, Nov 24');
  assert.equal(daysText(on('2026-12-01', '2026-12-01'), '2026-12-01'), 'Tue, Dec 1', 'today is coming, and a day is said once');
  assert.equal(daysText(on('2026-12-01', '2026-12-02', '2026-12-03', '2026-12-04', '2026-12-07'), '2026-11-30'), 'Tue, Dec 1, Wed, Dec 2 and Thu, Dec 3 (2 other days)');
  assert.deepEqual([daysText([], '2026-11-30'), daysText([{ date: null, title: 'L1', done: false }], '2026-11-30'), daysText([{ date: null, title: 'L1', done: true }], '2026-11-30')],
    ['', 'In your plan', 'In your plan, done']);
});

test('a unit counts each standard once', () => {
  assert.deepEqual(unitTaught(units[0]), { total: 2, taught: 1 });
  assert.deepEqual(unitTaught(units[1]), { total: 0, taught: 0 });
});

test('the receipt says what one click saved, and what it did not', () => {
  assert.equal(receiptText('6th Grade Science', { listed: 24, read: 18, standards: 16, skipped: 2 }),
    'Saved to 6th Grade Science: 24 lessons listed, 18 read for I Can and standards (16 with standards), 2 pages not saved.');
  assert.equal(receiptText('5 Mathematics', { listed: 0, read: 1, standards: 1, skipped: 0 }), 'Saved to 5 Mathematics: 1 lesson read for I Can and standards.');
  assert.equal(receiptText('5 Mathematics', { skipped: 1 }), '5 Mathematics: 1 page not saved.', 'it does not say it saved');
  assert.deepEqual([receiptText('5 Mathematics', {}), receiptText('5 Mathematics', null)], ['', '']);
});

// ---- Phase 132: which lessons are this class's grade ----
const fitted = [
  unit('one', '', 'Unit 1', [lesson('Cells', { place: 'own', standards: [{ code: '6.LS.1', own: true, taught: true, description: 'Cells are the unit of life.' }] }),
    lesson('Reproduction', { place: 'other', grades: ['8'], standards: [{ code: '8.LS.2', own: false, taught: true }] })], 'Life'),
  unit('two', '', 'Unit 1', [lesson('Water Cycle', { place: 'other', grades: ['7'], standards: [{ code: '7.ESS.1', own: false }] })], 'Earth'),
  unit('three', '', 'Unit 2', [lesson('Engineering', { place: 'none', standards: [] }), lesson('New')], 'Design'),
];

test('lessons are parted by whose grade they are, and a unit with none is out', () => {
  const titles = (place) => unitsIn(fitted, place).map((u) => [u.key, u.lessons.map((l) => l.title)]);
  assert.deepEqual(titles('own'), [['one', ['Cells']]]);
  assert.deepEqual(titles('other'), [['one', ['Reproduction']], ['two', ['Water Cycle']]]);
  assert.deepEqual([titles('none'), titles('open')], [[['three', ['Engineering']]], [['three', ['New']]]]);
  assert.equal(fitted[0].lessons.length, 2, 'the list itself is not changed');
  assert.deepEqual(unitTaught(unitsIn(fitted, 'own')[0]), { total: 1, taught: 1 });
  assert.deepEqual(unitTaught(fitted[1]), { total: 0, taught: 0 }, 'another grade’s standard is not one of this class’s');
});

test('what fits is said plainly', () => {
  assert.equal(fitLine({ own: 12, other: 48, none: 10, open: 0 }, '6', 'Ohio'), '12 are Ohio 6th grade · 48 are for other grades · 10 have no Ohio standard');
  assert.equal(fitLine({ own: 1, other: 0, none: 1, open: 2 }, '5', 'Ohio'), '1 is Ohio 5th grade · 1 has no Ohio standard · 2 not matched yet');
  assert.equal(fitLine({ own: 0, other: 0, none: 0, open: 70 }, '6', 'Ohio'), '');
  assert.deepEqual([unmatched(null), unmatched({ own: 0, other: 0, none: 0, open: 3 }), unmatched({ own: 0, other: 1, none: 0, open: 0 })], [true, true, false]);
  assert.deepEqual(['K', '1', '2', '3', '11', '12', '9-12', '', null].map(gradeName),
    ['kindergarten', '1st grade', '2nd grade', '3rd grade', '11th grade', '12th grade', 'grades 9-12', '', '']);
});

test('three Unit 1s are told apart by name, and one alone keeps its number', () => {
  const shared = sharedLabels(fitted);
  assert.deepEqual(fitted.map((u) => unitHeading(u, shared)), [{ title: 'Life', under: 'Unit 1' }, { title: 'Earth', under: 'Unit 1' }, { title: 'Unit 2: Design', under: '' }]);
  assert.deepEqual(unitHeading(units[0], sharedLabels(units)), { title: 'Unit 1: Cells', under: '' }, 'its discipline’s heading already tells it apart');
});

test('a lesson says whose standards it has and when it is another grade’s', () => {
  const said = (standards_from, standards = [{}]) => standardsSaid({ standards_from, standards }, 'Ohio');
  assert.deepEqual([said('hmh'), said('lulia'), said('teacher'), said('lulia', []), said(null, [])],
    ['Ohio standards, from HMH', 'Ohio standards, matched by Lulia', 'Ohio standards you chose', 'No Ohio standard covers this lesson', 'Ohio standards']);
  assert.equal(lessonNote({ place: 'other', grades: ['7', '8'], class_grade: '6' }, 'Ohio'),
    'Ohio teaches this in 7th grade and 8th grade. Lulia will keep it at a 6th grade level.');
  assert.equal(lessonNote({ place: 'own' }, 'Ohio'), '');
  assert.match(lessonNote({ place: 'none' }, 'Ohio'), /carries no standard/);
});

test('search reads a standard’s own words', () => {
  assert.deepEqual(searchUnits(fitted, 'unit of life').flatMap((u) => u.lessons.map((l) => l.title)), ['Cells']);
  assert.deepEqual(searchUnits(fitted, '7.ess').flatMap((u) => u.lessons.map((l) => l.title)), ['Water Cycle']);
});
