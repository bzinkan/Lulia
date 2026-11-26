// Run against a local production Next dashboard and an isolated, fictional Moodle course.
// Set SMOKE_OUTPUT_DIR, MOODLE_COURSE_URL and MOODLE_TEST_PASSWORD. Set CHROME_BINARY
// if using system Chrome. Playwright and Chrome supporting Extensions.triggerAction are required.
// SMOKE_SCENARIO=report, resource, practice, class_growth, site_work or video_worksheet selects one path. The practice scenario
// starts a real, loopback-only practice site. Lulia's API responses are deterministic.
import assert from 'node:assert/strict';
import { mkdir, mkdtemp, realpath, rm } from 'node:fs/promises';
import { createServer } from 'node:http';
import { createRequire } from 'node:module';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createPracticeFixture } from '../../extension/scripts/practice-fixture.mjs';

const {chromium} = createRequire(import.meta.url)('playwright');
const app = new URL(process.env.SMOKE_DASHBOARD_URL || 'http://localhost:3178');
const output = process.env.SMOKE_OUTPUT_DIR;
const scenario = process.env.SMOKE_SCENARIO || 'both';
const reviewVideo = process.env.SMOKE_VIDEO_REVIEW === '1';
const videoSlides = process.env.SMOKE_VIDEO_MATERIAL === 'slides';
const local = host => ['localhost', '127.0.0.1', '[::1]'].includes(host);
assert.ok(output && local(app.hostname), 'Set SMOKE_OUTPUT_DIR and use a loopback dashboard');
assert.ok(['both', 'report', 'resource', 'practice', 'class_growth', 'site_work','video_worksheet','school_pages'].includes(scenario));
const extension = 'amkphjjhladbnifgbibnckafibhohaln';
// Optionally exercise the real results routes with the same disposable teacher and class as smoke-class-growth.
const resultApi = scenario === 'site_work' && process.env.SMOKE_API_URL ? new URL(process.env.SMOKE_API_URL) : null;
const liveSitePlan = process.env.SMOKE_SITE_LIVE_PLANNING === '1';
assert.ok(!liveSitePlan || resultApi,'Live planning requires the disposable site_work API fixture');
const plannerApi = liveSitePlan && process.env.SMOKE_SITE_PLANNER_URL ? new URL(process.env.SMOKE_SITE_PLANNER_URL) : resultApi;
assert.ok(!plannerApi || plannerApi.protocol === 'http:' && local(plannerApi.hostname));
if (resultApi) {
  assert.ok(resultApi.protocol === 'http:' && local(resultApi.hostname) && process.env.SMOKE_TOKEN);
  const res = await fetch(new URL('/api/v1/auth/me',resultApi),{
    headers:{authorization:'Bearer ' + process.env.SMOKE_TOKEN},redirect:'error'});
  assert.equal(res.status,200);
  assert.equal((await res.json()).email,'growth-pilot@test.example');
}
const teacher = resultApi ? '25000000-0000-4000-a000-000000000001' : '10000000-0000-4000-a000-100000000001';
const classId = resultApi ? '25000000-0000-4000-a000-000000000002' : '10000000-0000-4000-a000-100000000002';
const className = resultApi ? 'Math Pilot' : 'Pilot Math';
const seventhGrade = '10000000-0000-4000-a000-100000000007';
const videoClass = {class_id:seventhGrade,name:'Earth Science',subject:'Science',grade_level:'7'};
const videoTask = '/lulia/browser-tasks/' + seventhGrade;
const videoCommand = 'Find a YouTube video on the water cycle and make a worksheet for it.';
const skippedId = 'skipped0001';
const deckId='30000000-0000-4000-a000-100000000008';
const videoMaterial = {title:'Tracing water through a watershed',thread_id:'20000000-0000-4000-a000-100000000007',
  assignment_id:'30000000-0000-4000-a000-100000000007',video:{title:'Water storage in a watershed',
    url:'https://www.youtube.com/watch?v=abcdefghijk',grade_level:'7'}};
const skill = 'Comparing fractions';
const due = '2026-11-27';
const fact = {source:'ixl', method:'csv', skill, numerator:4, denominator:5, target:80, dateFrom:'2026-11-01', dateTo:'2026-11-25'};
const materials = ['Friday fractions reteach', 'Fraction exit ticket', 'Fraction models follow-up'].map((title, index) => ({
  title, thread_id:'20000000-0000-4000-a000-10000000000' + index,
  assignment_id:'30000000-0000-4000-a000-10000000000' + index,
}));
const googleUrl = 'https://classroom.google.com/c/111/a/222/details';
const draft = '/integrations/google/classroom/drafts/' + materials[0].assignment_id;
const task = '/lulia/browser-tasks/' + classId;
const coaching = '/lulia/browser-coaching/' + classId;
const practice = '/lulia/practice/' + classId;
const practiceCommand = 'Assign practice on my attached teaching site and make a follow-up worksheet about the selected skill.';
const classGrowthCommand = 'Use my IXL Score Grid and MAP scores to recommend a growth plan for each fifth grader.';
const siteCommand = 'Open the teaching activities library and save a new activity titled Fraction strips.';
const foodCommand = 'Find a food-web activity on this site and make a worksheet.';
const classCommand='Assign Food web investigation to my whole class.';
const stopCommand = 'Find a fraction activity for tomorrow.';
const followup = 'Use fraction strips to explain two equivalent fractions.';
const siteStep = task + '/site-work/step';
const siteResults = task + '/site-work/results';
const storedRuns = new Map();
let resumeStoppedStep;
const itemId = '40000000-0000-4000-a000-100000000001';
let savedItem;
const calls = [];
const errors = [];
let sentReportDetail = false;
let lastDraft;
let ixlReport;
let quillReport;

function plan(body) {
  if (body.message===foodCommand) return {steps:body.reviewed_for_request?['make_material']:['work_on_site','make_material'],
    source:'resource',topic:'Food webs',format:'worksheet',directions:'Use the observed classroom activity.'};
  if (scenario === 'site_work') return {steps:['work_on_site'],reply:'I can work through the attached teaching tab.'};
  if (body.message === classGrowthCommand) return {steps:['review_class_growth'],requested_provider:'ixl',
    reply:'Choose the IXL Score Grid and optional MAP file for your class.'};
  if (body.message === practiceCommand) {
    const verified = body.practice_outcome === 'verified';
    return {steps:verified ? ['make_material'] : ['assign_site_practice','make_material'],
      source:verified ? 'practice' : 'none', topic:body.reviewed_practice || '', format:'worksheet',
      directions:'Use a number line to model the fractions.',reply:verified ? 'I can use the confirmed practice.' : 'Choose the learner and practice in Chrome.'};
  }
  let steps;
  if (/next week/i.test(body.message)) steps = ['stage_next_week'];
  else if (/Quill/i.test(body.message)) steps = body.fact ? [] : ['review_export'];
  else if (/IXL/i.test(body.message)) steps = body.fact ? ['make_material', 'prepare_classroom'] : ['review_export'];
  else steps = body.resource ? ['make_material'] : ['find_resource'];
  return {steps, source:body.resource ? 'resource' : body.fact ? 'report' : 'none',
    requested_provider:/Quill/i.test(body.message) ? 'quill' : /IXL/i.test(body.message) ? 'ixl' : null,
    topic:skill, query:'comparing fractions', format:body.resource ? 'exit_ticket' : 'worksheet',
    directions:body.resource ? 'Compare fractions on a common number line.' : 'Reteach with a short number-line exercise.',
    due_date:due, reply:'I can help you prepare this activity.'};
}

