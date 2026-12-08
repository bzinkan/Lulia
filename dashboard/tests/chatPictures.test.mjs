import assert from 'node:assert/strict';
import test from 'node:test';
import {
  ACCEPT, MAX_BYTES, MAX_DOC_BYTES, MAX_PICTURES, NEEDS_WORDS, NOTE, PDF, WORD, WHAT_IT_TAKES, canSend, carriesFiles,
  isDocument, isPicture, kindOf, picturesFrom, readyIds, stillUploading, takeFiles, tileLabel, uploadProblem,
} from '../src/lib/chatPictures.mjs';
import { OFFLINE } from '../src/lib/plainError.mjs';

const file = (type = 'image/png', size = 1000, name = 'shot.png') => ({ type, size, name });
const item = (f) => ({ kind: 'file', getAsFile: () => f });
const words = (text) => ({ kind: 'string', getAsFile: () => null, text });

test('a pasted screenshot is a picture, and a paste that holds words is words', () => {
  const shot = file();
  assert.deepEqual(picturesFrom({ items: [item(shot)], files: [shot], getData: () => '' }, { paste: true }), [shot]);
  // Text copied from Word or a spreadsheet comes with a picture of itself: the teacher meant the text.
  assert.deepEqual(picturesFrom({ items: [words('3/4 + 1/8'), item(shot)], files: [shot], getData: () => '3/4 + 1/8' }, { paste: true }), []);
  assert.deepEqual(picturesFrom({ items: [], files: [], getData: () => 'just words' }, { paste: true }), []);
  // A clipboard that will not say what text it holds is treated as holding none.
  assert.deepEqual(picturesFrom({ items: [item(shot)], getData: () => { throw new Error('denied'); } }, { paste: true }), [shot]);
  assert.deepEqual(picturesFrom(null), []);
});

test('a drop gives its pictures, PDFs and Word files once each, and leaves other files out', () => {
  const shot = file(), photo = file('image/jpeg', 2000, 'photo.jpg'), pdf = file(PDF, 3000, 'sheet.pdf');
  const docx = file(WORD, 3000, 'quiz.docx'), sheet = file('text/csv', 100, 'grades.csv');
  assert.deepEqual(picturesFrom({ items: [item(shot), item(pdf), item(sheet), item(photo), item(shot)], files: [shot, pdf, photo] }),
    [shot, pdf, photo]);
  assert.deepEqual(picturesFrom({ files: [sheet, docx, photo] }), [docx, photo]);   // a browser that gives no items
  assert.equal(carriesFiles({ types: ['Files'] }), true);
  assert.equal(carriesFiles({ types: ['text/plain'] }), false);                     // dragged words are left to the box
  assert.equal(carriesFiles(null), false);
});

test('Lulia reads the picture kinds, a PDF and a Word file', () => {
  for (const type of ['image/png', 'image/jpeg', 'IMAGE/WEBP', 'image/gif']) assert.equal(isPicture(file(type)), true);
  for (const type of ['image/svg+xml', 'image/heic', PDF, '']) assert.equal(isPicture(file(type)), false);
  assert.equal(isPicture(null), false);
  assert.equal(isDocument(file(PDF, 10, 'a.pdf')), true);
  assert.equal(isDocument(file(WORD, 10, 'a.docx')), true);
  assert.equal(isDocument(file('', 10, 'Unit 3 Quiz.PDF')), true);                // a drop with no type: its name decides
  assert.equal(isDocument(file('application/msword', 10, 'old.doc')), false);
  assert.equal(isDocument(file('text/plain', 10, 'notes.pdf')), false);           // a type that says otherwise wins
  assert.deepEqual([file(), file(PDF, 1, 'a.pdf'), file('', 1, 'b.docx'), file('text/csv', 1, 'c.csv')].map(kindOf),
    ['picture', 'pdf', 'word', null]);
  assert.equal(ACCEPT, `image/png,image/jpeg,image/webp,image/gif,${PDF},${WORD},.pdf,.docx`);
});

