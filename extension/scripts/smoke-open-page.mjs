// The real-page view, end to end in a fresh headless Chrome: the unpacked extension, its side panel, the
// dashboard's own bridge and task code, and a made-up public teaching site on loopback. The planner is a
// small script, so no model or account is used. Requires Playwright and Chrome with Extensions.triggerAction.
//   node extension/scripts/smoke-open-page.mjs      (set CHROME_BINARY to choose the browser)
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';

const { chromium } = createRequire(import.meta.url)('playwright');
const lib = name => readFile(new URL('../../dashboard/src/lib/' + name + '.mjs', import.meta.url));
const modules = new Map(await Promise.all(['browserBridge','browserTask','generationProgress','siteWork','teacherSiteRequests']
  .map(async name => ['/' + name + '.mjs', await lib(name)])));
const extensionPath = fileURLToPath(new URL('..', import.meta.url));
const picture = 'data:image/svg+xml,%3Csvg xmlns=%22http://www.w3.org/2000/svg%22 width=%22240%22 height=%22140%22%3E%3Crect width=%22240%22 height=%22140%22 fill=%22%236ba08a%22/%3E%3C/svg%3E';
const shell = (title, body) => '<!DOCTYPE html><html lang="en"><head><title>' + title + '</title></head><body>' +
  '<header><a href="/catalog">Pond Lab lessons</a>' +
  '<form role="search" action="/search"><input type="search" name="q" aria-label="Search lessons"><button>Search</button></form>' +
  '<button id="signin">Sign in</button></header>' +
  '<nav><button id="subjects" aria-expanded="false">Subjects</button><div id="menu" hidden><a href="/subjects/life">Life science</a></div></nav>' +
  '<main>' + body + '</main>' +
  '<script>subjects.addEventListener("click",()=>{menu.hidden=!menu.hidden;subjects.setAttribute("aria-expanded",String(!menu.hidden));});</script>' +
  '</body></html>';
