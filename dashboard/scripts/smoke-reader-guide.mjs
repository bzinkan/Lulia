// Pass a loopback production dashboard URL, then optionally unpacked Reader 1.7 and 1.6 folders.
// Set READER_TEST_MENU=on for the navigation rollout build. All site traffic stays local.
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { resolve } from 'node:path';
import { LULIA_ORIGIN, READER_STORE_ID, READER_STORE_URL } from '../src/lib/scoreTableImport.mjs';
import { checkDemos } from './reader-demo-checks.mjs';

const { chromium } = createRequire(import.meta.url)('playwright');
const base = new URL(process.argv[2]);
assert.ok(['localhost', '127.0.0.1'].includes(base.hostname));
const menu = process.env.READER_TEST_MENU === 'on';
const path = '/chrome-extension';
const ready = 'Reader is ready in this Chrome profile.';
const unknown = 'We couldn’t confirm Reader is connected.';
const browser = await chromium.launchPersistentContext('', {
  executablePath: process.env.CHROME_BINARY || undefined, headless: true,
  ignoreDefaultArgs: ['--disable-extensions'],
  args: ['--enable-unsafe-extension-debugging', '--disable-background-networking',
    '--no-proxy-server', '--host-resolver-rules=MAP * ~NOTFOUND'],
});
const cdp = await browser.browser().newBrowserCDPSession();
const failures = [];

async function fixture({ touch = false, studio = false, empty = false, mode = 'public', id, guest = false } = {}) {
  const context = await browser.browser().newContext({
    viewport: touch ? { width: 375, height: 812 } : { width: 1366, height: 800 },
    ...(touch ? { hasTouch: true, isMobile: true, userAgent: 'Mozilla/5.0 (Linux; Android 14) Chrome/130 Mobile' } : {}),
  });
  // Unpacked extensions run in the default profile. Isolate every other case.
  const profile = id ? browser : context;
  const page = await profile.newPage();
  page.setDefaultTimeout(25000);
  page.on('pageerror', err => failures.push(err.message));
  const api = [];
  const teacher = { teacher_id: 'example', name: 'Sample Teacher', onboarding_complete: true,
    workspace_environment: studio ? 'high_school' : 'classroom', create_video_enabled: mode === 'public' };
  const classes = empty ? [] : ['first', 'second'].map(class_id => ({
    class_id, name: 'Science ' + class_id, period: class_id, subject: 'Science', grade_level: '9', course_id: 'sample', course_name: 'Biology',
  }));
  await page.route('**/*', async route => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.pathname.startsWith('/api/v1/')) {
      const headers = { 'access-control-allow-origin': LULIA_ORIGIN, 'access-control-allow-credentials': 'true',
        'access-control-allow-methods': 'GET,POST,OPTIONS', 'access-control-allow-headers': 'content-type,x-lulia-client,x-lulia-csrf',
        'access-control-expose-headers': 'x-lulia-csrf', 'x-lulia-csrf': 'fixture' };
      if (request.method() === 'OPTIONS') return route.fulfill({ status: 204, headers });
      api.push(request.method() + ' ' + url.pathname);
      if (url.pathname === '/api/v1/auth/login') guest = false;
      const fixtures = {
        '/api/v1/auth/me': teacher,
        '/api/v1/auth/providers': { password: true, google: false },
        '/api/v1/classes/': { classes },
        '/api/v1/product-feedback': {
          kinds: [{ id: 'question', label: 'A question' }],
          areas: [{ id: 'grades', label: 'Grades and the gradebook' }],
          max_message: 2000, left_today: 10, items: [],
        },
        '/api/v1/bookmark/sites': { sites: { hmh: true, ixl: true, optionc: true } },
        '/api/v1/textbook/classes/second': { lessons: [], pacing: { lessons: 0, matched: 0 } },
        '/api/v1/textbook/classes/second/matches': { hmh: [], lessons: [] },
        '/api/v1/config': { product_mode: 'launch', reader_score_table_mode: mode,
          reader_sources_mode: mode, reader_grade_support: true, reader_grade_fill: true },
      };
      return route.fulfill({ headers, status: guest && url.pathname.endsWith('/auth/me') ? 401 : 200,
        json: fixtures[url.pathname] || {} });
    }
    if (url.origin !== LULIA_ORIGIN) return route.abort();
    const response = await route.fetch({ url: base.origin + url.pathname + url.search, maxRedirects: 0 });
    return route.fulfill({ response });
  });
  await page.addInitScript(({ empty, id, store }) => {
    if (!empty && !localStorage.lulia_active_class_id) localStorage.lulia_active_class_id = 'second';
    window.copies = [];
    Object.defineProperty(navigator, 'clipboard', { value: {
      writeText: async text => { if (window.denied) throw Error(); window.copies.push(text); },
    } });
    // Only substitute the unpacked build's ID. Chrome still checks the real sender and response.
    if (id) {
      const runtime = window.chrome.runtime;
      const send = runtime.sendMessage.bind(runtime);
      runtime.sendMessage = (to, ...args) => send(to === store ? id : to, ...args);
    }
  }, { empty, id, store: READER_STORE_ID });
  const close = async () => {
    // Abandon only pending prefetch requests as this page closes.
    await page.unrouteAll({ behavior: 'ignoreErrors' });
    await page.close();
    await context.close();
  };
  return { page, api, close };
}

