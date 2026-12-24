import assert from 'node:assert/strict';
import test from 'node:test';
import { dashboardReturn, rememberBrowserReturn, rememberReaderGuide, returnToDashboard } from '../src/lib/browserReturn.mjs';
import { demoAvailability } from '../src/lib/readerDiscovery.mjs';

test('the guide is a one-time signed-in destination with a fixed path and a ten-minute expiry', () => {
  const values = new Map();
  const store = { getItem: key => values.get(key), setItem: (key, value) => values.set(key, value),
    removeItem: key => values.delete(key) };
  rememberReaderGuide(store);
  assert.equal(dashboardReturn('/studio', store), '/chrome-extension');
  assert.equal(dashboardReturn('/studio', store), '/studio');
  values.set('lulia.browser.signin', JSON.stringify({ mode: 'reader-guide', at: Date.now() - 600001 }));
  assert.equal(dashboardReturn('/dashboard', store), '/dashboard');
  values.set('lulia.browser.signin', JSON.stringify({ mode: 'reader-guide', at: Date.now(), url: 'https://example.org' }));
  assert.equal(dashboardReturn('/studio', store), '/chrome-extension');
});

test('sign-in opens a fresh document only for Reader and preserves push vs replace', () => {
  const values = new Map();
  const calls = [];
  const record = method => href => calls.push([method, href]);
  const router = { push: record('push'), replace: record('replace') };
  const previous = globalThis.window;
  try {
    globalThis.window = {
      sessionStorage: { getItem: key => values.get(key), setItem: (key, value) => values.set(key, value),
        removeItem: key => values.delete(key) },
      location: { assign: record('location.assign'), replace: record('location.replace') },
    };
    rememberReaderGuide();
    returnToDashboard(router, '/studio');
    returnToDashboard(router, '/studio');
    rememberReaderGuide();
    returnToDashboard(router, '/admin', { replace: true });
    returnToDashboard(router, '/admin', { replace: true });
    rememberBrowserReturn('?browser=1');
    returnToDashboard(router);
    assert.deepEqual(calls, [
      ['location.assign', '/chrome-extension'], ['push', '/studio'],
      ['location.replace', '/chrome-extension'], ['replace', '/admin'],
      ['push', '/dashboard?browser=1'],
    ]);
  } finally {
    if (previous === undefined) delete globalThis.window;
    else globalThis.window = previous;
  }
});

test('practice labels reflect the teacher and site flags without hiding examples', () => {
  const config = { reader_sources_mode: 'public', reader_score_table_mode: 'pilot',
    reader_grade_fill: true, reader_grade_support: true };
  assert.deepEqual(demoAvailability(null, false), {});
  assert.ok(Object.values(demoAvailability({}, false)).every(Boolean));
  assert.ok(Object.values(demoAvailability(config, true)).every(value => !value));
  const limited = demoAvailability({ ...config, reader_grade_support: false }, false);
  assert.deepEqual(Object.keys(limited).filter(key => limited[key]), ['video', 'reteach']);
});

test('navigation only appears for the explicit rollout build', async () => {
  const previous = process.env.NEXT_PUBLIC_READER_MENU;
  try {
    for (const value of ['off', 'true', 'on']) {
      process.env.NEXT_PUBLIC_READER_MENU = value;
      const { readerMenuItems } = await import('../src/lib/readerDiscovery.mjs?setting=' + value);
      assert.deepEqual(readerMenuItems.map(({ label, href }) => [label, href]),
        value === 'on' ? [['Chrome Extension', '/chrome-extension']] : []);
    }
  } finally {
    if (previous === undefined) delete process.env.NEXT_PUBLIC_READER_MENU;
    else process.env.NEXT_PUBLIC_READER_MENU = previous;
  }
});
