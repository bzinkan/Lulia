import assert from 'node:assert/strict';
import test from 'node:test';
import { videoHost, videoProgress, videoReply, videoTurn } from '../src/lib/createVideo.mjs';

const video_id = 'a1b2C3d4-_5';
const video_request_id = '806ab733-2964-4406-a07b-504f4532752f';
const url = `https://www.youtube.com/watch?v=${video_id}`;
const choice = video_choice => ({ type: 'from_video', video_id, video_request_id, video_choice, label: 'A button' });

test('only the chosen action and its identifiers go back to Create', () => {
  for (const key of ['worksheet', 'slide_deck', 'quiz_test', 'approve', 'partial', 'retry', 'cancel']) {
    assert.deepEqual(videoTurn({ ...choice(key), primary: true, token: 'unused', evidence: 'unused' }),
      { action: 'from_video', video_id, video_request_id, video_choice: key });
  }
  assert.equal(videoTurn(choice('make')), null);
  assert.equal(videoTurn({ ...choice('approve'), video_id: 'short' }), null);
  assert.equal(videoTurn({ ...choice('approve'), video_request_id: '' }), null);
});

test('only the latest reply has video buttons, including after reopening a thread', () => {
  const other = { type: 'make', template_id: 'worksheet' };
  const approval = { video: { url }, actions: [choice('approve'), choice('cancel')] };
  const partial = { video: { url }, actions: [choice('partial'), choice('retry'), choice('cancel')] };
  assert.deepEqual(videoReply(approval, true, true), { preview: url, actions: approval.actions });
  assert.deepEqual(videoReply(approval, true, false).actions, []);
  assert.deepEqual(videoReply(partial, true, true).actions, partial.actions);
  assert.deepEqual(videoReply({ ...partial, actions: [...partial.actions, other] }, false, true),
    { preview: null, actions: [other] });
  assert.deepEqual(videoReply({ kind: 'make', artifact_id: 'sheet', actions: [choice('slide_deck')] }, true, true).actions,
    [choice('slide_deck')]);
});

test('only the canonical watch address from a reply can open a preview', () => {
  for (const bad of [url + '&list=other', url + 'X', url.replace('www.youtube.com', 'www.youtube.com.example'),
    'javascript:alert(1)', 'http://www.youtube.com/watch?v=a1b2C3d4-_5', undefined]) {
    assert.equal(videoReply({ video: { url: bad } }, true, true).preview, null);
  }
});

test('the status for a submitted link or retry uses the class grade', () => {
  for (const message of [url, `Make slides from https://youtu.be/${video_id}?t=60`, url.replace('www.', 'm.')]) {
    assert.equal(videoProgress({ message }, '5'), 'Checking that video for 5th grade…');
  }
  assert.equal(videoProgress(videoTurn(choice('retry')), 'K'), 'Checking that video for kindergarten…');
  assert.equal(videoProgress({ message: 'A video on moon phases' }, '5'), '');
  assert.equal(videoProgress({ message: url }, null), '');
  assert.equal(videoProgress(videoTurn(choice('cancel')), '6'), '');
});

test('NASA uses its own canonical page and source ID without a YouTube time link', () => {
  const nasa = 'https://svs.gsfc.nasa.gov/14947/';
  const button = { ...choice('slide_deck'), video_id: 'nasa:14947' };
  const message = { video: { url: nasa }, actions: [button] };
  assert.equal(videoHost(url), 'YouTube');
  assert.equal(videoHost(nasa), 'NASA');
  assert.deepEqual(videoReply(message, true, true), { preview: nasa, actions: [button] });
  assert.deepEqual(videoReply(message, false, true), { preview: null, actions: [] });
  assert.deepEqual(videoReply(message, true, false), { preview: nasa, actions: [] });
  assert.equal(videoTurn(button).video_id, 'nasa:14947');
  assert.equal(videoProgress({ message: nasa + ' about tides' }, '6'), 'Checking that video for 6th grade…');
  for (const bad of ['nasa:1', 'nasa:0000', 'nasa:1234567', 'nasa:12345/', 'NASA:12345']) {
    assert.equal(videoTurn({ ...button, video_id: bad }), null);
  }
  for (const bad of [nasa + '?t=10', nasa + '#t=20', nasa + 'extra', nasa.replace('https:', 'http:'),
    nasa.replace('.gov', '.gov.example'), nasa.replace('svs.', ''), nasa.replace('14947', '00000'), [nasa]]) {
    assert.equal(videoReply({ video: { url: bad } }, true, true).preview, null);
  }
});
