// Runs against a fresh headless Chrome profile and two local fixture origins.
// Requires Playwright, and Chrome with Extensions.triggerAction. No real accounts or browser profiles are used.
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import { createPracticeFixture } from './practice-fixture.mjs';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
const { chromium } = require('playwright');
const bridge = await readFile(new URL('../../dashboard/src/lib/browserBridge.mjs', import.meta.url));
const taskModules = new Map(await Promise.all(['browserTask','generationProgress','siteWork','teacherSiteRequests'].map(async name =>
  ['/' + name + '.mjs',await readFile(new URL('../../dashboard/src/lib/' + name + '.mjs',import.meta.url))])));
const fixture = await readFile(new URL('../fixtures/ixl-score-grid.html', import.meta.url));
const extensionPath = fileURLToPath(new URL('..', import.meta.url));
const EXT = 'amkphjjhladbnifgbibnckafibhohaln';
const source = 'Compare fractions with unlike denominators on a common number line.';
const practice = createPracticeFixture();
const http = createServer((req, res) => {
  const url = new URL(req.url,'http://localhost');
  if (taskModules.has(url.pathname)) {res.setHeader('Content-Type','text/javascript'); return res.end(taskModules.get(url.pathname));}
  if (url.pathname === '/bridge.mjs') {res.setHeader('Content-Type','text/javascript'); return res.end(bridge);}
  res.setHeader('Content-Type','text/html; charset=utf-8');
  if (url.pathname === '/dashboard') return res.end('<main><h1>Local class</h1></main>');
  if (url.pathname === '/ixl-score-grid.html') return res.end(fixture);
  if (practice.handle(req,res)) return;
  if (url.pathname === '/course/view.php') return res.end('<main><h1>Course materials</h1><p>Find classroom activities for comparing fractions on a number line.</p><form role="search" method="GET" action="/search"><input name="q" type="search"></form></main>');
  if (url.pathname === '/search') return res.end('<main><h1>Results</h1><p>These classroom activities compare fractions on a number line.</p><a href="/mod/page/view.php?id=13">Comparing fractions</a></main>');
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
      window.practiceReceipts = [];
      window.providerCommands = [];
      const {connectBrowserBridge} = await import('/bridge.mjs');
      window.bridge = connectBrowserBridge({
        extensionIds:[id],teacherId,classId,className:classId,gradeLevel:'5',
        onReady:ready => {window.ready=ready;},
        onCommand:(text,context) => {
          window.received.push(text);
          window.providerCommands.push(context.provider);
          if (window.videoTask) return window.videoTask.command(text,context);
          window.currentTask = crypto.randomUUID();
          const video = context.provider === 'youtube';
          window.bridge.publish({taskId:window.currentTask,working:video,
            status:video ? 'Finding a video for Grade 5…' : 'Finding resource',messages:[{role:'user',text}]});
        },
        onOpenTaskResult:() => {
          const result = document.createElement('section');
          result.dataset.taskId = window.currentTask;
          result.setAttribute('aria-label','Full task results');
          result.textContent = 'Verified video for this class';
          document.querySelector('main').append(result);
        },
        onChooseVideo:(choice,taskId,videoUrl) => window.videoTask?.chooseVideo(choice,taskId,videoUrl),
        onResource:resource => window.received.push(resource),
        onSitePractice:receipt => window.practiceReceipts.push(receipt),
        onTeacherSiteRequest:msg=>window.handleTeacherSiteRequest(msg),
      });
    },{classId,id,teacherId});
    await page.waitForFunction(() => window.ready === true);
    return page;
  }
  // The normal first-run panel opens this local dashboard in the same browser window.
  const panel = await context.newPage();
  await panel.goto('chrome-extension://'+id+'/sidepanel.html');
  const loadClasses = panel.getByRole('button',{name:'Load my classes'});
  await loadClasses.waitFor({timeout:5000});
  assert.equal(await panel.locator('#class').isVisible(),false);
  await panel.evaluate(origin => chrome.storage.local.set({luliaOrigin:origin}),new URL(localApp).origin);
  const openedDashboard = context.waitForEvent('page');
  await loadClasses.click();
  const opened = await openedDashboard;
  await opened.waitForURL(localApp+'?browser=1');
  const first = await dashboard('Room 12',opened), other = await dashboard('Room 14');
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
  await panel.bringToFront();
  await panel.waitForFunction(() => document.querySelector('#class').options.length === 3);
  assert.equal(await panel.locator('#class').isVisible(),true);
  assert.equal(await loadClasses.isVisible(),false);
  assert.equal(await panel.getByRole('button',{name:'Open dashboard'}).isVisible(),true);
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
  await panel.waitForFunction(() => document.querySelector('#capability').textContent.includes('Work on this tab'));
  const watch = 'https://www.youtube.com/watch?v=a0b1C2d3_-Z';
  await first.evaluate(url => bridge.publish({taskId:'previous-video',
    worksheetThreadId:'12345678-1234-1234-1234-123456789abc',worksheetVideo:{title:'Water cycle',url}}),watch);
  const videoLink = panel.getByRole('link',{name:watch,exact:true});
  await videoLink.waitFor();
  assert.equal(await panel.locator('#videoTitle').textContent(),'Water cycle');
  assert.equal(await panel.locator('#videoLocation').textContent(),'Watch on YouTube');
  assert.ok(await videoLink.isVisible());
  assert.equal(await videoLink.getAttribute('href'),watch);
  await context.route(watch, route => route.fulfill({contentType:'text/html',body:'<h1>Source video</h1>'}));
  const [watchTab] = await Promise.all([context.waitForEvent('page'),videoLink.click()]);
  await watchTab.waitForURL(watch);
  await watchTab.close();
  await panel.bringToFront();
  await panel.locator('#command').fill('Find a resource on comparing fractions.');
  await panel.locator('#ask button.primary').click();
  await first.waitForFunction(() => window.received.length === 1);
  await panel.waitForFunction(() => document.querySelector('#status').textContent === 'Finding resource');
  assert.equal(await videoLink.count(),0);
  assert.equal(await panel.locator('#worksheetVideo').getAttribute('href'),null);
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
  assert.deepEqual(await first.evaluate(() => providerCommands),[null]);
  const practiceTab = await context.newPage();
  const practiceUrl = 'http://127.0.0.1:'+port+'/practice';
  await practiceTab.goto(practiceUrl);
  const targets = await cdp.send('Target.getTargets',{filter:[{type:'tab'}]});
  const practiceTarget = targets.targetInfos.find(t => t.url === practiceUrl);
  await cdp.send('Extensions.triggerAction',{id,targetId:practiceTarget.targetId});
  await panel.bringToFront();
  async function stagePractice(taskId,skill) {
    await first.evaluate(taskId => bridge.publish({taskId,status:'Review practice',messages:[]}),taskId);
    assert.equal(await first.evaluate(() => bridge.preparePractice()),true);
    await panel.locator('#practiceStudent').selectOption({label:'Drew Rowan'});
    await panel.locator('#practiceActivity').selectOption({label:skill});
    await panel.locator('#practiceChoices button').click();
    await panel.waitForFunction(() => !document.querySelector('#practiceReview').hidden);
    assert.equal(await panel.locator('#attention > #practice').isVisible(),true);
    const preview = await panel.locator('#practiceSummary').textContent();
    assert.ok(preview.includes('Drew Rowan') && preview.includes(skill) && preview.includes('Room 12'));
    await panel.locator('#practiceAllowed').check();
  }
  await stagePractice('practice-1','Fraction models');
  // Switching the paired class invalidates even a previously captured confirmation.
  const stale = await panel.evaluate(async () => {
    const {id:windowId} = await chrome.windows.getCurrent();
    const s = await chrome.runtime.sendMessage({type:'state',windowId});
    return {type:'confirmPractice',windowId,pair:s.pair,taskId:s.snapshot.taskId,attachmentId:s.attachment.id,nonce:s.practice.nonce,confirmed:true};
  });
  const otherKey = await panel.locator('#class option').evaluateAll(opts => opts.find(o => o.textContent.includes('Room 14')).value);
  await panel.selectOption('#class',otherKey);
  await panel.waitForFunction(() => document.querySelector('#practiceReview').hidden);
  assert.equal((await panel.evaluate(packet => chrome.runtime.sendMessage(packet),stale)).ok,false);
  assert.equal(practice.records.length,0);
  await panel.selectOption('#class',classKey);
  await panel.waitForFunction(() => document.querySelector('#status').textContent === 'Review practice');
  await stagePractice('practice-reload','Fraction models');
  await practiceTab.reload();
  await panel.waitForFunction(() => document.querySelector('#practiceReview').hidden);
  assert.equal(practice.records.length,0);
  await practiceTab.locator('select[name="learner"]').evaluate(select => select.add(new Option('Everyone','all')));
  assert.equal(await first.evaluate(() => bridge.preparePractice()),false);
  await practiceTab.reload();
  await practiceTab.locator('select[name="learner"]').evaluate(select => {
    const hidden = new Option('Hidden recipient','u99');
    hidden.style.display = 'none'; select.add(hidden);
  });
  assert.equal(await first.evaluate(() => bridge.preparePractice()),true);
  await panel.waitForFunction(() => !document.querySelector('#practiceChoices').hidden);
  assert.deepEqual(await panel.locator('#practiceStudent option').allTextContents(),['Choose…','Drew Rowan']);
  await panel.locator('#cancelPractice').click();
  await panel.waitForFunction(() => document.querySelector('#practiceChoices').hidden);
  await stagePractice('practice-1','Fraction models');
  assert.equal(practice.records.length,0);
  // The test hosts the side panel in a separate tab. Real panel clicks keep
  // the resource tab active. Exercise the return action before confirming.
  await panel.bringToFront();
  await panel.locator('#returnAttached').click();
  await panel.locator('#confirmPractice').evaluate(button=>button.click());
  await practiceTab.waitForURL(url => url.pathname === '/practice/result');
  await first.waitForFunction(() => practiceReceipts.some(r => r.status === 'verified'));
  const receipt = await first.evaluate(() => practiceReceipts.find(r => r.status === 'verified'));
  assert.deepEqual(receipt,{status:'verified',host:'127.0.0.1',practice:'Fraction models',taskId:'practice-1',receiptId:receipt.receiptId});
  assert.match(receipt.receiptId,/^[\da-f-]{36}$/);
  assert.deepEqual(practice.records,[{student:'Drew Rowan',skill:'Fraction models'}]);
  assert.deepEqual(await other.evaluate(() => practiceReceipts),[]);
  assert.deepEqual(await separate.evaluate(() => practiceReceipts),[]);
  assert.equal(await first.evaluate(() => bridge.preparePractice()),false);
  assert.equal(practice.records.length,1);
  const session = JSON.stringify(await panel.evaluate(() => chrome.storage.session.get(null)));
  for (const privateValue of ['Drew','Rowan','u12','Fraction models','fixture-only']) assert.ok(!session.includes(privateValue));
  await practiceTab.goto(practiceUrl);
  await stagePractice('practice-2','Ratio tables');
  await practiceTab.bringToFront();
  await panel.locator('#confirmPractice').evaluate(button=>button.click());
  await practiceTab.waitForURL(url => url.pathname === '/practice/no-report');
  await first.waitForFunction(() => practiceReceipts.some(r => r.taskId === 'practice-2'));
  assert.equal(await first.evaluate(() => practiceReceipts.find(r => r.taskId === 'practice-2').status),'uncertain');
  assert.equal(await first.evaluate(() => practiceReceipts.find(r => r.taskId === 'practice-2').practice),'');
  assert.equal(practice.records.length,2);
  // A later page that happens to contain the same row cannot turn an uncertain post into a verified one.
  await practiceTab.goto(practiceUrl);
  await panel.waitForFunction(() => document.querySelector('#checkPractice').hidden);
  await stagePractice('practice-delayed','Clock models');
  await practiceTab.bringToFront();
  await panel.locator('#confirmPractice').evaluate(button=>button.click());
  await Promise.race([practice.pendingPractice,new Promise((_,reject) => setTimeout(() => reject(new Error('The local site did not receive the delayed POST')),12000).unref())]);
  await panel.selectOption('#class',otherKey);
  await first.waitForFunction(() => practiceReceipts.some(r => r.taskId === 'practice-delayed' && r.status === 'uncertain'));
  practice.release();
  await practiceTab.waitForURL(url => url.pathname === '/practice/result');
  assert.deepEqual(await other.evaluate(() => practiceReceipts),[]);
  assert.equal(await first.evaluate(() => practiceReceipts.some(r => r.taskId === 'practice-2' && r.status === 'verified')),false);
  assert.equal(await first.evaluate(() => practiceReceipts.some(r => r.taskId === 'practice-delayed' && r.status === 'verified')),false);
  assert.equal(practice.records.length,3);
  await panel.selectOption('#class',classKey);
  console.log('PASS: native practice POST, exact preview, separate server readback, no duplicate submission, uncertainty, class switching, private selection and scoped dashboard receipts');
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
  await course.bringToFront();
  const fixtureTargets = await cdp.send('Target.getTargets',{filter:[{type:'tab'}]});
  const fixtureTarget = fixtureTargets.targetInfos.find(t => t.url === course.url());
  assert.ok(fixtureTarget,'The fictional report tab is available');
  await cdp.send('Extensions.triggerAction',{id,targetId:fixtureTarget.targetId});
  await panel.bringToFront();
  try {
    await panel.waitForFunction(() => !document.querySelector('#report').hidden,undefined,{timeout:12000});
  } catch (e) {
    const detail = await panel.evaluate(async () => {
      const {id:windowId} = await chrome.windows.getCurrent();
      const s = await chrome.runtime.sendMessage({type:'state',windowId});
      return {mode:s.attachment?.mode,provider:s.attachment?.provider,paired:!!s.pair,info:s.info,error:s.error,problem:document.querySelector('#problem').textContent};
    });
    throw new Error('Report fixture panel failed to update: '+JSON.stringify(detail),{cause:e});
  }
  assert.equal(await first.evaluate(() => bridge.preparePractice()),false);
  await panel.locator('#command').fill('What should I do for this student here?');
  await panel.locator('#ask button.primary').click();
  await first.waitForFunction(() => providerCommands.includes('ixl'));
  await panel.waitForFunction(() => document.querySelector('#status').textContent === 'Finding resource');
  await panel.locator('#report').click();
  await first.waitForFunction(() => window.reports.length === 1);
  assert.equal(await first.evaluate(() => reports[0].provider),'ixl');
  assert.deepEqual(await other.evaluate(() => reports),[]);
  const data = await panel.evaluate(() => chrome.storage.session.get(null));
  assert.ok(!JSON.stringify(data).includes(source));
  assert.ok(!JSON.stringify(data).includes('Avery Brooks'));
  assert.ok(!Object.keys(data).some(key => key.startsWith('browser.report.')));
  // These vendor-origin documents are fulfilled by this test, without vendor requests or accounts.
  for (const [provider,url,practiceRef] of [['ixl','https://www.ixl.com/math','Z3K'],['quill','https://www.quill.org/teachers/classrooms/dashboard','Comma placement']]) {
    await course.route(new URL(url).origin+'/**',route => route.fulfill({contentType:'text/html',body:'<main>Teacher workspace fixture</main>'}));
    await course.goto(url);
    await course.bringToFront();
    const tabs = await cdp.send('Target.getTargets',{filter:[{type:'tab'}]});
    await cdp.send('Extensions.triggerAction',{id,targetId:tabs.targetInfos.find(t => t.url === url).targetId});
    await panel.bringToFront();
    await panel.waitForFunction(host => document.querySelector('#workingTarget').dataset.host===host,new URL(url).hostname);
    assert.match(await panel.locator('#capability').textContent(),provider==='ixl' ? /You suggest.*in IXL/ : /You choose.*in Quill/);
    const plan = {provider,practiceRef,evidenceKind:'diagnostic'};
    assert.equal(await other.evaluate(plan => bridge.showProviderSteps(plan),plan),false);
    assert.equal(await first.evaluate(plan => bridge.showProviderSteps(plan),plan),true);
    await panel.bringToFront();
    await panel.waitForFunction(value => !document.querySelector('#providerSteps').hidden && document.querySelector('#providerPractice').textContent === value,practiceRef);
    assert.equal(await panel.locator('#attention > #provider').isVisible(),true);
    assert.ok((await panel.locator('#providerDirections').textContent()).includes(provider === 'ixl' ? 'star' : 'Practice Recommendations'));
    assert.equal(await first.evaluate(() => bridge.preparePractice()),false);
    assert.equal(await panel.evaluate(() => document.querySelector('#practice').hidden),true);
    const saved = JSON.stringify(await panel.evaluate(() => chrome.storage.session.get(null)));
    assert.ok(!saved.includes(practiceRef));
    await first.evaluate(() => bridge.clearProviderSteps());
    await panel.waitForFunction(() => document.querySelector('#providerSteps').hidden);
    assert.equal(await panel.locator('#quillNavigation').isVisible(),provider === 'quill');
    if (provider === 'quill') {
      await panel.locator('#quillDiagnostics').click();
      await course.waitForURL('https://www.quill.org/teachers/progress_reports/diagnostic_reports');
      await panel.bringToFront();
      await panel.locator('#command').fill('Open Assign Activities');
      await panel.locator('#ask button.primary').click();
      await course.waitForURL('https://www.quill.org/assign');
    }
  }
  console.log('PASS: IXL and Quill guides, paired delivery, scoped clearing and Quill navigation by button and command');
  // Only the fictional Lulia API is used for this handoff. Intercept the provider
  // document before navigation so no ClassDojo account or remote server is touched.
  const dojoURL='https://teach.classdojo.com/classes/demo';
  await course.route('https://teach.classdojo.com/**',route=>route.fulfill({contentType:'text/html',
    body:'<main><h1>ClassDojo fixture</h1><button id="points">Give feedback</button></main>'}));
  const dojoCalls=[], confirmed=new Set();
  const dojoRows=[
    {studentId:'a',name:'Ada Example',approved:true,earned:0},
    {studentId:'b',name:'Ben Example',approved:true,earned:8},
    {studentId:'c',name:'Cam Example',approved:false,earned:8},
  ];
  await first.route('**/classdojo/*',async route=>{
    const req=route.request(), input=req.postDataJSON(), path=new URL(req.url()).pathname;
    assert.match(path,/\/Room%2012\/teacher-sites\/classdojo\/(source|confirm)$/);
    assert.equal(req.method(),'POST');
    const operation=req.headers()['x-smoke-operation'];
    dojoCalls.push({path,input,operation});
    if (path.endsWith('/confirm')) {
      assert.deepEqual(input,{assignmentId:'decimals',revision:'score-1',studentIds:['a']});
      confirmed.add('a');
      return route.fulfill({json:{awarded:[...confirmed]}});
    }
    const roster=dojoRows.map(({studentId,name,approved})=>({studentId,name,approved}));
    return route.fulfill({json:{source:{assignmentId:'decimals',title:'Decimal addition',revision:'score-1',rows:roster},
      awarded:[...confirmed]}});
  });
  await first.evaluate(async()=>{
    const {teacherSiteRequest}=await import('/teacherSiteRequests.mjs');
    window.handleTeacherSiteRequest=msg=>teacherSiteRequest(async(path,body,operationId)=>{
      const response=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-Smoke-Operation':operationId},
        body:JSON.stringify(body)});
      return response.json();
    },'Room 12',msg);
  });
  await course.goto(dojoURL);
  await course.evaluate(()=>{
    window.providerClicks=0;
    document.addEventListener('click',()=>window.providerClicks++);
  });
  await course.bringToFront();
  const dojoTab=(await cdp.send('Target.getTargets',{filter:[{type:'tab'}]})).targetInfos.find(t=>t.url===dojoURL);
  await cdp.send('Extensions.triggerAction',{id,targetId:dojoTab.targetId});
  await panel.bringToFront();
  await panel.locator('#dojoChecklist').waitFor();
  await panel.locator('#command').fill('Give my fifth graders a point for completed decimal work');
  await panel.locator('#ask button.primary').click();
  await panel.locator('#dojoStatus').filter({hasText:'2 ready'}).waitFor();
  assert.equal(await panel.locator('#dojoRows input').count(),2);
  await panel.getByLabel('Ben Example').uncheck();
  await panel.getByRole('button',{name:'I awarded these points'}).click();
  await panel.locator('#dojoStatus').filter({hasText:'Teacher confirmed'}).waitFor();
  await panel.locator('#dojoStart').click();
  await panel.locator('#dojoStatus').filter({hasText:'1 already confirmed'}).waitFor();
  assert.equal(await panel.getByLabel('Ada Example').isDisabled(),true);
  assert.equal(await panel.getByLabel('Ben Example').isChecked(),true);
  assert.equal(await panel.getByLabel('Cam Example').count(),0);
  assert.equal(dojoCalls.length,3);
  assert.equal(dojoCalls[0].operation,dojoCalls[1].operation);
  assert.notEqual(dojoCalls[0].operation,dojoCalls[2].operation);
  assert.equal(await course.evaluate(()=>window.providerClicks),0);
  assert.equal(course.url(),dojoURL);
  console.log('PASS: ClassDojo teacher handoff includes an approved zero, skips a pending grade, records only the selected award and remembers it on a repeat request');
  // Submit through the actual side panel and hold the dashboard response so the
  // native progress state can be checked before the verified source arrives.
  const videoRoom = await dashboard('Food webs class');
  await panel.waitForFunction(() => [...document.querySelector('#class').options].some(o => o.textContent.includes('Food webs class')));
  const foodClassKey = await panel.locator('#class option').evaluateAll(options => options.find(o => o.textContent.includes('Food webs class')).value);
  await panel.selectOption('#class',foodClassKey);
  const youtubeHome = 'https://www.youtube.com/';
  const foodWebs = {title:'Food webs in a pond',url:'https://www.youtube.com/watch?v=FoodWeb5abc'};
  const forest = {title:'Forest food webs',url:'https://www.youtube.com/watch?v=Forest5abcd'};
  const ocean = {title:'Ocean food webs',url:'https://www.youtube.com/watch?v=Ocean5abcde'};
  const deck = '52123f00-1234-4234-a234-123456789abc';
  await videoRoom.evaluate(async ({sources,deck}) => {
    const {createBrowserTask,panelSnapshot} = await import('/browserTask.mjs');
    window.videoCalls = [];
    window.videoTask = createBrowserTask({classId:'Food webs class',
      changed:state => {
        window.currentTask = state.taskId;
        window.bridge.publish(panelSnapshot(state));
      },
      api:async (path,body) => {
        window.videoCalls.push({path,body});
        if (path.endsWith('/plan')) return {topic:'food webs',directions:'Use examples from the video.',
          steps:[body.message.includes('worksheet') ? 'make_video_worksheet' : 'find_video'],reply:'Finding a video.'};
        const sourceId = source => new URL(source.url).searchParams.get('v');
        if (path.endsWith('/video')) {
          const source = sources.find(s => !body.excluded_video_ids?.includes(sourceId(s)));
          if (!source) throw Error('No more fixture videos.');
          if (window.videoCalls.filter(c => c.path.endsWith('/video')).length === 1)
            await new Promise(resolve => {window.releaseFirstVideo = resolve;});
          return {video:source,video_source_token:'checked-' + sourceId(source)};
        }
        const video = sources.find(s => sourceId(s) === body.video_id);
        if (!video || body.video_source_token !== 'checked-' + body.video_id) throw Error('Wrong source accepted');
        if (path.endsWith('/material')) return {video,thread_id:crypto.randomUUID(),assignment_id:crypto.randomUUID()};
        if (!path.endsWith('/video-slides')) throw Error('Unexpected route ' + path);
        await new Promise(resolve => {window.releaseDeck = resolve;});
        return {video,assignment_id:deck};
      }});
  },{sources:[foodWebs,forest,ocean],deck});
  await course.route(youtubeHome+'**', route => route.fulfill({contentType:'text/html',body:'<main>YouTube teaching fixture</main>'}));
  await course.goto(youtubeHome);
  await course.bringToFront();
  const youtubeTabs = await cdp.send('Target.getTargets',{filter:[{type:'tab'}]});
  const youtubeTarget = youtubeTabs.targetInfos.find(t => t.url === youtubeHome);
  await cdp.send('Extensions.triggerAction',{id,targetId:youtubeTarget.targetId});
  await panel.bringToFront();
  await panel.waitForFunction(() => document.querySelector('#workingTarget').dataset.host.endsWith('youtube.com'));
  const newTabs = [];
  const detectNewTab = page => newTabs.push(page);
  context.on('page',detectNewTab);
  const videoCommand = 'Find a food webs video for my class and make a worksheet.';
  await panel.locator('#command').fill(videoCommand);
  await panel.locator('#ask button.primary').click();
  await videoRoom.waitForFunction(text => received.at(-1) === text && providerCommands.at(-1) === 'youtube',videoCommand);
  await panel.waitForFunction(() => !document.querySelector('#working').hidden &&
    document.querySelector('#status').textContent.includes('Finding a YouTube video'));
  assert.ok(await panel.locator('#working').isVisible());
  assert.ok(await panel.locator('#ask button.primary').isDisabled());
  assert.equal(course.url(),youtubeHome);
  const sourceTask = await videoRoom.evaluate(() => {window.releaseFirstVideo(); return window.currentTask;});
  await course.waitForURL(foodWebs.url);
  const finalTabs = await cdp.send('Target.getTargets',{filter:[{type:'tab'}]});
  assert.equal(finalTabs.targetInfos.find(t => t.url === foodWebs.url).targetId,youtubeTarget.targetId);
  await panel.getByRole('link',{name:foodWebs.url,exact:true}).waitFor();
  assert.equal(await panel.locator('#worksheetVideo').getAttribute('href'),foodWebs.url);
  assert.equal(await panel.locator('#videoTitle').textContent(),foodWebs.title);
  await panel.waitForFunction(() => document.querySelector('#videoLocation').textContent === 'Open in your YouTube tab');
  assert.ok(await panel.locator('#videoResult').isVisible());
  assert.ok(await panel.evaluate(() => Boolean(document.querySelector('#videoResult').compareDocumentPosition(
    document.querySelector('#messages')) & Node.DOCUMENT_POSITION_FOLLOWING)));
  const pairedTabId = await panel.evaluate(async () => {
    const {id:windowId} = await chrome.windows.getCurrent();
    const state = await chrome.runtime.sendMessage({type:'state',windowId});
    return state.choices.find(choice => choice.key === state.pair).tabId;
  });
  await panel.getByRole('button',{name:'View full results in Lulia',exact:true}).click();
  const fullResult = videoRoom.getByRole('region',{name:'Full task results'});
  await fullResult.waitFor();
  assert.equal(await fullResult.getAttribute('data-task-id'),sourceTask);
  assert.equal(await panel.evaluate(async () => (await chrome.tabs.query({active:true,currentWindow:true}))[0].id),pairedTabId);
  assert.equal(await first.getByRole('region',{name:'Full task results'}).count(),0);
  await panel.bringToFront();
  assert.equal(await panel.locator('#working').isVisible(),false);
  assert.equal(await panel.locator('#openWorksheet').isVisible(),false);
  assert.ok(await panel.locator('#ask button.primary').isEnabled());
  const another = panel.getByRole('button',{name:'Find another',exact:true});
  const worksheet = panel.getByRole('button',{name:'Make a worksheet',exact:true});
  const slides = panel.getByRole('button',{name:'Make slides with questions',exact:true});
  await another.waitFor();
  assert.ok(await worksheet.isVisible() && await slides.isVisible());
  assert.equal(await videoRoom.evaluate(() => videoCalls.some(c => /\/(material|video-slides)$/.test(c.path))),false);
  await another.click();
  await course.waitForURL(forest.url);
  await panel.getByRole('link',{name:forest.url,exact:true}).waitFor();
  await panel.locator('#command').fill('No, find another');
  await panel.locator('#ask button.primary').click();
  await course.waitForURL(ocean.url);
  await panel.getByRole('link',{name:ocean.url,exact:true}).waitFor();
  assert.deepEqual(await videoRoom.evaluate(() => videoCalls.filter(c => c.path.endsWith('/video')).at(-1).body.excluded_video_ids),
    ['FoodWeb5abc','Forest5abcd']);
  assert.equal(await videoRoom.evaluate(() => videoCalls.some(c => /\/(material|video-slides)$/.test(c.path))),false);
  await worksheet.click();
  await videoRoom.waitForFunction(() => videoTask.state().worksheetState === 'pending');
  await videoRoom.evaluate(() => {
    const {material,taskId}=videoTask.state();
    videoTask.worksheetProgress(taskId,material.assignment_id,{status:'complete'});
  });
  await panel.getByRole('button',{name:'Open worksheet in Lulia',exact:true}).waitFor();
  assert.equal(await videoRoom.evaluate(() => videoCalls.find(c => c.path.endsWith('/material')).body.video_id),'Ocean5abcde');
  // Start a separate search. Its worksheet and slide choices must not act on the previous search.
  await panel.locator('#command').fill('Find a food webs video for tomorrow');
  await panel.locator('#ask button.primary').click();
  await course.waitForURL(foodWebs.url);
  await slides.click();
  await videoRoom.waitForFunction(() => typeof window.releaseDeck === 'function');
  await panel.waitForFunction(() => !document.querySelector('#working').hidden);
  assert.equal(await videoRoom.evaluate(() => videoCalls.find(c => c.path.endsWith('/video-slides')).body.video_id),'FoodWeb5abc');
  await videoRoom.evaluate(() => window.releaseDeck());
  const openSlides = panel.getByRole('button',{name:'Open slides in Lulia'});
  await openSlides.waitFor();
  assert.equal(await panel.locator('#working').isVisible(),false);
  assert.equal(await panel.locator('#worksheetVideo').getAttribute('href'),foodWebs.url);
  await openSlides.click();
  await videoRoom.waitForURL(new URL('/assignments/'+deck,localApp).href);
  assert.equal(first.url(),localApp);
  assert.equal(course.url(),foodWebs.url);
  context.off('page',detectNewTab);
  assert.equal(newTabs.length,0);
  await panel.bringToFront();
  await panel.selectOption('#class',classKey);
  console.log('PASS: teacher previews three distinct videos in the same tab, chooses the worksheet source, and makes slides from another approved video in the paired class');
  // Deliberately overlap the two app registrations, as can happen during an auth
  // transition. The older connection must stay retired after its retry interval.
  await first.evaluate(async id => {
    const {connectBrowserBridge} = await import('/bridge.mjs');
    window.replacement = connectBrowserBridge({extensionIds:[id],teacherId:'new-teacher',
      classId:'Room 20',className:'Room 20',gradeLevel:'5',onReady:value => {window.newReady=value;}});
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
  practice.release();
  if (context) await context.close();
  await new Promise(resolve => http.close(resolve));
}
