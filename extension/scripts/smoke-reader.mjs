// Run the built reader through Chrome's toolbar in an isolated, offline browser.
// Pass the unpacked build directory, and optionally a path for the Store screenshot.
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { resolve } from 'node:path';
import { readGrid } from '../../dashboard/src/lib/ixlGrid.mjs';
import { readHmh } from '../../dashboard/src/lib/hmhContents.mjs';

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

const report = `<h1>Math Gradebook</h1><table aria-label="Class grades"><tr><th>Student</th><th data-points-possible="10">Fractions</th></tr>
<tr><td>Alex Finch</td><td>8</td></tr></table>`;
const book = `<title>Grade 6 Science</title><iframe></iframe><script>
  function show(){const page=location.hash.match(/^#(pagefm\\d+)\\//);if(page)document.querySelector('iframe').src=page[1]+'.xhtml'}
  addEventListener('hashchange',show);show();
</script>`;

try {
  await context.route('**/*', async route => {
    const url = new URL(route.request().url());
    if (url.protocol === 'chrome-extension:') return route.continue();
    let html;
    if (url.origin === lulia) html = receiver;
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
    if (html === undefined) return route.abort();
    await route.fulfill({ contentType:'text/html', body:html });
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
  const click = async page => {
    await page.bringToFront();
    const {targetInfos} = await cdp.send('Target.getTargets', {filter:[{type:'tab'}]});
    const target = targetInfos.find(info => info.url === page.url());
    assert.ok(target, 'a real Chrome tab for ' + page.url());
    await cdp.send('Extensions.triggerAction', {id, targetId:target.targetId});
  };
  const receipt = async (popup, type) => {
    await popup.waitForFunction(t => window.receipts?.some(r => r.type === t), type);
    return popup.evaluate(t => window.receipts.find(r => r.type === t), type);
  };

  const outside = await open('https://unrelated.example/');
  await outside.evaluate(() => {
    window.mutations = 0; window.clipReads = 0;
    new MutationObserver(records => {window.mutations += records.length}).observe(document, {subtree:true,childList:true,attributes:true});
    Object.defineProperty(navigator, 'clipboard', {value:{readText:()=>{window.clipReads++;return Promise.resolve('')}}});
  });
  await click(outside);
  await worker.evaluate(async () => {
    const [tab] = await chrome.tabs.query({url:'https://unrelated.example/*'});
    if (!tab) throw new Error('No temporary activeTab grant for unsupported fixture');
    for (let i=0; i<50; i++) {
      if (await chrome.action.getBadgeText({tabId:tab.id}) === '?') return;
      await new Promise(resolve => setTimeout(resolve,50));
    }
    throw new Error('Missing unsupported-page feedback on tab '+tab.id+' ('+await chrome.action.getTitle({tabId:tab.id})+')');
  });
  assert.deepEqual(await outside.evaluate(() => [window.mutations,window.clipReads]),[0,0]);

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
  await click(grid);
  const gridWindow = grid.waitForEvent('popup');
  await grid.getByRole('button',{name:'Send to Lulia'}).click();
  const gridReceipt = await receipt(await gridWindow,'lulia-ixl-grid');
  assert.equal(gridReceipt.grid.students[0].firstName, 'Alex');
  assert.equal(gridReceipt.via, 'extension');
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
  await click(secondGrid);
  let secondReceived = false;
  for (let i = 0; i < 60 && !secondReceived; i++) {
    for (const p of context.pages().filter(page=>page.url().startsWith(lulia+'/grades/ixl'))) {
      secondReceived = await p.evaluate(() => window.receipts?.some(r=>r.grid?.students?.[0]?.firstName === 'Robin'));
      if (secondReceived) break;
    }
    if (!secondReceived) await new Promise(resolve=>setTimeout(resolve,100));
  }
  assert.ok(secondReceived, 'the Score Grid from the second source reaches its own receiver');

  const gradebook = await open(optionc+'/gradebook');
  const gradeWindow = gradebook.waitForEvent('popup');
  await click(gradebook);
  const gradeReceipt = await receipt(await gradeWindow,'lulia-optionc-grades');
  assert.deepEqual(gradeReceipt.report.rows[0],{name:'Alex Finch',scores:['8']});
  assert.equal(gradeReceipt.via,'extension');

  const program = await open(hmh+'/ui/#/discover/SCI');
  const programWindow = program.waitForEvent('popup');
  await click(program);
  const programReceipt = await receipt(await programWindow,'lulia-hmh-hello');
  assert.deepEqual(readHmh(programReceipt.reading).lessons.map(row=>row.title),['Clouds','Rain']);
  assert.equal(programReceipt.via,'extension');
  const ebook = await open(hmh+'/content/science/epub/SCI6/#original');
  await click(ebook);
  // Chrome may open another named window or reuse the previous HMH receiver.
  let bookResult;
  for (let i = 0; i < 100 && !bookResult; i++) {
    for (const receiverPage of context.pages().filter(p => p.url().startsWith(lulia + '/curriculum/hmh'))) {
      bookResult = await receiverPage.evaluate(() => window.receipts?.find(r => r.type === 'lulia-hmh-book'));
      if (bookResult) break;
    }
    if (!bookResult) await new Promise(resolve => setTimeout(resolve, 100));
  }
  assert.match(bookResult?.book.pages[0]?.text || '', /Clouds 12/);
  await ebook.waitForFunction(()=>location.hash==='#original');

  const entry = await open(optionc+'/fill');
  await click(entry);
  await entry.locator('.lf-text').fill('Lulia scores\tEquivalent fractions\t10\tGrade 6 Math\tmath\nAlex Finch\t8\nSam Grove\t7\nRobin Moss\t9');
  await entry.locator('.lf-go').click();
  assert.deepEqual(await entry.locator('input.points').evaluateAll(inputs=>inputs.map(x=>x.value)), ['8','7','9']);
  assert.deepEqual(await entry.evaluate(()=>window.edited),['Alex Finch','Robin Moss']);
  assert.equal(await entry.evaluate(()=>window.saves),0);
  if (process.argv[3]) await entry.screenshot({path:resolve(process.argv[3])});
  console.log('Passed real Chrome toolbar checks for unrelated pages, blocked pop-ups, IXL, HMH and its eBook, OptionC import, and teacher-reviewed Fill.');
} finally {
  await context.close();
}