function mock(path, method, body) {
  if (path === task + '/outcome' && method === 'POST') return {recorded:true};
  if (path === '/auth/me') return {teacher_id:teacher, name:'Pilot Teacher',email:'pilot@example.test',state_code:'MO',
    onboarding_complete:true,browser_assistant_enabled:true,browser_assistant_extension_ids:[extension]};
  if (path === '/config') return {product_mode:'launch', report_share_providers:['ixl','quill'],
    report_share_modes:{ixl:scenario === 'class_growth' ? ['lessons','growth'] : ['lessons'],quill:['lessons']},
    browser_assistant_enabled:false, report_share_extension_ids:[]};
  if (path === '/classes/') return {classes:[{class_id:classId,name:className,subject:'Math',grade_level:scenario === 'video_worksheet' ? '3' : '5'},
    ...(scenario === 'video_worksheet' ? [videoClass] : [])]};
  if (path==='/class-folders/'+classId) return {class_id:classId,name:className,students:5,subject:'Math',grade_level:'5'};
  if (path==='/lulia/browser-coaching/quill-reports') return {reports:quillReport?[quillReport]:[]};
  if (scenario === 'video_worksheet') {
    if (path === '/lulia/practice/' + seventhGrade) return {plans:[],remember:false,insights:[]};
    if (path === videoTask + '/plan') return {steps:['make_video_worksheet'],topic:'Water cycle',source:'none',
      format:'worksheet',directions:'Use the chosen video.',reply:'I’ll find a video for Earth Science.'};
    if (path === videoTask + '/video') {
      if (videoSlides && !reviewVideo && !body.excluded_video_ids?.includes(skippedId)) return {
        video:{title:'Rain and clouds',url:'https://www.youtube.com/watch?v='+skippedId,grade_level:'7'},video_source_token:'first-source'};
      if (reviewVideo && !body.excluded_video_ids?.includes(skippedId)) return {video_review:{
        title:'Floodwater in the city',url:'https://www.youtube.com/watch?v='+skippedId,grade_level:'7',reason:'Preview the flood footage for your class.',token:'first-review'}};
      if (reviewVideo && body.video_review_token!=='fixture-review') return {video_review:{
        ...videoMaterial.video,reason:'The video includes images of flood damage. Preview the footage for your class.',token:'fixture-review'}};
      return {video:{...videoMaterial.video,creator:'Fictional Earth Science',grade_level:'7'},video_source_token:'fixture-source'};
    }
    if (path === videoTask + '/material') {
      return {...videoMaterial,message:'Your water cycle worksheet is in Create.'};
    }
    if (path === videoTask+'/video-slides') return {assignment_id:deckId,title:'Water cycle discussion',video:videoMaterial.video};
    if (path === '/assignments/'+deckId) return {assignment_id:deckId,class_id:seventhGrade,title:'Water cycle discussion',status:'complete',
      output_template_id:'slide_deck',content_json:{deck:{slide_count:2}},questions:[{question_number:1,question_text:'How did rain enter the soil?'}],
      student_html:'<h1>Water cycle discussion</h1><p>How did rain enter the soil?</p>'};
    const {title,thread_id,assignment_id,video} = videoMaterial;
    const artifact = {assignment_id,title,class_id:seventhGrade,status:'complete',version:1,
      output_template_id:'worksheet',question_count:3,template_label:'Worksheet'};
    if (path === '/assignments/'+assignment_id+'/generation-status') return {assignment_id,class_id:seventhGrade,status:'complete'};
    if (path === '/assignments/' + assignment_id) return {...artifact,work_order:{browser_material:{video}},
      video_answer_sources:[{number:1,question:'What happened to the rain?',answer:'It seeped into the ground.',
        source_text:'The rain seeps into the soil beneath the surface.',kind:'video_observations',seconds:52,url:video.url + '&t=52s'}],
      student_html:'<p>What happened to the rain collected in the watershed?</p>',answer_key_html:'<p>It seeped into the ground.</p>'};
    if (path === '/create/threads/' + thread_id) return {thread_id,title,class_id:seventhGrade,
      messages:[{role:'assistant',text:'Your worksheet is ready.',artifact_id:assignment_id}],artifact_ids:[assignment_id],artifacts:{[assignment_id]:artifact}};
  }
  if (path === '/classes/' + classId + '/students') return {class_id:classId,students:scenario === 'class_growth' ?
    [{student_id:'42000000-0000-4000-a000-000000000001',display_name:'Ava Example',class_number:1}] : []};
  if (path === practice + '/growth-reports' && method === 'GET') return {reports:ixlReport ? [ixlReport] : []};
  if (scenario === 'class_growth' && path === practice + '/growth-reports' && method === 'POST') {
    ixlReport = {...body,id:body.operation_id,student_count:1,reviewed_count:1,
      students:body.students.map(row => ({...row,student_name:'Ava Example'}))};
    return ixlReport;
  }
  if (ixlReport && path === practice + '/growth-reports/' + ixlReport.id) return ixlReport;
  if (path === '/lulia/today') return {note:{headline:'Your class',lines:[]},items:savedItem ? [savedItem] : [],later:[]};
  if (path === '/dashboard/home') return {stats:{},mastery:{},today:{schedule:[]},weekly_activity:[],upcoming:[]};
  if (path === '/lulia/ask/history') return {messages:[]};
  if (path === '/next-week/focus') return {source:'none', units:[], current_unit_id:null};
  if (path === practice && method === 'GET') return {plans:[], remember:scenario === 'practice', insights:[]};
  if (path === practice + '/events' && method === 'POST') return {recorded:true};
  if (path === task + '/plan' && method === 'POST') return plan(body);
  if (path === siteStep && method === 'POST') {
    const controls = body.observation.controls;
    const ref = label => controls.find(c => c.label === label)?.ref;
    if (body.message===foodCommand) {
      const link=ref('Science activities') || ref('Food webs');
      return link?{action:{kind:'open',ref:link}}:{action:{kind:'finish',outcome:'complete'},summary:'Reviewed the meadow food web.'};
    }
    if (body.message===classCommand) {
      const has=(kind,label)=>body.history.some(step=>step.kind===kind && (!label || step.label===label));
      if (!has('click','Menu') && ref('Menu')) return {action:{kind:'click',ref:ref('Menu')}};
      if (!has('scroll') && ref('Scroll down')) return {action:{kind:'scroll',ref:ref('Scroll down')}};
      if (ref('Library')) return {action:{kind:'open',ref:ref('Library')}};
      if (!has('select') && ref('Choose recipient or class privately')) return {action:{kind:'select',ref:ref('Choose recipient or class privately')}};
      if (ref('Save')) return {action:{kind:'click',ref:ref('Save')}};
      throw new Error('Unexpected assignment controls: '+controls.map(c=>c.label).join(', '));
    }
    if (body.message === siteCommand) {
      if (ref('Activities library')) return {action:{kind:'open',ref:ref('Activities library')}};
      if (ref('Activity title') && !body.history.some(h => h.kind === 'fill')) {
        return {action:{kind:'fill',ref:ref('Activity title'),value:'Fraction strips'}};
      }
      if (ref('Save activity')) return {action:{kind:'click',ref:ref('Save activity')}};
    }
    return {action:{kind:'finish'},summary:'Reviewed the instructional activities.',recommendation:followup};
  }
  if (path === siteResults && method === 'GET') return {results:[...storedRuns.values()].reverse()};
  if (path.endsWith('/site-work/progress') || path.endsWith('/timing')) return {state:'working'};
  if (path === siteResults && method === 'POST') {
    const {receipt,summary_token,...result} = body;
    if (!storedRuns.has(result.run_id)) storedRuns.set(result.run_id,{...result,created_at:new Date().toISOString()});
    return storedRuns.get(result.run_id);
  }
  if (path === task + '/material' && method === 'POST') {
    const item = scenario === 'practice' ? materials[2] : materials[body.resource ? 1 : 0];
    return {...item,message:'The class material is ready.'};
  }
  if (path === coaching && method === 'POST') {
    if (body.fact?.source==='quill' && body.reviewed) quillReport={id:itemId,class_id:classId,class_name:className,fact:body.fact};
    savedItem = {item_id:itemId,class_id:classId,kind:'browser_coaching',title:className + ' · ' + skill,
      status:'open',body:'4 of 5 scored learners were below 80.',action:{type:'link',label:'Open in Lulia',
        href:'/dashboard?browser=1&class=' + classId + '&coaching=' + itemId}};
    return {item_id:itemId,status:savedItem.status,body:savedItem.body};
  }
  if (path === coaching + '/' + itemId && savedItem) return {...savedItem,fact};
  if (path === '/integrations/google') return {providers:{classroom:{enabled:true,connected:true,can_write:true}}};
  if (path === draft && method === 'GET') return {version:1,class_id:classId,
    courses:[{id:'111',name:className}],attachments:[{type:'pdf',label:'Private student PDF',disabled:false}]};
  if (path === draft && method === 'POST') { lastDraft = body; return {status:'draft',url:googleUrl}; }
  if (path === draft + '/preview' && lastDraft) return {preview_id:'fictional-preview',status:'draft',title:lastDraft.title,
    due_at:lastDraft.due_at,description:'Compare fractions using a number line.',recipients:'All students in Pilot Math',
    materials:[{title:'Student questions',url:'https://drive.google.com/file/d/fictional/view'}],url:googleUrl};
  if (path === draft + '/publish' && lastDraft) return {status:'published',url:googleUrl};
  if (path === '/create/threads') return {threads:[]};
  for (const item of materials) {
    const format = item === materials[1] ? 'exit_ticket' : 'worksheet';
    const artifact = {assignment_id:item.assignment_id,title:item.title,class_id:classId,
      status:'complete',version:1,output_template_id:format,question_count:3,template_label:format.replace('_',' ')};
    if (path === '/assignments/' + item.assignment_id) return artifact;
    if (path === '/create/threads/' + item.thread_id) return {...item,class_id:classId,messages:[
      {role:'assistant',text:'Student material: ' + item.title + '.',artifact_id:item.assignment_id}],
      artifacts:{[item.assignment_id]:artifact},artifact_ids:[item.assignment_id]};
  }
  return null;
}

