// Run the built reader through Chrome's toolbar in an isolated, offline browser.
// Pass the unpacked build directory, and optionally a path for the Store screenshot.
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { resolve } from 'node:path';
import { verifyReaderLogo } from './smoke-reader-logo.mjs';
import { readGrid } from '../../dashboard/src/lib/ixlGrid.mjs';
import { readHmh } from '../../dashboard/src/lib/hmhContents.mjs';
import { optioncMessage } from '../../dashboard/src/lib/optioncImport.mjs';
import { cleanReaderSource } from '../../dashboard/src/lib/readerSourceTransfer.mjs';

const { chromium } = createRequire(import.meta.url)('playwright');
if (!process.argv[2]) throw new Error('Pass the built reader directory.');
const context = await chromium.launchPersistentContext('', {
  headless: true,
  ignoreDefaultArgs: ['--disable-extensions', '--disable-popup-blocking'],
  executablePath: process.env.CHROME_BINARY || undefined,
  viewport: { width: 1280, height: 800 },
  args: ['--enable-unsafe-extension-debugging', '--disable-background-networking',
    '--no-proxy-server', '--host-resolver-rules=MAP * ~NOTFOUND'],
});
const lulia = 'https://lulialessonlab.com';
const ixl = 'https://www.ixl.com';
const hmh = 'https://www.hmhco.com';
const optionc = 'https://nextgensms.optionc.com';
const practice = 'https://practice.example';

// Stub only the remote pages. Clicking the toolbar, injection, window.open and the
// cross-origin exchanges all run in Chrome with the ZIP's actual scripts.
const receiver = `<h1>Lulia test receiver</h1><script>
  window.receipts = [];
  addEventListener('message', e => {
    if (!['${ixl}', '${hmh}', '${optionc}'].includes(e.origin)) return;
    if (e.origin !== '${hmh}' && e.source !== opener) return;
    if (e.data.type === 'lulia-hmh-ping') {
      e.source.postMessage({type:'lulia-hmh-ready'}, e.origin);
    } else window.receipts.push(e.data);
  });
  if (location.pathname === '/grades/ixl') opener.postMessage({type:'lulia-ixl-ready'}, '${ixl}');
  if (location.pathname === '/grades/optionc') opener.postMessage({type:'lulia-optionc-ready', nonce:location.hash.slice(1)}, '${optionc}');
</script>`;

const fill = `<!doctype html><meta charset="utf-8"><title>Assignment Grades • Sample class</title>
<style>
body{margin:0;color:#23343b;background:#f6f8f9;font:18px system-ui,sans-serif}
main{max-width:760px;margin:76px 50px}h1{font-size:36px;margin:12px 0}p{color:#50616a}
table{width:100%;border-collapse:collapse;background:white;margin:24px 0}th,td{padding:16px 20px;text-align:left;border-bottom:1px solid #dbe3e6}
th{background:#e8eff1}input,select,button{font:inherit;padding:6px 12px}input{width:70px}small{color:#50616a}
</style><main><small>Practice gradebook · Fictional class data</small>
<h1>Assignment Grades</h1><p>Grade 6 Math</p>
<label>Assignment <select><option>Equivalent fractions</option></select></label>
<p>Assignment Total Points: 10</p><table id="tblAssignmentGrades"><thead><tr><th>Student</th><th>Points</th></tr></thead>
<tbody><tr><td>Alex Finch</td><td><input class="points"></td></tr>
<tr><td>Sam Grove</td><td><input class="points" value="7"></td></tr>
<tr><td>Robin Moss</td><td><input class="points"></td></tr></tbody></table>
<button onclick="window.saves++">Save Grades</button></main>
<script>window.saves=0;window.edited=[];document.addEventListener('change',e=>{if(e.target.matches('.points'))window.edited.push(e.target.closest('tr').cells[0].textContent)})</script>`;

const scoreTable = `<!doctype html><meta charset="utf-8"><title>Practice quiz results</title>
<style>
body{margin:0;background:#eef3f6;color:#243747;font:17px/1.5 system-ui,sans-serif}
main{width:min(720px,65%);margin:60px 44px}
h1{margin:6px 0 24px;font-size:36px;letter-spacing:-.02em}
small{font-weight:700;color:#506578}table{width:100%;border-collapse:collapse;margin:24px 0;background:white}
caption{text-align:left;margin-bottom:8px;font-weight:700}td,th{padding:14px 16px;text-align:left;border-bottom:1px solid #dae3e9}
th{background:#dbe7ee}table table{margin:0}
</style><main><small>Practice report · Fictional class data</small><h1>Fractions quiz results</h1>
<table><caption>Other table</caption><tr><th>Other</th><th>Thing</th></tr><tr><td>Ignore</td><td>1</td></tr></table>
<table id="practice"><caption>Quiz report</caption><tr><th>Student</th><th>Fractions quiz</th><th>Notes</th></tr>
<tr><td>Alex Finch<span aria-hidden="true" style="display:contents">PRIVATE NAME</span><span style="opacity:0">INVISIBLE NAME</span></td><td><span>8</span><span hidden>0</span></td><td>Private notes</td></tr>
<tr><td>Sam Grove</td><td>0<table hidden><tr><td>99</td></tr></table></td><td>Private notes</td></tr>
<tr><td>Robin Moss</td><td>Excused</td><td>Private notes</td></tr></table></main>`;
const scoreGrid = `<main><h1>Practice results · fictional data</h1>
<div role="grid" aria-rowcount="9"><div role="row"><span role="columnheader">Student</span><span role="columnheader">Equivalent fractions</span></div>
<div role="row"><span role="gridcell">Jordan Reed</span><span role="gridcell">85%</span></div>
<div role="row"><span role="gridcell">Maya Flint</span><span role="gridcell">0%</span></div></div></main>`;
const scoreReceiver = '<h1>Review score table</h1>';

const report = `<h1>Math Gradebook</h1><table aria-label="Class grades"><tr><th>Student</th><th data-points-possible="10">Fractions</th></tr>
<tr><td>Alex Finch</td><td>8</td></tr></table>`;
// OptionC's All Assignments view can put the scrolling roster in its own table.
// There is no Student heading, and the C* summary is never an assignment.
function optioncOverview(split) {
  return `<!doctype html><main>
    <label>View: <select><option>All Assignments</option></select></label>
    <label>Class: <select name="classId"><option>Practice Math</option></select></label>
    <table>
      <tr><th></th><th>C*</th><th><a href="/assignment/1">Ratios</a></th><th><a href="/assignment/2">Angles</a></th></tr>
      <tr><td>Included in C *?</td><td></td><td>(grade it)</td><td>(grade it)</td></tr>
      <tr><td>Category:</td><td></td><td>Homework</td><td>Classwork</td></tr>
      <tr><td>Due Date:</td><td></td><td>11/03/2026</td><td>11/05/2026</td></tr>
      <tr><td>Total Points:</td><td></td><td>12</td><td>8</td></tr>
      <tr><td>Average:</td><td></td><td>5.50</td><td>5.00</td></tr>
    ${split ? '</table><div style="max-height:50px;overflow:auto"><table>' : ''}
      <tr><td><a href="/student/1">Finch, Alex</a></td><td>75.00 [C]</td>
        <td><a href="#"><span>11</span><span>91.67%</span></a></td><td>4 50.00% <i title="Late"></i></td></tr>
      <tr><td><a href="/student/2">Grove, Sam</a></td><td>30.00 [F]</td><td>0 0.00%</td><td>6 75.00%</td></tr>
      <tr><td><a href="/student/3">Moss, Robin</a></td><td></td><td>M</td><td>E</td></tr>
      <tr><td><a href="/student/4">Reed, Jordan</a></td><td></td><td>X</td><td>H</td></tr>
    </table>${split ? '</div>' : ''}</main>`;
}
const book = `<title>Grade 6 Science</title><iframe></iframe><script>
  function show(){const page=location.hash.match(/^#(pagefm\\d+)\\//);if(page)document.querySelector('iframe').src=page[1]+'.xhtml'}
  addEventListener('hashchange',show);show();
</script>`;

