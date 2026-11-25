// Runs against a fresh headless Chrome profile and two local fixture origins.
// Requires Playwright, and Chrome with Extensions.triggerAction. No real accounts or browser profiles are used.
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
const { chromium } = require('playwright');
const bridge = await readFile(new URL('../../dashboard/src/lib/browserBridge.mjs', import.meta.url));
const fixture = await readFile(new URL('../fixtures/ixl-score-grid.html', import.meta.url));
const extensionPath = fileURLToPath(new URL('..', import.meta.url));
const EXT = 'amkphjjhladbnifgbibnckafibhohaln';
const source = 'Fractions with unlike denominators can be compared on a common number line.';
const http = createServer((req, res) => {
  const url = new URL(req.url,'http://localhost');
  if (url.pathname === '/bridge.mjs') {res.setHeader('Content-Type','text/javascript'); return res.end(bridge);}
  res.setHeader('Content-Type','text/html; charset=utf-8');
  if (url.pathname === '/dashboard') return res.end('<main><h1>Local class</h1></main>');
  if (url.pathname === '/ixl-score-grid.html') return res.end(fixture);
  if (url.pathname === '/course/view.php') return res.end('<main><h1>Course materials</h1><form role="search" method="GET" action="/search"><input name="q" type="search"></form></main>');
  if (url.pathname === '/search') return res.end('<main><h1>Results</h1><a href="/mod/page/view.php?id=13">Comparing fractions</a></main>');
  if (url.pathname === '/mod/page/view.php') return res.end('<main><h1>Comparing fractions</h1><article><p>'+source+'</p></article></main>');
  return res.end('<main>Unknown page</main>');
});
await new Promise(resolve => http.listen(0,'127.0.0.1',resolve));
let context;
try {
  context = await chromium.launchPersistentContext('', {
    headless:true,
    executablePath:process.env.CHROME_BINARY || undefined,
    ignoreDefaultArgs:['--disable-extensions'],
    args:['--enable-unsafe-extension-debugging','--disable-background-networking'],
  });
  const cdp = await context.browser().newBrowserCDPSession();
  const {id} = await cdp.send('Extensions.loadUnpacked',{path:extensionPath});
  assert.equal(id, EXT);
  const port = http.address().port;
  const localApp = 'http://localhost:'+port+'/dashboard';
  async function dashboard(classId, suppliedPage, teacherId = 'teacher-1') {
    const page = suppliedPage || await context.newPage();
    await page.goto(localApp);
    await page.evaluate(async ({classId,id,teacherId}) => {
      window.received = [];
      const {connectBrowserBridge} = await import('/bridge.mjs');
      window.bridge = connectBrowserBridge({
        extensionIds:[id],teacherId,classId,className:classId,
        onReady:ready => {window.ready=ready;},
        onCommand:text => {window.received.push(text); window.bridge.publish({taskId:'task-1',status:'Finding resource',messages:[{role:'user',text}]});},
        onResource:resource => window.received.push(resource),
      });
    },{classId,id,teacherId});
    await page.waitForFunction(() => window.ready === true);
    return page;
  }
  const first = await dashboard('Room 12'), other = await dashboard('Room 14');
  const course = await context.newPage();
  const courseUrl = process.env.MOODLE_COURSE_URL || 'http://127.0.0.1:'+port+'/course/view.php?id=2';
  if (process.env.MOODLE_COURSE_URL) {
    const address = new URL(courseUrl);
    assert.equal(address.hostname, '127.0.0.1', 'Use an isolated loopback Moodle course with fictional data');
    await course.goto(address.origin+'/login/index.php');
    await course.locator('#username').fill('pilotteacher');
    await course.locator('#password').fill(process.env.MOODLE_TEST_PASSWORD || '');
    await course.locator('#loginbtn').click();
  }
  await course.goto(courseUrl);
  const {targetInfos} = await cdp.send('Target.getTargets',{filter:[{type:'tab'}]});
  const courseTab = targetInfos.find(target => target.url === course.url());
  assert.ok(courseTab, 'Chrome exposes the teaching course as a tab target');
  await cdp.send('Extensions.triggerAction',{id,targetId:courseTab.targetId});
  // Headless Chrome exposes the native side panel UI inconsistently as a DevTools target.
  // Exercise its actual packaged HTML and message sender in a tab in the same browser window.
  const panel = await context.newPage();
  await panel.goto('chrome-extension://'+id+'/sidepanel.html');
  await panel.waitForFunction(() => document.querySelector('#class').options.length === 3);
  const otherWindowPage = context.waitForEvent('page');
  await panel.evaluate(url => chrome.windows.create({url,focused:false}).then(() => undefined),localApp);
  const separate = await dashboard('Room 99',await otherWindowPage,'teacher-2');
  const visibleToPanel = await panel.evaluate(async () => {
    const {id:windowId} = await chrome.windows.getCurrent();
    return (await chrome.runtime.sendMessage({type:'state',windowId})).choices.map(c => c.name);
  });
  assert.deepEqual(visibleToPanel.sort(),['Room 12','Room 14']);
  const classKey = await panel.locator('#class option').evaluateAll(options => options.find(o => o.textContent.includes('Room 12')).value);
  await panel.selectOption('#class',classKey);
  await panel.locator('#command').fill('Find a resource on comparing fractions.');
  await panel.locator('#ask button.primary').click();
  await first.waitForFunction(() => window.received.length === 1);
  await panel.waitForFunction(() => document.querySelector('#status').textContent === 'Finding resource');
  assert.deepEqual(await other.evaluate(() => received),[]);
  assert.deepEqual(await separate.evaluate(() => received),[]);
  assert.equal(await first.evaluate(() => bridge.search('comparing fractions')),true);
  await course.waitForURL(url => url.pathname === '/mod/page/view.php' && url.searchParams.has('id'));
  await panel.waitForFunction(() => document.querySelector('#excerpt').value.includes('common number line'));
  assert.equal(await first.evaluate(() => received.length),1);
  await panel.locator('#checked').check();
  await panel.locator('#share button').click();
  await first.waitForFunction(() => window.received.length === 2);
  const shared = await first.evaluate(() => received[1]);
  assert.deepEqual(shared,{title:'Comparing fractions',excerpt:source,host:'127.0.0.1'});
  assert.deepEqual(await other.evaluate(() => received),[]);
  // Both report panels are active on the same origin. Only the selected tab/class gets
  // the reading, including when both classes happen to display the same report provider.
  for (const [page, classId] of [[first,'Room 12'],[other,'Room 14']]) {
    await page.evaluate(async ({classId,id}) => {
      const {connectBrowserBridge} = await import('/bridge.mjs');
      window.reports = [];
      window.reportBridge = connectBrowserBridge({extensionIds:[id],teacherId:'teacher-1',classId,
        onReady:value => {window.reportReady=value;}, onReading:raw => window.reports.push(raw)});
    }, {classId,id});
    await page.waitForFunction(() => window.reportReady === true);
  }
  const fixtureHost = process.env.MOODLE_COURSE_URL ? 'localhost' : '127.0.0.1';
  await course.goto('http://'+fixtureHost+':'+port+'/ixl-score-grid.html');
  await cdp.send('Extensions.triggerAction',{id,targetId:courseTab.targetId});
  await panel.locator('#report').click();
  await first.waitForFunction(() => window.reports.length === 1);
  assert.equal(await first.evaluate(() => reports[0].provider),'ixl');
  assert.deepEqual(await other.evaluate(() => reports),[]);
  const data = await panel.evaluate(() => chrome.storage.session.get(null));
  assert.ok(!JSON.stringify(data).includes(source));
  assert.ok(!JSON.stringify(data).includes('Avery Brooks'));
  assert.ok(!Object.keys(data).some(key => key.startsWith('browser.report.')));
  // Deliberately overlap the two app registrations, as can happen during an auth
  // transition. The older connection must stay retired after its retry interval.
  await first.evaluate(async id => {
    const {connectBrowserBridge} = await import('/bridge.mjs');
    window.replacement = connectBrowserBridge({extensionIds:[id],teacherId:'new-teacher',
      classId:'Room 20',className:'Room 20',onReady:value => {window.newReady=value;}});
  },id);
  await first.waitForFunction(() => window.newReady && !window.ready && !window.reportReady);
  await panel.bringToFront();
  await panel.waitForFunction(() => document.querySelector('#conversation').hidden);
  await new Promise(resolve => setTimeout(resolve,5200));
  const allowed = await panel.locator('#class option').allTextContents();
  assert.ok(allowed.some(label => label.includes('Room 20')));
  assert.ok(!allowed.some(label => label.includes('Room 12')));
  await first.evaluate(() => window.replacement.close());
  assert.deepEqual(await separate.evaluate(() => received),[]);
  console.log('PASS: toolbar, side panel command, dashboard chat, resource search/navigation, reviewed passage, scoped delivery, two teachers/windows, identity replacement, reconnect suppression and storage checks');
  if (process.env.MOODLE_COURSE_URL) console.log('PASS: teacher sign-in, course resource discovery and verified passage on the live Moodle installation');
} finally {
  if (context) await context.close();
  await new Promise(resolve => http.close(resolve));
}
