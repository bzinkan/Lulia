import assert from 'node:assert/strict';
import test from 'node:test';
import { mapScoreTable } from '../../dashboard/src/lib/scoreTableImport.mjs';
import { recognizeScores } from '../reader/score-recognition.js';

function report(headers, columns, caption = '', indexes = headers.map((_, i) => i)) {
  return recognizeScores({ headers, indexes, caption }, index => {
    assert.ok(columns[index], 'Do not inspect names, identifiers, comments or unavailable cells');
    return columns[index];
  });
}

test('only visible score candidates are inspected; zero, absences and fractions share one scale', () => {
  const values = ['8/10', '0 of 10', 'Excused', '', '7.5 out of 10 pts'];
  const result = report(
    ['Student ID', 'Notes', 'Learner Name', 'Fractions quiz', 'Hidden quiz', 'Attempts', 'Progress (%)'],
    { 3: values }, '', [0, 1, 2, 3, 5, 6],
  );
  assert.equal(result.student, 2);
  assert.equal(result.score, 3);
  const [quiz] = result.assignments;
  assert.equal(quiz.title, 'Fractions quiz');
  assert.equal(quiz.mode, 'points');
  assert.equal(quiz.maximum, '10');
  const mapped = mapScoreTable({ ...quiz, rows: values.map(v => ['Sample Learner', v]) });
  assert.deepEqual(mapped.report.rows.map(([, score]) => score), ['8/10', '0/10', 'Excused', '', '7.5/10']);
});

test('a plain score needs the teacher to choose the scale even if the largest value looks like a maximum', () => {
  const result = report(['Student', 'Fractions quiz'], { 1: ['0', '50', '100', 'Excused'] });
  assert.equal(result.score, 1);
  assert.equal(result.assignments[0].mode, '');
  assert.equal(result.assignments[0].maximum, '');
});

test('a duplicate or incomplete name heading requires manual selection before inspecting scores', () => {
  for (const headers of [['Name', 'Student', 'Score'], ['First name', 'Last name', 'Grade'], ['Student ID', 'Score']]) {
    const result = report(headers, {});
    assert.equal(result.student, null);
    assert.equal(result.score, null);
  }
});

test('assignment headings and explicit score formats give usable choices without picking the first', () => {
  const result = report(['Full name', 'Equivalent fractions', 'Unit 2 test (20 pts)', 'Warmup', 'Points possible'],
    { 1: ['0%', '85%'], 2: ['0', '15'], 3: ['Excused', ''] });
  assert.equal(result.score, null);
  assert.deepEqual(result.assignments.map(({ index, title, mode, maximum }) => [index, title, mode, maximum]), [
    [1, 'Equivalent fractions', 'percent', ''], [2, 'Unit 2 test', 'points', '20'],
  ]);
});

test('generic headers can use a visible assignment caption and a written scale', () => {
  for (const [heading, mode, maximum] of [
    ['Score (%)', 'percent', ''], ['Percent', 'percent', ''], ['Grade (out of 12.5)', 'points', '12.5'],
    ['Points', 'points', ''], ['Score / 25', 'points', '25'],
  ]) {
    const result = report([heading, 'Pupil'], { 0: ['8', '0'] }, 'Weather patterns');
    assert.equal(result.score, 0, heading);
    const [item] = result.assignments;
    assert.equal(item.title, 'Weather patterns', heading);
    assert.equal(item.mode, mode, heading);
    assert.equal(item.maximum, maximum, heading);
  }
});

test('conflicting formats and invalid maximums cannot silently supply a scale', () => {
  for (const [heading, values] of [
    ['Score', ['90%', '8/10']], ['Quiz (20 pts)', ['8/10']], ['Quiz', ['8/10', '6 of 8']],
    ['Grade (%)', ['8/10']], ['Points', ['90%']], ['Score', ['8/0']], ['Score', ['1/1001']],
  ]) {
    const [item] = report(['Student', heading], { 1: values }).assignments;
    assert.equal(item.mode, '');
    assert.equal(item.maximum, '');
    assert.ok(item.conflict);
  }
});