await mkdir(output,{recursive:true});
const profile = await mkdtemp(join(output,'profile-'));
const context = await chromium.launchPersistentContext(profile,{
  executablePath:process.env.CHROME_BINARY || undefined, headless:true, viewport:{width:1440,height:900},timezoneId:'UTC',
  ignoreDefaultArgs:['--disable-extensions'],args:['--enable-unsafe-extension-debugging','--disable-background-networking'],
});
const count = (path, method = 'POST') => calls.filter(c => c.path === path && c.method === method);
const last = path => count(path).at(-1)?.body;
async function verifyThread(page, item) {
  const link = page.getByRole('link',{name:'Open material in Create'});
  assert.equal(await link.getAttribute('href'), '/create?thread=' + item.thread_id);
  const create = await context.newPage();
  try {
    await create.goto(new URL(await link.getAttribute('href'),app).href);
    await create.getByRole('heading',{name:item.title,exact:true}).waitFor();
    await create.getByRole('button',{name:'View saved sheet'}).click();
    await create.getByRole('heading',{name:item.title,level:3}).waitFor();
    assert.ok(count('/create/threads/' + item.thread_id,'GET').length);
  } finally { await create.close(); }
}
async function command(page, message) {
  await page.locator('#browser-command').fill(message);
  await page.getByRole('region',{name:'Browser task'}).getByRole('button',{name:'Ask Lulia',exact:true}).click();
}

async function report(page) {
  await command(page, 'Use my IXL results to prepare a Friday reteach and send it to Classroom.');
  const csv = 'Skill,Canary A,Canary B,Canary C,Canary D,Canary E,Canary F,Canary F\nB.2 Compare fractions,20,25,30,35,95,42,40\nA.1 Place value,95,99,91,40,95,25,40';
  await page.getByLabel('Choose a local CSV').setInputFiles({name:'canary-roster.csv',mimeType:'text/csv',buffer:Buffer.from(csv)});
  await page.getByLabel('From',{exact:true}).fill(fact.dateFrom);
  await page.getByLabel('Through',{exact:true}).fill(fact.dateTo);
  await page.getByRole('button',{name:'Review this item'}).click();
  await page.getByText(/2 ambiguous entries/).waitFor();
  assert.equal(count(task + '/plan').length,1);
  await page.getByRole('button',{name:'Confirm and use class summary'}).click();
  const preview = page.getByRole('region',{name:'Classroom publication preview'});
  await preview.getByText('All students in Pilot Math').waitFor();
  await preview.getByText(/Student questions/).waitFor();
  assert.deepEqual(last(task + '/plan').fact,fact);
  assert.equal(last(task + '/plan').reviewed_for_request,'review_export');
  assert.equal(last(task + '/material').topic,skill);
  assert.equal(count(draft).length,1);
  assert.equal(lastDraft.due_at, due + 'T23:59:00.000Z');
  assert.equal(count(draft + '/publish').length,0);
  await preview.getByRole('button',{name:'Confirm and publish to this course'}).click();
  const receipt = page.getByRole('link',{name:'Open published assignment'});
  await receipt.waitFor();
  assert.equal(await receipt.getAttribute('href'),googleUrl);
  assert.deepEqual(last(draft + '/publish'),{class_id:classId,course_id:'111',version:1,preview_id:'fictional-preview',confirmed:true});
  await page.getByRole('button',{name:'Save for later in Today'}).click();
  await page.getByRole('button',{name:'Saved in Today'}).waitFor();
  assert.deepEqual(last(coaching),{fact,reviewed:true});
  await page.getByRole('button',{name:'Open in Lulia'}).first().waitFor();
  await verifyThread(page,materials[0]);
  const today = await context.newPage();
  try {
    await today.goto(new URL('/dashboard',app).href);
    await today.getByRole('button',{name:'Open in Lulia'}).first().click();
    await today.getByRole('heading',{name:'A next step for this class'}).waitFor();
    assert.ok(count(coaching + '/' + itemId,'GET').length);
  } finally { await today.close(); }
  console.log('IXL: reviewed CSV and omissions, created worksheet, checked private Classroom draft/preview/confirmation/receipt, reopened the Today recommendation and the saved sheet in Create.');

  await page.getByRole('button',{name:'Start a new task'}).click();
  await command(page,'Review my Quill class results.');
  const form = page.getByRole('region',{name:'Class report evidence'});
  await form.getByLabel('Choose a local CSV').waitFor();
  assert.equal(await form.getByRole('combobox',{name:/^Source/}).inputValue(),'quill');
  const rows = [80,30,40,65,100].map((score,i) => ['Quill Canary ' + i,'11/18/2026','Sentence fragments',score + '%','Language','Grammar'].join(','));
  const quill = ['Student,Date,Activity,Score,Standard,Tool',...rows].join('\n');
  await form.getByLabel('Choose a local CSV').setInputFiles({name:'canary-quill.csv',mimeType:'text/csv',buffer:Buffer.from(quill)});
  await form.getByLabel('From',{exact:true}).fill(fact.dateFrom);
  await form.getByLabel('Through',{exact:true}).fill(fact.dateTo);
  await form.getByRole('button',{name:'Review this item'}).click();
  await Promise.all([
    page.waitForResponse(response => response.url().endsWith(task + '/plan') && response.request().method() === 'POST'),
    form.getByRole('button',{name:'Confirm and use class summary'}).click(),
  ]);
  await page.getByRole('link',{name:/Quill.s diagnostic practice recommendations/}).waitFor();
  assert.deepEqual(last(task + '/plan').fact,{...fact,source:'quill',skill:'Sentence fragments',numerator:3});
  console.log('Quill: reviewed dated Premium export, confirmed class-level 3/5 need and provider coaching link.');
}

