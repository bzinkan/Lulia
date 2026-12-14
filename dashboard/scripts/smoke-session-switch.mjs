// Run against a compiled loopback dashboard with Playwright Core and Chrome.
// SMOKE_API_ORIGIN is the build's inlined API origin. It is only a request
// matching rule: even a production build must never connect to that service.
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';

const { chromium } = createRequire(import.meta.url)('playwright-core');
const site = new URL(process.env.SMOKE_DASHBOARD_URL || 'http://localhost:19886');
const local = hostname => ['localhost', '127.0.0.1', '[::1]'].includes(hostname);
assert.ok(local(site.hostname) && ['http:', 'https:'].includes(site.protocol));
const api = process.env.SMOKE_API_ORIGIN ? new URL(process.env.SMOKE_API_ORIGIN).origin : null;
const browser = await chromium.launch({
  headless: true,
  executablePath: process.env.CHROME_BINARY || undefined,
  // Keep browser Back caching available when Chrome considers the page eligible.
  ignoreDefaultArgs: ['--disable-back-forward-cache'],
  args: ['--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1'],
});
try {
  const context = await browser.newContext({ serviceWorkers: 'block' });
  context.setDefaultTimeout(30000);
  // A local development server may have to compile each route on first use.
  context.setDefaultNavigationTimeout(Number(process.env.SMOKE_NAVIGATION_TIMEOUT_MS || 120000));
  const errors = [];
  let teacher = 'Alice';
  let logoutCount = 0;
  let release;
  const completed = new Promise(resolve => { release = resolve; });
  context.on('page', page => page.on('pageerror', e => errors.push(e.message)));
  await context.route('**/*', async route => {
    const request = route.request();
    const url = new URL(request.url());
    if (!url.pathname.startsWith('/api/v1/')) {
      return url.origin === site.origin ? route.continue() : route.abort();
    }
    if (api ? url.origin !== api : !local(url.hostname)) {
      errors.push('Unexpected API origin');
      return route.abort();
    }
    const path = url.pathname.slice('/api/v1'.length);
    const headers = {
      'access-control-allow-origin': site.origin, 'access-control-allow-credentials': 'true',
      'access-control-allow-methods': 'GET,POST,OPTIONS', 'access-control-expose-headers': 'x-lulia-csrf',
      'access-control-allow-headers': 'content-type,x-lulia-client,x-lulia-csrf',
    };
    if (request.method() === 'OPTIONS') return route.fulfill({ status: 204, headers });
    const sent = request.headers();
    if (sent.authorization || sent['x-admin-token'] || sent['x-lulia-client'] !== 'dashboard') errors.push('unexpected credentials');
    if (path === '/auth/login') teacher = 'Blair';
    if (teacher) headers['x-lulia-csrf'] = teacher + '-binding';
    const reply = (json, status = 200) => route.fulfill({ headers, status, json });
    if (path === '/auth/providers') return reply({ password: true, google: false });
    if (path === '/config') return reply({ product_mode: 'launch' });
    if (!teacher) {
      if (path.startsWith('/billing/')) errors.push('Billing request after logout');
      return reply({ detail: 'session_ended' }, 401);
    }
    if (path === '/auth/me' || path === '/auth/login') {
      return reply({ teacher_id: teacher, name: teacher, tier: teacher === 'Alice' ? 'premium' : 'free', onboarding_complete: true });
    }
    if (sent['x-lulia-csrf'] !== headers['x-lulia-csrf']) return reply({ detail: 'session_mismatch' }, 403);
    if (path === '/auth/logout') {
      teacher = null;
      logoutCount++;
      return route.fulfill({ headers, status: 204 });
    }
    if (path === '/classes/') return reply({ classes: [] });
    if (path === '/billing/me') return reply(teacher === 'Alice'
      ? { tier: 'premium', credits_remaining: 731, has_subscription: true, has_billing_account: true }
      : { tier: 'free', credits_remaining: 24, has_subscription: false, has_billing_account: false });
    if (path === '/billing/credit-packs') return reply({ packs: [] });
    if (path === '/billing/usage') return reply({ usage: [] });
    if (path === '/billing/portal') {
      await completed;
      return reply({ portal_url: site.origin + '/stale-portal' }).catch(() => {});
    }
    return reply({});
  });
  const tab = await context.newPage();
  const second = await context.newPage();
  const open = (page, path) => page.goto(new URL(path, site).href, { waitUntil: 'domcontentloaded' });
  const signedOut = async page => {
    await page.locator('input[type=email]').waitFor({ timeout: 60000 });
    assert.equal(new URL(page.url()).pathname, '/login');
  };
  await open(tab, '/billing');
  await tab.getByText('731', { exact: true }).waitFor();
  await open(second, '/login');
  await second.locator('input[type=email]').fill('blair@example.test');
  await second.locator('input[type=password]').fill('fictional-password');
  const pending = tab.waitForRequest(request =>
    request.method() === 'POST' && new URL(request.url()).pathname === '/api/v1/billing/portal');
  await tab.getByRole('button', { name: 'Manage subscription' }).click();
  await pending;
  await second.getByRole('button', { name: 'Sign in', exact: true }).click();
  await Promise.all([signedOut(tab), second.waitForURL(url => url.pathname !== '/login', { waitUntil: 'commit' })]);
  release();
  assert.equal(new URL(tab.url()).pathname, '/login');
  assert.doesNotMatch(await tab.locator('body').innerText(), /Alice|731/);
  for (const page of [tab, second]) {
    await open(page, '/billing');
    await page.getByText('24', { exact: true }).waitFor();
    assert.doesNotMatch(await page.locator('body').innerText(), /Alice|731|Manage subscription/);
    assert.equal(await page.evaluate(() => Boolean(localStorage.getItem('lulia.auth.token') || localStorage.getItem('admin_token'))), false);
  }
  // Leave a loaded, protected entry in the history. Logout replaces only
  // the current entry, so Back must return to the earlier billing page.
  await open(second, '/billing?before-logout=1');
  await second.getByText('24', { exact: true }).waitFor();
  await second.getByRole('button', { name: 'Account menu for Blair' }).click();
  await second.getByRole('button', { name: 'Log out' }).click();
  await Promise.all([signedOut(tab), signedOut(second)]);
  await Promise.all([
    second.waitForURL(url => url.pathname === '/billing', { waitUntil: 'commit' }),
    second.waitForResponse(response => new URL(response.url()).pathname === '/api/v1/auth/me'
      && response.status() === 401 && response.request().method() === 'GET'),
    second.goBack({ waitUntil: 'commit' }),
  ]);
  await signedOut(second);
  assert.doesNotMatch(await second.locator('body').innerText(), /Alice|Blair|731|Available credits|Manage subscription/);
  assert.equal(logoutCount, 1);
  assert.deepEqual(errors, []);
  console.log('Two-tab login, billing switch, pending portal cancellation, logout and browser Back passed.');
} finally {
  await browser.close();
}
