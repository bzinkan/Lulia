import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync, readdirSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';
import vm from 'node:vm';

const worker = new URL('../reader/background.js', import.meta.url);
import * as scoreData from '../../dashboard/src/lib/scoreTableImport.mjs';
const build = fileURLToPath(new URL('../reader/build.mjs', import.meta.url));

test('Store build packages only the action, icons and canonical production reader', async (t) => {
  const output = mkdtempSync(join(tmpdir(), 'lulia-reader-test-'));
  t.after(() => rmSync(output, { recursive: true, force: true }));
  execFileSync(process.execPath, [build, output]);
  assert.deepEqual(readdirSync(output).sort(), ['background.js', 'optioncMatches.mjs', 'font-licenses.txt', 'icons', 'manifest.json', 'reader-video-data.mjs',
    'reader.js', 'scoreTableImport.mjs', 'score-table.js', 'video-picker.js',
    'readerActions.mjs', 'readerSourceTransfer.mjs', 'manual.html',
    ...['import_scores','reteach','support','import_grades','fill_grades'].map(a => 'reader-' + a + '.js')].sort());
  const manifest = JSON.parse(readFileSync(join(output, 'manifest.json')));
  assert.deepEqual(manifest.permissions.sort(), ['activeTab', 'scripting', 'storage']);
  assert.equal(manifest.name, 'Lulia Reader');
  assert.equal(manifest.manifest_version, 3);
  assert.equal(manifest.background.service_worker, 'background.js');
  assert.equal(manifest.background.type, 'module');
  assert.deepEqual(manifest.externally_connectable.matches, ['https://lulialessonlab.com/*']);
  for (const key of ['host_permissions', 'optional_permissions', 'content_scripts', 'web_accessible_resources', 'key', 'side_panel']) {
    assert.equal(key in manifest, false, key);
  }
  for (const size of [16, 32, 48, 128]) {
    const icon = manifest.icons[size];
    if (size <= 32) assert.equal(manifest.action.default_icon[size], icon);
    const png = readFileSync(join(output, icon));
    assert.deepEqual(png, readFileSync(new URL('../reader/' + icon, import.meta.url)), icon);
    assert.equal(png.readUInt32BE(16), size, icon + ' width');
    assert.equal(png.readUInt32BE(20), size, icon + ' height');
  }
  const { luliaBookmarkCode } = await import('../../dashboard/src/lib/luliaBookmark.mjs');
  const script = readFileSync(join(output, 'reader.js'), 'utf8');
  assert.equal(script.trimEnd(), luliaBookmarkCode('https://lulialessonlab.com', 'extension'));
  assert.doesNotMatch(script, /__LULIA_|localhost/);
  new vm.Script(script);
  const picker = readFileSync(join(output, 'video-picker.js'), 'utf8');
  new vm.Script(picker);
  assert.doesNotMatch(picker, /READER_ASSETS/);
  const licenses = readFileSync(join(output, 'font-licenses.txt'), 'utf8');
  for (const font of ['dm-sans', 'instrument-serif']) {
    const base = new URL('../../dashboard/public/fonts/' + font, import.meta.url);
    assert.ok(picker.includes(readFileSync(new URL(base.href + '.woff2'), 'base64')));
    assert.ok(licenses.includes(readFileSync(new URL(base.href + '-license.txt'), 'utf8')));
  }
  for (const icon of ['worksheet', 'chalkboard']) {
    const file = new URL('../../dashboard/public/icons/' + icon + '.svg', import.meta.url);
    assert.ok(picker.includes(JSON.stringify(readFileSync(file, 'utf8'))));
  }
  assert.throws(() => execFileSync(process.execPath, [build, output], {stdio: 'pipe'}), /empty/i);
});

function toolbar(result) {
  const calls = [];
  let click;
  const action = { onClicked: { addListener: (listener) => { click = listener; } } };
  for (const name of ['setBadgeText', 'setTitle']) action[name] = async (details) => calls.push([name, details]);
  const executeScript = async (details) => {
    calls.push(['inject', details]);
    if (result instanceof Error) throw result;
    return [{ result: details.files[0] === 'reader.js' ? result : 'score-table-ready', documentId: 'doc1' }];
  };
  const chrome = {
    action, scripting: { executeScript },
    storage: { local: { setAccessLevel: async () => {} }, session: { set: async () => {} } },
    runtime: { onMessage: { addListener() {} }, onMessageExternal: { addListener() {} } },
    tabs: { onRemoved: { addListener() {} } },
  };
  vm.runInNewContext(readFileSync(worker, 'utf8').replace(/^import .*;$/gm, ''),
    { ...scoreData, chrome, URL });
  return { click, calls };
}

test('insecure, Lulia and browser-internal tabs get toolbar guidance without injection', async () => {
  for (const url of ['http://www.ixl.com/analytics/score-grid', 'https://lulialessonlab.com/grades', 'chrome://settings']) {
    const { click, calls } = toolbar();
    await click({ id: 7, url });
    assert.equal(calls.some(([name]) => name === 'inject'), false);
    assert.ok(calls.some(([name, details]) => name === 'setTitle' && /IXL.*HMH.*OptionC/.test(details.title)));
  }
});

test('an unfamiliar HTTPS site with no video falls through to scores in the isolated world', async () => {
  const { click, calls } = toolbar();
  await click({ id: 7, url: 'https://school.example/report' });
  const scripts = calls.filter(([name]) => name === 'inject').map(([, options]) => options);
  assert.deepEqual(JSON.parse(JSON.stringify(scripts)), [
    { target: { tabId: 7 }, files: ['video-picker.js'], world: 'ISOLATED' },
    { target: { tabId: 7 }, files: ['score-table.js'], world: 'ISOLATED' },
  ]);
});

test('vendor clicks classify in isolation before opening a vetted adapter', async () => {
  for (const result of [undefined, 'unsupported', new Error('blocked by policy')]) {
    const { click, calls } = toolbar(result);
    await click({ id: 8, url: 'https://www.ixl.com/analytics/score-grid' });
    const injections = calls.filter(([name]) => name === 'inject');
    assert.equal(injections.length, result instanceof Error ? 1 : result === 'unsupported' ? 3 : 2);
    assert.deepEqual(JSON.parse(JSON.stringify(injections[0][1])), {target: {tabId: 8}, files: ['video-picker.js'], world: 'ISOLATED'});
    if (injections[1]) assert.equal(injections[1][1].files[0], 'reader.js');
    const badge = calls.filter(([name]) => name === 'setBadgeText').at(-1)[1];
    assert.equal(badge.tabId, 8);
    assert.equal(Boolean(badge.text), result instanceof Error);
  }
});