async function attachSite(cdp, site, waitForSource = true) {
  await site.bringToFront();
  const {targetInfos} = await cdp.send('Target.getTargets',{filter:[{type:'tab'}]});
  const selected = targetInfos.find(target => target.url === site.url());
  assert.ok(selected);
  await cdp.send('Extensions.triggerAction',{id:extension,targetId:selected.targetId});
  // The packaged side panel is opened in a tab for stable headless DevTools targeting.
  const panel = await context.newPage();
  await panel.goto('chrome-extension://' + extension + '/sidepanel.html');
  const option = panel.locator('#class option').filter({hasText:className});
  try {await option.waitFor({state:'attached',timeout:12000});} catch(error) {
    throw new Error('Class picker unavailable: '+await panel.locator('body').innerText()+'; '+errors.join(', '),{cause:error});
  }
  await panel.selectOption('#class',await option.getAttribute('value'));
  if (waitForSource) await panel.waitForFunction(host=>document.querySelector('#workingTarget').dataset.host===host,new URL(site.url()).hostname);
  return panel;
}

async function classGrowth(page, cdp) {
  const site = await context.newPage();
  try {
    // Intercept the provider origin in Chrome so the real toolbar sees an IXL tab.
    await site.route('https://www.ixl.com/**',route => route.fulfill({contentType:'text/html',
      body:'<main>Fictional IXL dashboard · Canary private roster</main>'}));
    await site.goto('https://www.ixl.com/dashboard');
    const panel = await attachSite(cdp,site);
    await panel.getByRole('button',{name:'Import IXL Score Grid'}).click();
    await page.waitForURL(url => url.pathname === '/dashboard/growth-reports' && !!url.searchParams.get('class') && !!url.searchParams.get('import'));
    await page.getByLabel('Choose IXL CSV').waitFor();
    assert.equal(count(task + '/plan').length,0);
    await page.getByLabel('Choose IXL CSV').setInputFiles({name:'fictional-grid.csv',mimeType:'text/csv',
      buffer:Buffer.from('Skill,Ava Example\nDecimal place value,72')});
    await page.getByLabel('IXL period start').fill('2026-11-01');
    await page.getByLabel('IXL period end').fill('2026-11-25');
    await page.getByRole('button',{name:'Review class plan'}).click();
    await page.getByRole('button',{name:'Save class growth report'}).click();
    await panel.getByRole('button',{name:'Open report',exact:true}).click();
    await page.waitForURL(url => url.searchParams.get('class') === classId && url.searchParams.get('report') === ixlReport?.id);
    await page.getByRole('article',{name:'Class growth report'}).waitFor();
    assert.doesNotMatch(JSON.stringify(last(practice + '/growth-reports')),/Ava Example|fictional-grid/);
    const tabId = Number(await panel.locator('#class option:checked').getAttribute('data-tab-id'));
    assert.ok(tabId);
    await panel.getByLabel('What would you like to do?').fill(classGrowthCommand);
    await panel.getByRole('button',{name:'Ask Lulia',exact:true}).click();
    await page.waitForURL(url => url.pathname === '/dashboard/growth-reports' && !!url.searchParams.get('task'));
    await page.getByRole('region',{name:'Import class results'}).getByLabel('Choose IXL CSV').waitFor();
    await page.getByLabel('MAP Growth RIT CSV (optional)').waitFor();
    assert.equal(count(task + '/plan').length,1);
    assert.equal(last(task + '/plan').message,classGrowthCommand);
    assert.equal(last(task + '/plan').attached_provider,'ixl');
    assert.equal(count(practice + '/growth-reports').length,1);
    assert.equal(count(task + '/material').length,0);
    await panel.getByRole('button',{name:'Open dashboard',exact:true}).click();
    await panel.waitForFunction(async id => (await chrome.tabs.query({active:true,currentWindow:true}))[0]?.id === id,tabId);
    console.log('IXL class growth: direct import and the paired command opened the selected class. Open dashboard reused the same tab.');
    await site.route('https://www.quill.org/**',route=>route.fulfill({contentType:'text/html',body:'<main>Fictional Quill dashboard</main>'}));
    await site.goto('https://www.quill.org/teachers/progress_reports');
    const quillPanel=await attachSite(cdp,site);
    await quillPanel.getByRole('button',{name:'Import Quill report in Lulia'}).click();
    const quill=page.getByRole('region',{name:'Quill reports'});
    await quill.getByRole('combobox',{name:/^Evidence/}).selectOption('teacher');
    await quill.getByLabel('Instructional skill to share').selectOption({label:'Sentence fragments'});
    await quill.getByLabel('From',{exact:true}).fill('2026-11-01');
    await quill.getByLabel('Through',{exact:true}).fill('2026-11-21');
    await quill.getByLabel('Learners below target').fill('3');
    await quill.getByLabel('Learners with scores').fill('5');
    await quill.getByRole('button',{name:'Save reviewed Quill report'}).click();
    await quillPanel.getByRole('button',{name:'Open report',exact:true}).click();
    await page.waitForURL(url=>url.pathname==='/classes/'+classId && url.searchParams.get('report')===itemId);
    await quill.getByText(className+' · 3 of 5 learners scored below 80%.').waitFor();
    console.log('Quill: the extension opened the selected class importer, then reopened the exact saved class report from its receipt.');
  } finally { await site.close(); }
}

