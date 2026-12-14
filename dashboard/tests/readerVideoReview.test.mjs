import assert from 'node:assert/strict';
import test from 'node:test';
import { READER_STORE_ID } from '../src/lib/scoreTableImport.mjs';
import { claimReaderVideo, readerMatches, readerMatchRequest, readerTurn, readerVideoUrl } from '../src/lib/readerVideoReview.mjs';

const id = '806ab733-2964-4406-a07b-504f4532752f';
const hash = '#reader-video=' + id;
const videoId = 'a1b2C3d4-_5';
const watch = 'https://www.youtube.com/watch?v=' + videoId;
const format = 'worksheet';
const lookup = { kind: 'lookup', format, title: 'Orbit of the Moon', publisher: 'Science Class' };
const youtube = { ...lookup, kind: 'youtube', videoId };
const nasa = { ...lookup, kind: 'nasa', nasaId: '14947' };

test('only the ticket goes to the installed Reader and only clean video metadata comes back', async () => {
  const sent = [];
  const runtime = { sendMessage(store, message, reply) {
    sent.push({ store, message });
    reply({ ...youtube, url: 'https://other.example', captions: 'ignored', student: 'ignored' });
  } };
  assert.deepEqual(await claimReaderVideo(runtime, hash), youtube);
  assert.equal(await claimReaderVideo(runtime, hash + '&extra=1'), null);
  assert.equal(await claimReaderVideo(runtime, '#' + id), null);
  assert.deepEqual(sent, [{ store: READER_STORE_ID, message: { type: 'claim-reader-video', id } }]);
});

test('a missing extension, capability error or stale handoff cannot start a review', async () => {
  for (const runtime of [undefined, {}, { sendMessage() { throw new Error('Extension unavailable'); } },
    { lastError: {}, sendMessage(_store, _message, reply) { reply(youtube); } },
    { sendMessage(_store, _message, reply) { reply(); } },
    { sendMessage(_store, _message, reply) { reply({ ...youtube, videoId: 'bad' }); } },
  ]) assert.equal(await claimReaderVideo(runtime, hash), null);
});

test('direct links use the confirmed format and only the teacher’s optional focus', () => {
  assert.equal(readerVideoUrl(youtube), watch);
  assert.equal(readerVideoUrl({ ...youtube, videoId: videoId + '&t=1' }), null);
  assert.equal(readerVideoUrl({ ...nasa, nasaId: '14947/more' }), null);
  assert.equal(readerVideoUrl(lookup), null);
  assert.deepEqual(readerTurn({ video: youtube, format, notes: '  ' }), { template_id: format, message: watch });
  assert.deepEqual(readerTurn({ video: nasa, format: 'slide_deck', notes: '  Moon phases  ' }),
    { template_id: 'slide_deck', message: 'https://svs.gsfc.nasa.gov/14947/ about Moon phases' });
  assert.equal(readerTurn({ video: youtube, format, notes: 'another video ' + watch }), null);
  assert.equal(readerTurn({ video: youtube, format: 'student_slides', notes: 'Moon' }), null);
});

test('a lookup uses the edited title, publisher and chosen class only', () => {
  const title = 'The Sun';
  assert.deepEqual(readerMatchRequest({ ...lookup, url: watch, notes: 'private' }, '  The   Sun ', 'grade-five'),
    { title, publisher: lookup.publisher, class_id: 'grade-five' });
  assert.equal(readerMatchRequest(lookup, title, null), null);
  for (const bad of ['', watch, 'Student@example.org', 'x'.repeat(181)]) {
    assert.equal(readerMatchRequest(lookup, bad, 'grade-five'), null);
  }
  for (const video of [youtube, nasa, { ...lookup, kind: 'topic' }]) {
    assert.equal(readerMatchRequest(video, title, 'grade-five'), null);
  }
});

test('even a single search result must be explicitly selected from the current list', () => {
  const candidate = { video_id: videoId, title: 'Moon', creator: 'Space', url: 'javascript:alert(1)' };
  const matches = readerMatches([candidate, candidate, null, { ...candidate, video_id: 'bad' }]);
  assert.deepEqual(matches, [{ title: 'Moon', creator: 'Space', url: watch }]);
  const review = { video: lookup, format, notes: '', matches };
  assert.equal(readerTurn(review), null);
  assert.equal(readerTurn({ ...review, selected: watch, matches: [] }), null);
  assert.equal(readerTurn({ ...review, selected: candidate.url }), null);
  assert.deepEqual(readerTurn({ ...review, selected: watch }), { template_id: format, message: watch });
});

test('a restricted page or topic fallback sends only original teacher text, never the video or page title', () => {
  for (const video of [{ ...lookup, kind: 'topic' }, lookup]) {
    const review = { video, format: 'slide_deck', ownTopic: video.kind === 'lookup', matches: [{ url: watch }], selected: watch };
    for (const notes of ['  ', watch, 'youtu.be/' + videoId, 'https://svs.gsfc.nasa.gov/14947/']) {
      assert.equal(readerTurn({ ...review, notes }), null);
    }
    assert.deepEqual(readerTurn({ ...review, notes: '  Compare rocks and minerals. ' }),
      { template_id: 'slide_deck', message: 'Compare rocks and minerals.' });
  }
});


test('a quiz retains the confirmed source, length, question style and focus', async () => {
  const quiz = { ...youtube, format: 'quiz_test' };
  const runtime = { sendMessage(_store, _message, reply) { reply(quiz); } };
  assert.deepEqual(await claimReaderVideo(runtime, hash), quiz);
  const review = { video: quiz, format: quiz.format, count: '6', questionType: 'short_answer', notes: '  Orbits ' };
  assert.deepEqual(readerTurn(review), {
    template_id: 'quiz_test', message: watch + ' about Orbits', question_count: 6, video_question_type: 'short_answer',
  });
  assert.equal(readerTurn({ ...review, count: '51' }), null);
  assert.equal(readerTurn({ ...review, questionType: 'arbitrary' }), null);
  assert.equal(readerTurn({ ...review, count: '13', format: 'slide_deck' }), null);
  assert.deepEqual(readerTurn({ ...review, video: nasa, format: 'worksheet' }),
    { template_id: 'worksheet', message: 'https://svs.gsfc.nasa.gov/14947/ about Orbits', question_count: 6 });
  assert.deepEqual(readerTurn({ ...review, ownTopic: true }), { template_id: 'quiz_test', message: 'Orbits' });
  assert.equal(readerTurn({ ...review, video: lookup }), null);
});
