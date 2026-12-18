import test from 'node:test';
import assert from 'node:assert/strict';
import {
  apiFetch, discardSession, hasSession, SESSION_SIGNAL,
} from '../src/lib/api.js';

const ME = '/api/v1/auth/me';
const LOGIN = '/api/v1/auth/login';
const CSRF = 'X-Lulia-CSRF';

function fakeStorage() {
  return {
    setItem(key, value) { this[key] = value; },
    removeItem(key) { delete this[key]; },
  };
}

function setup(t) {
  const localStorage = fakeStorage(), sessionStorage = fakeStorage();
  globalThis.window = { localStorage, sessionStorage };
  t.after(() => {
    discardSession();
    delete globalThis.window;
  });
  return { localStorage, sessionStorage };
}

test('rotating an account cancels old requests and clears credentials and account data', async t => {
  const { localStorage, sessionStorage } = setup(t);
  Object.assign(localStorage, {
    'lulia.auth.token': 'legacy', admin_token: 'legacy', lulia_active_class_id: 'class',
    'lulia.create.saved': 'draft', 'lulia.ixl.data': 'report', 'other-app': 'untouched',
  });
  sessionStorage.setItem('lulia.google.resume', 'old selection');
  sessionStorage.setItem('lulia.browser.signin', 'return');
  let finish, signal;
  const pending = new Promise(resolve => { finish = resolve; });
  t.mock.method(globalThis, 'fetch', async (url, options) => {
    assert.equal(options.credentials, 'include');
    assert.equal(options.cache, 'no-store');
    assert.equal(options.redirect, 'error');
    assert.equal(options.headers.get('Authorization'), null);
    assert.equal(options.headers.get('X-Admin-Token'), null);
    assert.equal(options.headers.get('X-Lulia-Client'), 'dashboard');
    if (url.endsWith(ME)) return Response.json({}, { headers: { [CSRF]: 'one' } });
    if (url.endsWith(LOGIN)) return Response.json({}, { headers: { [CSRF]: 'two' } });
    if (url.endsWith('/portal')) {
      signal = options.signal;
      assert.equal(options.headers.get(CSRF), 'one');
      return pending;
    }
    assert.equal(options.headers.get(CSRF), 'two');
    return Response.json({ tier: 'free' });
  });
  await apiFetch(ME);
  const portal = apiFetch('/api/v1/billing/portal', { method: 'POST' });
  await apiFetch(LOGIN, { method: 'POST' });
  assert.ok(signal.aborted);
  finish(Response.json({ portal_url: 'stale' }));
  await assert.rejects(portal, { name: 'AbortError' });
  assert.equal((await apiFetch('/api/v1/billing/me')).tier, 'free');
  for (const key of ['lulia.auth.token', 'admin_token', 'lulia_active_class_id', 'lulia.create.saved', 'lulia.ixl.data']) {
    assert.equal(localStorage[key], undefined);
  }
  assert.ok(localStorage[SESSION_SIGNAL]);
  assert.equal(localStorage['other-app'], 'untouched');
  assert.equal(sessionStorage['lulia.google.resume'], undefined);
  assert.equal(sessionStorage['lulia.browser.signin'], 'return');
  discardSession();
  assert.equal(sessionStorage['lulia.browser.signin'], undefined);
  assert.equal(hasSession(), false);
});

test('a missing binding cannot create a dashboard session', async t => {
  setup(t);
  t.mock.method(globalThis, 'fetch', async () => Response.json({ teacher_id: 'one' }));
  await assert.rejects(apiFetch(ME), /verify the dashboard session/);
  assert.equal(hasSession(), false);
});

test('only a recent anonymous sign-up time can carry into onboarding', async t => {
  const { sessionStorage } = setup(t);
  const key = 'lulia.sample.registration';
  const now = String(Date.now());
  t.mock.method(globalThis, 'fetch', async () => Response.json({}, { headers: { [CSRF]: 'test' } }));
  for (const path of ['/api/v1/auth/register', '/api/v1/auth/google/exchange']) {
    sessionStorage.setItem(key, now);
    await apiFetch(path, { method: 'POST' });
    assert.equal(sessionStorage[key], now);
    discardSession();
    assert.equal(sessionStorage[key], undefined);
    for (const invalid of ['free text', String(Date.now() + 60_000), String(Date.now() - 1_800_001)]) {
      sessionStorage.setItem(key, invalid);
      await apiFetch(path, { method: 'POST' });
      assert.equal(sessionStorage[key], undefined);
    }
  }
  sessionStorage.setItem(key, now);
  await apiFetch(LOGIN, { method: 'POST' });
  assert.equal(sessionStorage[key], undefined);
});

test('a different session on refresh hides the old page and redirects without adopting it', async t => {
  setup(t);
  let redirect;
  window.location = { pathname: '/billing', replace: path => { redirect = path; } };
  globalThis.document = { body: { hidden: false } };
  t.after(() => { delete globalThis.document; });
  let current = 'one';
  t.mock.method(globalThis, 'fetch', async () => Response.json({}, { headers: { [CSRF]: current } }));
  await apiFetch(ME);
  current = 'two';
  await assert.rejects(apiFetch(ME), { name: 'AbortError' });
  assert.equal(hasSession(), false);
  assert.equal(document.body.hidden, true);
  assert.equal(redirect, '/login');
});
