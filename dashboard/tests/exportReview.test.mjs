import test from 'node:test';
import assert from 'node:assert/strict';
import { destinationReview, formGuidance, instructorFiles } from '../src/lib/exportReview.mjs';
import { googleResult } from '../src/lib/googleChoices.mjs';

test('Forms shows the actual planned total, automatic and manual grading, and visual risk', () => {
  const review = { form: { graded: 4, manual: 2, points: 11, pictures: 1 } };
  const result = destinationReview('form', { review });
  assert.equal(result.blocked, false);
  assert.match(result.detail, /11 points.*4 auto-graded, 2 for you to grade/);
  assert.match(result.detail, /Publishes.*Missing images keep it unpublished/);
  assert.doesNotMatch(formGuidance({ manual: 1, points: 5 }), /auto-graded|undefined|NaN/);
  assert.match(formGuidance({ graded: 0, manual: 1, points: 1 }), /1 point\./);
});

test('destination constraints stay independent', () => {
  const review = { qti: { blocked: 'Keep the source.' }, form: { points: 2, graded: 0, manual: 1 } };
  assert.deepEqual(destinationReview('qti', { review }), { blocked: true, detail: 'Keep the source.' });
  assert.equal(destinationReview('form', { review }).blocked, false);
  assert.match(destinationReview('qti').detail, /Text only.*one correct choice.*whole points/);
  assert.equal(destinationReview('form', { review: { form: { blocked: 'Check the points.' } } }).blocked, true);
});

test('editable sheets and decks identify the selected copy and picture limits', () => {
  for (const kind of ['docx', 'doc']) {
    assert.match(destinationReview(kind).detail, /Student copy.*Editable text.*images/);
    assert.match(destinationReview(kind, { variant: 'teacher' }).detail, /answer key.*private/);
    assert.doesNotMatch(destinationReview(kind, { variant: 'teacher', keyTerms: true }).detail, /answer key/);
  }
  assert.match(destinationReview('pptx-look').detail, /single image.*fixed text/);
  assert.match(destinationReview('pptx-edit', { variant: 'teacher' }).detail, /Includes teacher notes.*Edit slide text/);
  assert.match(destinationReview('slides', { guide: true }).detail, /Board pictures/);
  assert.match(destinationReview('student_slides').detail, /type answers.*No key/);
});

test('a stale responder URL is never offered for drawings, fallback items or unconfirmed publication', () => {
  for (const failure of [{ drawings_pending: true }, { plain: 1 }, { pictures_missing: 1 },
    { publication_pending: true }, { review_questions: [1] }]) {
    const result = googleResult('form', { ...failure, url: 'edit', responder_url: 'stale' });
    assert.equal(result.student, null);
    assert.equal(result.url, 'edit');
  }
});

test('Schoology and Teams distinguish one-point import from manual scoring', () => {
  const review = { schoology: { questions: 2, points: 2 }, teams: { questions: 2, points: 5 } };
  assert.match(destinationReview('schoology', { review }).detail, /One point each.*private Resources/);
  assert.match(destinationReview('teams', { review }).detail, /5 points.*Microsoft Forms.*Set answers and points yourself/);
  assert.equal(destinationReview('schoology', { review: { schoology: review.teams } }).blocked, true);
  for (const kind of ['schoology', 'teams']) {
    assert.equal(destinationReview(kind, { review: {} }).blocked, true);
    assert.deepEqual(destinationReview(kind, { review: { [kind]: { blocked: 'Check the key.' } } }),
      { blocked: true, detail: 'Check the key.' });
  }
  assert.match(instructorFiles.schoology.file, /instructor\.imscc$/);
  assert.match(instructorFiles.schoology.message, /Common Cartridge 1\.3.*unpublished/);
  assert.match(instructorFiles.teams.file, /instructor\.zip$/);
  assert.match(instructorFiles.teams.message, /only Import into Forms\.docx.*private checklist/);
});

test('Moodle reports a private question bank and only counts confirmed by the server', () => {
  const review = { moodle: { questions: 3, points: 7, directions: true } };
  const result = destinationReview('moodle', { review });
  assert.equal(result.blocked, false);
  assert.match(result.detail, /3 questions, 7 points.*private question bank.*ungraded directions first.*key/);
  assert.match(result.detail, /set the quiz timer separately/i);
  assert.match(instructorFiles.moodle.message, /timer.*separately/i);
  assert.match(result.detail, /grade visibility after corrections/i);
  assert.match(instructorFiles.moodle.message, /correcting a grade.*visibility.*whole quiz/i);
  review.moodle = { questions: 1, points: 1, directions: false };
  assert.match(destinationReview('moodle', { review }).detail, /1 question, 1 point\./);
  assert.doesNotMatch(destinationReview('moodle', { review }).detail, /directions/);
  for (const invalid of [null, {}, { questions: 1, points: 1.5 }, { questions: 2, points: 1 }]) {
    assert.equal(destinationReview('moodle', { review: { moodle: invalid } }).blocked, true);
  }
  review.moodle = { blocked: 'Check question 2.' };
  assert.deepEqual(destinationReview('moodle', { review }), { blocked: true, detail: 'Check question 2.' });
  assert.equal(destinationReview('qti', { review }).blocked, false);
});
