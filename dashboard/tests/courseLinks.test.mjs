import test from 'node:test';
import assert from 'node:assert/strict';
import {
  NEW_CLASS, gradeFrom, gradeWarning, initialRows, linksBody, matchClass, newClassesFor, rowProblem, schoolYear, subjectFrom,
} from '../src/lib/courseLinks.js';

const classes = [
  { class_id: 'c5math', name: '5 Mathematics', grade_level: '5', subject: 'Mathematics' },
  { class_id: 'c5sci', name: 'Science block', grade_level: '5', subject: 'Science' },
  { class_id: 'c6ela', name: 'Reading 6', grade_level: '6', subject: 'ELA' },
];

test('course names give a grade however a teacher writes it', () => {
  for (const [name, grade] of [
    ['6th Math', '6'], ['Grade 5 Science', '5'], ['Gr. 3 Reading', '3'], ['5 Mathematics', '5'], ['1st Grade ELA', '1'],
    ['Kindergarten Phonics', 'K'], ['K Math', 'K'], ['Fifth grade science', '5'], ['10th Grade Biology', '10'], ['5', '5'],
    ['Homeroom', ''], ['Period 3 Math', ''], ['Room 214', ''],
  ]) assert.equal(gradeFrom(name), grade, name);
});

test('course names give a subject from the class form list', () => {
  for (const [name, subject] of [
    ['6th Math', 'Mathematics'], ['Algebra I', 'Mathematics'], ['5th Science', 'Science'], ['Earth Science 7', 'Science'],
    ['ELA 4', 'English Language Arts'], ['Language Arts', 'English Language Arts'], ['US History', 'History'],
    ['Civics', 'Social Studies'], ['Homeroom', ''],
  ]) assert.equal(subjectFrom(name), subject, name);
});

test('a course matches a class by name first, then by grade and subject family', () => {
  assert.equal(matchClass({ id: 'a', name: '5 mathematics' }, classes)?.class_id, 'c5math');
  assert.equal(matchClass({ id: 'b', name: '5th Grade Math' }, classes)?.class_id, 'c5math');
  assert.equal(matchClass({ id: 'c', name: 'Grade 5 Science', section: 'Period 2' }, classes)?.class_id, 'c5sci');
  assert.equal(matchClass({ id: 'd', name: '6th English' }, classes)?.class_id, 'c6ela');
  assert.equal(matchClass({ id: 'e', name: '6th Math' }, classes), null);
  assert.equal(matchClass({ id: 'f', name: 'Homeroom' }, classes), null);
});

test('rows start from existing links, then a match, then a new class the name describes', () => {
  const courses = [
    { id: 'linked', name: '6th Math' },
    { id: 'match', name: '5th Science' },
    { id: 'fresh', name: '6th Math', section: 'Period 4' },
    { id: 'vague', name: 'Homeroom' },
  ];
  const sources = [
    { provider: 'classroom', external_id: 'linked', class_id: 'c5math' },
    { provider: 'classroom', external_id: 'linked', class_id: 'gone' },
    { provider: 'drive', external_id: 'match', class_id: 'c6ela' },
  ];
  const rows = initialRows(courses, classes, sources);
  assert.deepEqual(rows.map(row => row.classIds), [['c5math'], ['c5sci'], [NEW_CLASS], []]);
  assert.deepEqual(rows[2].draft, { name: '6th Math', grade_level: '6', subject: 'Mathematics' });
  assert.match(gradeWarning(courses[0], classes[0]), /grade 6.*grade 5/);
  assert.equal(gradeWarning(courses[1], classes[1]), '');
});

test('two sections of one course share a single new class, and the body sends every row', () => {
  const rows = [
    { course: { id: 'p1', name: '6th Math' }, classIds: [NEW_CLASS], draft: { name: '6th Math', grade_level: '6', subject: 'Mathematics' } },
    { course: { id: 'p2', name: '6th Math' }, classIds: [NEW_CLASS, 'c5math'], draft: { name: '6th math', grade_level: '6', subject: 'Mathematics' } },
    { course: { id: 'hr', name: 'Homeroom' }, classIds: [], draft: { name: 'Homeroom', grade_level: '', subject: '' } },
  ];
  const made = newClassesFor(rows);
  assert.equal(made.length, 1);
  assert.deepEqual(made[0].courseIds, ['p1', 'p2']);
  const created = new Map([['p1', 'new-id'], ['p2', 'new-id']]);
  assert.deepEqual(linksBody(rows, created), { links: [
    { course_id: 'p1', class_ids: ['new-id'] },
    { course_id: 'p2', class_ids: ['new-id', 'c5math'] },
    { course_id: 'hr', class_ids: [] },
  ] });
});

test('a new class needs a name, a grade and a subject before saving', () => {
  const row = { course: { id: 'x', name: 'Homeroom' }, classIds: [NEW_CLASS], draft: { name: 'Homeroom', grade_level: '', subject: '' } };
  assert.match(rowProblem(row), /grade and subject/);
  assert.match(rowProblem({ ...row, draft: { name: ' ', grade_level: '5', subject: 'Science' } }), /Name/);
  assert.equal(rowProblem({ ...row, draft: { name: 'Homeroom', grade_level: '5', subject: 'Science' } }), '');
  assert.equal(rowProblem({ ...row, classIds: [] }), '');
});

test('new classes belong to the school year that starts in summer', () => {
  assert.equal(schoolYear(new Date(2026, 10, 25)), '2026-2027');
  assert.equal(schoolYear(new Date(2027, 2, 1)), '2026-2027');
  assert.equal(schoolYear(new Date(2027, 7, 1)), '2027-2028');
});