async function videoWorksheet(page, cdp) {
  const site = await context.newPage();
  await site.route('https://www.youtube.com/**',route => route.fulfill({contentType:'text/html',body:'<main>Fictional YouTube page</main>'}));
  await site.goto('https://www.youtube.com/');
  const panel = await attachSite(cdp,site);
  const pick = panel.getByRole('combobox',{name:'Lulia class'});
  const choice = pick.locator('option').filter({hasText:'Earth Science · Grade 7'});
  await choice.waitFor({state:'attached'});
  const newDashboard = context.waitForEvent('page');
  await pick.selectOption(await choice.getAttribute('value'));
  const selected = await newDashboard;
  await selected.getByRole('combobox',{name:'Class for this task'}).waitFor();
  await panel.waitForFunction(() => document.querySelector('#class').selectedOptions[0].text.includes('Earth Science · Grade 7') &&
    document.querySelector('#class').selectedOptions[0].dataset.tabId);
  assert.equal(await page.getByLabel('Class for this task').inputValue(),classId);
  await site.bringToFront();
  await panel.evaluate(command=>{
    Object.defineProperty(document,'hidden',{configurable:true,get:()=>false});
    document.querySelector('#command').value=command;
    document.querySelector('#ask').requestSubmit();
  },videoCommand);
  const worksheet = panel.getByRole('button',{name:'Open worksheet in Lulia'});
  if (reviewVideo) {
    await panel.getByRole('button',{name:'Review video in Lulia'}).click();
    const review = selected.getByRole('region',{name:'Review video'});
    await review.waitFor();
    assert.equal(await worksheet.isVisible(),false);
    await review.getByRole('link',{name:'Floodwater in the city'}).waitFor();
    assert.equal(count(videoTask + '/material').length,0);
    await review.getByRole('button',{name:'Skip this video'}).click();
    await selected.getByRole('button',{name:'Find another video for Earth Science'}).click();
    await review.getByRole('link',{name:videoMaterial.video.title}).waitFor();
    assert.equal(await review.getByRole('link',{name:videoMaterial.video.title}).getAttribute('href'),videoMaterial.video.url);
    assert.deepEqual(last(videoTask + '/video').excluded_video_ids,[skippedId]);
    assert.equal(await selected.evaluate(() => JSON.stringify(sessionStorage).includes('fixture-review')),false);
    await review.getByRole('button',{name:'Use this video for Earth Science · Grade 7'}).click();
  }
  const make=panel.getByRole('button',{name:'Make a worksheet',exact:true});
  await make.waitFor();
  if (videoSlides && !reviewVideo) {
    await site.waitForURL('https://www.youtube.com/watch?v='+skippedId);
    await panel.getByRole('button',{name:'Find another',exact:true}).evaluate(button=>button.click());
    await panel.waitForFunction(url=>document.querySelector('#worksheetVideo').href===url,videoMaterial.video.url);
    assert.deepEqual(last(videoTask+'/video').excluded_video_ids,[skippedId]);
  }
  await site.waitForURL(videoMaterial.video.url);
  assert.equal(await panel.locator('#worksheetVideo').getAttribute('href'),videoMaterial.video.url);
  await panel.getByRole('button',{name:'Find another',exact:true}).waitFor();
  await panel.getByRole('button',{name:'Make slides with questions',exact:true}).waitFor();
  for(const width of [320,400]) {
    await panel.setViewportSize({width,height:700});
    await panel.evaluate(()=>{document.documentElement.style.fontSize='125%';});
    assert.ok(await panel.evaluate(()=>document.documentElement.scrollWidth<=innerWidth &&
      document.querySelector('#ask').getBoundingClientRect().bottom<=innerHeight));
    await panel.locator('#activity summary').focus();
    await panel.keyboard.press('Enter');
    assert.equal(await panel.locator('#activity').getAttribute('open'),'');
    await panel.keyboard.press('Enter');
    assert.equal(await panel.locator('#activity').getAttribute('open'),null);
    await panel.evaluate(()=>{document.activeElement.blur();document.querySelector('main').scrollTop=0;});
    await panel.screenshot({path:join(output,'video-choice-'+width+'.png')});
  }
  await panel.evaluate(()=>{document.documentElement.style.fontSize='';});
  assert.equal(count(videoTask + '/material').length,0);
  if (videoSlides) {
    await panel.getByRole('button',{name:'Make slides with questions',exact:true}).click();
    await panel.getByRole('button',{name:'Open slides in Lulia'}).click();
    await selected.waitForURL('**/assignments/'+deckId);
    await selected.getByRole('heading',{name:'Water cycle discussion',exact:true}).waitFor();
    assert.equal(count(videoTask + '/video-slides').length,1);
    assert.equal(last(videoTask+'/video-slides').video_id,'abcdefghijk');
    assert.equal(count(videoTask + '/material').length,0);
    console.log('YouTube slides: rejected video excluded, alternate opened in the original tab, teaching deck saved and opened for the selected class.');
    return;
  }
  await make.click();
  await worksheet.waitFor();
  assert.equal(count(videoTask + '/plan').length,1);
  assert.equal(last(videoTask + '/plan').attached_provider,'youtube');
  assert.equal(last(videoTask + '/plan').has_site_attachment,false);
  assert.equal(count(videoTask + '/material').length,1);
  assert.equal(last(videoTask + '/material').youtube_video,true);
  assert.equal(count(task + '/material').length,0);
  assert.equal(await panel.getByRole('button',{name:'Work on this tab'}).count(),0);
  await worksheet.click();
  await selected.getByRole('heading',{name:videoMaterial.title,exact:true}).waitFor();
  await selected.getByRole('button',{name:'View saved sheet'}).click();
  const source = selected.getByRole('link',{name:videoMaterial.video.title}).last();
  assert.equal(await source.getAttribute('href'),videoMaterial.video.url);
  await selected.getByRole('link',{name:'scan completed worksheets'}).last().waitFor();
  await selected.getByRole('button',{name:'With key'}).click();
  const moment = selected.getByRole('link',{name:'Watch at 0:52'});
  assert.equal(await moment.getAttribute('href'), videoMaterial.video.url + '&t=52s');
  await selected.getByText('Video observation',{exact:true}).click();
  await selected.getByText('The rain seeps into the soil beneath the surface.',{exact:true}).waitFor();
  console.log('YouTube worksheet: one command from the attached tab opened a saved, source-linked worksheet for the selected seventh-grade class. The original third-grade conversation stayed open.');
}

async function schoolPages(cdp) {
  const site = await context.newPage();
  const origin = 'https://curriculum.example';
  await site.route(origin + '/**',route => route.fulfill({contentType:'text/html',
    body:new URL(route.request().url()).pathname === '/community'
      ? '<main><h1>Today’s offers</h1><p>Claim your sportsbook bonus and place your bets now. Canary withheld text.</p></main>'
      : '<main><h1>Middle school history lesson</h1><p>Use primary sources to examine how rationing affected families during World War II.</p></main>'}));
  await site.goto(origin + '/history');
  async function arm(panel) {
    await panel.evaluate(()=>Object.defineProperty(document,'hidden',{configurable:true,get:()=>false}));
    await site.bringToFront();
    await panel.locator('#workTab').evaluate(button=>button.click());
  }
  const first = await attachSite(cdp,site);
  await arm(first);
  const approval = 'Use this page for Pilot Math · Grade 5';
  await first.getByRole('button',{name:approval}).waitFor();
  assert.equal(await first.getByRole('button',{name:'Ask Lulia',exact:true}).isVisible(),false);
  await first.getByRole('button',{name:'Skip this page'}).evaluate(button=>button.click());
  await first.getByRole('button',{name:approval}).waitFor({state:'hidden'});
  await first.close();
  const second = await attachSite(cdp,site);
  await arm(second);
  await second.getByRole('button',{name:approval}).evaluate(button=>button.click());
  await second.getByRole('button',{name:'Release tab'}).waitFor();
  await site.goto(origin + '/community');
  const changed = await attachSite(cdp,site);
  await arm(changed);
  await changed.getByRole('heading',{name:'Lulia blocked this page'}).waitFor();
  assert.equal(await changed.getByRole('button',{name:approval}).isVisible(),false);
  assert.doesNotMatch(await changed.locator('body').innerText(),/curriculum\.example|sportsbook|Canary/i);
  assert.doesNotMatch(await changed.evaluate(async () => JSON.stringify(await chrome.storage.session.get(null))),/sportsbook|Canary/i);
  await site.goto(origin + '/watch-porn');
  const blocked = await attachSite(cdp,site,false);
  await blocked.getByRole('heading',{name:'Lulia blocked this page'}).waitFor();
  assert.equal(await blocked.getByRole('button',{name:approval}).isVisible(),false);
  assert.equal(await blocked.getByRole('button',{name:'Work on this tab',exact:true}).isVisible(),false);
  assert.doesNotMatch(await blocked.locator('body').innerText(),/curriculum\.example|watch-porn/);
  assert.deepEqual(calls.filter(c => c.method === 'POST'),[]);
  console.log('School page safety: a fifth-grade history warning allowed a deliberate skip or approval; an unsuitable page on the same host and a prohibited URL both blocked without override. No page was sent to the dashboard API.');
}

