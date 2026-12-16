import assert from 'node:assert/strict';
import test from 'node:test';
import {
  backLink, fromCalendar, fromClassFolder, fromNextWeek, isSlides, isStudentSlides, shownTopic, SHEET_STAGES, stagesFor,
} from '../src/lib/materialView.mjs';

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
  const calendar = { from: null, classId: null, href: '/calendar', label: 'Back to Calendar', search: '' };
  assert.deepEqual(backLink('?from=next-week'), { from: 'next-week', classId: null, href: '/next-week', label: 'Back to Week Plan', search: '?from=next-week' });
  assert.deepEqual(backLink(''), calendar);
  assert.deepEqual(backLink('?export=student-slides'), calendar);
  assert.deepEqual(backLink('?week=2026-11-23'), calendar);
});

test('the back link remembers the week on Next Week, and so does the next version of the material', () => {
  const back = backLink(fromNextWeek('2026-11-23'));
  assert.deepEqual(back, { from: 'next-week', classId: null, href: '/next-week?week=2026-11-23', label: 'Back to Week Plan', search: '?from=next-week&week=2026-11-23' });
  assert.deepEqual(backLink(back.search), back);
  // A week that is not a date is left out, never passed on.
  assert.equal(backLink('?from=next-week&week=2026-13-45').href, '/next-week');
  assert.equal(backLink('?from=next-week&week=//example.test').href, '/next-week');
});

test('a sheet opened from the Calendar or a class folder goes back there, and knows the class it was opened in', () => {
  const day = backLink(fromCalendar('2026-12-07'));
  assert.equal(day.href, '/calendar?week=2026-12-07');
  assert.deepEqual(backLink(day.search), day);
  const math = '11111111-1111-4111-8111-111111111111';
  const folder = backLink(fromClassFolder(math, 'week'));
  assert.equal(folder.href, `/classes/${math}?tab=week`);
  assert.equal(folder.classId, math);
  assert.deepEqual(backLink(folder.search), folder);
  // A class or a tab that is not one is never passed on.
  assert.equal(backLink('?from=class&class=../../admin').href, '/calendar');
  assert.equal(backLink(`?from=class&class=${math}&tab=//example.test`).href, `/classes/${math}?tab=materials`);
});

test('slides say the steps slides have while they are made', () => {
  assert.equal(isSlides({ output_template_id: 'slide_deck' }), true);
  assert.equal(isSlides({ output_template_id: 'worksheet', delivery: 'student_slides' }), true);
  assert.equal(isSlides({ output_template_id: 'worksheet' }), false);
  assert.equal(isSlides(null), false);
  // Teaching slides have no brief step, so their strip never waits on one that does not come.
  assert.deepEqual(stagesFor({ output_template_id: 'slide_deck' }).map((s) => s.id), ['writing', 'checking', 'rendering']);
  assert.deepEqual(stagesFor({ output_template_id: 'worksheet', delivery: 'student_slides' }).map((s) => s.id), SHEET_STAGES.map((s) => s.id));
  assert.equal(stagesFor({ delivery: 'student_slides' }).at(-1).label, 'Laying out the slides');
  assert.equal(stagesFor({ output_template_id: 'worksheet' }), SHEET_STAGES);
});

test('painting science pictures is a step only while it happens', () => {
  const ids = (a) => stagesFor(a).map((s) => s.id);
  assert.deepEqual(ids({ output_template_id: 'worksheet', stage: 'drawing' }), ['brief', 'writing', 'checking', 'drawing', 'rendering']);
  assert.deepEqual(ids({ output_template_id: 'slide_deck', stage: 'drawing' }), ['writing', 'checking', 'drawing', 'rendering']);
  assert.equal(stagesFor({ stage: 'drawing' }).find((s) => s.id === 'drawing').label, 'Drawing the pictures');
  assert.deepEqual(ids({ output_template_id: 'worksheet', stage: 'checking' }), SHEET_STAGES.map((s) => s.id));
});
test('a reprinted sheet opened from the Library keeps the class that opened it', () => {
  const id = '22222222-2222-4222-8222-222222222222';
  const view = backLink(`?from=library&class=${id}`);
  assert.equal(view.href, '/library');
  assert.equal(view.classId, id);
  assert.equal(new URLSearchParams(view.search).get('class'), id);
});

test('an assignment and its revisions return to the same Library unit, with no arbitrary redirects', () => {
  const id = '22222222-2222-4222-8222-222222222222';
  const unit = '11111111-1111-4111-8111-111111111111';
  const source = `?from=library&class=${id}&unit=`;
  for (const folder of [unit, 'unassigned']) {
    const view = backLink(source + folder);
    assert.equal(view.href, `/library?unit=${folder}`);
    assert.equal(backLink(view.search).href, view.href);
  }
  assert.equal(backLink(source + 'other%26view%3Dall').href, '/library');
  assert.equal(backLink(`?from=library&unit=${unit}`).href, '/library');
});
