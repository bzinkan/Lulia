import assert from 'node:assert/strict';
import { test } from 'node:test';
import { checkReaderConnection } from '../src/lib/readerConnection.mjs';
import { LULIA_ORIGIN, READER_STORE_ID } from '../src/lib/scoreTableImport.mjs';

const page = LULIA_ORIGIN + '/chrome-extension';

function browser(t, runtime) {
  const previous = globalThis.window;
  const win = { chrome: { runtime }, location: { href: page } };
  win.top = win;
  globalThis.window = win;
  t.after(() => {
    if (previous === undefined) delete globalThis.window;
    else globalThis.window = previous;
  });
  return win;
}

test('only the top-level Reader page checks the Store installation and sends no page data', async t => {
  const calls = [];
  const win = browser(t, {
    sendMessage(id, message, reply) {
      calls.push([id, message]);
      reply(true);
    },
  });
  for (const href of [page + '?x=1', page + '/other', LULIA_ORIGIN + '/create', 'https://example.org/chrome-extension']) {
    win.location.href = href;
    assert.equal(await checkReaderConnection(), false);
  }
  win.location.href = page + '#try-reader';
  win.top = {};
  assert.equal(await checkReaderConnection(), false);
  win.top = win;
  assert.equal(await checkReaderConnection(), true);
  assert.deepEqual(calls, [[READER_STORE_ID, { type: 'reader-ready' }]]);
});

test('server rendering, missing APIs, invalid responses and runtime errors leave status unconfirmed', async t => {
  assert.equal(await checkReaderConnection(), false);
  const win = browser(t);
  assert.equal(await checkReaderConnection(), false);
  for (const response of [true, false, null, undefined, 'true', 1, { ready: true }]) {
    win.chrome.runtime = { sendMessage(id, message, reply) { reply(response); } };
    assert.equal(await checkReaderConnection(), response === true);
  }
  win.chrome.runtime = { lastError: { message: 'Disconnected' }, sendMessage(id, message, reply) { reply(true); } };
  assert.equal(await checkReaderConnection(), false);
  win.chrome.runtime = { sendMessage() { throw new Error('Unavailable'); } };
  assert.equal(await checkReaderConnection(), false);
});

test('an unanswered check times out and a late reply cannot affect the next check', async t => {
  let late;
  const win = browser(t, { sendMessage(id, message, reply) { late = reply; } });
  const expired = checkReaderConnection();
  assert.equal(await expired, false);
  win.chrome.runtime = { sendMessage(id, message, reply) { late(true); reply(false); } };
  assert.equal(await checkReaderConnection(), false);
  assert.equal(await expired, false);
});