// This site deliberately has its own native form, success notice and published policy.
async function ordinarySite(page, cdp) {
  const writes = [];
  const assignments=[];
  let showAssigned=false;
  let policyReads = 0;
  const server = createServer(async (req,res) => {
    const path = new URL(req.url,'http://localhost').pathname;
    res.setHeader('Content-Type','text/html; charset=utf-8');
    const lesson = '<p>This math lesson uses fraction strips to compare equivalent fractions.</p>';
    if (path === '/portal') res.end('<main><h1>Teaching portal</h1>'+lesson+'<a href="/activities">Activities library</a></main>');
    else if (path==='/lesson-tools') res.end('<main><h1>Teaching tools</h1>'+lesson+'<details><summary>Menu</summary><div style="height:90vh"></div>'+
      '<a href="/lessons/library">Library</a></details></main>');
    else if (path==='/lessons/library') res.end('<main><h1>My assignments</h1>'+lesson+'<form method="post" action="/assign">'+
      '<label>Activity title<input name="title" value="Food web investigation"></label>'+
      '<label>Class<select name="recipient"><option value="other">Other Class</option><option value="pilot">'+className+'</option></select></label>'+
      '<button>Save</button></form><div role="status">'+(assignments.length?'Assigned!':'')+'</div>'+
      '<table><caption>Assigned activities</caption><tr><th>Activity</th><th>Class</th></tr>'+
      '<tr><td>Food web investigation</td><td>Other Class</td></tr>'+
      (showAssigned?'<tr><td>Food web investigation</td><td>'+className+'</td></tr>':'')+'</table></main>');
    else if (path==='/assign' && req.method==='POST') {
      let data='';for await (const part of req) data+=part;
      assignments.push(Object.fromEntries(new URLSearchParams(data)));
      res.writeHead(303,{location:'/lessons/library'});res.end();
    }
    else if (path === '/science') res.end('<main><h1>Science lessons</h1><p>This science lesson offers classroom activities to explore ecosystems.</p><a href="/science/library">Science activities</a></main>');
    else if (path === '/science/library') res.end('<main><h1>Science lesson library</h1><p>This science lesson explores habitats and ecosystems.</p><a href="/science/food-webs">Food webs</a></main>');
    else if (path === '/science/food-webs') res.end('<main><h1>Meadow food webs lesson</h1><article><p>In the meadow food web, mice eat seeds and owls eat mice. In this science lesson we trace energy from plants into those animals.</p></article></main>');
    else if (path === '/activities') res.end('<main><h1>Activity builder</h1>'+lesson+'<form method="post" action="/save">' +
      '<label>Activity title<input name="title" required></label><button>Save activity</button></form>' +
      '<table><tr><td>Canary private roster</td></tr></table></main>');
    else if (path === '/save' && req.method === 'POST') {
      let data = '';
      for await (const part of req) data += part;
      writes.push(new URLSearchParams(data).get('title'));
      res.writeHead(303,{location:'/receipt'}); res.end();
    } else if (path === '/receipt') res.end('<main><h1>Activities</h1>'+lesson+'<p role="status">Activity saved</p></main>');
    else if (path === '/restricted') res.end('<main><h1>Another teaching site</h1>'+lesson+'<a href="/activities">Activities library</a>' +
      '<footer><a href="/terms">Acceptable use</a></footer></main>');
    else if (path === '/terms') { policyReads++; res.end('<main><p>Automated access is prohibited.</p></main>'); }
    else { res.writeHead(404); res.end(); }
  });
  await new Promise(resolve => server.listen(0,'127.0.0.1',resolve));
  const origin = 'http://127.0.0.1:' + server.address().port;
  const site = await context.newPage();
  let restrictedSite;
  const panels = [];
  async function attach(target = site) {
    const panel = await attachSite(cdp,target);
    panels.push(panel);
    return panel;
  }
  async function start(panel,message,target=site) {
    // The headless panel lives in a regular tab. Drive its events while the teaching tab stays active.
    await panel.evaluate(()=>Object.defineProperty(document,'hidden',{configurable:true,get:()=>false}));
    await target.bringToFront();
    await panel.locator('#workTab').waitFor();
    await panel.locator('#workTab').evaluate(button=>button.click());
    await panel.locator('#siteStop').waitFor();
    await panel.evaluate(message=>{document.querySelector('#command').value=message;document.querySelector('#ask').requestSubmit();},message);
  }
  const receipt = status => page.waitForResponse(response => response.url().endsWith(siteResults) &&
    response.request().method() === 'POST' && response.request().postDataJSON()?.status === status);
  try {
    await site.goto(origin + '/portal');
    const panel = await attach();
    await panel.waitForFunction(() => document.querySelector('#capability').textContent.includes('Work on this tab'));
    await start(panel,siteCommand);
    await site.waitForURL(origin + '/activities',{timeout:30000});
    await panel.locator('#siteReview').waitFor();
    await site.locator('#lulia-site-work-indicator').getByText(/^Lulia is working here/).waitFor();
    assert.match(await panel.locator('#siteReview').textContent(),/Fraction strips/);
    assert.equal(await panel.locator('#attention > #siteWork').isVisible(),true);
    assert.match(await panel.locator('#siteTitle').textContent(),/Fraction strips/);
    assert.match(await panel.locator('#siteTrail').textContent(),/Opened .*Activities library.*Prepared .*Activity title/i);
    assert.equal(await panel.getByRole('button',{name:'Stop task',exact:true}).count(),1);
    assert.deepEqual(writes,[]);
    await site.bringToFront();
    const [verified,completion] = await Promise.all([receipt('verified'),
      page.waitForRequest(req=>req.url().endsWith(task+'/outcome') && req.method()==='POST' && req.postDataJSON()?.outcome==='completed'),
      panel.locator('#siteConfirm').evaluate(button=>button.click())]);
    await site.waitForURL(origin + '/receipt',{timeout:30000});
    await site.getByRole('status').filter({hasText:'Activity saved'}).waitFor();
    assert.equal(verified.status(),200);
    const taskHeader='x-lulia-browser-task';
    assert.match(completion.headers()[taskHeader],/^[\da-f-]{36}$/i);
    assert.equal(completion.headers()[taskHeader],verified.request().headers()[taskHeader]);
    const {summary:savedSummary,recommendation:savedRecommendation} = await verified.json();
    assert.match(savedSummary,/Fraction strips/);
    if (resultApi) assert.ok(savedRecommendation);
    assert.deepEqual(writes,['Fraction strips']);
    await panel.waitForFunction(() => document.querySelector('#siteEvidence').textContent.includes('new site notice included “saved”'));
    assert.equal(last(siteResults).receipt.status,'verified');
    if (liveSitePlan) {
      assert.equal(count(task + '/plan').length,1);
      assert.ok(count(siteStep).length >= 3);
      console.log('Live planning: one fictional teacher command, real OpenAI page decisions, one confirmed native write and a verified API result.');
      return;
    }
    assert.deepEqual(count(siteStep).slice(0,3).map(({body})=>body.history.map(h=>h.kind)),[[],['open'],['open','fill']]);
    const [reading] = await Promise.all([receipt('complete'),start(panel,'Review these teaching activities and recommend a next lesson.')]);
    assert.equal(reading.status(),200);
    assert.equal(last(siteResults).recommendation,followup);
    await page.reload();
    await page.getByRole('button',{name:'Work with a site'}).click();
    await page.getByRole('button',{name:'Practice history'}).click();
    const history = page.getByRole('region',{name:'Teaching-site history'});
    await history.getByText(savedSummary,{exact:true}).first().waitFor();
    await history.getByText(savedRecommendation || followup,{exact:true}).first().waitFor();

    await site.goto(origin + '/activities');
    const interruptPanel = await attach();
    await Promise.all([page.waitForRequest(req => req.url().endsWith(siteStep) && req.postDataJSON()?.message === stopCommand),
      start(interruptPanel,stopCommand)]);
    const [stopped] = await Promise.all([receipt('stopped'),
      site.locator('#lulia-site-work-indicator').getByRole('button',{name:'Stop',exact:true}).click()]);
    assert.equal(stopped.status(),200);
    resumeStoppedStep?.();
    assert.deepEqual(writes,['Fraction strips']);

    await site.goto(origin+'/science');
    const food=await attach();
    await start(food,foodCommand);
    await food.locator('#share').waitFor();
    assert.match(await food.locator('#excerpt').inputValue(),/owls eat mice/);
    const previousMaterials=count(task+'/material').length;
    await site.bringToFront();
    await food.evaluate(()=>{document.querySelector('#checked').checked=true;document.querySelector('#share').requestSubmit();});
    await food.locator('#openWorksheet').waitFor();
    assert.equal(count(task+'/material').length,previousMaterials+1);
    assert.equal(last(task+'/material').resource.host,'127.0.0.1');
    assert.match(last(task+'/material').resource.excerpt,/owls eat mice/);
    console.log('Food-web source: two links, a reviewed meadow passage and a saved worksheet for the selected class.');

    await site.goto(origin+'/lesson-tools');
    const classPanel=await attach();
    await start(classPanel,classCommand);
    await classPanel.locator('#siteReview').waitFor();
    assert.equal(await classPanel.locator('#siteChoices').isVisible(),false);
    assert.match(await classPanel.locator('#siteReview').textContent(),/Food web investigation/);
    assert.ok((await classPanel.locator('#siteReview').textContent()).includes(className));
    assert.deepEqual(assignments,[]);
    const steps=count(siteStep).filter(call=>call.body.message===classCommand);
    assert.ok(steps.at(-1).body.history.some(h=>h.kind==='scroll'));
    assert.ok(!steps.some(call=>JSON.stringify(call.body.observation).includes(className)));
    await site.bringToFront();
    await classPanel.locator('#siteConfirm').evaluate(b=>b.click());
    await classPanel.getByRole('button',{name:'Check saved assignment'}).waitFor();
    assert.equal(count(siteResults).filter(call=>call.body?.summary?.includes('Food web investigation')).length,0);
    assert.deepEqual(assignments,[{title:'Food web investigation',recipient:'pilot'}]);
    showAssigned=true;
    await site.reload();
    await site.bringToFront();
    await Promise.all([receipt('verified'),classPanel.locator('#siteResume').evaluate(b=>b.click())]);
    assert.equal(assignments.length,1);
    console.log('Whole-class assignment: menu, scroll and local recipient match, one approval and one POST. A notice alone paused verification; rechecking the exact saved row verified without resubmitting.');

    // Distinct origin, explicit policy. No model step even begins for this site.
    restrictedSite = await context.newPage();
    await restrictedSite.goto(origin.replace('127.0.0.1','localhost') + '/restricted');
    const restrictions = await attach(restrictedSite);
    const before = count(siteStep).length;
    const [blocked] = await Promise.all([receipt('blocked'),start(restrictions,siteCommand,restrictedSite)]);
    assert.equal(blocked.status(),200);
    assert.match(last(siteResults).receipt.detail,/restricts automated access/i);
    await restrictions.locator('#sitePolicyLink').waitFor();
    assert.match(await restrictions.locator('#sitePolicyLink').getAttribute('href'),/\/terms$/);
    assert.ok(policyReads > 0);
    assert.equal(count(siteStep).length,before);
    assert.deepEqual(writes,['Fraction strips']);
    // Reuse the original tab too: crossing origins ends activeTab access until a fresh toolbar click.
    await site.goto(origin.replace('127.0.0.1','localhost') + '/restricted?reopened=1');
    await attach(site);
    console.log('Ordinary teaching site: multi-page navigation, staged submission, confirmed native write, checked receipt, saved recommendation, stop and published-site restriction.');
  } catch (error) {
    const panel = panels.at(-1);
    console.error('Teaching site path',new URL(site.url()).pathname,'Step actions',
      count(siteStep).map(c => c.body.history.map(s => s.kind).join('/')),
      'Saved outcomes',count(siteResults).map(c => c.body.status),'Plan commands',count(task + '/plan').map(c=>c.body.message),'Policy reads',policyReads);
    if (panel) console.error('Extension state',await panel.evaluate(async () => {
      const {id:windowId} = await chrome.windows.getCurrent();
      const s = await chrome.runtime.sendMessage({type:'state',windowId});
      return {attachment:s.attachment,pair:s.choices.some(c=>c.key===s.pair),armed:s.siteArmed,stage:s.siteWork?.stage,
        status:s.snapshot?.status,policy:s.sitePolicy?.reason,safety:s.pageSafety?.verdict,safetyReason:s.pageSafety?.reason,
        info:s.info,problem:document.querySelector('#problem')?.textContent};
    }));
    throw error;
  } finally {
    resumeStoppedStep?.();
    for (const panel of panels) await panel.close();
    await restrictedSite?.close();
    await site.close();
    await new Promise(resolve => { server.close(resolve); server.closeAllConnections(); });
  }
}

