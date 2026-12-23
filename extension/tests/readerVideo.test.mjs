import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import vm from 'node:vm';
import * as scoreData from '../../dashboard/src/lib/scoreTableImport.mjs';
import * as videoData from '../../dashboard/src/lib/readerVideoTransfer.mjs';

import * as sourceData from '../../dashboard/src/lib/readerSourceTransfer.mjs';
const worker = readFileSync(new URL('../reader/background.js', import.meta.url), 'utf8').replace(/^import .*;$/gm, '');
const id = 'a9306c9a-19ca-4f34-9f5c-b9d91f4b69e3';
const source = { id: 'reader', tab: { id: 7 }, frameId: 0, documentId: 'doc', origin: 'https://player.example' };
const url = scoreData.LULIA_ORIGIN + '/create#reader-video=' + id;
const destination = { tab: { id: 9 }, frameId: 0, origin: scoreData.LULIA_ORIGIN, url };
const video = { kind: 'youtube', title: 'Eclipses', publisher: 'NASA', format: 'worksheet', videoId: 'Acde_fG9-12' };
const claim = { type: videoData.READER_VIDEO_CLAIM, id };
const send = { type: 'reader-video-select', selection: { ...video, cookies: 'ignore', src: 'https://example.org' } };

function setup() {
  const listeners = {}, memory = new Map(), opened = [], scripts = [];
  let now = 4000;
  const event = name => ({ addListener(fn) { listeners[name] = fn; } });
  const chrome = {
    runtime: { id: source.id, onMessage: event('select'), onMessageExternal: event('claim') },
    action: { onClicked: event('click'), setTitle() {}, setBadgeText() {} },
    scripting: { async executeScript(options) {
      scripts.push(options);
      return [{ result: options.files[0] === 'video-picker.js' ? 'video-ready' : 'score-table-ready', documentId: 'doc' }];
    } },
    storage: { local: { async setAccessLevel() {} }, session: {
      async get(key) { return key == null ? Object.fromEntries(memory) : { [key]: memory.get(key) }; },
      async set(items) { for (const [k, v] of Object.entries(items)) memory.set(k, v); },
      async remove(keys) { for (const k of [keys].flat()) memory.delete(k); },
    } },
    tabs: { onRemoved: event('remove'), async create() { return { id: 9 }; },
      async update(tab, details) { opened.push([tab, details.url]); }, async remove() {} },
  };
  const restart = () => vm.runInNewContext(worker, { chrome, ...scoreData, ...videoData, ...sourceData, URL,
    crypto: { randomUUID: () => id }, Date: { now: () => now }, setTimeout() {} });
  restart();
  const message = (type, data, sender) => new Promise(resolve => {
    if (!listeners[type](data, sender, resolve)) resolve(undefined);
  });
  return { memory, opened, scripts, restart, listeners, chrome,
    click: () => listeners.click({ id: source.tab.id, url: source.origin + '/a?key=secret' }),
    select: (s = {}, data = send) => message('select', data, { ...source, ...s }),
    claim: (s = {}, data = claim) => message('claim', data, { ...destination, ...s }),
    expire: () => { now += 600001; } };
}

test('a status check only replies to the top-level Reader page without using a pending transfer', async () => {
  const t = setup();
  await t.click();
  await t.select();
  const before = [...t.memory];
  const page = scoreData.LULIA_ORIGIN + '/chrome-extension';
  const check = { type: 'reader-ready' };
  for (const change of [{ id: 'another' }, { frameId: 1 }, { tab: undefined }, { tab: { id: -1 } },
    { origin: 'https://other.example' }, { url: 'https://other.example/chrome-extension' },
    { url: url }, { url: page + '/other' }, { url: page + '?query' }, { url: undefined }]) {
    assert.equal(await t.claim({ url: page, ...change }, check), undefined);
  }
  assert.equal(await t.claim({ url: page }, { ...check, id }), undefined);
  assert.equal(await t.claim({ url: page }, check), true);
  assert.equal(await t.claim({ url: page + '#try-reader' }, check), true);
  assert.deepEqual([...t.memory], before);
  assert.equal(t.opened.length, 1);
  assert.equal(t.scripts.length, 1);
  assert.deepEqual(await t.claim(), video);
});

test('typed handoff discards incidental page data and rejects unsafe fields and malformed tokens', () => {
  assert.deepEqual(videoData.cleanReaderVideo(send.selection), video);
  assert.equal(videoData.readerVideoToken('#reader-video=' + id + '&site=bad'), null);
  for (const change of [{ videoId: 'abc' }, { title: 'www.example.org' }, { publisher: 'x@y.org' },
    { title: 'a\u202e' }, { title: '<b>Title</b>' }, { title: 'a'.repeat(181) }, { format: 'exam' },
    { kind: 'nasa', nasaId: '../1' }, { kind: 'vimeo' }]) {
    assert.equal(videoData.cleanReaderVideo({ ...video, ...change }), null);
  }
});

