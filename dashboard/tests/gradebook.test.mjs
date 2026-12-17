import assert from 'node:assert/strict';
import test from 'node:test';
import {
  asideScore, automaticClassroomCell, cellText, classroomCopyNote, columnType, copyScores, googleFileName, gradesView, isLow, markedLine, overallTone, reconcileClassroomCopy, scoreStep, teacherMarkWords,
  weakestStandards,
} from '../src/lib/gradebook.mjs';

const quiz = { key: 's:q', kind: 'sheet', category: 'quiz', possible: 20 };
const added = { key: 'c:x', kind: 'added', category: 'classwork', possible: 100 };

test('a cell shows points or a percent, and says excused or missing in words', () => {
  assert.equal(cellText({ state: 'approved', earned: 18, possible: 20 }, quiz), '18/20');
  assert.equal(cellText({ state: 'approved', earned: 18, possible: 20 }, quiz, 'percent'), '90%');
  assert.equal(cellText({ state: 'ready', earned: 7.5, possible: 20 }, quiz), '7.5/20');
  assert.equal(cellText({ state: 'typed', earned: 90 }, added), '90/100');
  assert.equal(cellText({ state: 'excused' }, quiz), 'Ex');
  assert.equal(cellText({ state: 'missing', auto: true }, quiz), 'Missing');
  assert.equal(cellText({ state: 'empty' }, quiz), '–');
  assert.equal(cellText(undefined, quiz), '–');
});

test('only counted scores can be low, and the overall has three tones', () => {
  assert.equal(isLow({ state: 'approved', earned: 13, possible: 20 }, quiz), true);
  assert.equal(isLow({ state: 'ready', earned: 1, possible: 20 }, quiz), false);
  assert.deepEqual([overallTone(95), overallTone(80), overallTone(61), overallTone(null)], ['hi', 'mid', 'lo', 'none']);
  assert.deepEqual(columnType(added), ['Typed in', '#94A3B8']);
  assert.equal(columnType({ ...added, source: { provider: 'file', site: 'i-Ready' } })[0], 'Imported');
  assert.equal(columnType(quiz)[0], 'Quiz');
});

test('copied scores follow class numbers and leave drafts and missing work empty', () => {
  const students = [
    { class_number: 3, cells: { 's:q': { state: 'excused' } } },
    { class_number: 1, cells: { 's:q': { state: 'approved', earned: 18 } } },
    { class_number: 2, cells: { 's:q': { state: 'ready', earned: 12 } } },
    { class_number: 4, cells: { 's:q': { state: 'missing' } } },
    { class_number: 5, former: true, cells: { 's:q': { state: 'approved', earned: 20 } } },
  ];
  assert.equal(copyScores(students, quiz), '18\n\nEX\n');
});

test('a student\'s weakest standards need two questions behind them', () => {
  const cells = {
    '6.RP.A.1': { total: 5, correct: 5, percent: 100, level: 'got' },
    '6.RP.A.3b': { total: 9, correct: 2, percent: 22.2, level: 'not' },
    '6.RP.A.3a': { total: 8, correct: 3, percent: 37.5, level: 'not' },
    '6.RP.A.2': { total: 1, correct: 0, percent: 0, level: 'not' },
  };
  assert.deepEqual(weakestStandards(cells).map((s) => [s.code, s.wrong, s.total]), [['6.RP.A.3b', 7, 9], ['6.RP.A.3a', 5, 8]]);
});

test('a cell the teacher decided says so, and names the paper it set aside (Phase 149)', () => {
  const sheet = { key: 's:a', kind: 'sheet', category: 'classwork', possible: 18 };
  const aside = { submission_id: 'p', earned: 0, possible: 18 };
  assert.equal(teacherMarkWords({ state: 'missing', auto: true }, sheet), 'Not in the scanned stack.');
  assert.equal(teacherMarkWords({ state: 'missing', auto: false }, sheet), 'You marked it missing.');
  assert.equal(teacherMarkWords({ state: 'missing', auto: false, set_aside: aside }, sheet),
    'You marked it missing, so the paper Lulia graded (0/18) is set aside and does not count.');
  assert.equal(teacherMarkWords({ state: 'typed', earned: 15 }, sheet), 'You typed this score.');
  assert.equal(teacherMarkWords({ state: 'typed', earned: 15, set_aside: { ...aside, earned: 11 } }, sheet),
    'You typed this score. It counts in place of the paper Lulia graded (11/18).');
  assert.equal(teacherMarkWords({ state: 'approved', earned: 11 }, sheet), null);
  assert.equal(asideScore({ set_aside: { earned: 8.5, possible: null } }, { possible: 19 }), '8.5/19');
  assert.equal(asideScore({ set_aside: { earned: null } }, sheet), '');
  assert.equal(asideScore({ state: 'typed' }, sheet), '');
});