async function nativePractice(page, cdp) {
  const fixture = createPracticeFixture();
  const server = createServer((req,res) => { if (!fixture.handle(req,res)) { res.writeHead(404); res.end(); } });
  await new Promise(resolve => server.listen(0,'127.0.0.1',resolve));
  const site = await context.newPage();
  try {
    await site.goto('http://127.0.0.1:' + server.address().port + '/practice');
    const panel = await attachSite(cdp,site);
    await panel.locator('#command').fill(practiceCommand);
    await panel.locator('#ask button.primary').click();
    await page.getByRole('region',{name:'Browser task'}).getByText(practiceCommand,{exact:false}).waitFor();
    await panel.locator('#practiceStudent').selectOption({label:'Drew Rowan'});
    await panel.locator('#practiceActivity').selectOption({label:'Fraction models'});
    await panel.locator('#practiceChoices button').click();
    await panel.locator('#practiceReview').waitFor();
    const preview = await panel.locator('#practiceSummary').textContent();
    for (const detail of ['Drew Rowan','Fraction models',className,'127.0.0.1']) assert.ok(preview.includes(detail));
    assert.equal(fixture.records.length,0);
    assert.equal(count(task + '/material').length,0);
    assert.equal(count(task + '/plan').length,1);
    assert.ok(!last(task + '/plan').reviewed_practice);
    await panel.locator('#practiceAllowed').check();
    await site.bringToFront();
    await panel.locator('#confirmPractice').evaluate(button=>button.click());
    await site.waitForURL(url => url.pathname === '/practice/result');
    await site.getByRole('row').filter({hasText:'Drew Rowan'}).getByRole('cell',{name:'Assigned'}).waitFor();
    assert.deepEqual(fixture.records,[{student:'Drew Rowan',skill:'Fraction models'}]);
    assert.equal(fixture.readbacks,1);
    await page.bringToFront();
    await page.getByRole('link',{name:'Open material in Create'}).waitFor();
    await page.getByText(/The site confirmed the assignment of Fraction models/).waitFor();
    assert.equal(count(task + '/plan').length,2);
    const reviewed = last(task + '/plan');
    assert.equal(reviewed.message,practiceCommand);
    assert.equal(reviewed.reviewed_for_request,'assign_site_practice');
    assert.equal(reviewed.practice_outcome,'verified');
    assert.equal(reviewed.reviewed_practice,'Fraction models');
    assert.equal(count(task + '/material').length,1);
    assert.equal(last(task + '/material').topic,'Fraction models');
    const event = last(practice + '/events');
    assert.deepEqual(event,{provider:'site',kind:'practice_verified',event_id:event?.event_id,host:'127.0.0.1'});
    assert.match(event.event_id,/^[\da-f-]{36}$/i);
    assert.doesNotMatch(JSON.stringify(calls),/Drew|Rowan|\bu12\b|fixture-only|csrf_token/);
    await verifyThread(page, materials[2]);
    console.log('Native practice: extension command, selected student and activity, reviewed assignment, real teaching-site POST and list readback, verified scoped event, automatic follow-up worksheet and saved sheet in Create.');
  } finally {
    await site.close();
    await new Promise(resolve => {
      server.close(resolve);
      server.closeAllConnections();
    });
  }
}