test('ambiguous bare numbers and calendar dates do not set the assignment maximum', () => {
  assert.equal(report(['Name', 'Count'], { 1: ['8'] }).score, null);
  const [quiz] = report(['Student', 'Quiz 5/8'], { 1: ['8', '0'] }).assignments;
  assert.equal(quiz.maximum, '');
  assert.equal(quiz.title, 'Quiz 5/8');
});

test('numbered assignments stay distinct from student numbers and possible-points metadata', () => {
  const result = report(
    ['Name', 'Student #', 'Points possible', 'Quiz #3 (15 points possible)', 'Number lines (10 pts)'],
    { 3: ['8'], 4: ['5'] },
  );
  assert.deepEqual(result.assignments.map(({ title, maximum }) => [title, maximum]), [
    ['Quiz #3', '15'], ['Number lines', '10'],
  ]);
});

test('unknown columns, malformed values and missing names cannot auto-select a score', () => {
  assert.equal(report(['Student', 'Student #', 'Class', 'Score'], { 3: ['8.', '', 'N/A'] }).score, null);
  assert.equal(report(['Name', 'Homework', 'Time spent'], { 1: ['no', 'maybe', '1'] }).score, null);
  const mixed = report(['Student', 'Score'], { 1: ['8/10', '7'] }).assignments[0];
  assert.equal(mixed.mode, '', 'a bare score needs scale confirmation');
  assert.equal(mixed.maximum, '10');
});

test('a generic heading without an assignment does not invent a title', () => {
  const item = report(['Student', 'Percent score'], { 1: ['8'] }, 'Student scores').assignments[0];
  assert.equal(item.mode, 'percent');
  assert.equal(item.title, '');
});

test('before a teacher asks to review, only clear headers identify a likely grade report', () => {
  for (const heading of ['Score', 'Practice', 'Exit Ticket', 'Unit 2 quiz', 'Science (/25)', 'Percent']) {
    const headers = ['Student ID', 'Name', heading];
    assert.deepEqual(recognizeScores({ headers, indexes: [0, 1, 2] }),
      { student: 1, likelyReport: true, possibleScores: [2] }, heading);
  }
  const headers = ['Learner', 'Fractions', 'Grades'];
  assert.deepEqual(recognizeScores({ headers, indexes: [0, 1] }),
    { student: 0, likelyReport: false, possibleScores: [1] });
  assert.deepEqual(recognizeScores({ headers: ['Student ID', 'Score'], indexes: [0, 1] }),
    { student: null, likelyReport: false, possibleScores: [] });
});

test('a roster is not a report and personal fields are excluded before sampling any cells', () => {
  const headers = ['Student', 'Student Number', 'DOB', 'Date of Birth', 'Home room', 'Homeroom', 'Gender',
    'Class', 'Enrollment', 'Teacher', 'Locker', 'Grade Level', 'Phone', 'Email', 'Age', 'Parent', 'School', 'Address'];
  const indexes = headers.map((_, i) => i);
  assert.deepEqual(recognizeScores({ headers, indexes }), { student: 0, likelyReport: false, possibleScores: [] });
  assert.deepEqual(report(headers, {}).assignments, []);
});

test('a lone subject with plain numbers needs report context and still asks for a scale', () => {
  const table = { headers: ['Name', 'Fractions'], indexes: [0, 1] };
  const values = () => ['8', '0', 'Excused'];
  assert.equal(recognizeScores(table, values).score, null);
  const result = recognizeScores({ ...table, resultsPage: true }, values);
  assert.equal(result.score, 1);
  assert.equal(result.assignments[0].mode, '');
  assert.equal(result.assignments[0].maximum, '');
  assert.equal(recognizeScores({ ...table, resultsPage: true }, () => ['8', 'free text']).score, null);
});