try {
  await context.route('**/*', async route => {
    const url = new URL(route.request().url());
    if (url.protocol === 'chrome-extension:') return route.continue();
    let html;
    if (url.origin === lulia) html = url.pathname === '/grades/score-table' ? scoreReceiver : receiver;
    if (url.origin === practice) {
      html = url.pathname === '/grid' ? scoreGrid : scoreTable;
      if (url.pathname === '/mixed') html += '<video title="Moon phases" controls></video>';
      if (url.pathname === '/showcase') html = html.replace('PRIVATE NAME', '').replace('Private notes', 'Reviewed')
        .replaceAll('Private notes', '—').replace('Other table', 'Report filters').replace('Ignore', 'Week 4');
    }
    if (url.origin === ixl) html = '<div class="score-grid-cell"></div>';
    if (url.origin === optionc) html = url.pathname === '/fill' ? fill : report;
    if (url.origin === hmh && url.pathname === '/ui/') {
      html = '<main><h1>Science 6</h1><h3>Module 1: Weather</h3><ul>' +
        ['Clouds','Rain'].map((title, i) => '<li><h4>Lesson '+(i+1)+': '+title+'</h4><a href="#/allResources/SCI/pCID/'+String(i+1).repeat(32)+'">Open lesson</a></li>').join('')+'</ul></main>';
    }
    if (url.origin === hmh && url.pathname.startsWith('/content/')) {
      html = url.pathname.endsWith('.xhtml') ? (url.pathname.endsWith('pagefm1.xhtml') ? 'Lesson 1 Clouds 12' : 'Front matter') : book;
    }
    if (url.hostname === 'unrelated.example') html = '<h1>Unrelated site</h1>';
    if (url.hostname === 'science.example') {
      html = '<iframe title="Moon phases" src="https://www.youtube-nocookie.com/embed/forest00001?si=omit"></iframe>';
      if (url.pathname === '/pair') html += '<iframe title="Solar eclipse" src="https://www.youtube.com/embed/shadow00002"></iframe>';
    }
    if (url.hostname === 'science.example' && ['/reading','/text'].includes(url.pathname)) {
      if (url.pathname === '/text') html = '';
      html += '<article><h1>Wetlands</h1><p>Wetlands filter water as it travels to lakes. <span hidden>HIDDEN</span></p>'
        + '<aside><p>IGNORE this block.</p></aside><p>Plants hold soil and help slow the flow of rainwater. <span style="opacity:0">SECRET</span></p></article>';
    }
    if (/^(?:www\.)?earth\.example$/.test(url.hostname)) {
      const line = 'Rain falls on the hills and runs into the river below them. ';
      const part = name => `<h2>${name}</h2><p>${line.repeat(55)}</p><p>${line.repeat(55)}</p>`;
      if (url.pathname === '/storm') html = `<title>Storms - Earth</title><iframe title="Storm clouds" src="https://www.youtube.com/embed/forest00001"></iframe>
        <main><h1>Storms</h1><p>${line.repeat(20)}</p><p>${line.repeat(20)}</p></main>`;
      if (url.pathname === '/long') html = `<main><h1>Rivers</h1>${['Rain', 'Streams', 'Rivers', 'Seas'].map(part).join('')}</main>`;
      if (url.pathname === '/plain') html = `<title>Rain | Earth</title><div class="menu"><p>Teaching ideas</p></div>
        <div class="page"><div class="story">${`<p>${line.repeat(5)}</p>`.repeat(6)}<p>Ask SECRET@earth.example for more about rain in your town this year.</p></div></div>`;
      if (url.pathname === '/sign-in') html = `<main><h1>SECRET notes</h1><p>${line.repeat(40)}</p><input type="password"></main>`;
    }
    if (url.hostname === 'www.pbs.org') html = '<title>Moon phases</title><video controls></video>';
    if (url.hostname === 'svs.gsfc.nasa.gov') {
      html = '<title>Eclipse</title><video controls><track kind="captions" src="/vis/eclipse.en_US.vtt"></video>';
    }
    if (url.hostname === 'ed.ted.com') html = '<title>Do not transfer</title><video controls></video>';
    if (html === undefined) return route.abort();
    await route.fulfill({ contentType:'text/html; charset=utf-8', body:html });
  });
  const cdp = await context.browser().newBrowserCDPSession();
  const {id} = await cdp.send('Extensions.loadUnpacked', {path:resolve(process.argv[2])});
  const worker = context.serviceWorkers().find(w => w.url().includes(id)) || await context.waitForEvent('serviceworker');
  await worker.evaluate(() => { if (!chrome.action.onClicked.hasListeners()) throw new Error('Reader toolbar worker did not register'); });
  const open = async url => {
    const page = await context.newPage();
    await page.goto(url);
    return page;
  };
  // Use the isolated unpacked ID only inside these offline Lulia fixtures.
  const discovery = await open(lulia + '/chrome-extension#try-reader');
  const status = () => discovery.evaluate(extension => new Promise(resolve => {
    chrome.runtime.sendMessage(extension, { type: 'reader-ready' }, reply => {
      resolve(chrome.runtime.lastError ? null : reply ?? null);
    });
  }), id);
  assert.equal(await status(), true);
  await discovery.goto(lulia + '/create');
  assert.equal(await status(), null);
  await discovery.close();

  const click = async page => {
    await page.bringToFront();
    const {targetInfos} = await cdp.send('Target.getTargets', {filter:[{type:'tab'}]});
    const target = targetInfos.find(info => info.url === page.url());
    assert.ok(target, 'a real Chrome tab for ' + page.url());
    await cdp.send('Extensions.triggerAction', {id, targetId:target.targetId});
  };
  // Reader creates a blank tab first, then navigates it once the ticket is
  // bound. Wait for the real tab to commit before claiming the ticket.
  async function waitForReview(page, path) {
    const prefix = lulia + path;
    for (let i = 0; i < 150 && !page.url().startsWith(prefix); i++) {
      await new Promise(resolve => setTimeout(resolve, 100));
    }
    assert.ok(page.url().startsWith(prefix), 'Navigation to ' + path);
    await page.waitForLoadState('domcontentloaded');
  }
  const receipt = async (popup, type) => {
    await popup.waitForFunction(t => window.receipts?.some(r => r.type === t), type);
    return popup.evaluate(t => window.receipts.find(r => r.type === t), type);
  };

  const outside = await open('https://unrelated.example/');
  await outside.evaluate(() => {
    window.mutations = []; window.clipReads = 0;
    new MutationObserver(records => records.forEach(r => window.mutations.push(...[...r.addedNodes, ...r.removedNodes].map(n => n.nodeName), ...(r.type === 'attributes' ? [r.attributeName] : []))))
      .observe(document, {subtree:true,childList:true,attributes:true});
    Object.defineProperty(navigator, 'clipboard', {value:{readText:()=>{window.clipReads++;return Promise.resolve('')}}});
  });
  const videoHost = 'lulia-video-picker';
  // Every click opens a panel. Reader adds only its own element to the page.
  const nothing = await picker(outside, videoHost);
  assert.ok(await nothing.query('a[data-action="topic"][href="https://lulialessonlab.com/create"]'));
  for (const kind of ['article', 'pdf', 'lesson']) assert.ok(await nothing.query('.card[data-action="use-' + kind + '"]'));
  assert.deepEqual(await outside.evaluate(() => [window.mutations,window.clipReads]),[['LULIA-VIDEO-PICKER'],0]);
  const ticketOf = async (page, opened) => {
    const create = await opened;
    await waitForReview(create, '/create#reader-source=');
    const data = await create.evaluate(extension => new Promise(resolve => {
      chrome.runtime.sendMessage(extension, {type:'claim-reader-source', id:location.hash.split('=')[1]}, resolve);
    }), id);
    await create.close();
    assert.deepEqual(cleanReaderSource(data), data, 'Lulia accepts the handoff');
    return data;
  };
  const blank = {kind:'article', action:'comprehension', title:'Use your own reading', attribution:'', blocks:[]};
  async function pasteOwn(cards, page) {
    await cards.press('[data-action="use-article"]');
    const opened = context.waitForEvent('page');
    await cards.press('button[data-action="comprehension"]');
    assert.deepEqual(await ticketOf(page, opened), blank);
  }
  await pasteOwn(nothing, outside);
  // A page asking for a password gives the same choices, and none of its words.
  const signIn = await open('https://earth.example/sign-in');
  await pasteOwn(await picker(signIn, videoHost), signIn);
  await signIn.close();
  // A new tab or one of Chrome's own pages can't show the panel, so Reader opens its own page.
  for (const address of ['about:blank', 'chrome://version/', lulia + '/create']) {
    const internal = await open(address);
    const opening = context.waitForEvent('page');
    await click(internal);
    const own = await opening;
    await own.waitForLoadState();
    assert.equal(own.url(), 'chrome-extension://' + id + '/manual.html');
    await pasteOwn(await picker(own, videoHost, '', true), own);
    await Promise.all([own.close(), internal.close()]);
  }
  console.log('Passed the start panel on an empty page, a sign-in page, a blank tab, a Chrome page and Lulia.');

  const storm = await open('https://earth.example/storm');
  const both = await picker(storm, videoHost);
  assert.ok(await both.query('.tabs button[data-action="article"][aria-pressed="true"]'));
  assert.ok(await both.query('button[data-action="key_terms"]'));
  await both.press('.tabs button[data-action="video"]');
  assert.ok(await both.query('.tabs button[data-action="video"][aria-pressed="true"]'));
  assert.equal(await both.query('button[data-action="key_terms"]'), 0);
  await storm.close();
  for (const [path, title, count] of [['/long', 'Rivers', 6], ['/plain', 'Rain', 6]]) {
    const page = await open('https://www.earth.example' + path);
    const cards = await picker(page, videoHost);
    await cards.press('button[data-action="worksheet"]');
    const opened = context.waitForEvent('page');
    await cards.press('button.send');
    const sent = await ticketOf(page, opened);
    assert.equal(sent.title, title);
    assert.equal(sent.blocks.length, count);
    assert.ok(sent.blocks.reduce((total, block) => total + block.text.length, 0) <= 20000);
    assert.ok(sent.blocks.every(block => Object.keys(block).join() === 'id,text'));
    assert.doesNotMatch(JSON.stringify(sent), /SECRET|@|Teaching ideas/);
    await page.close();
  }
  console.log('Passed an article with a video in it, a long article sent in part, and a page with no marked article.');

  const mixed = await open(practice + '/mixed');
  await mixed.evaluate(() => window.getSelection().selectAllChildren(document.querySelector('#practice td')));
  const reportCards = await picker(mixed, videoHost);
  assert.ok(await reportCards.query('[data-action="support"]'));
  assert.ok(await reportCards.query('[data-action="reteach"]'));
  assert.equal(await reportCards.query('[data-action="worksheet"]'), 0);
  await mixed.keyboard.press('Escape');
  await mixed.waitForSelector(videoHost, { state: 'detached' });

  await Promise.all([mixed.close(), outside.close()]);
  const reading = await open('https://science.example/reading');
  const videoTools = await picker(reading, videoHost);
  await verifyReaderLogo(reading, resolve(process.argv[2]));
  assert.ok(await videoTools.query('header svg.sky'));
  assert.ok(await videoTools.query('button[data-action="worksheet"] svg'));
  assert.ok(await videoTools.query('button[data-action="slide_deck"] svg'));
  await videoTools.press('.tabs button[data-action="article"]');
  assert.ok(await videoTools.query('[data-action="comprehension"]'));
  await videoTools.press('button[aria-label="Change source"]');
  await videoTools.press('.options button[data-action="lesson"]');
  assert.ok(await videoTools.query('[data-action="lesson_plan"]'));
  await videoTools.press('button[aria-label="Close"]');
  await reading.waitForSelector(videoHost, { state: 'detached' });
  await reading.close();

  const contexts = [
    ['article','https://science.example/text',['comprehension','worksheet','slide_deck','key_terms']],
    ['selection','https://science.example/text',['explain','simplify','questions','differentiate']],
    ['pdf','https://science.example/reading.pdf',['worksheet','study_guide','quiz_test','slide_deck']],
    ['lesson',hmh+'/ui/#/allResources/SCI/pCID/'+'1'.repeat(32),['lesson_plan','worksheet','slide_deck','exit_ticket']],
  ];
  for (const [kind, address, choices] of contexts) {
    for (const action of choices) {
      const page = await open(address);
      if (kind === 'selection') await page.evaluate(() => {
        const range=document.createRange(), text=document.querySelector('article p').firstChild;
        range.setStart(text, 0); range.setEnd(text, 9);
        window.getSelection().addRange(range);
      });
      const cards = await picker(page, videoHost);
      const handoff = context.waitForEvent('page');
      await cards.press('button[data-action="'+action+'"]');
      if (kind === 'article' || kind === 'selection') await cards.press('button.send');
      const create = await handoff;
      await waitForReview(create, '/create#reader-source=');
      const claim = p => p.evaluate(extension => new Promise(resolve => {
        chrome.runtime.sendMessage(extension, {type:'claim-reader-source', id:location.hash.split('=')[1]}, data => {
          resolve(chrome.runtime.lastError ? null : data || null);
        });
      }), id);
      const result = await claim(create);
      assert.equal(result?.kind, kind);
      assert.deepEqual(cleanReaderSource(result), result, 'Lulia accepts the handoff');
      assert.equal(result.action, action);
      assert.doesNotMatch(JSON.stringify(result), /HIDDEN|IGNORE|SECRET/);
      if (kind === 'selection') assert.equal(result.blocks[0].text, 'Wetlands');
      if (kind === 'article') assert.equal(result.blocks.length, 2);
      if (kind === 'lesson') assert.equal(result.ref, 'SCI/'+'1'.repeat(32));
      if (kind === 'pdf') assert.deepEqual(result.blocks, []);
      assert.equal(await claim(create), null);
      await Promise.all([create.close(),page.close()]);
    }
  }
  console.log('All 16 article, highlight, PDF and lesson cards reached one-use review.');

  for (const [url, expected, format = 'worksheet'] of [
    ['https://science.example/lesson', { kind: 'youtube', videoId: 'forest00001', title: 'Moon phases', publisher: 'YouTube' }, 'quiz_test'],
    ['https://science.example/lesson', { kind: 'youtube', videoId: 'forest00001', title: 'Moon phases', publisher: 'YouTube' }],
    ['https://science.example/pair', { kind: 'youtube', videoId: 'shadow00002', title: 'Solar eclipse', publisher: 'YouTube' }, 'slide_deck'],
    ['https://www.pbs.org/video/moon/', { kind: 'lookup', title: 'Moon phases', publisher: 'PBS' }, 'slide_deck'],
    ['https://svs.gsfc.nasa.gov/14527/', { kind: 'nasa', nasaId: '14527', title: 'Eclipse', publisher: 'NASA' }],
    ['https://ed.ted.com/lessons/moon', { kind: 'topic', title: 'Your own topic', publisher: 'TED-Ed' }],
  ]) {
    const video = await open(url);
    const cards = await picker(video, videoHost);
    if (url.endsWith('/pair')) {
      assert.ok(await cards.query('select'), 'Multiple videos require an explicit choice');
      await video.keyboard.press('End');
      await video.keyboard.press('Tab');
    }
    const destination = context.waitForEvent('page');
    if (format === 'slide_deck' || format === 'quiz_test') await video.keyboard.press('Tab');
    if (format === 'quiz_test') await video.keyboard.press('Tab');
    await video.keyboard.press('Enter');
    const create = await destination;
    await waitForReview(create, '/create#reader-video=');
    assert.match(create.url(), /\/create#reader-video=[\da-f-]{36}$/);
    const getVideo = page => page.evaluate(extension => new Promise(resolve => {
      const ticket = location.hash.split('=')[1];
      chrome.runtime.sendMessage(extension, { type: 'claim-reader-video', id: ticket }, value => {
        resolve(chrome.runtime.lastError ? null : value ?? null);
      });
    }), id);
    const copy = await open(create.url());
    assert.equal(await getVideo(copy), null);
    assert.deepEqual(await getVideo(create), { ...expected, format });
    assert.equal(await getVideo(create), null);
    await Promise.all([copy.close(), create.close(), video.close()]);
  }
  console.log('Passed dismissal, score switching, keyboard clip choice, and single-use Create handoffs for embeds, title lookup, NASA and teacher notes.');

  async function picker(page, host = 'lulia-score-table', action = 'import_scores', opened = false) {
    if (host === 'lulia-score-table') {
      const menu = await picker(page, videoHost);
      await menu.press('button[data-action="' + action + '"]');
    } else if (!opened) await click(page);
    await page.waitForSelector(host, { state: 'attached' });
    const dom = await context.newCDPSession(page);
    async function query(selector) {
      const { root } = await dom.send('DOM.getDocument', { depth: 3, pierce: true });
      const { nodeId } = await dom.send('DOM.querySelector', { nodeId: root.nodeId, selector: host });
      const { node } = await dom.send('DOM.describeNode', { nodeId, depth: 1, pierce: true });
      return (await dom.send('DOM.querySelector', { nodeId: node.shadowRoots[0].nodeId, selector })).nodeId;
    }
    async function press(selector) {
      const nodeId = await query(selector);
      const { model: { content } } = await dom.send('DOM.getBoxModel', { nodeId });
      await page.mouse.click((content[0] + content[4]) / 2, (content[1] + content[5]) / 2);
    }
    async function select(name, index) {
      const selector = 'select[name="' + name + '"]';
      let nodeId;
      for (let tries = 0; tries < 30 && !nodeId; tries++) {
        nodeId = await query(selector);
        if (!nodeId) await new Promise(resolve => setTimeout(resolve, 30));
      }
      assert.ok(nodeId, name + ' selector');
      await dom.send('DOM.focus', { nodeId });
      await page.keyboard.press('Home');
      for (let i = 0; i < index; i++) await page.keyboard.press('ArrowDown');
      await page.keyboard.press('Enter');
    }
    async function ready(selector) {
      for (let i = 0; i < 60; i++) {
        const id = await query(selector);
        if (id) return id;
        await page.waitForTimeout(50);
      }
      assert.fail('Missing ' + selector + ' on ' + new URL(page.url()).pathname);
    }
    return { press, select, query, dom, ready };
  }

  const schoolReport = await open(practice + '/report');
  const scorePicker = await picker(schoolReport);
  await scorePicker.ready('section[data-ready]');
  await scorePicker.select('mode', 1);
  await scorePicker.dom.send('DOM.focus', { nodeId: await scorePicker.query('input[name="maximum"]') });
  await schoolReport.keyboard.insertText('10');
  await schoolReport.evaluate(() => document.querySelector('#practice tr:nth-child(2) td:nth-child(2)').prepend('1'));
  await scorePicker.press('button[type="submit"]');
  const staleNotice = await scorePicker.dom.send('DOM.getOuterHTML', { nodeId: await scorePicker.query('[role="alert"]') });
  assert.match(staleNotice.outerHTML, /report changed/i);
  await schoolReport.evaluate(() => document.querySelector('#practice tr:nth-child(2) td:nth-child(2)').firstChild.remove());
  const reviewPage = context.waitForEvent('page');
  await scorePicker.press('button[type="submit"]');
  const review = await reviewPage;
  await waitForReview(review, '/grades/score-table#');
  const send = page => page.evaluate(extension => new Promise(resolve => {
    const token = location.hash.slice(1);
    chrome.runtime.sendMessage(extension, { type: 'claim-score-table', id: token }, value => {
      if (chrome.runtime.lastError) return resolve(null);
      resolve(value ?? null);
    });
  }), id);
  const wrongTab = await open(review.url());
  assert.equal(await send(wrongTab), null);
  assert.deepEqual(await send(review), {
    action: 'import_scores', title: 'Fractions quiz', partial: false, skipped: 0,
    rows: [['Alex Finch', '8/10'], ['Sam Grove', '0/10'], ['Robin Moss', 'Excused']],
  });
  assert.equal(await send(review), null);

  const choices = await open(practice + '/results');
  await choices.setContent('<table><tr><th>Name</th><th>Locker</th><th>Practice</th><th>Exit ticket</th></tr>'
    + '<tr><td>Alex Finch</td><td>107</td><td>5/10</td><td>90%</td></tr>'
    + '<tr><td>Robin Moss</td><td>115</td><td>0/10</td><td>0%</td></tr></table>');
  const multi = await picker(choices);
  await multi.ready('section[data-ready]');
  assert.equal(await multi.query('details[open]'), 0);
  assert.ok(await multi.query('button[type=submit]:disabled'));
  const assignments = await multi.dom.send('DOM.getOuterHTML', {nodeId: await multi.query('select[name=assignment]')});
  assert.match(assignments.outerHTML, /Practice.*Exit ticket/);
  assert.doesNotMatch(assignments.outerHTML, /Locker/);
  await multi.select('assignment', 1);
  await multi.ready('button[type=submit]:enabled');
  const multiTab = context.waitForEvent('page');
  await multi.press('button[type=submit]');
  const result = await multiTab;
  await waitForReview(result, '/grades/score-table#');
  assert.deepEqual(await send(result), {
    action: 'import_scores', title:'Practice', partial:false, skipped:0,
    rows: [['Alex Finch','5/10'],['Robin Moss','0/10']],
  });
  await result.close();
  await choices.close();

  const staff = await open(practice + '/staff');
  await staff.setContent('<table><tr><th>Name</th><th>Team</th></tr>'
    + '<tr><td>Staff</td><td><span aria-hidden="true">90%</span></td></tr></table>');
  const noScores = await picker(staff, videoHost);
  assert.equal(await noScores.query('[data-action=import_scores]'), 0);
  await staff.close();
  const accessibleReport = await open(practice + '/grid');
  for (const action of ['import_scores', 'support', 'reteach']) {
    const accessiblePicker = await picker(accessibleReport, 'lulia-score-table', action);
    await accessiblePicker.ready('button[type="submit"]:enabled');
    const accessibleReview = context.waitForEvent('page');
    await accessiblePicker.press('button[type="submit"]');
    const secondReview = await accessibleReview;
    await waitForReview(secondReview, '/grades/score-table#');
    assert.deepEqual(await send(secondReview), {
      action, title: 'Equivalent fractions', partial: true, skipped: 0,
      rows: [['Jordan Reed', '85%'], ['Maya Flint', '0%']],
    });
    await secondReview.close();
  }
  console.log('All score actions reached the correct Grades tab and reported visible rows only.');
  if (process.env.SCORE_TABLE_SCREENSHOT) {
    const shotPage = await open(practice + '/showcase');
    const shot = await picker(shotPage);
    await shot.ready('section[data-ready]');
    await shot.select('mode', 1);
    await shot.dom.send('DOM.focus', { nodeId: await shot.query('input[name="maximum"]') });
    await shotPage.keyboard.insertText('10');
    await shotPage.screenshot({ path: process.env.SCORE_TABLE_SCREENSHOT });
  }

  await Promise.all([review.close(), wrongTab.close(), schoolReport.close(), accessibleReport.close()]);
  const grid = await open(ixl+'/analytics/score-grid');
  const installGrid = (page, student) => page.evaluate(student => {
    const skill = {permacode:'83P', enhancedSkillCode:'6-A.2', taglessSkillName:'Equivalent fractions',
      studentMap:{[student.userId]:{userId:student.userId,score:82,questionsAnswered:12,secondsSpent:300}}};
    const reportJson = {studentLegend:[student],table:[{gradeShortOrdinal:'6th',categories:[{categoryName:'Fractions',skills:[skill]}]}]};
    const data = {reportJson};
    document.querySelector('.score-grid-cell').__reactFiber$fixture = {memoizedProps:{store:{getState:()=>({scoreGridReport:{data}})}}};
  }, student);
  await installGrid(grid, {userId:1,firstName:'Alex',lastName:'Finch'});
  await grid.evaluate(() => {
    const original = window.open;
    // Exercise the documented fallback even on Chrome versions that propagate activation.
    window.open = function(...args){window.open=original;return null};
  });
  const ixlCards = await picker(grid, videoHost);
  await ixlCards.press('button[data-action="import_scores"]');
  const gridWindow = grid.waitForEvent('popup');
  await grid.getByRole('button',{name:'Send to Lulia'}).click();
  const gridReceipt = await receipt(await gridWindow,'lulia-ixl-grid');
  assert.equal(gridReceipt.grid.students[0].firstName, 'Alex');
  assert.equal(gridReceipt.via, 'extension');
  assert.equal(gridReceipt.action, 'import_scores');
  const [skill] = readGrid(gridReceipt.grid).skills;
  assert.equal(skill.name, 'Equivalent fractions');
  assert.deepEqual(skill.cells[0], {id:'1',score:82,questions:12,seconds:300});

  // Launch a second Score Grid from the first tab's browsing context. A reused
  // window must still receive data from the new source, matching the dashboard's
  // original-opener check.
  const secondSource = grid.waitForEvent('popup');
  await grid.evaluate(() => window.open(location.href + '?otherClass=1', '_blank') && undefined);
  const secondGrid = await secondSource;
  await secondGrid.waitForLoadState();
  await installGrid(secondGrid, {userId:2,firstName:'Robin',lastName:'Moss'});
  const supportCards = await picker(secondGrid, videoHost);
  await supportCards.press('button[data-action="support"]');
  // Named windows can reload between the URL check and reading the fixture.
  // Retry that navigation in the existing polling loop, preserving all other failures.
  function duringNavigation(error) {
    if (!error.message.includes('Execution context was destroyed')) throw error;
  }
  let secondReceived = false;
  const retryGrid = secondGrid.getByRole('button', { name:'Send to Lulia' });
  for (let i = 0; i < 150 && !secondReceived; i++) {
    if (await retryGrid.isVisible()) await retryGrid.click();
    for (const p of context.pages().filter(page=>page.url().startsWith(lulia+'/grades/ixl'))) {
      secondReceived = await p.evaluate(() => window.receipts?.some(r=>r.action === 'support' && r.grid?.students?.[0]?.firstName === 'Robin'))
        .catch(duringNavigation);
      if (secondReceived) break;
    }
    if (!secondReceived) await new Promise(resolve=>setTimeout(resolve,100));
  }
  assert.ok(secondReceived, 'the Score Grid from the second source reaches its own receiver');

  const classes = await open(optionc+'/view-myclass');
  await classes.setContent('<h1>My Classes</h1><table><tr><th>Class Name</th><th>Teacher</th><th>Enrollment</th></tr><tr><td>Science</td><td>Sample</td><td>15</td></tr></table>');
  const directory = await picker(classes, videoHost);
  assert.equal(await directory.query('[data-action="import_scores"]'), 0);
  assert.equal(await classes.locator('lulia-score-table').count(), 0);
  const destination = classes.waitForURL(optionc + '/gradebook');
  await directory.press('a[href="' + optionc + '/gradebook"]');
  await destination;
  await classes.setContent('<main><label>Class <select name="classId"><option>Practice Math</option></select></label><button>Go</button></main>');
  const waiting = await picker(classes, videoHost);
  assert.equal(await waiting.query('[data-action="import_grades"]'), 0);
  await classes.evaluate(html => {
    document.querySelector('button').onclick = () => {
      document.querySelector('main').outerHTML = new DOMParser().parseFromString(html,'text/html').body.innerHTML;
    };
  }, optioncOverview(true).replace('name="classId"', ''));
  await classes.getByRole('button', { name: 'Go' }).click();
  await waiting.ready('button[data-action="import_grades"]');
  const detected = await waiting.dom.send('DOM.getOuterHTML', {nodeId:await waiting.query('article')});
  assert.match(detected.outerHTML, /Practice Math/);
  assert.match(detected.outerHTML, /2 assignments/);
  assert.doesNotMatch(detected.outerHTML, /Finch|Grove/);
  if (process.env.READER_GRADEBOOK_SCREENSHOT) await classes.screenshot({path:process.env.READER_GRADEBOOK_SCREENSHOT});
  await classes.evaluate(() => { document.querySelectorAll('main select')[1].selectedOptions[0].textContent = 'Different class'; });
  await waiting.press('button[data-action="import_grades"]');
  await waiting.ready('[role="alert"]:not(:empty)');
  await waiting.press('button[aria-label="Close"]');
  await classes.close();
  console.log('Passed class directory, waiting gradebook and automatic split-report recognition.');

  const gradebook = await open(optionc+'/gradebook');
  const gradeWindow = gradebook.waitForEvent('popup');
  const importCards = await picker(gradebook, videoHost);
  assert.equal(await importCards.query('button[data-action="fill_grades"]'), 0);
  await importCards.press('button[data-action="import_grades"]');
  async function receiveWithPopupFallback(page, popup, type) {
    const retry = page.getByRole('button', { name:'Send to Lulia' });
    if (await Promise.race([popup.then(() => false), retry.waitFor().then(() => true)])) {
      await retry.click();
    }
    return receipt(await popup, type);
  }
  const gradeReceipt = await receiveWithPopupFallback(gradebook, gradeWindow, 'lulia-optionc-grades');
  assert.deepEqual(gradeReceipt.report.rows[0],{name:'Alex Finch',scores:['8']});
  assert.equal(gradeReceipt.via,'extension');

  for (const split of [true, false]) {
    await gradebook.setContent(split ? optioncOverview(true) : optioncOverview(false).replace('name="classId"', ''));
    const cards = await picker(gradebook, videoHost);
    assert.ok(await cards.query('button[data-action="import_grades"]'));
    assert.equal(await cards.query('button[data-action="fill_grades"]'), 0);
    assert.equal(await gradebook.locator('lulia-score-table').count(), 0);
    const popup = gradebook.waitForEvent('popup');
    await cards.press('button[data-action="import_grades"]');
    const message = await receiveWithPopupFallback(gradebook, popup, 'lulia-optionc-grades');
    const optioncReview = await popup;
    const reviewUrl = new URL(optioncReview.url());
    assert.equal(reviewUrl.origin + reviewUrl.pathname, lulia + '/grades/optionc');
    assert.equal(optioncMessage({ origin: optionc, source: gradebook, data: message }, gradebook, reviewUrl.hash.slice(1)), message);
    assert.deepEqual(message.report, {
      className: 'Practice Math',
      columns: [
        { title: 'Ratios', points: 12, date: '2026-11-03', category: 'homework' },
        { title: 'Angles', points: 8, date: '2026-11-05', category: 'classwork' },
      ],
      rows: [
        { name: 'Finch, Alex', scores: ['11', '4'] },
        { name: 'Grove, Sam', scores: ['0', '6'] },
        { name: 'Moss, Robin', scores: ['', ''] },
        { name: 'Reed, Jordan', scores: ['', ''] },
      ],
    });
    await optioncReview.close();
  }

  for (const unsafe of [
    optioncOverview(false).replace('4 50.00%', '4 75.00%'),
    optioncOverview(true).replace('<td>M</td>', ''),
    optioncOverview(true).replace('</table><div', '</table><h2>Different class</h2><div'),
    optioncOverview(true).replace(/<span>[\d.]+%<\/span>|\s[\d.]+%/g, ''),
  ]) {
    await gradebook.setContent(unsafe);
    const menu = await picker(gradebook, videoHost);
    await menu.press('button[data-action="import_grades"]');
    let alert;
    for (let i = 0; i < 30 && !alert; i++) {
      alert = await menu.query('[role="alert"]:not(:empty)');
      if (!alert) await new Promise(resolve => setTimeout(resolve, 40));
    }
    assert.ok(alert, 'An unsafe OptionC pairing stays on the page with guidance');
  }

  const program = await open(hmh+'/ui/#/discover/SCI');
  const programWindow = program.waitForEvent('popup');
  await (await picker(program, videoHost)).press('button[data-action="hmh"]');
  const programReceipt = await receiveWithPopupFallback(program, programWindow, 'lulia-hmh-hello');
  assert.deepEqual(readHmh(programReceipt.reading).lessons.map(row=>row.title),['Clouds','Rain']);
  assert.equal(programReceipt.via,'extension');
  const ebook = await open(hmh+'/content/science/epub/SCI6/#original');
  await (await picker(ebook, videoHost)).press('button[data-action="hmh"]');
  // Chrome may open another named window or reuse the previous HMH receiver.
  let bookResult;
  const retryBook = ebook.getByRole('button', { name:'Send to Lulia' });
  for (let i = 0; i < 300 && !bookResult; i++) {
    if (await retryBook.isVisible()) await retryBook.click();
    for (const receiverPage of context.pages().filter(p => p.url().startsWith(lulia + '/curriculum/hmh'))) {
      bookResult = await receiverPage.evaluate(() => window.receipts?.find(r => r.type === 'lulia-hmh-book'))
        .catch(duringNavigation);
      if (bookResult) break;
    }
    if (!bookResult) await new Promise(resolve => setTimeout(resolve, 100));
  }
  assert.match(bookResult?.book.pages[0]?.text || '', /Clouds 12/);
  await ebook.waitForFunction(()=>location.hash==='#original');

  const entry = await open(optionc+'/fill');
  async function previewFill(revise = value => value) {
    const fillCards = await picker(entry, videoHost);
    assert.equal(await fillCards.query('button[data-action="import_grades"]'), 0);
    await fillCards.press('button[data-action="fill_grades"]');
    await entry.locator('.lf-text').fill(revise('Lulia scores\tEquivalent fractions\t10\tGrade 6 Math\tmath\t9\tclass-a\treader-fill\nAlex Finch\t8\nSam Grove\t6\nRobin Moss\t9'));
    await entry.locator('.lf-go').click();
    await entry.locator('#lulia-fill .lf-result').waitFor({timeout:4000});
  }
  const marks = () => entry.locator('input.points').evaluateAll(inputs => inputs.map(x => x.value));
  await previewFill();
  assert.equal(await entry.locator('.lf-replace:checked').count(),0);
  assert.equal(await entry.locator('.lf-new:checked').count(),2);
  await entry.locator('.lf-replace').check();
  assert.match(await entry.locator('.lf-count').innerText(), /2 new · 1 replacement/);
  await entry.locator('.lf-new').first().uncheck();
  assert.deepEqual(await marks(), ['', '7', '']);
  await entry.locator('.lf-close').click();
  assert.deepEqual(await marks(), ['', '7', '']);
  await previewFill();
  await entry.evaluate(() => document.querySelector('select option').textContent = 'Wrong quiz');
  await entry.locator('.lf-confirm').click();
  assert.deepEqual(await marks(), ['', '7', '']);
  await entry.locator('.lf-close').click();
  await entry.evaluate(() => document.querySelector('select option').textContent = 'Equivalent fractions');
  await previewFill();
  await entry.evaluate(() => {
    document.querySelector('input.points').value = '0';
    document.querySelector('input.points').closest('td').dataset.status = 'excused';
  });
  await entry.locator('.lf-confirm').click();
  assert.deepEqual(await marks(), ['0','7',''], 'Never partially apply a stale selection');
  assert.deepEqual(await entry.evaluate(()=>window.edited),[], 'No synthetic save handlers fired');
  await entry.locator('.lf-close').click();
  await entry.evaluate(() => {document.querySelectorAll('input.points')[2].value='9';});
  await previewFill();
  assert.equal(await entry.locator('.lf-confirm').isDisabled(),true);
  assert.equal(await entry.locator('.lf-replace').count(),1);
  assert.deepEqual(await marks(), ['0','7','9']);
  assert.equal(await entry.evaluate(()=>window.saves),0);
  await entry.locator('.lf-replace').check();
  await entry.locator('.lf-confirm').click();
  assert.deepEqual(await marks(),['0','6','9'],'Can update an existing grade with no empty boxes');
  assert.equal(await entry.evaluate(()=>window.saves),0);
  await entry.locator('.lf-close').click();

  for (const mutation of ['score','flag','rerender','total','save','student','navigate']) {
    await entry.goto(optionc+'/fill');
    await previewFill();
    await entry.locator('.lf-replace').check();
    await entry.evaluate(change => {
      const box = document.querySelectorAll('.points')[1];
      if (change==='score') box.value='5';
      if (change==='flag') box.parentElement.insertAdjacentHTML('beforeend','<input type="checkbox" checked>');
      if (change==='rerender') box.replaceWith(box.cloneNode());
      if (change==='total') document.querySelector('table').previousElementSibling.textContent='Assignment Total Points: 12';
      if (change==='save') document.querySelector('main button').disabled=true;
      if (change==='student') box.closest('tr').cells[0].textContent='Another Student';
      if (change==='navigate') history.pushState({},'','/fill?change');
    },mutation);
    await entry.locator('.lf-confirm').click();
    assert.deepEqual(await marks(), ['', mutation==='score'?'5':'7', ''],mutation+' invalidates all selections');
    assert.equal(await entry.evaluate(()=>window.saves),0);
  }

  await entry.goto(optionc+'/fill');
  await previewFill();
  await entry.locator('.lf-replace').check();
  await entry.locator('.lf-new').first().uncheck();
  await entry.locator('.lf-confirm').click();
  assert.deepEqual(await marks(),['','6','9']);
  assert.match(await entry.locator('#lulia-fill').innerText(), /unsaved/i);
  assert.deepEqual(await entry.evaluate(()=>window.edited),[]);
  assert.equal(await entry.evaluate(()=>window.saves),0);
  await entry.locator('main button').click();
  assert.equal(await entry.evaluate(()=>window.saves),1);


  // The current assignment page puts the class and term in one heading,
  // and prefixes the selected assignment with its date.
  await entry.goto(optionc + '/assignment-grades');
  await entry.setContent(fill
    .replace('<h1>Assignment Grades</h1><p>Grade 6 Math</p>',
      '<div id="title"><span>ASSIGNMENT GRADES</span> <span>(Math 6 - Trimester 2)</span></div>')
    .replace('<label>Assignment <select><option>Equivalent fractions</option></select></label>',
      '<label>Change To: <select><option>12/15/2026 Equivalent fractions</option></select></label>' +
      '<div><a href="/assignment/12">Equivalent fractions</a></div>'));
  const setClass = name => entry.locator('#title span:last-child').evaluate((element, value) => {
    element.textContent = '(' + value + ' - Trimester 2)';
  }, name);
  await previewFill();
  assert.equal(await entry.locator('.lf-confirm').count(), 1, 'Math 6 and Grade 6 Math should match');
  assert.deepEqual(await marks(), ['', '7', ''], 'Preview does not write points');
  await setClass('Math 7');
  await entry.locator('.lf-confirm').click();
  assert.deepEqual(await marks(), ['', '7', ''], 'A changed class invalidates the preview');
  await entry.locator('.lf-close').click();
  for (const other of ['Math 7', 'Math 6 Section B']) {
    await setClass(other);
    await previewFill();
    assert.equal(await entry.locator('.lf-confirm').count(), 0, 'Cannot fill ' + other);
    assert.deepEqual(await marks(), ['', '7', '']);
    await entry.locator('.lf-close').click();
  }
  const mismatch = value => value.replace('Equivalent fractions', 'Fractions with tiles');
  await previewFill(mismatch);
  await entry.locator('.lf-class').click();
  assert.equal(await entry.locator('.lf-confirm').count(),0);
  await entry.locator('.lf-assignment').click();
  assert.equal(await entry.locator('.lf-confirm').count(),1);
  assert.deepEqual(await marks(), ['', '7', '']);
  await entry.locator('.lf-back').click();
  assert.ok(await entry.locator('.lf-go').isDisabled());
  await entry.locator('.lf-close').click();
  await previewFill(mismatch);
  assert.equal(await entry.locator('.lf-class').count(),1);
  await entry.locator('.lf-close').click();
  await entry.evaluate(() => Object.assign(document.querySelector('#title').dataset,
    {schoolName:'Practice School',accountId:'teacher1',sectionId:'section-b',schoolYear:'2026'}));
  const withId = value => mismatch(value).replace('class-a','ac31f628-57ee-41ad-9562-f2bb2171a452');
  await previewFill(withId);
  await entry.locator('.lf-remember').check();
  await entry.locator('.lf-class').click();
  await entry.locator('.lf-assignment').waitFor();
  await entry.locator('.lf-close').click();
  await previewFill(withId);
  assert.equal(await entry.locator('.lf-class').count(),0);
  assert.equal(await entry.locator('.lf-assignment').count(),1,'Remembering the class cannot approve a title');
  await entry.locator('.lf-forget').click();
  await entry.locator('.lf-class').waitFor();
  await entry.locator('.lf-close').click();
  await previewFill(withId);
  assert.equal(await entry.locator('.lf-class').count(),1);
  await entry.locator('.lf-close').click();
  await setClass('Math 6');
  await entry.evaluate(() => document.querySelector('select').add(new Option('12/01/2026 Equivalent fractions', 'another')));
  await previewFill();
  assert.equal(await entry.locator('.lf-confirm').count(), 0, 'Repeated titles with different dates are ambiguous');
  await entry.locator('.lf-close').click();
  await entry.evaluate(() => document.querySelector('select').remove(1));
  await entry.evaluate(() => {
    const control = document.querySelector('select');
    const menu = document.createElement('span');
    menu.setAttribute('role', 'combobox');
    menu.textContent = control.selectedOptions[0].textContent;
    control.replaceWith(menu);
  });
  await previewFill();
  assert.equal(await entry.locator('.lf-confirm').count(), 1, 'Visible Change To menu matches the separate title');
  await entry.locator('a[href="/assignment/12"]').evaluate(link => { link.textContent = 'Changed assignment'; });
  await entry.locator('.lf-confirm').click();
  assert.deepEqual(await marks(), ['', '7', ''], 'Changed title stops a custom menu fill');
  await entry.locator('.lf-close').click();
  await entry.locator('a[href="/assignment/12"]').evaluate(link => { link.textContent = 'Equivalent fractions'; });
  const targetLink = entry.locator('a[href*="/assignment/"]');
  const unsafe = [];
  await entry.locator('#title').evaluate(el => {el.dataset.className = 'Math 7';});
  await previewFill();
  if (await entry.locator('.lf-confirm,.lf-class,.lf-assignment').count()) unsafe.push('conflicting class');
  await entry.locator('.lf-close').click();
  await entry.locator('#title').evaluate(el => {delete el.dataset.className;});
  await targetLink.evaluate(el => {el.dataset.assignmentTitle = el.innerText;});
  await entry.locator('[role=combobox]').evaluate(el => {el.textContent = '12/15/2026 Wrong quiz';});
  await previewFill();
  if (await entry.locator('.lf-confirm,.lf-class,.lf-assignment').count()) unsafe.push('conflicting custom title');
  await entry.locator('.lf-close').click();
  await entry.locator('[role=combobox]').evaluate(el => {el.textContent = '12/15/2026 Equivalent fractions';});
  await targetLink.evaluate(el => {delete el.dataset.assignmentTitle;});
  await previewFill();
  await targetLink.evaluate(el => {el.href = '/assignment/13';});
  await entry.locator('.lf-confirm').click();
  if ((await marks())[0] !== '') unsafe.push('changed assignment link');
  await entry.locator('.lf-close').click();
  await entry.evaluate(() => {
    const boxes = document.querySelectorAll('.points');
    boxes[0].value = boxes[2].value = '';
    boxes[0].type = 'number';
  });
  await previewFill();
  const numeric = entry.locator('.points').first();
  await numeric.pressSequentially('1e');
  assert.equal(await numeric.evaluate(el=>el.validity.badInput),true);
  await entry.locator('.lf-confirm').click();
  if ((await marks())[2] !== '') unsafe.push('incomplete number');
  await entry.locator('.lf-close').click();
  assert.deepEqual(unsafe,[]);
  await numeric.fill('');
  await previewFill();
  await entry.locator('.lf-confirm').click();
  assert.deepEqual(await marks(), ['8', '7', '9'], 'Unchecked replacements keep the original value');
  assert.deepEqual(await entry.evaluate(() => window.edited), []);
  assert.equal(await entry.evaluate(() => window.saves), 0, 'The teacher still saves grades');
  // Exercise a whole transfer, using a class with mixed grades and all four OptionC flags.
  await entry.goto(optionc + '/assignment-grades');
  await entry.setContent(fill.replace('Grade 6 Math','Life Science 6B - Trimester 2')
    .replace('Equivalent fractions','Cell structure slides')
    .replace('<th>Points</th>','<th>Points</th><th>E</th><th>L</th><th>M</th><th>H</th><th>Comment</th>'));
  const sample = [['Alex Finch','',9],['Sam Grove','8',9],['Robin Moss','0',7],['Jamie Park','10',10],
    ['Parker Wells','',8,'M'],['Rory Hill','4',6,'L'],['Ali Ray','',6,'E'],['Jesse Gray','5',9,'H']];
  await entry.evaluate(rows => {
    const table = document.querySelector('table');
    table.tBodies[0].replaceChildren();
    for (const [name, before, , flag] of rows) {
      const tr = table.tBodies[0].insertRow();
      tr.insertCell().textContent = name;
      tr.insertCell().innerHTML = '<input class="points">';
      tr.querySelector('.points').value = before;
      for (const code of 'ELMH') {
        const input = document.createElement('input');
        input.type = 'checkbox';
        input.checked = code === flag;
        input.style.width = 'auto';
        tr.insertCell().append(input);
      }
      tr.insertCell().innerHTML = '<input value="Keep">';
    }
  },sample);
  await previewFill(() => ['Lulia scores\tCells working together\t10\t6th Grade Science\tscience\t9\tclass-a\treader-fill',
    ...sample.map(([name,,score]) => name + '\t' + score)].join('\n'));
  await entry.locator('.lf-class').click();
  await entry.locator('.lf-assignment').click();
  assert.equal(await entry.locator('.lf-replace').count(),2);
  assert.equal(await entry.locator('.lf-new:checked').count(),1);
  assert.equal(await entry.locator('.lf-replace:checked').count(),0);
  for (const reason of ['Missing','Excused','Late','Hidden']) assert.match(await entry.locator('.lf-result').innerText(),new RegExp(reason));
  await entry.locator('.lf-replace').first().check();
  if (process.argv[3]) await entry.screenshot({path:resolve(process.argv[3])});
  await entry.locator('.lf-confirm').click();
  assert.deepEqual(await marks(), ['9','9','0','10','','4','','5']);
  assert.equal(await entry.locator('tbody :checked').count(),4);
  assert.deepEqual(await entry.locator('tbody td:last-child input').evaluateAll(els=>els.map(el=>el.value)),Array(8).fill('Keep'));
  assert.equal(await entry.evaluate(()=>window.saves),0);
  console.log('Passed real Chrome toolbar checks for unrelated pages, blocked pop-ups, IXL, HMH and its eBook, OptionC import, and teacher-reviewed Fill.');
} finally {
  await context.close();
}
