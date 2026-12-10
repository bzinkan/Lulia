import test from 'node:test';
import assert from 'node:assert/strict';
import {
  READ_NAME_LINE, SAY_WHOSE, addedLine, bareName, classroomName, leftOutLine, nameToCheck, notOnListLine, noteBesideName,
  papersRead, rostersToLoad, studentLabel, takenFor, unnamedLine, whoseGroups,
} from '../src/lib/whosePaper.mjs';

const classes = [{ class_id: 'g5', name: '5th Grade Science' }, { class_id: 'g6', name: '6th Grade Science' }];
const rosters = {
  g5: [{ student_id: 'eli', class_number: 1, display_name: 'Eli Park' }],
  g6: [{ student_id: 'ava', class_number: 1, display_name: 'Ava Stone' }, { student_id: 'ben', class_number: 2, display_name: null }],
};

test('a paper with no code may be any of the teacher’s classes’, its own class first', () => {
  const groups = whoseGroups({ classes, rosters, ownClassId: 'g6', plain: true });
  assert.deepEqual(groups.map((g) => [g.class_id, g.name, g.students.map((s) => s.student_id)]),
    [['g6', '6th Grade Science', ['ava', 'ben']], ['g5', '5th Grade Science', ['eli']]]);
  assert.equal(studentLabel(rosters.g6[0]), 'Ava Stone (#1)');
  assert.equal(studentLabel(rosters.g6[1]), 'Student 2');
});

test('a coded paper lists its own class alone, and a name already on a paper of the sheet is not offered again', () => {
  assert.deepEqual(whoseGroups({ classes, rosters, ownClassId: 'g6', plain: false }).map((g) => g.class_id), ['g6']);
  const papers = [
    { submission_id: 'p1', assignment_id: 'q', student_id: 'ava' },
    { submission_id: 'p2', assignment_id: 'q', student_id: null, class_id: 'g6', plain: true },
    { submission_id: 'p3', assignment_id: 'other', student_id: 'eli' },
  ];
  const taken = takenFor(papers[1], papers);
  assert.deepEqual(taken, ['ava']);
  const groups = whoseGroups({ classes, rosters, ownClassId: 'g6', plain: true, taken });
  assert.deepEqual(groups.map((g) => g.students.map((s) => s.student_id)), [['ben'], ['eli']]);
  // a class with nobody left, or whose list is not loaded yet, is not shown
  assert.deepEqual(whoseGroups({ classes, rosters: { g6: rosters.g6 }, ownClassId: 'g6', plain: true, taken: ['ava', 'ben'] }), []);
});

test('the lists to read: every class for a paper with no code, its own for a coded one, none once named', () => {
  assert.deepEqual(rostersToLoad([{ class_id: 'g6', plain: true }], classes), ['g5', 'g6']);
  assert.deepEqual(rostersToLoad([{ class_id: 'g6', plain: false }], classes), ['g6']);
  assert.deepEqual(rostersToLoad([{ class_id: 'g6', plain: true, student_id: 'ava' }], classes), []);
});

test('a name Lulia read is shown with its picture and can be changed, until the paper is approved', () => {
  const read = { class_id: 'g6', plain: true, read_name: true, student_id: 'ava', review_state: 'ready', note: 'Lulia read the name on this paper.' };
  assert.equal(nameToCheck(read), true);
  assert.equal(noteBesideName(read), null);                       // the line beside the picture says it already
  assert.equal(noteBesideName({ ...read, note: 'Lulia read the name on this paper. This student already has a paper for this sheet, so both are kept.' }),
    'This student already has a paper for this sheet, so both are kept.');
  assert.match(READ_NAME_LINE, /Check it against the picture/);
  assert.deepEqual(rostersToLoad([read], classes), ['g5', 'g6']); // the lists, to choose someone else
  // Not for a paper the teacher named, a coded paper, a paper with no student, or one already approved.
  assert.equal(nameToCheck({ ...read, read_name: false }), false);
  assert.equal(nameToCheck({ ...read, plain: false }), false);
  assert.equal(nameToCheck({ ...read, student_id: null }), false);
  assert.equal(nameToCheck({ ...read, review_state: 'approved' }), false);
  assert.equal(nameToCheck({ ...read, approved_at: '2026-12-08T10:00:00Z' }), false);
  assert.equal(nameToCheck(null), false);
  assert.equal(noteBesideName({ ...read, read_name: false, note: 'A page is missing.' }), 'A page is missing.');
  assert.deepEqual(rostersToLoad([{ ...read, review_state: 'approved' }], classes), []);
});

test('what the stack says about papers with no name and papers left out', () => {
  assert.match(unnamedLine(2, 2), /2 papers have no code, so say whose each is below\. A paper can be any of your classes/);
  assert.doesNotMatch(unnamedLine(1, 1), /any of your classes/);
  assert.equal(unnamedLine(0, 2), '');
  assert.equal(leftOutLine(0), null);
  assert.match(leftOutLine(1), /^1 paper was left out/);
  assert.match(leftOutLine(3), /^3 papers were left out/);
});

test('a name without its class number, and papers read counted only once every paper has a name', () => {
  assert.equal(bareName('Ava Stone  (#1)'), 'Ava Stone');
  assert.equal(bareName('Lee  (#-3)'), 'Lee');
  assert.equal(bareName(''), 'this student');
  assert.equal(papersRead([1, 2, 3, 4], 3, 4), '4');
  assert.equal(papersRead([1, 2, 3], 5, 0), '3 of 5');
  assert.equal(papersRead([1, 2, 3], 2, 0), '3 of 3');
  assert.equal(papersRead([1], 0, 0), '1');
});

test('a Classroom paper whose student is not on the list offers to add the name Classroom gave it', () => {
  const paper = { student_id: null, class_id: 'g5', student_name: "Journee'  Thompson ", classroom: { url: null, note: null },
    review_state: 'needs_you' };
  assert.equal(classroomName(paper), "Journee' Thompson");
  assert.equal(notOnListLine("Journee' Thompson", '5th Morning Work'),
    "Journee' Thompson is in your Google Classroom course but not on 5th Morning Work’s class list in Lulia.");
  // a scanned paper, a named one, an approved one or one with no name from Classroom asks whose it is as before
  assert.equal(classroomName({ ...paper, classroom: null }), null);
  assert.equal(classroomName({ ...paper, student_id: 'ava' }), null);
  assert.equal(classroomName({ ...paper, approved_at: '2026-12-09' }), null);
  assert.equal(classroomName({ ...paper, student_name: '' }), null);
  assert.equal(classroomName({ ...paper, class_id: null }), null);
  assert.equal(SAY_WHOSE, 'Say whose paper this is.');
});

test('the line after adding says whether the name was new to the list', () => {
  assert.equal(addedLine({ student_name: "Journee' Thompson  (#21)", added: true }, '5th Morning Work'),
    "Added Journee' Thompson to 5th Morning Work’s list, and the paper is theirs.");
  assert.equal(addedLine({ student_name: "Journee' Thompson  (#21)", added: false }, '5th Morning Work'),
    "Journee' Thompson was already on 5th Morning Work’s list, so the paper is theirs now.");
});
