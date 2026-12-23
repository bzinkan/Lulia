import assert from 'node:assert/strict';
import test from 'node:test';
import { dashboardReturn, rememberReaderGuide } from '../src/lib/browserReturn.mjs';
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
