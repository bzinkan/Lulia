import assert from 'node:assert/strict';
import test from 'node:test';
import { chosenIds, firstName, namesLine, resultLine, studentName } from '../src/lib/printChoices.mjs';

test('a print for some students names them', () => {
  assert.equal(namesLine(['Dee Park']), 'Dee Park');
  assert.equal(namesLine(['Dee Park', 'Ben Ortiz']), 'Dee Park and Ben Ortiz');
  assert.equal(namesLine(['A', 'B', 'C']), 'A, B and C');
  assert.equal(namesLine(['A', 'B', 'C', 'D']), 'A, B and 2 more');
  assert.equal(resultLine({ coded: true, kind: 'students', copies: 1 }, ['Dee Park']), 'A copy for Dee Park, with their own code.');
  assert.equal(resultLine({ coded: true, kind: 'students', copies: 2 }, ['Dee Park', 'Ben Ortiz']),
    '2 copies for Dee Park and Ben Ortiz, with each one’s own code.');
});

test('the class set and the master read as before', () => {
  assert.equal(resultLine({ coded: true, kind: 'class_set', copies: 28, spares: 3 }), '25 copies, one for each student, plus 3 spares.');
  assert.equal(resultLine({ coded: true, kind: 'master', copies: 1 }), 'One master to photocopy. Students fill in their class number.');
  assert.equal(resultLine({ coded: false, reason: 'No codes for slides.' }), 'No codes for slides.');
});

test('a student with no name is their number, and the button uses a first name', () => {
  assert.equal(studentName({ class_number: 7, display_name: '' }), 'Student 7');
  assert.equal(studentName({ class_number: 7, display_name: ' Ava Moss ' }), 'Ava Moss');
  assert.equal(firstName('Dee Park'), 'Dee');
  assert.equal(firstName('Student 4'), 'Student 4');
  assert.equal(firstName(''), 'them');
});

test('the chosen students go in class-list order, and one who left the list is dropped', () => {
  const roster = [{ student_id: 'a', class_number: 1 }, { student_id: 'b', class_number: 2 }, { student_id: 'c', class_number: 3 }];
  assert.deepEqual(chosenIds(roster, ['c', 'a', 'gone']), ['a', 'c']);
  assert.deepEqual(chosenIds(null, ['a']), []);
});
