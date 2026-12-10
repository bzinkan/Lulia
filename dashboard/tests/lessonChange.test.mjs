import assert from 'node:assert/strict';
import test from 'node:test';
import { askedDay, canChangeLesson, changeHref, lessonDraft } from '../src/lib/lessonChange.mjs';

test('a lesson can be changed once the week is built and every sheet is made', () => {
  const sheets = [{ assignment_id: 'a' }];
  assert.equal(canChangeLesson({ status: 'complete' }, sheets), true);
  assert.equal(canChangeLesson({ status: 'partial' }, sheets), true);
  assert.equal(canChangeLesson({ status: 'generating' }, sheets), false);      // sheets are still being made
  assert.equal(canChangeLesson({ status: 'complete' }, []), false);
  assert.equal(canChangeLesson(null, sheets), false);                           // a preview changes in its own box
});

test('the pack box starts the sentence with the day', () => {
  assert.equal(lessonDraft({ day: 'wed' }), 'On Wednesday, ');
  assert.equal(lessonDraft('Friday'), 'On Friday, ');
  assert.equal(lessonDraft({ day: 'sat' }), '');
  assert.equal(lessonDraft(null), '');
});

test('a link names a day only when the week has a lesson on it', () => {
  const days = [{ day: 'wed' }, { day: 'thu' }];
  assert.equal(askedDay('wed', days), 'wed');
  assert.equal(askedDay('Thursday', days), 'thu');
  assert.equal(askedDay('mon', days), null);
  assert.equal(askedDay('', days), null);
  assert.equal(askedDay('wed', null), null);
});

test('the Calendar links a built lesson to its own week and plan', () => {
  const lesson = { plan_id: 'p1', plan_status: 'complete' };
  assert.equal(changeHref('2026-12-09', lesson), '/next-week?week=2026-12-07&plan=p1&change=wed');
  assert.equal(changeHref('2026-12-07', lesson), '/next-week?week=2026-12-07&plan=p1&change=mon');
  assert.equal(changeHref('2026-12-11', { ...lesson, plan_status: 'generating' }), '/next-week?week=2026-12-07&plan=p1&change=fri');
  assert.equal(changeHref('2026-12-12', lesson), null);                         // a Saturday
  assert.equal(changeHref('2026-12-09', { plan_id: 'p1', plan_status: 'suggested' }), null);
  assert.equal(changeHref('2026-12-09', { plan_status: 'complete' }), null);
  assert.equal(changeHref('nonsense', lesson), null);
});
