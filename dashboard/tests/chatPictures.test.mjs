import assert from 'node:assert/strict';
import test from 'node:test';
import {
  ACCEPT, MAX_BYTES, MAX_PICTURES, NEEDS_WORDS, NOTE, canSend, carriesFiles, isPicture, picturesFrom, readyIds, stillUploading,
  takeFiles, uploadProblem,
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

test('a drop gives its picture files once each, and leaves other files out', () => {
  const shot = file(), photo = file('image/jpeg', 2000, 'photo.jpg'), pdf = file('application/pdf', 3000, 'sheet.pdf');
  assert.deepEqual(picturesFrom({ items: [item(shot), item(pdf), item(photo), item(shot)], files: [shot, pdf, photo] }), [shot, photo]);
  assert.deepEqual(picturesFrom({ files: [pdf, photo] }), [photo]);                 // a browser that gives no items
  assert.equal(carriesFiles({ types: ['Files'] }), true);
  assert.equal(carriesFiles({ types: ['text/plain'] }), false);                     // dragged words are left to the box
  assert.equal(carriesFiles(null), false);
});

test('only the picture kinds Lulia reads are pictures', () => {
  for (const type of ['image/png', 'image/jpeg', 'IMAGE/WEBP', 'image/gif']) assert.equal(isPicture(file(type)), true);
  for (const type of ['image/svg+xml', 'image/heic', 'application/pdf', '']) assert.equal(isPicture(file(type)), false);
  assert.equal(isPicture(null), false);
  assert.equal(ACCEPT, 'image/png,image/jpeg,image/webp,image/gif');
});

test('up to four pictures go with a message, and the rest is said in plain words', () => {
  const five = Array.from({ length: 5 }, (_, n) => file('image/png', 1000, `p${n}.png`));
  const all = takeFiles(five);
  assert.equal(all.take.length, MAX_PICTURES);
  assert.equal(all.problem, 'Up to 4 pictures in one message.');
  assert.deepEqual(takeFiles(five.slice(0, 2), 3), { take: [five[0]], problem: 'Up to 4 pictures in one message.' });
  assert.deepEqual(takeFiles(five.slice(0, 2), 4).take, []);
  assert.deepEqual(takeFiles(five.slice(0, 2)), { take: five.slice(0, 2), problem: null });

  const huge = file('image/png', MAX_BYTES + 1);
  assert.deepEqual(takeFiles([huge, five[0]]).take, [five[0]]);
  assert.match(takeFiles([huge]).problem, /over 12 MB/);
  assert.match(takeFiles([file('application/pdf')]).problem, /take a screenshot of it/);
  assert.deepEqual(takeFiles(null), { take: [], problem: null });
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
  const fallback = 'Lulia couldn’t take that picture. Try again.';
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
  assert.equal(NEEDS_WORDS, 'Say what to do with the picture.');
});