test("a student's own Google file is named by its kind, and a Classroom sheet is not a scanned stack (Phase 149)", () => {
  assert.equal(googleFileName('https://docs.google.com/presentation/d/abc/edit'), 'slides');
  assert.equal(googleFileName('https://docs.google.com/document/d/abc/edit'), 'doc');
  assert.equal(googleFileName('https://docs.google.com/spreadsheets/d/abc/edit'), 'sheet');
  assert.equal(googleFileName('https://docs.google.com/forms/d/abc/viewform'), 'form');
  assert.equal(googleFileName('https://drive.google.com/file/d/abc/view'), 'file');
  assert.equal(googleFileName(null), 'file');
  assert.equal(teacherMarkWords({ state: 'missing', auto: true }, { classroom: true }), 'Not turned in on Classroom.');
});

test('Missing, Excuse and Clear close the box and say what was kept', () => {
  const ava = { name: 'Ava' };
  assert.equal(markedLine('missing', ava, { ...quiz, title: 'Ratios Quiz' }, { state: 'empty' }), 'Ava is marked missing for Ratios Quiz.');
  assert.equal(markedLine('excused', ava, { title: 'IXL' }, { state: 'missing', auto: true }), 'Ava is excused from IXL.');
  assert.equal(markedLine('clear', ava, { title: 'IXL' }, { state: 'excused' }), 'Ava is no longer excused from IXL.');
  assert.equal(markedLine('clear', ava, { title: 'Quiz' }, { state: 'missing', auto: false, set_aside: { earned: 0 } }),
    "Ava's paper counts again for Quiz.");
  assert.equal(markedLine('clear', ava, { title: 'Quiz' }, { state: 'typed', earned: 8 }), "Cleared Ava's mark for Quiz.");
  assert.equal(markedLine('score', ava, { title: 'Quiz' }, {}), null);
});

test('Save with nothing new moves to the next student, and saves only a real change', () => {
  const paper = { state: 'approved', earned: 15.56, possible: 20 };
  assert.equal(scoreStep('', paper), 'next');
  assert.equal(scoreStep('   ', { state: 'empty' }), 'next');
  assert.equal(scoreStep('18', paper), 'save');
  assert.equal(scoreStep('0', { state: 'missing' }), 'save');
  assert.equal(scoreStep('8', { state: 'typed', earned: 8 }), 'next');
  assert.equal(scoreStep('8.0', { state: 'typed', earned: 8 }), 'next');
  assert.equal(scoreStep('9', { state: 'typed', earned: 8 }), 'save');
  assert.equal(scoreStep('abc', paper), 'invalid');
  assert.equal(scoreStep('-2', paper), 'invalid');
});

test('Grades opens on the gradebook unless the address asks for Review', () => {
  const at = (q) => gradesView(new URLSearchParams(q));
  assert.equal(at(''), 'gradebook');
  assert.equal(at('?view=gradebook'), 'gradebook');
  assert.equal(at('?view=review'), 'review');
  assert.equal(at('?filter=review'), 'review');
  assert.equal(at('?filter=ready'), 'review');
  assert.equal(at('?filter=nonsense'), 'gradebook');
  assert.equal(at('?view=gradebook&filter=review'), 'gradebook');
  assert.equal(gradesView(null), 'gradebook');
});

const target = { classId: 'class', studentId: 'one', assignmentId: 'q', key: quiz.key };
const copy = { kind: 'slides', status: 'found', turned_in: true };
function classroomBook(cell = { state: 'missing', auto: true }) {
  const missing = cell.state === 'missing' ? [quiz.key] : [];
  return {
    class: { class_id: 'class' },
    columns: [{ ...quiz, classroom: true, assignment_id: 'q', to_grade: 0 }, { ...added, hidden: true }],
    students: [
      { student_id: 'one', name: 'A', missing, cells: { [quiz.key]: cell, [added.key]: { state: 'missing' } } },
      { student_id: 'two', name: 'B', missing: [quiz.key], cells: { [quiz.key]: { state: 'missing', auto: false } } },
      { student_id: 'past', name: 'C', former: true, missing: [quiz.key], cells: { [quiz.key]: { state: 'missing', auto: true } } },
    ],
    summary: { missing: missing.length + 1, missing_students: missing.length ? ['A', 'B'] : ['B'], waiting: { ready: 2 } },
  };
}

