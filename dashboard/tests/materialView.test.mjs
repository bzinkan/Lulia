import assert from 'node:assert/strict';
import test from 'node:test';
import { backLink, isStudentSlides, shownTopic } from '../src/lib/materialView.mjs';

test("Lulia's instruction to the writer is not shown as the topic", () => {
  const topic = 'Fractions with unlike denominators. Learning objective: I can add fractions. (a Chromebook slides activity: '
    + 'students answer every question by typing a short answer; no drawing, circling or matching)';
  assert.equal(shownTopic(topic), 'Fractions with unlike denominators. Learning objective: I can add fractions.');
  assert.equal(shownTopic('Adding fractions (with models)'), 'Adding fractions (with models)', "a teacher's own brackets stay");
  assert.equal(shownTopic(null), '');
});

test('student slides are known by how they are given', () => {
  assert.equal(isStudentSlides({ work_order: { delivery: 'student_slides' } }), true);
  assert.equal(isStudentSlides({ work_order: { topic: 'x' } }), false);
  assert.equal(isStudentSlides(null), false);
});

test('the back link goes where the teacher came from', () => {
  assert.deepEqual(backLink('?from=next-week'), { href: '/next-week', label: 'Back to Next Week' });
  assert.deepEqual(backLink(''), { href: '/calendar', label: 'Back to Calendar' });
  assert.deepEqual(backLink('?export=student-slides'), { href: '/calendar', label: 'Back to Calendar' });
});