const pages = {
  // A picture and a long page: the kind of page the older rules stopped at for a review.
  '/catalog': shell('Science lessons', '<h1>Science lessons</h1><img src="' + picture + '" width="240" height="140" alt="A pond in summer">' +
    '<p>These classroom lessons explain how energy moves through an ecosystem. Students compare producers and consumers.</p>' +
    '<button id="favourite">Add to favorites</button> <a href="/files/pack.pdf">Download the lesson pack</a> ' +
    '<a href="https://elsewhere.example/moon">Moon phases with cookies</a> <a href="/students">My students</a>' +
    '<form method="post" action="/classes"><label>Class name <input name="title"></label><button>Create class</button></form>' +
    '<form action="https://search.example/find"><input type="search" name="q" aria-label="Search the web"></form>'),
  '/search': shell('Results for food webs', '<h1>Results</h1><p>Lessons that explain food webs for a science class.</p>' +
    '<ul><li><a href="/lessons/food-webs">Food webs: who eats whom</a></li><li><a href="/lessons/pond-life">Pond life up close</a></li></ul>' +
    '<button id="older">Show grade 6 only</button>' +
    '<script>older.addEventListener("click",()=>{history.pushState({},"","/search?q=food+webs&grade=6");document.querySelector("h1").textContent="Grade 6 results";});</script>'),
  '/lessons/food-webs': shell('Food webs: who eats whom', '<h1>Food webs: who eats whom</h1><article><p>Students trace how energy moves from pond plants to a heron and explain what happens when one animal is removed.</p></article>'),
  '/students': shell('My students', '<h1>My students</h1><table><thead><tr><th>Student</th><th>Score</th></tr></thead><tbody>' +
    '<tr><td>Fictional Learner One</td><td>81</td></tr><tr><td>Fictional Learner Two</td><td>64</td></tr></tbody></table>'),
};
const http = createServer((req, res) => {
  const url = new URL(req.url, 'http://localhost');
  if (modules.has(url.pathname)) { res.setHeader('Content-Type', 'text/javascript'); return res.end(modules.get(url.pathname)); }
  res.setHeader('Content-Type', 'text/html; charset=utf-8');
  if (url.pathname === '/dashboard') return res.end('<main><h1>Local class</h1></main>');
  res.end(pages[url.pathname] || shell('Not found', '<h1>Not found</h1>'));
});
await new Promise(resolve => http.listen(0, '127.0.0.1', resolve));
let context;
try {
  context = await chromium.launchPersistentContext('', {headless: true, executablePath: process.env.CHROME_BINARY || undefined,
    ignoreDefaultArgs: ['--disable-extensions'], args: ['--enable-unsafe-extension-debugging', '--disable-background-networking']});
  const cdp = await context.browser().newBrowserCDPSession();
  const {id} = await cdp.send('Extensions.loadUnpacked', {path: extensionPath});
  const port = http.address().port, site = 'http://127.0.0.1:' + port, localApp = 'http://localhost:' + port + '/dashboard';

  const panel = await context.newPage();
  await panel.goto('chrome-extension://' + id + '/sidepanel.html');
  await panel.evaluate(origin => chrome.storage.local.set({luliaOrigin: origin}), new URL(localApp).origin);
  const opening = context.waitForEvent('page');
  await panel.getByRole('button', {name: 'Load my classes'}).click();
  const dashboard = await opening;
  await dashboard.waitForURL(localApp + '?browser=1');
  await dashboard.evaluate(async ({id}) => {
    const {connectBrowserBridge} = await import('/browserBridge.mjs');
    const {createBrowserTask, panelSnapshot} = await import('/browserTask.mjs');
    window.steps = []; window.results = [];
    // The planner, as a script. It works only from what the real-page view names.
    window.plan = body => {
      window.steps.push(body);
      const open = body.observation.open;
      if (!open) return {action: {kind: 'finish', outcome: 'blocked'}, summary: 'This page is not one Lulia reads.'};
      const find = test => open.controls.find(test);
      if (open.page.title.startsWith('Food webs: who eats whom')) {
        return {action: {kind: 'finish', outcome: 'complete'}, summary: 'Food webs: who eats whom is open.', summary_token: 'a'.repeat(64)};
      }
      const lesson = find(c => c.kind === 'link' && c.label === 'Food webs: who eats whom');
      const narrow = find(c => c.kind === 'button' && c.label === 'Show grade 6 only');
      if (narrow && !open.page.path.includes('grade=6')) return {action: {kind: 'click', ref: narrow.ref}};
      if (lesson) return {action: {kind: 'open', ref: lesson.ref}};
      const menu = find(c => c.kind === 'button' && c.label === 'Subjects' && c.state === 'collapsed');
      if (menu) return {action: {kind: 'click', ref: menu.ref}};
      const search = find(c => c.kind === 'search' && c.label === 'Search lessons');
      if (search) return {action: {kind: 'fill', ref: search.ref, value: 'food webs'}};
      return {action: {kind: 'finish', outcome: 'blocked'}, summary: 'Nothing here fits.'};
    };
    window.task = createBrowserTask({classId: 'Room 12', siteBridge: () => window.bridge,
      changed: state => { window.phase = state.phase; window.bridge?.publish(panelSnapshot(state)); },
      api: async (path, body) => {
        if (path.endsWith('/plan')) return {steps: ['work_on_site'], topic: 'food webs', format: 'worksheet', directions: '', query: '', reply: 'Looking on the site.'};
        if (path.endsWith('/site-work/step')) return window.plan(body);
        if (path.endsWith('/site-work/results')) { window.results.push(body); return body; }
        return {};
      }});
    window.bridge = connectBrowserBridge({extensionIds: [id], teacherId: 'teacher-1', classId: 'Room 12', className: 'Room 12', gradeLevel: '6',
      onReady: ready => { window.ready = ready; }, onCommand: (text, context) => window.task.command(text, context),
      onSiteObservation: window.task.siteObservation, onSiteOutcome: window.task.siteOutcome, onSiteProgress: window.task.siteProgress,
      onSiteDisconnect: window.task.siteDisconnect, onSiteReviewedPassage: window.task.siteReviewedPassage});
  }, {id});
  await dashboard.waitForFunction(() => window.ready === true);

  const teaching = await context.newPage();
  const attach = async address => {
    await teaching.goto(site + address);
    await teaching.bringToFront();
    const {targetInfos} = await cdp.send('Target.getTargets', {filter: [{type: 'tab'}]});
    await cdp.send('Extensions.triggerAction', {id, targetId: targetInfos.find(target => target.url === teaching.url()).targetId});
  };
  // The side panel sits beside the teaching tab in Chrome. Here it is a background tab, so it is driven by
  // the same messages its buttons send, while the teaching tab stays the one in front.
  const send = (type, data = {}) => panel.evaluate(async ({type, data}) => {
    const windowId = (await chrome.windows.getCurrent()).id;
    const now = await chrome.runtime.sendMessage({type: 'state', windowId});
    if (type === 'state') return now;
    return chrome.runtime.sendMessage({type, windowId, pair: now.pair, taskId: now.snapshot?.taskId, attachmentId: now.attachment?.id || '', ...data});
  }, {type, data});
  const state = () => send('state');
  const ask = async text => {
    await teaching.bringToFront();
    const armed = await send('workTab');
    assert.equal(armed.siteArmed, true, armed.error || 'Work on this tab');
    const sent = await send('command', {text});
    assert.equal(sent.ok, true, sent.error);
  };

  await attach('/catalog');
  const choices = (await state()).choices;
  const paired = await send('pair', {key: choices.find(choice => choice.name === 'Room 12').key});
  assert.equal(paired.attachment.mode, 'resource');
  await ask('Find a food web lesson for my class');
  await dashboard.waitForFunction(() => window.results.length === 1, null, {timeout: 45000});

  const steps = await dashboard.evaluate(() => window.steps);
  const labels = step => step.observation.open.controls.map(c => c.label);
  // 1. The first page is read as a person sees it, with no review prompt for its picture.
  const first = steps[0].observation.open;
  assert.equal(first.page.title, 'Science lessons');
  assert.match(first.page.text, /energy moves through an ecosystem/);
  for (const name of ['Search lessons', 'Subjects', 'My students']) assert.ok(labels(steps[0]).includes(name), name);
  // What could change something, sign in, download or leave the site is never offered.
  for (const name of ['Sign in', 'Add to favorites', 'Download the lesson pack', 'Create class', 'Class name', 'Search the web', 'Life science', 'Pond Lab lessons'])
    assert.ok(!labels(steps[0]).includes(name), name);     // the last is a link to the page already open
  assert.deepEqual(first.elsewhere, [{label: 'Moon phases with cookies', host: 'elsewhere.example'}]);
  for (const kind of ['open', 'click', 'fill', 'finish']) assert.ok(steps[0].observation.capabilities.includes(kind), kind);
  // 2. Pressing a plain button with no special markup opens the menu in place.
  assert.ok(labels(steps[1]).includes('Life science'));
  assert.equal(steps[1].observation.open.controls.find(c => c.label === 'Subjects').state, 'expanded');
  assert.deepEqual(steps[1].trail, [{kind: 'click', label: 'Subjects', outcome: 'observed', page: 'Science lessons'}]);
  // 3. Typing in the search box sends the form, and the results page is read when it has loaded.
  assert.equal(steps[2].observation.open.page.title, 'Results for food webs');
  assert.equal(steps[2].observation.open.page.path, '/search?q=food+webs');
  assert.equal(steps[2].trail.at(-1).value, 'food webs');
  // 4. A button that changes the address without a page load is followed, not treated as the teacher taking over.
  assert.equal(steps[3].observation.open.page.path, '/search?q=food+webs&grade=6');
  assert.deepEqual(steps[3].observation.open.page.headings, ['Grade 6 results']);
  // 5. The lesson's link is followed, and the task ends there with the planner's own line.
  assert.equal(steps[4].observation.open.page.title, 'Food webs: who eats whom');
  assert.equal(steps.length, 5);
  assert.equal(teaching.url(), site + '/lessons/food-webs');
  const saved = await dashboard.evaluate(() => window.results[0]);
  assert.equal(saved.status, 'complete');
  assert.equal(saved.summary, 'Food webs: who eats whom is open.');
  assert.equal((await state()).pageSafety, null);
  console.log('PASS: real names read, a menu pressed, a search typed and sent, an in-page address change followed, the lesson opened, no review prompt, no write control offered');

  // A page of student records on the same site is never read: the reader declines it, the caption reader
  // refuses its address as before, and the task ends without the planner being asked anything.
  await attach('/students');
  await ask('Find a food web lesson for my class');
  await dashboard.waitForFunction(() => window.results.length === 2, null, {timeout: 45000});
  const after = await dashboard.evaluate(() => ({steps: window.steps.length, result: window.results[1], all: JSON.stringify([window.steps, window.results])}));
  assert.equal(after.steps, steps.length);
  assert.equal(after.result.status, 'blocked');
  assert.doesNotMatch(after.all, /Fictional Learner/);
  console.log('PASS: a roster page on the same site is declined, the planner is not asked, and none of its names leave the tab');
} finally {
  await context?.close();
  http.close();
}