test('opening a late paper removes its automatic Missing, with the same row and class counts as the server', () => {
  const book = classroomBook();
  const current = reconcileClassroomCopy(book, target, copy);
  assert.deepEqual(current.students[0].cells[quiz.key], { state: 'turned_in' });
  assert.deepEqual(current.students[0].missing, []);
  assert.deepEqual(current.summary, { missing: 1, missing_students: ['B'], waiting: { ready: 2 } });
  assert.equal(current.columns[0].to_grade, 1);
  assert.equal(current.students[1], book.students[1]);
  assert.deepEqual(book, classroomBook());
  assert.equal(reconcileClassroomCopy(current, target, copy), current);
  const back = reconcileClassroomCopy(current, target, { ...copy, turned_in: false });
  assert.deepEqual(back, book);
});

test('answers in an unsubmitted deck count as work to grade, without claiming a turn-in or recording a score', () => {
  const found = { ...copy, turned_in: false, slides_complete: true };
  const book = reconcileClassroomCopy(classroomBook(), target, found);
  assert.deepEqual(book.students[0].cells[quiz.key], { state: 'slides_ready' });
  assert.equal(cellText(book.students[0].cells[quiz.key], quiz), 'Answers found');
  assert.equal(book.columns[0].to_grade, 1);
  assert.equal(book.summary.missing, 1);
  assert.equal(classroomCopyNote(found, true), 'Answers found in Slides. Not turned in on Classroom.');
  assert.equal(copyScores(book.students, quiz).trim(), '');
  const submitted = reconcileClassroomCopy(book, target, { ...found, turned_in: true });
  assert.equal(submitted.columns[0].to_grade, 1);
  assert.deepEqual(submitted.students[0].cells[quiz.key], { state: 'turned_in' });
});

test('returned and no-attachment submissions are distinct from an absent submission', () => {
  const returned = { ...copy, returned: true };
  assert.equal(classroomCopyNote(returned, true), 'Returned on Classroom.');
  assert.equal(classroomCopyNote(copy, true), 'Turned in on Classroom, not graded yet.');
  assert.equal(classroomCopyNote(copy, false), 'Turned in on Classroom.');
  assert.match(classroomCopyNote({ ...copy, turned_in: false }, true), /^Not turned in/);
  const noFile = { ...copy, status: 'no_copy' };
  assert.match(classroomCopyNote(noFile, true), /^Turned in on Classroom\. No copy/);
  const received = reconcileClassroomCopy(classroomBook(), target, noFile);
  assert.equal(received.students[0].cells[quiz.key].state, 'turned_in');
  const absent = reconcileClassroomCopy(received, target, { ...noFile, turned_in: false });
  assert.deepEqual(absent.students[0].cells[quiz.key], { state: 'missing', auto: true });
});

test('an unmatched Form response clears automatic Missing without claiming a match', () => {
  const form = { ...copy, kind: 'form', status: 'unplaced', turned_in: false };
  const uncertain = reconcileClassroomCopy(classroomBook(), target, form);
  assert.deepEqual(uncertain.students[0].cells[quiz.key], { state: 'empty' });
  assert.equal(uncertain.summary.missing, 1);
  assert.equal(uncertain.columns[0].to_grade, 0);
  assert.match(classroomCopyNote(form, true), /unmatched/);
  assert.match(classroomCopyNote({ ...form, status: 'no_copy' }, true), /^No response/);
  const found = { ...form, status: 'found', turned_in: true };
  assert.match(classroomCopyNote(found, true), /^Their response is in/);
  assert.equal(reconcileClassroomCopy(uncertain, target, found).students[0].cells[quiz.key].state, 'turned_in');
  assert.match(classroomCopyNote({ ...found, status: 'no_copy' }, true), /No Form response matches/);
});

test('pending, failed, uncertain and stale lookups cannot change a gradebook', () => {
  const book = classroomBook();
  for (const answer of [null, { loading: true }, { failed: true }, { status: 'not_in_course', turned_in: false },
    { kind: 'slides', status: 'found' }]) {
    assert.equal(reconcileClassroomCopy(book, target, answer), book);
    assert.doesNotMatch(classroomCopyNote(answer, true), /turned in|missing/i);
  }
  for (const field of Object.keys(target)) {
    assert.equal(reconcileClassroomCopy(book, { ...target, [field]: 'different' }, copy), book);
  }
  book.columns[0].classroom = false;
  assert.equal(reconcileClassroomCopy(book, target, copy), book);
});

test('the teacher’s decisions, saved copies, drafts and approved papers are never replaced by Classroom status', () => {
  for (const cell of [{ state: 'typed', earned: 0 }, { state: 'missing', auto: false }, { state: 'excused' },
    { state: 'missing', auto: false, set_aside: { submission_id: 'prior' } },
    { state: 'empty', file_url: 'stored' }, { state: 'needs_you' }, { state: 'ready', submission_id: 'draft' },
    { state: 'approved', submission_id: 'paper', earned: 9 }]) {
    const book = classroomBook(cell);
    assert.equal(automaticClassroomCell(cell), false);
    assert.equal(reconcileClassroomCopy(book, target, copy), book);
  }
});
