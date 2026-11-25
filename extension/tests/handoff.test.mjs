import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import {
  HOLD_MS, LULIA_ORIGIN, deliveryOrigin, hostProvider, luliaOrigin, takeReading,
} from '../handoff.mjs';

test('reads only IXL, Quill and BrainPOP pages over https', () => {
  assert.equal(hostProvider('https://www.ixl.com/analytics/score-grid?subject=math'), 'ixl');
  assert.equal(hostProvider('https://ixl.com/analytics'), 'ixl');
  assert.equal(hostProvider('https://www.quill.org/teachers/progress_reports'), 'quill');
  assert.equal(hostProvider('https://www.brainpop.com/my-brainpop/assignments'), 'brainpop');
  for (const url of [
    'http://www.ixl.com/analytics', 'https://notixl.com/', 'https://ixl.com.example.net/', 'https://mail.google.com/',
    'chrome://extensions/', 'https://lulialessonlab.com/dashboard', '', undefined, 'not a url',
  ]) assert.equal(hostProvider(url), null, String(url));
});

test('local test pages are read only by an unpacked copy, by the provider in their name', () => {
  assert.equal(hostProvider('http://localhost:8123/ixl-score-grid.html'), null);
  assert.equal(hostProvider('http://localhost:8123/ixl-score-grid.html', true), 'ixl');
  assert.equal(hostProvider('file:///C:/Users/me/Downloads/IXL%20-%20Score%20grid.html', true), 'ixl');
  assert.equal(hostProvider('http://127.0.0.1:8123/quill/activity.html', true), 'quill');
  assert.equal(hostProvider('http://localhost:8123/report.html', true), null);
  assert.equal(hostProvider('http://example.test/ixl.html', true), null);
  assert.equal(hostProvider('http://localhost:8123/ixl%E0%A4%A.html', true), 'ixl');
});

test('only Lulia may collect a reading, and a local Lulia only from an unpacked copy', () => {
  assert.equal(luliaOrigin(LULIA_ORIGIN), true);
  assert.equal(luliaOrigin('http://localhost:3001'), false);
  assert.equal(luliaOrigin('http://localhost:3001', true), true);
  assert.equal(luliaOrigin('http://localhost:3002', true), true);
  assert.equal(luliaOrigin('http://localhost.example.com', true), false);
  assert.equal(luliaOrigin('https://localhost:3001', true), false);
  assert.equal(luliaOrigin('http://127.0.0.1:3001', true), false);
  assert.equal(luliaOrigin('https://www.ixl.com', true), false);
  assert.equal(deliveryOrigin({ origin: 'http://localhost:3001' }, null, true), 'http://localhost:3001');
  assert.equal(deliveryOrigin({ origin: 'http://localhost:3001' }, null, false), LULIA_ORIGIN);
  assert.equal(deliveryOrigin(null, 'http://localhost:3001', true), 'http://localhost:3001');
  assert.equal(deliveryOrigin(null, 'https://evil.example', true), LULIA_ORIGIN);
});

test('a reading is handed over once, to its own Lulia address, while fresh', () => {
  const pending = { reading: { provider: 'ixl' }, origin: LULIA_ORIGIN, at: 1_000 };
  assert.deepEqual(takeReading(pending, LULIA_ORIGIN, 2_000), { reading: pending.reading, drop: true });
  assert.deepEqual(takeReading(pending, 'http://localhost:3001', 2_000), { reading: null, drop: false });
  assert.deepEqual(takeReading(pending, LULIA_ORIGIN, 1_000 + HOLD_MS + 1), { reading: null, drop: true });
  assert.deepEqual(takeReading(pending, 'http://localhost:3001', 1_000 + HOLD_MS + 1), { reading: null, drop: true });
  assert.deepEqual(takeReading(pending, LULIA_ORIGIN, 500), { reading: null, drop: true });
  assert.deepEqual(takeReading(undefined, LULIA_ORIGIN, 2_000), { reading: null, drop: false });
});

test('the manifest asks for activeTab, scripting and storage, and no host permissions', () => {
  const manifest = JSON.parse(readFileSync(new URL('../manifest.json', import.meta.url), 'utf8'));
  assert.equal(manifest.manifest_version, 3);
  assert.deepEqual(manifest.permissions, ['activeTab', 'scripting', 'storage']);
  assert.equal(manifest.host_permissions, undefined);
  assert.equal(manifest.optional_host_permissions, undefined);
  assert.equal(manifest.content_scripts, undefined);
  assert.deepEqual(manifest.externally_connectable.matches, ['https://lulialessonlab.com/*', 'http://localhost/*']);
});

test('the store copy has no key and no localhost', async () => {
  const { storeManifest } = await import('../scripts/build-store.mjs');
  const manifest = storeManifest(JSON.parse(readFileSync(new URL('../manifest.json', import.meta.url), 'utf8')));
  assert.equal(manifest.key, undefined);
  assert.deepEqual(manifest.externally_connectable.matches, ['https://lulialessonlab.com/*']);
  assert.deepEqual(manifest.permissions, ['activeTab', 'scripting', 'storage']);
});