test('requires toolbar activation and same isolated main document, opens only once', async () => {
  const t = setup();
  assert.ok((await t.select()).error);
  await t.click();
  assert.equal(t.opened.length, 0);
  for (const s of [{ frameId: 1 }, { id: 'another' }, { documentId: 'other' }, { origin: 'https://other.example' }]) {
    assert.ok((await t.select(s))?.error || t.opened.length === 0);
  }
  assert.equal(t.opened.length, 0);
  await Promise.all([t.select(), t.select()]);
  assert.deepEqual(t.opened, [[9, url]]);
  assert.doesNotMatch(JSON.stringify([...t.memory]), /secret|cookies|https:\/\/example.org/);
  assert.ok((await t.select()).error);
});

test('claim survives worker restart but is restricted to one tab and one Lulia Create request', async () => {
  const t = setup();
  await t.click();
  await t.select();
  t.restart();
  for (const s of [{ tab: { id: 22 } }, { frameId: 1 }, { origin: 'https://bad.example' },
    { url: url.replace('/create', '/grades') }, { url: url.replace('lulialessonlab.com', 'other.example') }]) {
    assert.equal(await t.claim(s), null);
  }
  assert.equal(await t.claim({}, { ...claim, id: id.replace(/^a/, 'b') }), null);
  assert.equal(await t.claim({}, { ...claim, type: scoreData.SCORE_TABLE_CLAIM }), null);
  const results = await Promise.all([t.claim({ url: scoreData.LULIA_ORIGIN + '/create' }), t.claim()]);
  assert.deepEqual(results.filter(Boolean), [video]);
  assert.equal(await t.claim(), null);
  assert.equal(t.memory.size, 0);
});

test('navigation failure, tab closure and expiry leave no usable selection', async () => {
  for (const scenario of ['failed', 'closed', 'expired', 'stale']) {
    const t = setup();
    await t.click();
    if (scenario === 'failed') t.chrome.tabs.update = async () => { throw Error('closed'); };
    if (scenario === 'stale') t.expire();
    const result = await t.select();
    if (scenario === 'failed' || scenario === 'stale') assert.ok(result.error);
    if (scenario === 'closed') t.listeners.remove(9);
    if (scenario === 'expired') t.expire();
    assert.equal(await t.claim(), null);
    assert.equal(t.memory.has('video-transfer:9'), false);
  }
});

test('score fallback uses the original document, without opening any video transfer', async () => {
  const t = setup();
  await t.click();
  await t.select({}, { type: 'reader-video-scores' });
  assert.equal(t.scripts.at(-1).files[0], 'score-table.js');
  assert.equal(t.scripts.at(-1).target.documentIds[0], 'doc');
  assert.ok((await t.select()).error);
  assert.equal(t.opened.length, 0);
});

test('instructional handoffs are tab-bound, one-use, and never redeem as videos', async () => {
  const t = setup();
  const input = {kind:'article',action:'comprehension',title:'Clouds',attribution:'Earth',blocks:[{id:1,text:'A cloud.'}]};
  await t.click();
  await t.select({}, {type:'reader-source-select',selection:input});
  const dest = url.replace('reader-video','reader-source');
  assert.deepEqual(t.opened, [[9,dest]]);
  t.restart();
  const data = {type:sourceData.READER_SOURCE_CLAIM,id};
  assert.equal(await t.claim({url:dest,tab:{id:10}},data),null);
  assert.equal(await t.claim({},claim),null);
  assert.deepEqual(await t.claim({url:dest},data),input);
  assert.equal(await t.claim({url:dest},data),null);
});

test('expired instructional text is purged on wake and subsequent toolbar clicks without a claim', async () => {
  for (const event of ['wake','click']) {
    const t = setup();
    await t.click();
    const input = {kind:'article',action:'worksheet', title:'Rain',attribution:'Science', blocks:[{id:1,text:'Expiring text'}]};
    await t.select({}, {type:'reader-source-select', selection:input});
    t.memory.set('unrelated', {expires:1});
    t.memory.set('video-transfer:4', {expires:2000000});
    t.expire();
    if (event === 'wake') t.restart();
    else await t.click();
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(t.memory.has('video-transfer:9'), false, event);
    assert.ok(t.memory.has('unrelated'));
    assert.ok(t.memory.has('video-transfer:4'));
  }
});

test('score recognition has a document grant before startup and revokes it on failure', async () => {
  for (const result of ['no-score-table', 'throw']) {
    const t = setup();
    await t.click();
    let grant;
    t.chrome.scripting.executeScript = async () => {
      grant = t.memory.get('score-table-picker:7');
      if (result === 'throw') throw Error();
      return [{ result, documentId:'doc' }];
    };
    assert.ok((await t.select({}, {type:'reader-video-scores', action:'support'})).error);
    assert.equal(grant?.documentId, 'doc');
    assert.equal(grant.action, 'support');
    assert.equal(t.memory.has('score-table-picker:7'), false);
  }
});

test('vendor-only tabs cannot open a generic score tool via a stale message', async () => {
  const t = setup();
  const origin = 'https://nextgensms.optionc.com';
  await t.listeners.click({ id:7, url:origin + '/view-myclass' });
  assert.ok((await t.select({origin}, {type:'reader-video-scores'})).error);
  assert.equal(t.scripts.length, 1);
});
