import test from 'node:test';
import assert from 'node:assert/strict';
import {
  MAX_CLASSES, SUBJECTS, addLabel, classesPayload, nameList, newRow, nextRow, rowName, sameNames,
} from '../src/lib/onboardingClasses.mjs';

test('a class is named from its grade and subject until the teacher types a name', () => {
  const row = newRow('5', 'Science');
  assert.equal(rowName(row), '5th Grade Science');
  assert.equal(rowName({ ...row, name: '  Science,   Period 2 ' }), 'Science, Period 2');
  assert.equal(rowName({ ...row, name: '   ' }), '5th Grade Science');
  assert.equal(rowName(newRow('K', 'Art')), 'Kindergarten Art');
});

test('the next class keeps the grade and takes the first subject that grade does not have', () => {
  const first = newRow('5', 'Mathematics');
  const second = nextRow([first]);
  assert.deepEqual([second.grade, second.subject], ['5', 'Science']);
  const third = nextRow([first, second]);
  assert.deepEqual([third.grade, third.subject], ['5', 'English Language Arts']);
  // Another grade's subjects do not count against this grade.
  const sixth = newRow('6', 'Science');
  assert.equal(nextRow([first, second, sixth]).subject, 'Mathematics');
  assert.notEqual(second.id, third.id);
});

test('a grade with every subject taken still gets a row', () => {
  const rows = SUBJECTS.map((subject) => newRow('3', subject));
  assert.equal(nextRow(rows).grade, '3');
});

test('two classes with one name are caught, whatever the capitals', () => {
  const a = newRow('5', 'Mathematics');
  const b = newRow('5', 'Mathematics');
  const c = { ...newRow('6', 'Science'), name: '5TH GRADE mathematics' };
  assert.deepEqual(sameNames([a, b, c]), [b.id, c.id]);
  assert.deepEqual(sameNames([a, { ...b, name: '5th Grade Mathematics, Period 2' }]), []);
});

test('the API is sent a name, a subject and a grade for each class', () => {
  const rows = [newRow('5', 'Mathematics'), { ...newRow('6', 'Science'), name: 'Life Science' }];
  assert.deepEqual(classesPayload(rows), [
    { name: '5th Grade Mathematics', subject: 'Mathematics', grade_level: '5' },
    { name: 'Life Science', subject: 'Science', grade_level: '6' },
  ]);
});

test('the button and the last step say how many classes', () => {
  assert.equal(addLabel(1), 'Add this class');
  assert.equal(addLabel(4), 'Add these 4 classes');
  assert.equal(nameList(['A']), 'A');
  assert.equal(nameList(['A', 'B']), 'A and B');
  assert.equal(nameList(['A', 'B', 'C']), 'A, B and C');
  assert.equal(MAX_CLASSES, 8);
});