async function resource(page, cdp) {
  const courseUrl = new URL(process.env.MOODLE_COURSE_URL);
  assert.ok(local(courseUrl.hostname) && process.env.MOODLE_TEST_PASSWORD,'Use a local Moodle instance with a fictional pilot account');
  const course = await context.newPage();
  await course.goto(courseUrl.origin + '/login/index.php');
  await course.locator('#username').fill('pilotteacher');
  await course.locator('#password').fill(process.env.MOODLE_TEST_PASSWORD);
  await course.locator('#loginbtn').click();
  await course.waitForURL(url => !url.pathname.includes('/login/'));
  await course.goto(courseUrl.href);
  const panel = await attachSite(cdp,course);
  const before = count(task + '/material').length;
  await panel.locator('#command').fill('Find my Moodle resource on comparing fractions and make an exit ticket.');
  await panel.locator('#ask button.primary').click();
  await course.waitForURL(url => url.pathname === '/mod/page/view.php');
  await panel.waitForFunction(() => document.querySelector('#excerpt').value.includes('common number line'));
  assert.equal(count(task + '/material').length,before);
  assert.ok(!last(task + '/plan').resource);
  await panel.locator('#checked').check();
  await panel.locator('#share button').click();
  await page.bringToFront();
  await page.getByRole('link',{name:'Open material in Create'}).waitFor();
  const sent = last(task + '/material');
  assert.equal(last(task + '/plan').reviewed_for_request,'find_resource');
  assert.deepEqual(last(task + '/plan').resource,sent.resource);
  assert.equal(sent.format,'exit_ticket');
  assert.deepEqual(Object.keys(sent.resource).sort(),['excerpt','host','reviewed','title']);
  assert.equal(sent.resource.host,courseUrl.hostname);
  assert.equal(sent.resource.reviewed,true);
  assert.match(sent.resource.excerpt,/common number line/);
  assert.equal(sent.resource.title,skill);
  await verifyThread(page,materials[1]);
  await command(page,'Add this as a follow-up for next week.');
  await page.getByRole('link',{name:'Review in Next Week'}).click();
  await page.getByText('Planning evidence is in your note. Review it before building the preview.').waitFor();
  assert.ok((await page.locator('textarea').evaluateAll(inputs => inputs.map(i => i.value))).some(s => s.includes(skill) && s.includes(courseUrl.hostname)));
  console.log('Moodle: real toolbar attachment, extension command and site search, passage approval, exit-ticket creation, Create thread and Next Week note.');
}

let page;
try {
  context.setDefaultTimeout(30000);
  context.setDefaultNavigationTimeout(240000);
  context.on('page',opened => opened.on('pageerror',error => {
    if (opened.url().startsWith(app.origin + '/') || opened.url().startsWith('chrome-extension://')) errors.push(error.message);
  }));
  context.on('request',req => { if (/canary/i.test(req.url() + (req.postData() || ''))) sentReportDetail = true; });
  await context.route('**/*',route => {
    const url = new URL(route.request().url());
    return /^https?:$/.test(url.protocol) && !local(url.hostname) ? route.abort() : route.continue();
  });
  await context.route('**/api/v1/**',async route => {
    const req = route.request(), url = new URL(req.url());
    if (!local(url.hostname)) return route.abort();
    const path = url.pathname.slice('/api/v1'.length);
    const headers = {'access-control-allow-origin':app.origin,'access-control-allow-methods':'GET,POST,PUT,OPTIONS',
      'access-control-allow-headers':'content-type,authorization,x-lulia-browser-task'};
    if (req.method() === 'OPTIONS') return route.fulfill({status:204,headers});
    const method = req.method(), body = req.postData() ? JSON.parse(req.postData()) : null;
    calls.push({method,path,body});
    if (path === siteStep && body?.message === stopCommand) await new Promise(resolve => {resumeStoppedStep = resolve;});
    if (resultApi && (path === siteResults || (liveSitePlan && [task + '/plan',siteStep].includes(path)))) {
      try {
        const response = await fetch(new URL(url.pathname,path === siteResults ? resultApi : plannerApi),{
          method,headers:{authorization:'Bearer ' + process.env.SMOKE_TOKEN,'content-type':'application/json'},
          body:method === 'POST' ? req.postData() : undefined,redirect:'error'});
        return route.fulfill({status:response.status,headers,contentType:'application/json',body:await response.text()});
      } catch {
        return route.fulfill({status:503,headers,json:{detail:'The local test API is unavailable.'}});
      }
    }
    const result = mock(path,method,body);
    await route.fulfill({status:result ? 200 : 404,headers,contentType:'application/json',body:JSON.stringify(result || {})});
  });
  await context.addInitScript(origin => {
    if (location.origin === origin) localStorage.setItem('lulia.auth.token','fictional-pilot-token');
  }, app.origin);
  const cdp = await context.browser().newBrowserCDPSession();
  const loaded = await cdp.send('Extensions.loadUnpacked',{path:fileURLToPath(new URL('../../extension/',import.meta.url))});
  assert.equal(loaded.id,extension);
  page = await context.newPage();
  await page.goto(new URL('/dashboard',app).href);
  await page.getByRole('button',{name:'Work with a site'}).click();
  if (scenario === 'both' || scenario === 'report') await report(page);
  if (scenario === 'both') await page.getByRole('button',{name:'Start a new task'}).click();
  if (scenario === 'both' || scenario === 'resource') await resource(page,cdp);
  if (scenario === 'practice') await nativePractice(page,cdp);
  if (scenario === 'class_growth') await classGrowth(page,cdp);
  if (scenario === 'site_work') await ordinarySite(page,cdp);
  if (scenario === 'video_worksheet') await videoWorksheet(page,cdp);
  if (scenario === 'school_pages') await schoolPages(cdp);
  assert.equal(sentReportDetail,false,'CSV names or filenames appeared in an outgoing request');
  assert.doesNotMatch(JSON.stringify(calls),/canary|fictional-pilot-token/i);
  assert.deepEqual(errors,[]);
} catch (error) {
  console.error('Dashboard route:',page?.url(),'API routes:',Array.from(new Set(calls.map(c => c.method + ' ' + c.path))).join(', '));
  const panel = context.pages().find(p => p.url() === 'chrome-extension://' + extension + '/sidepanel.html');
  if (panel) console.error('Side panel:',await panel.locator('#status, #problem').allTextContents());
  if (page?.url().startsWith(app.origin)) await page.screenshot({path:join(output,'failure.png')}).catch(() => {});
  throw error;
} finally {
  await context.close();
  const owned = await realpath(profile);
  if (dirname(owned) === await realpath(output)) await rm(owned,{recursive:true,force:true,maxRetries:3});
}
