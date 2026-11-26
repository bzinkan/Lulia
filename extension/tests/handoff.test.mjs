import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import {
  HOLD_MS, LULIA_ORIGIN, fixtureExpired, hostProvider, luliaOrigin,
} from '../handoff.mjs';

test('recognizes known report provider addresses over https', () => {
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
});

test('a fixture document reference expires at ten minutes and after a clock rollback', () => {
  assert.equal(fixtureExpired(1000,1001),false);
  assert.equal(fixtureExpired(1000,1000+HOLD_MS),true);
  assert.equal(fixtureExpired(1000,999),true);
  assert.equal(fixtureExpired(undefined,1000),true);
});

test('the teacher attaches a tab and opens the side panel without host permissions', () => {
  const manifest = JSON.parse(readFileSync(new URL('../manifest.json', import.meta.url), 'utf8'));
  assert.equal(manifest.manifest_version, 3);
  assert.deepEqual(manifest.permissions, ['activeTab', 'scripting', 'storage', 'sidePanel']);
  assert.equal(manifest.side_panel.default_path, 'sidepanel.html');
  assert.deepEqual(manifest.optional_permissions,['tabGroups']);
  assert.equal(manifest.commands._execute_action.suggested_key.default,'Alt+Shift+L');
  assert.equal(manifest.action.default_popup, undefined);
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
  assert.deepEqual(manifest.permissions, ['activeTab', 'scripting', 'storage', 'sidePanel']);
});

test('the unpacked production pilot pairs with the registered ID and the production dashboard only', async () => {
  const { createHash } = await import('node:crypto');
  const { storeManifest } = await import('../scripts/build-store.mjs');
  const source = JSON.parse(readFileSync(new URL('../manifest.json', import.meta.url), 'utf8'));
  const pilot = storeManifest(source,{pilot:true});
  const hash = createHash('sha256').update(Buffer.from(pilot.key,'base64')).digest('hex').slice(0,32);
  const id = [...hash].map(c => String.fromCharCode(97 + parseInt(c,16))).join('');
  assert.equal(id,'amkphjjhladbnifgbibnckafibhohaln');
  assert.deepEqual(pilot.externally_connectable.matches,['https://lulialessonlab.com/*']);
});
