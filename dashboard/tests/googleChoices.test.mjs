import test from 'node:test';
import assert from 'node:assert/strict';
import {
  googleChoicesFor, googleErrorCode, googleResult, needsGooglePermission, needsOkLine, saveNowRun, savingLabel,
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
  assert.equal(googleResult('form', { existing: true, url: 'u' }).message, 'This sheet already has a Google Form. Check the saved Form and its publication settings before sharing.');
});

test('a Form says which items Google would only take as plain text', () => {
  assert.equal(googleResult('form', { graded: 4, manual: 4, plain: 1 }).message,
    'Google Form made. 4 questions mark themselves, 4 for you to mark in Forms. Google would not take 1 item as written, so it is in the Form as plain text. Check it there.');
  assert.match(googleResult('form', { graded: 2, manual: 3, plain: 2 }).message, /would not take 2 items as written, so they are in the Form as plain text\. Check them there\.$/);
  assert.doesNotMatch(googleResult('form', { graded: 5, manual: 3, plain: 0 }).message, /plain text/);
});

test('a quiz asked for as a Google Form is made into one with no second press', () => {
  // The reply of a turn that copied or made the quiz says so; the page presses the button itself, quietly.
  assert.deepEqual(saveNowRun({ kind: 'from_file', artifact_id: 'a1', save_now: 'form' }),
    { kind: 'form', assignmentId: 'a1', quiet: true });
  assert.deepEqual(saveNowRun({ kind: 'make', artifact_id: 'a2', save_now: 'form' }),
    { kind: 'form', assignmentId: 'a2', quiet: true });
  // Nothing else is saved unasked: no flag, another kind, or a reply with nothing made.
  assert.equal(saveNowRun({ kind: 'make', artifact_id: 'a3' }), null);
  assert.equal(saveNowRun({ kind: 'make', artifact_id: 'a4', save_now: 'doc' }), null);
  assert.equal(saveNowRun({ kind: 'make', artifact_id: 'a5', save_now: 'slides' }), null);
  assert.equal(saveNowRun({ kind: 'info', save_now: 'form' }), null);
  assert.equal(saveNowRun(null), null);
});

test('a save Lulia started says which button to press when Google has to ask first', () => {
  assert.equal(needsOkLine('form'), 'Google needs your OK before Lulia can make this. Press Google Form and allow it.');
  assert.match(needsOkLine('student_slides'), /Press Google Slides and allow it\.$/);
  assert.match(needsOkLine('other'), /Press the Google button and allow it\.$/);
});

test('a Form being made says so, and a made Form carries the link students answer at', () => {
  assert.equal(savingLabel('form'), 'Making the Form…');
  assert.equal(savingLabel('doc'), 'Saving…');
  assert.deepEqual(googleResult('form', { graded: 6, manual: 2, url: 'edit', responder_url: 'answer' }),
    { message: 'Google Form made. 6 questions mark themselves, 2 for you to mark in Forms.', url: 'edit', link: 'Open the Form', student: 'answer' });
  assert.equal(googleResult('form', { existing: true, url: 'edit', responder_url: 'answer' }).student, 'answer');
  assert.equal(googleResult('form', { graded: 1, drawings_pending: true, url: 'edit', responder_url: null }).student, null);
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

test('unpublished or uncertain Forms explain what needs checking', () => {
  const result = googleResult('form', { plain: 2, review_questions: [2, 7], url: 'edit', responder_url: null });
  assert.equal(result.student, null);
  assert.match(result.message, /unpublished.*2, 7/);
  assert.match(googleResult('form', { publication_pending: true }).message, /did not confirm publication/);
  const uncertain = googleResult('form', { verification_pending: true, url: 'edit', responder_url: 'answer' });
  assert.equal(uncertain.student, null);
  assert.equal(uncertain.url, 'edit');
  assert.match(uncertain.message, /could not verify the saved draft/);
  const draft = googleResult('form', { draft: true, manual: 5, url: 'edit', responder_url: 'answer' });
  assert.equal(draft.student, null);
  assert.equal(draft.link, 'Review the draft');
  assert.match(draft.message, /select Publish when ready/);
});
