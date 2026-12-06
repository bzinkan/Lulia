import test from 'node:test';
import assert from 'node:assert/strict';
import { courseSetupPayload, setupProblem, studioCourses, studioGrade, studioMaterialLabel, workspaceClasses, workspaceHome } from '../src/lib/studio.mjs';

const sections = [
  { class_id: 'old', subject: 'Mathematics', grade_level: '9' },
  { class_id: 'p10', course_id: 'a', course_name: 'Algebra 1', course_subject: 'Mathematics', subject: 'Math', period: 'Period 10' },
  { class_id: 'bio', course_id: 'b', course_name: 'Biology', subject: 'Science', period: 'Period 2' },
  { class_id: 'p2', course_id: 'a', course_name: 'Algebra 1', subject: 'Mathematics', period: 'Period 2' },
];
const course = { name: ' Algebra   1 ', subject: 'Mathematics', sections: [
  { period: ' Period  2 ', grade_level: '9', class_id: 'existing', key: 42 },
  { period: 'Period 10', grade_level: '10', class_id: '' },
] };

test('entry follows the saved preference, including legacy accounts with high school classes', () => {
  assert.equal(workspaceHome({ workspace_environment: 'high_school' }), '/studio');
  for (const environment of ['k8', null, undefined]) {
    assert.equal(workspaceHome({ workspace_environment: environment }), '/dashboard');
    assert.equal(workspaceClasses(sections, environment), sections);
  }
  assert.deepEqual(workspaceClasses(sections, 'high_school').map(row => row.class_id), ['p10', 'bio', 'p2']);
});

test('courses group and naturally order their periods without combining different section records', () => {
  const courses = studioCourses(sections);
  assert.deepEqual(courses.map(c => c.name), ['Algebra 1', 'Biology']);
  assert.equal(courses[0].subject, 'Mathematics');
  assert.deepEqual(courses[0].sections.map(s => s.class_id), ['p2', 'p10']);
  assert.deepEqual(courses[1].sections.map(s => s.class_id), ['bio']);
});

test('setup submits existing IDs and normalized labels', () => {
  assert.deepEqual(courseSetupPayload([course]), [{ name: 'Algebra 1', subject: 'Mathematics', sections: [
    { period: 'Period 2', grade_level: '9', class_id: 'existing' }, { period: 'Period 10', grade_level: '10' },
  ] }]);
  assert.equal(setupProblem([course]), '');
  assert.match(setupProblem([course, { ...course, name: 'algebra 1' }]), /course once/);
  assert.match(setupProblem([{ ...course, sections: [...course.sections, { period: 'period 2' }] }]), /different name/);
  assert.match(setupProblem([course, { ...course, name: 'Geometry' }]), /linked to one period/);
  for (const label of ['Grade 9', '9th', '9th Grade', 9]) assert.equal(studioGrade(label), '9');
  for (const label of ['8', 'Grades 9–12', null]) assert.equal(studioGrade(label), '');
});

test('Studio vocabulary distinguishes a lab activity from a science problem set and a formal lab report', () => {
  assert.equal(studioMaterialLabel('warm_up', 'Warm-up', 'warm_up'), 'Bell ringer');
  assert.equal(studioMaterialLabel('worksheet', 'Worksheet', 'worksheet'), 'Problem set');
  assert.equal(studioMaterialLabel('other', 'Lab activity', 'lab_activity'), 'Lab');
  assert.equal(studioMaterialLabel('other', 'Lab report', 'lab_report'), 'Lab report');
  assert.equal(studioMaterialLabel('quiz_test', 'Quiz', 'quiz_test'), 'Quiz');
});