test('up to four files go with a message, and the rest is said in plain words', () => {
  const five = Array.from({ length: 5 }, (_, n) => file('image/png', 1000, `p${n}.png`));
  const all = takeFiles(five);
  assert.equal(all.take.length, MAX_PICTURES);
  assert.equal(all.problem, 'Up to 4 files or pictures in one message.');
  assert.deepEqual(takeFiles(five.slice(0, 2), 3), { take: [five[0]], problem: 'Up to 4 files or pictures in one message.' });
  assert.deepEqual(takeFiles(five.slice(0, 2), 4).take, []);
  assert.deepEqual(takeFiles(five.slice(0, 2)), { take: five.slice(0, 2), problem: null });

  const huge = file('image/png', MAX_BYTES + 1);
  assert.deepEqual(takeFiles([huge, five[0]]).take, [five[0]]);
  assert.match(takeFiles([huge]).problem, /over 12 MB/);
  const bigPdf = file(PDF, MAX_BYTES + 1, 'unit.pdf');                              // a PDF may be larger than a picture
  assert.deepEqual(takeFiles([bigPdf]), { take: [bigPdf], problem: null });
  assert.match(takeFiles([file(PDF, MAX_DOC_BYTES + 1, 'book.pdf')]).problem, /over 20 MB/);
  assert.match(takeFiles([file('application/msword', 10, 'old.doc')]).problem, /older Word file/);
  assert.equal(takeFiles([file('text/csv', 10, 'grades.csv')]).problem, WHAT_IT_TAKES);
  assert.deepEqual(takeFiles(null), { take: [], problem: null });
});

test("a file's tile says what it is", () => {
  assert.equal(tileLabel({ kind: 'picture' }), '');
  assert.equal(tileLabel({ kind: 'pdf', pages: 1 }), 'PDF');
  assert.equal(tileLabel({ kind: 'pdf', pages: 3 }), 'PDF · 3 pages');
  assert.equal(tileLabel({ kind: 'word', pages: 0 }), 'Word');
  assert.equal(tileLabel(null), '');
});

test('a message goes once its pictures are up, and Next Week wants words with a picture', () => {
  const ready = { status: 'ready', id: 'a' }, uploading = { status: 'uploading', id: null }, failed = { status: 'failed', id: null };
  assert.deepEqual(readyIds([ready, uploading, failed, { status: 'ready', id: null }]), ['a']);
  assert.equal(stillUploading([ready, uploading]), true);
  assert.equal(stillUploading([ready, failed]), false);

  assert.equal(canSend('fractions', []), true);
  assert.equal(canSend('   ', []), false);
  assert.equal(canSend('', [ready]), true);                                        // Create: a picture alone says enough
  assert.equal(canSend('', [failed]), false);                                      // one that never arrived says nothing
  assert.equal(canSend('like this', [ready, uploading]), false);                   // wait for the one still going up
  assert.equal(canSend('', [ready], { wordsNeeded: true }), false);                // Next Week: which day, which sheet?
  assert.equal(canSend('Tuesday like this', [ready], { wordsNeeded: true }), true);
  assert.equal(canSend('Tuesday like this', [ready, failed], { wordsNeeded: true }), true);
});

test('a failed upload says the server\'s own sentence, never its raw text', () => {
  const sentence = 'That picture is too small to read. Send a larger one.';
  assert.equal(uploadProblem(new Error(`Upload 400: ${JSON.stringify({ error: sentence })}`)), sentence);
  assert.equal(uploadProblem(new Error(`Upload 422: ${JSON.stringify({ detail: sentence })}`)), sentence);
  const fallback = 'Lulia couldn’t take that file. Try again.';
  assert.equal(uploadProblem(new Error('Upload 500: Traceback (most recent call last)')), fallback);
  assert.equal(uploadProblem(new Error('Upload 400: <html>Bad Request</html>')), fallback);
  assert.equal(uploadProblem(new Error(`Upload 400: ${JSON.stringify({ error: 'KeyError: {file}' })}`)), fallback);
  assert.equal(uploadProblem(new Error(`Upload 422: ${JSON.stringify({ detail: [{ msg: 'field required' }] })}`)), fallback);
  assert.equal(uploadProblem(new TypeError('Failed to fetch')), OFFLINE);         // no connection says so
  assert.equal(uploadProblem(new TypeError('x is not a function')), fallback);
  assert.equal(uploadProblem(null, 'Try again.'), 'Try again.');
});

test('the page says what happens to a picture and what to leave out', () => {
  assert.match(NOTE, /makes its own/);
  assert.match(NOTE, /student’s name/);
  assert.equal(NEEDS_WORDS, 'Say what to do with it.');
});
