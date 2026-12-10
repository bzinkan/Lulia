import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync, readdirSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';
import vm from 'node:vm';

const worker = new URL('../reader/background.js', import.meta.url);
const build = fileURLToPath(new URL('../reader/build.mjs', import.meta.url));

test('Store build packages only the action, icons and canonical production reader', async (t) => {
  const output = mkdtempSync(join(tmpdir(), 'lulia-reader-test-'));
  t.after(() => rmSync(output, { recursive: true, force: true }));
  execFileSync(process.execPath, [build, output]);
  assert.deepEqual(readdirSync(output).sort(), ['background.js', 'icons', 'manifest.json', 'reader.js']);
  const manifest = JSON.parse(readFileSync(join(output, 'manifest.json')));
  assert.deepEqual(manifest.permissions.sort(), ['activeTab', 'scripting']);
  assert.equal(manifest.name, 'Lulia Reader');
  assert.equal(manifest.manifest_version, 3);
  assert.equal(manifest.background.service_worker, 'background.js');
  for (const key of ['host_permissions', 'optional_permissions', 'externally_connectable', 'content_scripts', 'key', 'side_panel']) {
    assert.equal(key in manifest, false, key);
  }
  for (const icon of Object.values(manifest.icons)) assert.ok(readFileSync(join(output, icon)).length);
  const { luliaBookmarkCode } = await import('../../dashboard/src/lib/luliaBookmark.mjs');
  const script = readFileSync(join(output, 'reader.js'), 'utf8');
  assert.equal(script.trimEnd(), luliaBookmarkCode('https://lulialessonlab.com', 'extension'));
  assert.doesNotMatch(script, /__LULIA_|localhost/);
  new vm.Script(script);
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
    return [{ result }];
  };
  vm.runInNewContext(readFileSync(worker, 'utf8'), { chrome: { action, scripting: { executeScript } }, URL });
  return { click, calls };
}

test('unrelated, insecure and browser-internal tabs get toolbar guidance without injection', async () => {
  for (const url of ['https://school.example', 'http://www.ixl.com/analytics/score-grid', 'https://ixl.com.example', 'chrome://settings']) {
    const { click, calls } = toolbar();
    await click({ id: 7, url });
    assert.equal(calls.some(([name]) => name === 'inject'), false);
    assert.ok(calls.some(([name, details]) => name === 'setTitle' && /IXL.*HMH.*OptionC/.test(details.title)));
  }
});

test('a click runs only the packaged code in the main frame of that tab', async () => {
  for (const result of [undefined, 'unsupported', new Error('blocked by policy')]) {
    const { click, calls } = toolbar(result);
    await click({ id: 8, url: 'https://www.ixl.com/analytics/score-grid' });
    const injections = calls.filter(([name]) => name === 'inject');
    assert.equal(injections.length, 1);
    assert.deepEqual(JSON.parse(JSON.stringify(injections[0][1])), {target: {tabId: 8}, files: ['reader.js'], world: 'MAIN'});
    const badge = calls.filter(([name]) => name === 'setBadgeText').at(-1)[1];
    assert.equal(badge.tabId, 8);
    assert.equal(Boolean(badge.text), result !== undefined);
  }
});
