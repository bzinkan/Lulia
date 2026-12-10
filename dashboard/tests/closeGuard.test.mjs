import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { changedFrom, closeWords, hasEntries, stableKey } from '../src/lib/closeGuard.mjs';

test('a window opened and left alone has nothing unsaved', () => {
  const start = { name: 'Spheres of our Planet', rows: [{ title: 'Biosphere', days: 5 }], codes: ['5-ESS2-1'] };
  assert.equal(changedFrom(start, structuredClone(start)), false);
});

test('the order of a form\'s fields and the spaces around words are not changes', () => {
  assert.equal(changedFrom({ name: 'Rocks', about: '' }, { about: '  ', name: 'Rocks ' }), false);
  assert.equal(stableKey({ b: 1, a: [2, ' x '] }), stableKey({ a: [2, 'x'], b: 1 }));
});

test('a word typed, a lesson added or a standard ticked is unsaved', () => {
  const start = { name: '', rows: [], codes: [] };
  assert.equal(changedFrom(start, { ...start, name: 'Spheres of our Planet' }), true);
  assert.equal(changedFrom(start, { ...start, rows: [{ title: '', days: 3 }] }), true);
  assert.equal(changedFrom(start, { ...start, codes: ['5-ESS2-1'] }), true);
});

test('a field the window did not have yet counts once it holds something', () => {
  assert.equal(changedFrom({ drafts: null }, { drafts: null, extra: undefined }), false);
  assert.equal(changedFrom({ drafts: null }, { drafts: [] }), true);
});

test('a set compares by what it holds, not the order it was ticked in', () => {
  assert.equal(changedFrom({ keys: new Set(['a', 'b']) }, { keys: new Set(['b', 'a']) }), false);
  assert.equal(changedFrom({ keys: new Set(['a']) }, { keys: new Set(['a', 'b']) }), true);
});

test('only what the teacher entered counts as entries', () => {
  assert.equal(hasEntries({ files: [], title: '   ', keyFiles: [] }), false);
  assert.equal(hasEntries({ files: [{ name: 'quiz.pdf' }], title: '' }), true);
  assert.equal(hasEntries({ title: 'Lab: density' }), true);
  assert.equal(hasEntries(null), false);
  assert.equal(hasEntries(new Set()), false);
  assert.equal(hasEntries(new Set(['x'])), true);
});

test('the question names what would be lost, and keeps editing as the safe answer', () => {
  const words = closeWords('this unit');
  assert.equal(words.title, 'Close without saving?');
  assert.match(words.body, /^You have not saved this unit yet\./);
  assert.equal(words.keep, 'Keep editing');
  assert.equal(words.leave, 'Close without saving');
  assert.match(closeWords('your quarters').body, /You have not saved your quarters yet/);
  assert.match(closeWords().body, /You have not saved your changes yet/);
});

// Every window on the live site that holds typed work behind a Save asks before it closes (Brian, 2026-12-09: a
// click outside Add a unit closed it and he had to start over). A new window with a Save joins this list.
const GUARDED = [
  'src/components/OwnUnitsDialog.jsx',
  'src/components/ClassFormModal.jsx',
  'src/components/curriculum/HmhPlanDialog.jsx',
  'src/components/curriculum/PanelShell.jsx',
  'src/components/curriculum/LessonPanel.jsx',
  'src/components/calendar/CalendarModals.jsx',
  'src/components/gradebook/ClassGrades.jsx',
  'src/components/gradebook/GradebookModals.jsx',
  'src/components/gradebook/SchoolSend.jsx',
  'src/components/gradebook/ScoreFileImport.jsx',
  'src/components/gradebook/StudentPanel.jsx',
  'src/components/next-week/LessonStandards.jsx',
  'src/components/ownSheets/OwnSheetUpload.jsx',
  'src/components/scan/StackTray.jsx',
  'src/components/create/FileQuizUpload.jsx',
  'src/components/SchoolCalendarPreviewModal.jsx',
  'src/components/StandardsPickerModal.jsx',
  'src/components/UploadModal.jsx',
  'src/app/accommodations/page.jsx',
];

const SHELLS = ['src/components/calendar/CalendarModals.jsx', 'src/components/gradebook/GradebookModals.jsx'];

test('each window with a Save closes through the guard, never straight from its backdrop', () => {
  for (const file of GUARDED) {
    const source = readFileSync(new URL(`../${file}`, import.meta.url), 'utf8');
    if (file.endsWith('LessonPanel.jsx')) {
      assert.match(source, /<PanelShell[^>]*unsaved=/, `${file} tells its panel what is unsaved`);
      continue;
    }
    assert.match(source, /useCloseGuard\(/, `${file} uses the close guard`);
    assert.match(source, /\{guard\}/, `${file} draws the question`);
    // A shared shell's backdrop calls the onClose its windows hand it, which is their requestClose.
    if (SHELLS.includes(file)) continue;
    assert.doesNotMatch(source, /fixed inset-0[^\n]*onClick=\{onClose\}/, `${file} backdrop closes without asking`);
    assert.doesNotMatch(source, /onClick=\{\(\) => \{ if \(!busy\) onClose\(\); \}\}/, `${file} backdrop closes without asking`);
  }
});
