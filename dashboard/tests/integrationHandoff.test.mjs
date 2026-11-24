import test from 'node:test';
import assert from 'node:assert/strict';
import {
  NOTE_LIMIT, appendPlanningNote, queuePlanningNote, takePlanningNote,
  integrationError, allowedGoogleUrl, classroomWorkId,
} from '../src/lib/integrationHandoff.mjs';

test('the planner preserves an existing note and avoids duplicating evidence', () => {
  assert.equal(appendPlanningNote('Existing note', 'New evidence'), 'Existing note\n\nNew evidence');
  assert.equal(appendPlanningNote('Existing note\n\nNew evidence', 'New evidence'), 'Existing note\n\nNew evidence');
  assert.equal(appendPlanningNote('x'.repeat(NOTE_LIMIT - 1), 'No room'), null);
});

test('planning evidence travels once and only to its teacher and class', () => {
  assert.equal(queuePlanningNote('teacher', 'math', 'Review ratios'), true);
  assert.equal(takePlanningNote('different-teacher', 'math'), null);
  assert.equal(takePlanningNote('teacher', 'science'), null);
  assert.equal(takePlanningNote('teacher', 'math'), 'Review ratios');
  assert.equal(takePlanningNote('teacher', 'math'), null);
  assert.equal(queuePlanningNote('teacher', 'math', 'y'.repeat(NOTE_LIMIT + 1)), false);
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