async function checkMenu(page) {
  await page.getByRole('button', { name: /Account menu for/ }).click();
  await page.getByRole('navigation', { name: 'Account' }).waitFor();
  const entry = page.getByRole('link', { name: 'Chrome Extension', exact: true });
  assert.equal(await entry.count(), Number(menu));
  if (menu) assert.equal(await entry.getAttribute('href'), path);
  await page.keyboard.press('Escape');
}

async function checkReaderSetup() {
  const { page, api, close } = await fixture();
  // An existing bookmark, a previous handoff or a supported class must not
  // replace the normal Reader instructions or start the optional setup.
  await page.addInitScript(() => {
    localStorage.setItem('lulia.bookmark', '1');
    localStorage.setItem('lulia.bookmark.version', '6');
    for (const job of ['ixl', 'hmh', 'optionc-import', 'optionc-fill']) {
      localStorage.setItem('lulia.reader.lastMethod.' + job, 'bookmark');
    }
  });
  await page.goto(LULIA_ORIGIN + '/settings');
  const card = page.getByRole('region', { name: 'Lulia Reader', exact: true });
  const fallback = card.getByRole('button', { name: /install extensions at your school/ });
  await fallback.waitFor();
  assert.equal(await fallback.getAttribute('aria-expanded'), 'false');
  assert.equal(await card.getByRole('link', { name: /Check setup/ }).getAttribute('href'), path);
  assert.equal(await card.getByRole('link', { name: /six demos/ }).getAttribute('href'), path + '#try-reader');
  assert.doesNotMatch(await card.innerText(), /bookmark|not set up/i);
  assert.equal(api.some(call => call.endsWith('/bookmark/sites')), false);
  const drag = page.getByTitle('Drag me onto your bookmarks bar');
  assert.equal(await drag.count(), 0);
  if (process.env.READER_SCREENSHOTS) await card.screenshot({ path: resolve(process.env.READER_SCREENSHOTS, 'settings-reader.png') });
  await fallback.press('Enter');
  await drag.waitFor();
  await card.getByText('A newer one is ready').waitFor();
  await page.waitForFunction(() => document.querySelector('#bookmark a[draggable="true"]')?.getAttribute('href')?.startsWith('javascript:'));
  assert.ok(api.some(call => call.endsWith('/bookmark/sites')));
  await card.getByRole('button', { name: 'Copy it instead' }).click();
  assert.ok(await page.evaluate(() => window.copies[0]?.startsWith('javascript:')));
  await fallback.click();
  assert.equal(await drag.count(), 0);
  assert.equal(await page.evaluate(() => localStorage.getItem('lulia.bookmark.version')), '6');
  await card.getByRole('link', { name: /Check setup/ }).click();
  await page.getByText(unknown).waitFor();
  const school = page.getByText('My school manages Chrome.', { exact: false });
  await school.click();
  await page.getByRole('link', { name: 'Lulia bookmark', exact: true }).click();
  await page.waitForURL(LULIA_ORIGIN + '/settings#bookmark');
  await drag.waitFor();
  assert.equal(await fallback.getAttribute('aria-expanded'), 'true');
  await page.reload();
  await drag.waitFor();
  await card.getByRole('button', { name: 'Done', exact: true }).click();
  await card.getByText('Up to date on this computer').waitFor();
  for (const route of ['/grades/ixl', '/grades/optionc', '/curriculum/hmh']) {
    await page.goto(LULIA_ORIGIN + route);
    const setup = page.getByRole('link', { name: /Lulia Reader setup/ });
    await setup.waitFor();
    assert.equal(await setup.getAttribute('href'), path);
    assert.equal(await setup.getAttribute('target'), '_blank');
    assert.doesNotMatch(await page.locator('body').innerText(), /bookmark|🟧/i, route);
    await page.getByText('School blocks extensions?', { exact: true }).click();
    const alternative = page.getByRole('link', { name: 'Lulia bookmark in Settings' });
    assert.equal(await alternative.getAttribute('href'), '/settings#bookmark');
    assert.equal(await alternative.getAttribute('target'), '_blank');
  }
  await close();
  console.log('Reader-first Settings, imports, hidden bookmark, legacy links and copy passed');
}

