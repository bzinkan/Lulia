import assert from 'node:assert/strict';
import test from 'node:test';
import { chipLabel, dayWords, lessonLine, localDay, matches, sections, sheetStatus } from '../src/lib/printShelf.mjs';

const sheet = (more) => ({ assignment_id: 'a', kind: 'worksheet', label: 'Worksheet', title: 'Adding Fractions', papers: 0, approved: 0, printed_at: null, ...more });
const lesson = (more) => ({ title: 'Adding Fractions with Unlike Denominators', day: '2026-12-01', made: '2026-11-30', sheets: [sheet()], ...more });

test('a day reads the way a teacher says it', () => {
  assert.equal(dayWords('2026-12-02'), 'Wed Dec 2');
  assert.equal(dayWords(null), '');
  assert.equal(localDay(new Date(2026, 11, 2, 23, 30)), '2026-12-02');
});

test('each sheet says what has happened to it in this class', () => {
  assert.equal(sheetStatus(sheet(), 20), 'not printed yet');
  assert.equal(sheetStatus(sheet({ printed_at: '2026-12-01' }), 20), 'printed Tue Dec 1');
  assert.equal(sheetStatus(sheet({ printed_at: '2026-12-01', papers: 18 }), 20), '18 of 20 scanned');
  assert.equal(sheetStatus(sheet({ papers: 18, approved: 5 }), 20), '18 of 20 scanned, 5 approved');
  assert.equal(sheetStatus(sheet({ papers: 20, approved: 20 }), 20), '20 of 20 approved');
  assert.equal(sheetStatus(sheet({ papers: 3 }), 0), '3 scanned');
});

test('a lesson line gives the day, then each sheet only when they differ', () => {
  const two = lesson({ sheets: [sheet(), sheet({ kind: 'exit_ticket', label: 'Exit ticket' })] });
  assert.equal(lessonLine(two, 20), 'For Tue Dec 1 · not printed yet, both');
  const apart = lesson({ sheets: [sheet({ papers: 20, approved: 20 }), sheet({ kind: 'exit_ticket', label: 'Exit ticket' })] });
  assert.equal(lessonLine(apart, 20), 'For Tue Dec 1 · Worksheet: 20 of 20 approved · Exit ticket: not printed yet');
  assert.equal(lessonLine(lesson({ day: null }), 20), 'Made Mon Nov 30 · not on the calendar · not printed yet');
});

test('two sheets of one kind for one lesson are told apart', () => {
  const twins = lesson({ sheets: [sheet({ assignment_id: 'x', kind: 'exit_ticket', label: 'Exit ticket' }),
    sheet({ assignment_id: 'y', kind: 'exit_ticket', label: 'Exit ticket' })] });
  assert.deepEqual(twins.sheets.map((s) => chipLabel(s, twins)), ['Exit ticket 1', 'Exit ticket 2']);
  assert.equal(chipLabel(sheet(), lesson()), 'Worksheet');
});

test('search finds words of the title, a kind, a weekday, a date or what is left to do', () => {
  const l = lesson({ sheets: [sheet(), sheet({ kind: 'exit_ticket', label: 'Exit ticket', printed_at: '2026-12-01' })] });
  for (const q of ['', 'unlike', 'adding unlike', 'exit ticket', 'tuesday', 'dec 1', '12/1', 'not printed', 'WORKSHEET']) {
    assert.equal(matches(l, q), true, q);
  }
  for (const q of ['subtracting', 'wednesday', 'quiz']) assert.equal(matches(l, q), false, q);
});

test('lessons are sorted into this week, coming up, earlier and not on the calendar', () => {
  const days = ['2026-11-24', '2026-12-04', '2026-11-30', '2026-12-09', null, '2026-12-06', '2026-11-20'];
  const all = days.map((day, i) => lesson({ day, made: `2026-11-${10 + i}`, title: String(i) }));
  const out = sections(all, '2026-12-02');                       // a Wednesday: the week is Nov 30 to Dec 6
  assert.deepEqual(out.map((s) => [s.title, s.lessons.map((l) => l.day)]), [
    ['This week', ['2026-11-30', '2026-12-04', '2026-12-06']],
    ['Coming up', ['2026-12-09']],
    ['Earlier', ['2026-11-24', '2026-11-20']],
    ['Not on the calendar', [null]],
  ]);
  assert.deepEqual(sections([], '2026-12-02'), []);
});
