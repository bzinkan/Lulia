import assert from 'node:assert/strict';
import test from 'node:test';
import { dayWords, localDay, printedAny, sheetStatus } from '../src/lib/printShelf.mjs';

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

test('a class has something printed once a sheet was printed for it or a paper came back', () => {
  assert.equal(printedAny([]), false);
  assert.equal(printedAny(null), false);
  assert.equal(printedAny([lesson(), lesson({ sheets: [] })]), false);
  assert.equal(printedAny([lesson(), lesson({ sheets: [sheet(), sheet({ printed_at: '2026-12-01' })] })]), true);
  assert.equal(printedAny([lesson({ sheets: [sheet({ papers: 2 })] })]), true);       // an old copy with no class on its code
});