async function guide(touch) {
  const { page, api, close } = await fixture({ touch, studio: touch });
  await page.goto(LULIA_ORIGIN + '/library');
  if (touch) await page.getByRole('button', { name: 'Open navigation' }).tap();
  await page.getByRole('link', { name: 'Library', exact: true }).first().waitFor();
  await checkMenu(page);
  if (menu) {
    const entry = page.locator('aside a[href="/library"] + a');
    assert.equal(await entry.getAttribute('href'), path);
    await entry.click();
  } else await page.goto(LULIA_ORIGIN + path);
  await page.getByText(unknown).waitFor();
  await checkMenu(page);
  const back = page.getByRole('link', { name: /^Back to/ });
  assert.equal(await back.getAttribute('href'), touch ? '/studio' : '/dashboard');
  const install = page.getByRole('link', { name: 'Add to Chrome' });
  const copy = page.getByRole('button', { name: 'Copy link for desktop Chrome' });
  await (touch ? copy : install).waitFor();
  await page.evaluate(() => document.fonts.ready);
  if (process.env.READER_SCREENSHOTS) await page.screenshot({
    path: resolve(process.env.READER_SCREENSHOTS, touch ? 'guide-mobile.png' : 'guide.png'), fullPage: true,
  });
  const traffic = api.length;
  await checkDemos(page, touch);
  assert.deepEqual(api.slice(traffic), []);
  assert.deepEqual(await page.evaluate(() => window.copies), []);
  if (touch) {
    await copy.tap();
    assert.deepEqual(await page.evaluate(() => window.copies), [READER_STORE_URL]);
  } else {
    assert.equal(await install.getAttribute('href'), READER_STORE_URL);
    assert.equal(await install.getAttribute('target'), '_blank');
    await page.getByText('My school manages Chrome.', { exact: false }).click();
    const it = page.getByRole('button', { name: 'Copy request for IT' });
    await it.click();
    assert.ok(await page.evaluate(url => window.copies[0].endsWith(url), READER_STORE_URL));
    await page.evaluate(() => { window.denied = true; });
    await it.click();
    await page.getByRole('textbox', { name: 'Select and copy this text' }).waitFor();
    await page.getByRole('button', { name: 'Import grades', exact: true }).click();
    const title = await page.locator('#reader-practice h3').innerText();
    await page.evaluate(() => {
      window.pending = [];
      window.chrome.runtime = { sendMessage: (id, msg, reply) => window.pending.push({ id, msg, reply }) };
      document.dispatchEvent(new Event('visibilitychange'));
    });
    await page.waitForFunction(() => window.pending.length === 1);
    await page.evaluate(() => window.dispatchEvent(new Event('focus')));
    await page.waitForFunction(() => window.pending.length === 2);
    assert.deepEqual(await page.evaluate(() => window.pending.map(({ id, msg }) => [id, msg])),
      Array(2).fill([READER_STORE_ID, { type: 'reader-ready' }]));
    await page.evaluate(() => window.pending[1].reply(true));
    await page.getByText(ready).waitFor();
    await page.evaluate(() => window.pending[0].reply(false));
    assert.equal(await install.count(), 0);
    assert.equal(await page.locator('#reader-practice h3').innerText(), title);
    await page.getByRole('button', { name: 'Check again' }).click();
    await page.getByText('Checking for Reader…').waitFor();
    await page.getByText(unknown).waitFor();
    await page.evaluate(() => window.pending.at(-1).reply(true));
    await install.waitFor();
  }
  await back.click();
  await page.waitForURL(LULIA_ORIGIN + (touch ? '/studio' : '/dashboard'));
  assert.equal(await page.evaluate(() => localStorage.lulia_active_class_id), 'second');
  await close();
  console.log(touch ? 'Touch, Studio and all demos passed' : 'Keyboard, class, setup, status and all demos passed');
}

