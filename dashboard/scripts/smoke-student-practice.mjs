// Start the local dashboard, set SMOKE_DASHBOARD_URL (and CHROME_BINARY for system Chrome).
// The teacher, student, report, recommendations and API responses in this smoke are fictional.
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';

const {chromium} = createRequire(import.meta.url)('playwright');
const app = new URL(process.env.SMOKE_DASHBOARD_URL || 'http://localhost:3189');
const loopback = host => ['localhost','127.0.0.1','[::1]'].includes(host);
assert.ok(loopback(app.hostname), 'Use the local dashboard');
const teacher = '10000000-0000-4000-a000-100000000001';
const classId = '10000000-0000-4000-a000-100000000002';
const student = {student_id:'10000000-0000-4000-a000-100000000003', display_name:'Synthetic Learner',class_number:3};
const tasks = '/lulia/browser-tasks/' + classId;
const practice = '/lulia/practice/' + classId;
const material = {assignment_id:'20000000-0000-4000-a000-100000000001',thread_id:'30000000-0000-4000-a000-100000000002',message:'The follow-up is ready.'};
const calls = [];
const plans = [];
const errors = [];
const insights = [{provider:'ixl',text:'You reviewed individual IXL practice plans with Lulia on 2 days in the past 30 days. Compare a new diagnostic with an earlier plan before selecting more practice.'}];
let remember = true;

function response(path, method, body) {
  if (path === '/auth/me') return {teacher_id:teacher,name:'Synthetic Teacher',state_code:'MO',onboarding_complete:true};
  if (path === '/config') return {product_mode:'launch',browser_assistant_enabled:true,report_share_providers:['ixl','quill'],
    report_share_modes:{ixl:['growth','lessons'],quill:['growth','lessons']},report_share_extension_ids:[]};
  if (path === '/classes/') return {classes:[{class_id:classId,name:'Practice Pilot',grade_level:'5',subject:'ELA'}]};
  if (path === '/classes/' + classId + '/students') return {class_id:classId,students:[student]};
  if (path === '/lulia/today') return {note:{headline:'Practice Pilot',lines:[]},items:[],later:[]};
  if (path === '/dashboard/home') return {stats:{},mastery:{},today:{schedule:[]},weekly_activity:[],upcoming:[]};
  if (path === '/lulia/ask/history') return {messages:[]};
  if (path === '/next-week/focus') return {source:'none',units:[],current_unit_id:null};
  if (path === practice && method === 'GET') return {remember,insights:remember ? insights : [],plans};
  if (path === practice + '/preferences' && method === 'PUT') { remember = body.remember; return {remember}; }
  if (path === practice + '/events' && method === 'POST') return {recorded:remember};
  if (path === practice + '/plans' && method === 'POST') {
    const {operation_id, ...fields} = body;
    const plan = {id:operation_id, ...fields,student_name:student.display_name,status:'prepared',created_at:'2026-11-25T10:00:00Z'};
    plans.unshift(plan);
    return plan;
  }
  if (path.startsWith(practice + '/plans/') && path.endsWith('/checks') && method === 'POST') {
    const plan = plans.find(p => path === practice + '/plans/' + p.id + '/checks');
    assert.equal(body.item,plan.baseline.item);
    const {date_from,date_to,score} = body;
    plan.checks = [{date_from,date_to,score}];
    return plan.checks[0];
  }
  if (path.startsWith(practice + '/plans/') && path.endsWith('/teacher-confirmation') && method === 'POST') {
    const plan = plans.find(p => path === practice + '/plans/' + p.id + '/teacher-confirmation');
    if (plan && body.confirmed === true) { plan.status = 'teacher_reported'; return plan; }
  }
  if (path === tasks + '/plan' && method === 'POST') {
    if (/follow-up/i.test(body.message)) return {steps:['make_material'],source:'none',topic:'Comparing fractions',format:'worksheet',directions:'Practice with number lines.'};
    return {steps:['review_student_practice'],source:'none',requested_provider:/quill/i.test(body.message) ? 'quill' : 'ixl'};
  }
  if (path === tasks + '/material' && method === 'POST') return material;
  if (path === tasks + '/outcome' && method === 'POST') return {recorded:true};
  return null;
}

const browser = await chromium.launch({executablePath:process.env.CHROME_BINARY || undefined,
  args:['--disable-background-networking'],headless:true});
