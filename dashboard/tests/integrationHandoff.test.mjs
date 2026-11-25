import test from 'node:test';
import assert from 'node:assert/strict';
import {
  NOTE_LIMIT, acceptPlanningNote, appendPlanningNote, planningNoteCapacity, queuePlanningNote, peekPlanningNote, finishPlanningNote,
  currentPlanningNote, rememberPlanningNote,
  integrationError, allowedGoogleUrl, classroomWorkId,
} from '../src/lib/integrationHandoff.mjs';

test('the planner preserves an existing note and avoids duplicating evidence', () => {
  assert.equal(appendPlanningNote('Existing note', 'New evidence'), 'Existing note\n\nNew evidence');
  assert.equal(appendPlanningNote('Existing note\n\nNew evidence', 'New evidence'), 'Existing note\n\nNew evidence');
  assert.equal(appendPlanningNote('x'.repeat(NOTE_LIMIT - 1), 'No room'), null);
});

test('the planning budget preserves every character of the existing note and budgets the separator', () => {
  for (const [used, remaining] of [[0, 600], [1, 597], [500, 98], [599, 0], [600, 0]]) {
    const note = 'y'.repeat(used);
    assert.equal(planningNoteCapacity(note), remaining);
    if (remaining) assert.equal(appendPlanningNote(note, 'z'.repeat(remaining)).length, NOTE_LIMIT);
    assert.equal(appendPlanningNote(note, 'z'.repeat(remaining + 1)), null);
  }
  assert.equal(appendPlanningNote('a  ', 'b'), 'a  \n\nb');
  assert.equal(appendPlanningNote('a\n', 'b'), 'a\n\nb');
  assert.equal(appendPlanningNote('a\n\n', 'b'), 'a\n\nb');
  assert.equal(planningNoteCapacity('a'.repeat(597) + '\n\n'), 1);
  assert.equal(appendPlanningNote('y'.repeat(500), 'z'.repeat(148)), null);
  assert.equal(appendPlanningNote('Existing\n\nFirst\n\nSecond', 'First\n\nSecond'), 'Existing\n\nFirst\n\nSecond');
  assert.equal(appendPlanningNote('Existing\n\nFirst', 'First\n\nSecond'), 'Existing\n\nFirst\n\nSecond');
});

test('Next Week consumes a queued suggestion only after its accepted text is in the scoped note', () => {
  const note = 'n'.repeat(500);
  const candidate = 'x'.repeat(148);
  rememberPlanningNote('one', 'math', note);
  queuePlanningNote('one', 'math', candidate);
  assert.equal(acceptPlanningNote('one', 'math', candidate), null);
  assert.equal(currentPlanningNote('one', 'math'), note);
  assert.equal(peekPlanningNote('one', 'math'), candidate);
  assert.equal(acceptPlanningNote('another', 'math', candidate, 'Short suggestion'), null);
  assert.equal(acceptPlanningNote('one', 'other', candidate, 'Short suggestion'), null);
  assert.equal(acceptPlanningNote('one', 'math', candidate, 'Short suggestion'), note + '\n\nShort suggestion');
  assert.equal(currentPlanningNote('one', 'math'), note + '\n\nShort suggestion');
  assert.equal(peekPlanningNote('one', 'math'), null);
  assert.equal(acceptPlanningNote('one', 'math', candidate), null);
});

test('queued evidence survives refusal and is acknowledged once for the matching teacher and class', () => {
  assert.equal(queuePlanningNote('teacher', 'math', 'Review ratios'), true);
  assert.equal(queuePlanningNote('teacher', 'math', 'Review ratios'), true);
  assert.equal(queuePlanningNote('teacher', 'math', 'Overwrite'), false);
  assert.equal(peekPlanningNote('different-teacher', 'math'), null);
  assert.equal(peekPlanningNote('teacher', 'science'), null);
  assert.equal(peekPlanningNote('teacher', 'math'), 'Review ratios');
  assert.equal(appendPlanningNote('x'.repeat(600), peekPlanningNote('teacher', 'math')), null);
  assert.equal(finishPlanningNote('teacher', 'math', 'Stale entry'), false);
  assert.equal(finishPlanningNote('another', 'math', 'Review ratios'), false);
  assert.equal(peekPlanningNote('teacher', 'math'), 'Review ratios');
  assert.equal(finishPlanningNote('teacher', 'math', 'Review ratios'), true);
  assert.equal(peekPlanningNote('teacher', 'math'), null);
  assert.equal(queuePlanningNote('teacher', 'math', 'y'.repeat(NOTE_LIMIT + 1)), false);
});

test('planning note drafts survive dashboard navigation only within their teacher and class', () => {
  rememberPlanningNote('teacher', 'math', 'Keep this note.');
  assert.equal(currentPlanningNote('teacher', 'math'), 'Keep this note.');
  assert.equal(currentPlanningNote('another', 'math'), '');
  assert.equal(currentPlanningNote('teacher', 'other'), '');
  rememberPlanningNote('teacher', 'math', '');
  assert.equal(currentPlanningNote('teacher', 'math'), '');
});

test('Google outputs only link to known HTTPS Google services', () => {
  const url = 'https://classroom.google.com/c/test';
  assert.equal(allowedGoogleUrl(url), url);
  assert.equal(allowedGoogleUrl('https://classroom.google.com.evil.example/'), null);
  assert.equal(allowedGoogleUrl('javascript:alert(1)'), null);
  assert.equal(allowedGoogleUrl('https://abc:password@docs.google.com/'), null);
});

test('existing draft recovery accepts a coursework ID or Classroom assignment link', () => {
  assert.equal(classroomWorkId('987654321'), '987654321');
  assert.equal(classroomWorkId('https://classroom.google.com/c/course/a/OTg3NjU0MzIx/details'), '987654321');
  assert.equal(classroomWorkId('https://example.com/c/course/a/987654321/details'), null);
  assert.equal(classroomWorkId('https://classroom.google.com/c/course'), null);
});

test('API errors present useful details without dumping an unrecognized response', () => {
  assert.deepEqual(integrationError(new Error('API 403: {"detail":{"code":"classroom_write_required","message":"Grant access."}}')), {
    code: 'classroom_write_required', message: 'Grant access.',
  });
  assert.equal(integrationError(new Error('API 502: <html>bad gateway</html>')).message, 'Lulia couldn’t complete that Google request. Try again.');
});