try {
  await checkReaderSetup();
  await guide(false);
  await guide(true);
  for (const mode of ['pilot', 'off']) {
    const { page, close } = await fixture({ mode, empty: true, studio: mode === 'off' });
    await page.goto(LULIA_ORIGIN + path);
    await page.getByText(/Video creation is currently unavailable/).waitFor();
    await checkMenu(page);
    assert.equal(await page.locator('a[href*="chromewebstore"]').count(), 0);
    assert.equal(await page.getByRole('link', { name: /^Back to/ }).getAttribute('href'), mode === 'off' ? '/studio' : '/environments');
    await close();
  }
  const guest = await fixture({ guest: true });
  await guest.page.goto(LULIA_ORIGIN + path);
  await guest.page.waitForURL(/\/login/);
  await guest.page.locator('input[type=email]').fill('guide@example.org');
  await guest.page.locator('input[type=password]').fill('fictional example');
  await guest.page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await guest.page.waitForURL(LULIA_ORIGIN + path);
  await guest.page.getByText(unknown).waitFor();
  await guest.close();
  for (const [index, folder] of process.argv.slice(3).entries()) {
    const { id } = await cdp.send('Extensions.loadUnpacked', { path: resolve(folder) });
    const { page, close } = await fixture({ id });
    await page.goto(LULIA_ORIGIN + path);
    await page.getByText(index === 0 ? ready : unknown).waitFor();
    if (index === 0) {
      // Load another document first. An in-app URL change alone can leave
      // Chrome identifying the sender as the previous page.
      async function follow(entry, from) {
        await entry.click();
        await page.getByText(ready, { exact: true }).waitFor();
        assert.equal(new URL(await page.evaluate(() => performance.getEntriesByType('navigation')[0].name)).pathname,
          path, 'Reader guide must open its own document from ' + from);
        console.log('Reader ready from ' + from);
      }
      if (menu) {
        await page.goto(LULIA_ORIGIN + '/library');
        await follow(page.getByRole('link', { name: 'Chrome Extension', exact: true }), 'sidebar');
        await page.goto(LULIA_ORIGIN + '/environments');
        await page.getByRole('button', { name: /Account menu for/ }).click();
        await follow(page.getByRole('link', { name: 'Chrome Extension', exact: true }), 'account menu');
      }
      for (const name of ['Check setup or install Reader', 'Try the six demos']) {
        await page.goto(LULIA_ORIGIN + '/settings');
        await follow(page.getByRole('link', { name, exact: true }), name);
      }
    }
    await cdp.send('Extensions.uninstall', { id });
    await page.getByRole('button', { name: 'Check again' }).click();
    await page.getByText(unknown).waitFor();
    await close();
  }
  assert.deepEqual(failures, []);
  console.log('Account menus, release gates, signed-out redirect and supplied Reader packages passed');
} finally {
  await browser.close();
}