let page;
try {
  const context = await browser.newContext({viewport:{width:1400,height:900}});
  context.setDefaultTimeout(30000);
  await context.route('**/*', async route => {
    const req = route.request();
    const url = new URL(req.url());
    if (!loopback(url.hostname)) return route.abort();
    if (!url.pathname.startsWith('/api/v1/')) return route.continue();
    const path = url.pathname.slice('/api/v1'.length);
    const headers = {'access-control-allow-origin':app.origin,'access-control-allow-methods':'GET,POST,PUT,OPTIONS',
      'access-control-allow-headers':'content-type,authorization,x-lulia-browser-task'};
    if (req.method() === 'OPTIONS') return route.fulfill({status:204,headers});
    const method = req.method(), body = req.postDataJSON();
    calls.push({path, method, body});
    const result = response(path, method, body);
    return route.fulfill({headers, status:result ? 200 : 404, contentType:'application/json',body:JSON.stringify(result || {})});
  });
  await context.addInitScript(origin => {
    if (location.origin === origin) localStorage.setItem('lulia.auth.token','fictional-test-token');
  },app.origin);
  page = await context.newPage();
  page.on('pageerror', e => errors.push(e.message));
  await page.goto(new URL('/dashboard',app).href, {timeout:180000});
  await page.getByRole('button',{name:/^Open Lulia\./}).click();
  await page.getByRole('button',{name:'Work with a site'}).click();
  const task = page.getByRole('region',{name:'Browser task'});
  const review = task.getByRole('region',{name:'Individual practice review'});
  const history = task.getByRole('region',{name:'Student practice plans'});
  async function ask(message) {
    await task.locator('#browser-command').fill(message);
    await task.getByRole('button',{name:'Ask Lulia',exact:true}).click();
  }
  await ask('What IXL growth plan should I use for one student?');
  await review.getByLabel('Lulia student').selectOption(student.student_id);
  await review.getByLabel('Practice evidence').selectOption('export');
  const csv = 'Skill,Local Canary,Duplicate Canary,Duplicate Canary\nA.1 Place value,95,40,60\nB.2 Compare fractions,48,62,71';
  await review.getByLabel('Choose a local IXL CSV').setInputFiles({name:'canary-score-grid.csv',mimeType:'text/csv',buffer:Buffer.from(csv)});
  const duplicate = review.getByRole('option',{name:/Duplicate Canary/});
  assert.equal(await duplicate.evaluate(option => option.disabled),true,await duplicate.textContent());
  await review.getByLabel('Learner in the export').selectOption({label:'Local Canary'});
  await review.getByText(/Start with B.2 Compare fractions/).waitFor();
  await review.getByLabel('Period start').fill('2026-09-01');
  await review.getByLabel('Period end').fill('2026-09-30');
  assert.equal(await review.getByLabel('Instructional skill').inputValue(),'Comparing fractions');
  await review.getByLabel('IXL permanent skill ID').fill('m2c');
  const save = review.getByRole('button',{name:'Save reviewed practice in Lulia'});
  assert.equal(await save.isDisabled(),true);
  assert.equal(plans.length,0);
  await review.getByRole('checkbox',{name:/I matched/}).check();
  await save.click();
  const first = history.getByRole('article').filter({hasText:'IXL · M2C'});
  await first.getByText('Prepared in Lulia').waitFor();
  assert.equal(plans.length,1);
  const saved = calls.find(c => c.path === practice + '/plans').body;
  const {operation_id,...approved} = saved;
  assert.match(operation_id,/^[a-f\d-]{36}$/i);
  assert.deepEqual(approved,{provider:'ixl',student_id:student.student_id,skill:'Comparing fractions',practice_ref:'M2C',evidence_kind:'export',
    baseline:{item:'B.2 Compare fractions',score:48,target:80,date_from:'2026-09-01',date_to:'2026-09-30'}});
  await first.getByText('Apply this plan in IXL').click();
  assert.equal(await first.getByRole('link',{name:'Open IXL'}).getAttribute('href'),'https://www.ixl.com/');
  await first.getByRole('button',{name:'I suggested this skill in IXL'}).click();
  await first.getByText('Teacher confirmed in IXL').waitFor();
  assert.equal(await first.count(),1,'Refreshing an updated plan should render exactly one copy of its history');
  await first.getByRole('button',{name:'Make follow-up material'}).click();
  await task.getByRole('link',{name:'Open material in Create'}).waitFor();
  assert.equal(calls.find(c => c.path === tasks + '/material').body.topic,'Comparing fractions');

  await ask('Compare the latest IXL export to this student’s saved growth goal.');
  await review.getByLabel('Lulia student').selectOption(student.student_id);
  await review.getByLabel('Practice evidence').selectOption('export');
  const newer = 'Skill,Local Canary\nA.1 Place value,40\nB.2 Compare fractions,82';
  await review.getByLabel('Choose a local IXL CSV').setInputFiles({name:'new-scores.csv',mimeType:'text/csv',buffer:Buffer.from(newer)});
  await review.getByLabel('Learner in the export').selectOption({label:'Local Canary'});
  await review.getByLabel('Period start').fill('2026-10-01');
  await review.getByLabel('Period end').fill('2026-10-31');
  await review.getByText(/Up 34 SmartScore points. Target met/).waitFor();
  await review.getByRole('button',{name:'Confirm learner match and save follow-up'}).click();
  await first.getByText(/Up 34 SmartScore points. Target met/).waitFor();
  assert.equal(plans.length,1);
  assert.deepEqual(plans[0].checks,[{date_from:'2026-10-01',date_to:'2026-10-31',score:82}]);

  await ask('Use Quill diagnostic recommendations to plan practice for one student.');
  await review.getByLabel('Lulia student').selectOption(student.student_id);
  const method = review.getByLabel('Practice evidence');
  assert.equal(await method.inputValue(),'diagnostic');
  await method.selectOption('export');
  const attempts = 'Class,Student,Date,Activity,Score\nBlue,Local Canary,11/01/2026,Dialogue punctuation,48%\nBlue,Local Canary,11/02/2026,Commas,85%';
  await review.getByLabel('Choose a local Quill CSV').setInputFiles({name:'canary-quill.csv',mimeType:'text/csv',buffer:Buffer.from(attempts)});
  assert.equal(await review.getByRole('option',{name:/Local Canary/}).evaluate(option => option.disabled),true);
  await review.getByLabel(/I filtered Quill/).check();
  await review.getByLabel('Learner in the export').selectOption({label:'Local Canary'});
  await review.getByText(/Start with Dialogue punctuation/).waitFor();
  assert.equal(await review.getByLabel('Public instructional goal').inputValue(),'');
  await method.selectOption('diagnostic');
  await review.getByLabel('Instructional skill').selectOption('custom');
  await review.getByLabel('Public instructional goal').fill('Punctuating dialogue in narrative writing');
  await review.getByLabel('Exact Quill practice pack or activity title').fill('Dialogue Practice');
  await review.getByRole('checkbox',{name:/I checked this student/}).check();
  await save.click();
  await history.getByText('Quill · Dialogue Practice').waitFor();
  assert.equal(plans[0].evidence_kind,'diagnostic');
  assert.equal(plans[0].skill,'Punctuating dialogue in narrative writing');
  await ask('Review a scored Quill export for this learner.');
  await review.getByLabel('Lulia student').selectOption(student.student_id);
  await method.selectOption('export');
  const heading = 'Class,Student,Student ID,Date,Activity,Score';
  const quillFile = rows => ({name:'quill-results.csv',mimeType:'text/csv',buffer:Buffer.from([heading,...rows].join('\n'))});
  await review.getByLabel('Choose a local Quill CSV').setInputFiles(quillFile(['Blue,Local Canary,123,11/10/2026,Commas,52.5%']));
  await review.getByLabel('Learner in the export').selectOption({label:'Local Canary'});
  await review.getByLabel('Exact Quill practice pack or activity title').fill('Comma practice');
  await review.getByRole('checkbox',{name:/I matched/}).check();
  await save.click();
  const quillPlan = history.getByRole('article').filter({hasText:'Quill · Comma practice'});
  await quillPlan.getByRole('button',{name:'Compare a later export'}).click();
  assert.equal(await review.getByLabel('Lulia student').inputValue(),student.student_id);
  assert.equal(await method.inputValue(),'export');
  await review.getByLabel('Choose a local Quill CSV').setInputFiles(quillFile([
    'Blue,Local Canary,123,11/20/2026,Commas,74%','Blue,Local Canary,123,11/21/2026,Verb tense,22%']));
  await review.getByLabel('Learner in the export').selectOption({label:'Local Canary'});
  await review.getByText(/Up 21.5 percentage points. Continue practice/).waitFor();
  await review.getByRole('button',{name:'Confirm learner match and save follow-up'}).click();
  await quillPlan.getByText(/Up 21.5 percentage points. Continue practice/).waitFor();
  await page.reload();
  await page.getByRole('button',{name:'Work with a site'}).click();
  await task.getByRole('button',{name:'Practice history'}).click();
  await history.getByText('Teacher confirmed in IXL').waitFor();
  await history.getByText('Quill · Dialogue Practice').waitFor();
  await history.getByRole('list',{name:'Suggestions from practice history'}).getByText(insights[0].text).waitFor();
  const rememberHistory = history.getByRole('checkbox',{name:'Use my practice history for suggestions'});
  await rememberHistory.click();
  await history.getByRole('list',{name:'Suggestions from practice history'}).waitFor({state:'detached'});
  assert.equal(await rememberHistory.isChecked(),false);
  assert.equal(remember,false);
  assert.equal(await history.getByRole('article').count(),3);
  assert.doesNotMatch(JSON.stringify(calls),/canary/i);
  const modelRequests = calls.filter(c => c.path === tasks + '/plan' || c.path === tasks + '/material');
  assert.doesNotMatch(JSON.stringify(modelRequests),/Synthetic Learner|Dialogue Practice|M2C/i);
  assert.ok(!JSON.stringify(modelRequests).includes(student.student_id));
  assert.deepEqual(errors,[]);
  console.log('Passed IXL and Quill scored follow-ups, diagnostic review, selected-recipient plans, teacher confirmation, Create reuse, history reload and preferences.');
} catch (error) {
  console.error('Location',page?.url(),'Dashboard errors',errors,'API routes', [...new Set(calls.map(c => c.method + ' ' + c.path))]);
  if (page && new URL(page.url()).origin === app.origin) console.error('Visible controls',await page.getByRole('button').allTextContents());
  throw error;
} finally {
  await browser.close();
}
