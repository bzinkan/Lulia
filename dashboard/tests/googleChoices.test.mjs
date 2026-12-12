import test from 'node:test';
import assert from 'node:assert/strict';
import {
  googleChoicesFor, googleErrorCode, googleResult, needsGooglePermission,
} from '../src/lib/googleChoices.mjs';

test('a sheet offers a Form, a Doc and Slides; a deck and student slides offer Slides', () => {
  assert.deepEqual(googleChoicesFor('quiz_test').map((c) => c.kind), ['form', 'doc', 'student_slides', 'slides']);
  assert.deepEqual(googleChoicesFor('worksheet').find((c) => c.kind === 'student_slides'),
    { kind: 'student_slides', label: 'Google Slides' });
  assert.deepEqual(googleChoicesFor('worksheet').find((c) => c.kind === 'slides'),
    { kind: 'slides', label: 'Make teaching slides and save', needsDeck: true });
  assert.deepEqual(googleChoicesFor('slide_deck'), [{ kind: 'slides', label: 'Google Slides' }]);
  assert.deepEqual(googleChoicesFor('teacher_guide'), [{ kind: 'slides', label: 'Google Slides' }]);
  assert.deepEqual(googleChoicesFor('student_slides').map((c) => c.kind), ['student_slides']);
  assert.deepEqual(googleChoicesFor('label_diagram'), []);
  assert.deepEqual(googleChoicesFor('key_terms'), [{ kind: 'doc', label: 'Google Doc' }]);
  assert.deepEqual(googleChoicesFor(undefined).map((c) => c.kind), ['form', 'doc', 'student_slides', 'slides']);
});

test('a saved Form says how many questions mark themselves', () => {
  assert.equal(googleResult('form', { graded: 1, manual: 0, url: 'u' }).message, 'Google Form made. 1 question marks itself.');
  assert.equal(googleResult('form', { graded: 4, manual: 2, pictures_missing: 1 }).message,
    'Google Form made. 4 questions mark themselves, 2 for you to mark in Forms. 1 image could not go in. Check the Form.');
  assert.match(googleResult('form', { pictures_missing: 1, drawings_pending: true }).message, /Form is unpublished/);
  assert.equal(googleResult('form', { existing: true, url: 'u' }).message, 'This sheet already has a Google Form.');
});

test('a Form says which items Google would only take as plain text', () => {
  assert.equal(googleResult('form', { graded: 4, manual: 4, plain: 1 }).message,
    'Google Form made. 4 questions mark themselves, 4 for you to mark in Forms. Google would not take 1 item as written, so it is in the Form as plain text. Check it there.');
  assert.match(googleResult('form', { graded: 2, manual: 3, plain: 2 }).message, /would not take 2 items as written, so they are in the Form as plain text\. Check them there\.$/);
  assert.doesNotMatch(googleResult('form', { graded: 5, manual: 3, plain: 0 }).message, /plain text/);
});

test('other files name the Google place they went to', () => {
  assert.deepEqual(googleResult('sheet', { url: 'u' }), { message: 'Saved to Google Sheets.', url: 'u', link: 'Open in Google Sheets' });
  assert.equal(googleResult('doc', { existing: true }).message, 'Already in your Google Drive.');
  assert.equal(googleResult('student_slides', {}).link, 'Open in Google Slides');
});

test('a disconnected Drive asks for permission; other errors do not', () => {
  const error = (code) => new Error(`API 409: ${JSON.stringify({ detail: { code, message: 'x' } })}`);
  assert.equal(googleErrorCode(error('disconnected')), 'disconnected');
  assert.equal(needsGooglePermission(error('reconnect')), true);
  assert.equal(needsGooglePermission(error('unavailable')), false);
  assert.equal(needsGooglePermission(new Error('network')), false);
});
