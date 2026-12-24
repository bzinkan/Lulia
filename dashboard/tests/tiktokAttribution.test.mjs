import test from 'node:test';
import assert from 'node:assert/strict';
import config from '../next.config.js';
import { apiFetch, discardSession } from '../src/lib/api.js';
import { sampleCounter } from '../src/lib/sampleCounts.mjs';

const key = 'lulia.sample.tiktok';
const register = '/api/v1/auth/register';
const google = '/api/v1/auth/google/exchange';

function browser(t) {
  const events = [];
  const store = {
    getItem(k) { return this[k] ?? null; },
    setItem(k, v) { this[k] = v; },
    removeItem(k) { delete this[k]; },
  };
  const state = { response: {}, binding: true, status: 200 };
  globalThis.window = { sessionStorage: store, localStorage: { ...store }, location: { search: '' } };
  globalThis.document = { referrer: '' };
  t.after(() => {
    discardSession();
    delete globalThis.window;
    delete globalThis.document;
    delete navigator.globalPrivacyControl;
    delete navigator.doNotTrack;
  });
  t.mock.method(globalThis, 'fetch', async (url, options) => {
    if (url === '/sample-events') {
      events.push(options);
      return new Response(null, { status: 204 });
    }
    return Response.json(state.response, { status: state.status,
      headers: state.binding ? { 'X-Lulia-CSRF': 'test' } : {} });
  });
  return { state, store, events, names: () => events.map(e => e.headers['X-Lulia-Sample']) };
}

test('only a TikTok source or actual TikTok HTTPS host counts, once per active tab visit', async t => {
  const { events, names, store } = browser(t);
  const { recordLanding } = await import('../src/lib/sampleEvents.mjs?host');
  for (const value of ['', 'invalid', 'https://nottiktok.com/', 'https://tiktok.com.example.org/',
    'https://tiktok.com@example.org/', 'http://www.tiktok.com/']) {
    document.referrer = value;
    recordLanding();
    assert.equal(store[key], undefined);
  }
  document.referrer = 'https://www.tiktok.com/private?secret=value';
  window.location.search = '?utm_source=other';
  recordLanding();
  assert.equal(store[key], undefined);
  window.location.search = '';
  recordLanding();
  const first = store[key];
  assert.match(first, /^\d{13}$/);
  const reload = await import('../src/lib/sampleEvents.mjs?reload');
  reload.recordLanding();
  assert.equal(store[key], first);
  assert.deepEqual(names(), ['visit', 'tiktok_visit', 'visit']);
  for (const item of events) {
    assert.equal(item.credentials, 'omit');
    assert.equal(item.referrerPolicy, 'no-referrer');
    assert.equal(item.body, undefined);
    assert.deepEqual(Object.keys(item.headers), ['X-Lulia-Sample']);
    assert.ok(!JSON.stringify(item).includes('secret'));
  }
});

test('the short address marks the public home page and only a verified new account converts', async t => {
  const { state, store, names } = browser(t);
  const route = (await config.redirects()).find(r => r.source === '/tiktok');
  assert.equal(route.destination, '/?utm_source=tiktok');
  window.location.search = route.destination.slice(1);
  const { recordLanding } = await import('../src/lib/sampleEvents.mjs');
  recordLanding();
  assert.deepEqual(names(), ['visit', 'tiktok_visit']);
  const arrival = store[key];
  state.response = { new_teacher: true };
  state.binding = false;
  await assert.rejects(apiFetch(register, { method: 'POST' }), /verify/);
  state.binding = true;
  state.status = 409;
  await assert.rejects(apiFetch(register, { method: 'POST' }), /409/);
  state.status = 200;
  assert.equal(store[key], arrival);
  for (const [path, flag, time] of [
    [google, undefined, arrival], [register, false, arrival], [google, 'true', arrival],
    ['/api/v1/auth/login', true, arrival], [google, true, String(Date.now() - 1_800_001)],
    [register, true, String(Date.now() + 60_000)], [register, true, 'invalid'],
  ]) {
    store.setItem(key, time);
    state.response = { new_teacher: flag };
    await apiFetch(path, { method: 'POST' });
    assert.equal(store[key], undefined);
  }
  assert.deepEqual(names(), ['visit', 'tiktok_visit']);
  state.response = { new_teacher: true };
  await apiFetch(register, { method: 'POST' }); // No arrival.
  assert.deepEqual(names(), ['visit', 'tiktok_visit']);
  store.setItem(key, arrival);
  await apiFetch(google, { method: 'POST' });
  assert.equal(store[key], undefined);
  assert.deepEqual(names(), ['visit', 'tiktok_visit', 'tiktok_signup']);
});

test('privacy signals and blocked storage suppress TikTok counts without breaking registration', async t => {
  const { names, state, store } = browser(t);
  const { recordLanding, recordNewTeacher } = await import('../src/lib/sampleEvents.mjs?privacy');
  window.location.search = '?utm_source=tiktok';
  for (const flag of ['globalPrivacyControl', 'doNotTrack']) {
    navigator[flag] = flag === 'doNotTrack' ? '1' : true;
    recordLanding();
    assert.equal(store[key], undefined);
    store.setItem(key, String(Date.now()));
    recordNewTeacher();
    assert.deepEqual(names(), []);
    delete navigator[flag];
  }
  Object.defineProperty(window, 'sessionStorage', { get() { throw Error('private'); } });
  recordLanding();
  state.response = { new_teacher: true };
  await apiFetch(register, { method: 'POST' });
  assert.deepEqual(names(), ['visit']);
});

test('Next.js passes a stream even on an empty POST with a zero content length', () => {
  const counts = sampleCounter();
  const request = new Request('https://example.test/sample-events', {
    method: 'POST', body: new Uint8Array(0),
    headers: { 'sec-fetch-site': 'same-origin', 'x-lulia-sample': 'tiktok_visit', 'content-length': '0' },
  });
  assert.ok(request.body);
  assert.ok(counts.count(request));
  request.headers.delete('content-length');
  assert.equal(counts.count(request), false);
  request.headers.set('content-length', '4');
  assert.equal(counts.count(request), false);
  request.headers.set('content-length', '0');
  request.headers.set('transfer-encoding', 'chunked');
  assert.equal(counts.count(request), false);
  assert.equal(request.bodyUsed, false);
  assert.deepEqual(counts.flush(), { tiktok_visit: 1 });
});

test('the aggregate accepts only fixed, same-origin, bodyless events', () => {
  const counts = sampleCounter();
  for (const name of ['tiktok_visit', 'tiktok_signup', 'tiktok_signup.person', 'tiktok_signup?token']) {
    const req = (site, body) => new Request('https://example.test/sample-events', {
      method: 'POST', headers: { 'sec-fetch-site': site, 'x-lulia-sample': name }, body,
    });
    counts.count(req('same-origin'));
    for (const optOut of ['dnt', 'sec-gpc']) {
      const blocked = req('same-origin');
      blocked.headers.set(optOut, '1');
      assert.equal(counts.count(blocked), false);
    }
    assert.equal(counts.count(req('cross-site')), false);
    assert.equal(counts.count(req('same-origin', 'body')), false);
  }
  assert.deepEqual(counts.flush(), { tiktok_visit: 1, tiktok_signup: 1 });
});
