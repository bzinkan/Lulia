import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { classGrades, classKind, fitKind, misfit, skillsMisfit, sourceGrades } from '../src/lib/classFit.mjs';

const cases = JSON.parse(readFileSync(new URL('../../tests/fixtures/class_fit_cases.json', import.meta.url), 'utf8'));

test('a program belongs in a class by subject and grade, the same here as on the server', () => {
  for (const c of cases) {
    assert.equal(misfit(c.source, c.cls, { chosen: c.chosen === true })?.reason ?? null, c.reason, `${c.source} in ${c.cls.name}${c.chosen ? ', chosen' : ''}`);
  }
});

test('the refusal says what it was, the class, and that nothing was saved', () => {
  assert.equal(misfit('Into Math: Grade 5', { name: '5th Grade Science', subject: 'Science', grade_level: '5' }).message,
    'Nothing was saved. That is Into Math: Grade 5, which is math, and 5th Grade Science is a science class.');
  assert.equal(misfit('Into Math: Grade 5', { name: '6th Grade Mathematics', subject: 'Mathematics', grade_level: '6' }).message,
    'Nothing was saved. That is Into Math: Grade 5, and 6th Grade Mathematics is grade 6.');
});

test('subjects and grades are read from plain names', () => {
  assert.equal(fitKind('HMH Into Science: Grades 6-8'), 'science');
  assert.equal(fitKind('Social Sciences'), 'social');
  assert.equal(fitKind('Morning Work'), null);
  assert.equal(classKind({ subject: 'Other', name: '5th Grade Science' }), 'science');
  assert.deepEqual([classGrades('5th'), classGrades('6-8'), classGrades('K'), classGrades('')], [[5], [6, 7, 8], [0], []]);
  assert.deepEqual([sourceGrades('Into Math: Grade 6'), sourceGrades('Grades 6-8'), sourceGrades('Into Math: Accelerated 7')], [[6], [6, 7, 8], []]);
});

test('IXL skills stay in their subject, and another grade needs the teacher', () => {
  const science = { name: '5th Grade Science', subject: 'Science', grade_level: '5' };
  const math6 = { name: '6th Grade Mathematics', subject: 'Mathematics', grade_level: '6' };
  assert.equal(skillsMisfit('Math', '5', science, { chosen: true }).message, 'Nothing was added. These are math skills in IXL, and 5th Grade Science is a science class.');
  assert.equal(skillsMisfit('Math', '5', math6).reason, 'grade');
  assert.equal(skillsMisfit('Math', '5', math6, { chosen: true }), null);
  assert.equal(skillsMisfit('Math', '6', math6), null);
  assert.equal(skillsMisfit(null, null, math6), null, 'an exported file says neither');
});
