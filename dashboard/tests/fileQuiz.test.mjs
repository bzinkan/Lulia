import assert from 'node:assert/strict';
import test from 'node:test';
import {
  ACCEPT, CHOOSE, MAX_FILES, MAX_MB, NOT_READ, OLD_WORD, ONE_WORD, fileProblem, kindOf, namesOf, opensUpload,
} from '../src/lib/fileQuiz.mjs';

const file = (name, size = 1000, type = '') => ({ name, size, type });

test('a PDF, a Word file and a photo are taken, by name or by type', () => {
  assert.equal(kindOf(file('Unit 3 Quiz.PDF')), 'pdf');
  assert.equal(kindOf(file('quiz', 10, 'application/pdf')), 'pdf');
  assert.equal(kindOf(file('quiz.docx')), 'word');
  assert.equal(kindOf(file('quiz', 10, 'application/vnd.openxmlformats-officedocument.wordprocessingml.document')), 'word');
  assert.equal(kindOf(file('page1.jpeg')), 'image');
  assert.equal(kindOf(file('IMG_2', 10, 'image/png')), 'image');
  assert.equal(kindOf(file('old.doc')), 'old_word');
  for (const name of ['scores.xlsx', 'deck.pptx', 'notes.txt', 'quiz.pages', 'photo.heic']) assert.equal(kindOf(file(name)), 'other');
  assert.ok(ACCEPT.includes('.pdf') && ACCEPT.includes('.docx'));
});

test('what cannot be sent is said before anything is uploaded', () => {
  assert.equal(fileProblem([]), CHOOSE);
  assert.equal(fileProblem([file('quiz.pdf')]), null);
  assert.equal(fileProblem([file('quiz.docx')], [file('key.pdf')]), null);
  assert.equal(fileProblem([file('p1.jpg'), file('p2.jpg')]), null);
  assert.equal(fileProblem([file('old.doc')]), OLD_WORD);
  assert.equal(fileProblem([file('quiz.pdf')], [file('key.doc')]), OLD_WORD);
  assert.equal(fileProblem([file('scores.xlsx')]), NOT_READ);
  assert.equal(fileProblem([file('a.docx'), file('b.docx')]), ONE_WORD);
  assert.equal(fileProblem([file('a.docx'), file('p1.jpg')]), ONE_WORD);
  assert.equal(fileProblem([file('big.pdf', (MAX_MB + 1) * 1024 * 1024)]), `big.pdf is larger than ${MAX_MB} MB.`);
  assert.match(fileProblem(Array.from({ length: MAX_FILES + 1 }, (_, i) => file(`p${i}.jpg`))), /up to 12 files/);
});

test('the thread says which file was uploaded', () => {
  assert.equal(namesOf([file('Unit 3 Quiz.pdf')]), 'Unit 3 Quiz.pdf');
  assert.equal(namesOf([file('p1.jpg'), file('p2.jpg'), file('p3.jpg')]), 'p1.jpg and 2 more');
  assert.equal(namesOf([]), 'a file');
});

test('only a reply that offers the upload and nothing else opens it', () => {
  const upload = { type: 'file_quiz', label: 'Choose a PDF or Word file', primary: true };
  assert.equal(opensUpload({ kind: 'file_quiz', actions: [upload] }), true);
  assert.equal(opensUpload({ kind: 'file_quiz', actions: [upload, { type: 'own_sheet' }] }), false);     // two roads: the teacher picks
  assert.equal(opensUpload({ kind: 'file_quiz', actions: [{ type: 'make', template_id: 'quiz_test' }, upload] }), false);
  assert.equal(opensUpload({ kind: 'info', actions: [upload] }), false);                                  // a file that could not be read
  assert.equal(opensUpload({ kind: 'own_sheet', actions: [{ type: 'own_sheet' }, upload] }), false);
  assert.equal(opensUpload(null), false);
});
