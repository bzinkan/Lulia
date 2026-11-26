// Run against the loopback-only Math Pilot fixture described in the browser assistant guide.
// Real report saves and reloads use FastAPI and Postgres. Planner and material responses are fixtures.
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';

const {chromium} = createRequire(import.meta.url)('playwright');
const app = new URL(process.env.SMOKE_DASHBOARD_URL || 'http://127.0.0.1:3178');
const api = new URL(process.env.SMOKE_API_URL || 'http://127.0.0.1:8237');
const local = u => u.protocol === 'http:' && ['localhost','127.0.0.1','[::1]'].includes(u.hostname);
assert.ok(local(app) && local(api), 'Use a local dashboard and disposable API');
const fixtureOnly = process.env.SMOKE_LOCAL_GROWTH_FIXTURE === '1';
const token = fixtureOnly ? 'fictional-in-memory-teacher' : process.env.SMOKE_TOKEN;
assert.ok(token, 'Set SMOKE_TOKEN for the fictional growth-pilot teacher or SMOKE_LOCAL_GROWTH_FIXTURE=1 for the in-memory API');
const prefix = '/api/v1';
const classId = '25000000-0000-4000-a000-000000000002';
const practice = '/lulia/practice/' + classId;
const reports = practice + '/growth-reports';
const library = '/lulia/imported-reports';
const emptyClass = '25000000-0000-4000-a000-000000000003';
const tasks = '/lulia/browser-tasks/' + classId;
const headers = {authorization:'Bearer ' + token};
const fixtureReports = [];
const quillReports = [];
let emptyRoster = [];
const fixtureStudents = ['Ava','Ben','Cleo','Drew','Em','Finn','Gia'].map((name,i) => ({
  student_id:crypto.randomUUID(),display_name:name + ' Example',class_number:i+1,
}));
function fixtureResponse(path,body) {
  if (path === '/auth/me') return {teacher_id:'25000000-0000-4000-a000-000000000001',email:'growth-pilot@test.example',
    name:'Fictional teacher',state_code:'MO',onboarding_complete:true};
  if (path === '/classes/') return {classes:[{class_id:classId,name:'Math Pilot',grade_level:'5',subject:'Math'},
    {class_id:emptyClass,name:'New section',grade_level:'6',subject:'Math'}]};
  if (path === '/classes/' + emptyClass + '/students') {
    if (body?.students) emptyRoster = body.students.map(s => ({...s,student_id:crypto.randomUUID()}));
    return {class_id:emptyClass,students:emptyRoster};
  }
  if (path === '/lulia/practice/' + emptyClass + '/growth-reports') return {reports:[]};
  if (path === '/class-folders/' + classId) return {class_id:classId,name:'Math Pilot',students:7,subject:'Math',grade_level:'5'};
  if (path === library) return {reports:fixtureReports.map(({id,subject,grade,date_from,date_to,reviewed_count,student_count}) =>
    ({id,subject,grade,date_from,date_to,reviewed_count,student_count,class_name:'Math Pilot',class_id:classId}))};
  if (path === '/classes/' + classId + '/students') return {class_id:classId,students:fixtureStudents};
  if (path === '/config') return {product_mode:'launch',browser_assistant_enabled:true,report_share_providers:['ixl','quill'],
    report_share_modes:{ixl:['growth','lessons'],quill:['lessons']},report_share_extension_ids:[]};
  if (path === practice) return {remember:false,plans:[],insights:[]};
  if (path === reports && !body) return {reports:[...fixtureReports]};
  if (path === reports) {
    const students = body.students.map(s => ({...s,student_name:fixtureStudents.find(r => r.student_id === s.student_id).display_name}));
    const value = {...body,id:body.operation_id,students,student_count:students.length,reviewed_count:students.filter(s => s.status === 'reviewed').length,
      baseline_report:fixtureReports.find(r => r.id === body.baseline_report_id),
      followup_scores:Object.fromEntries(Object.entries(body.followup_scores || {}).map(([id,item]) => [id,item.score]))};
    fixtureReports.unshift(value);
    return value;
  }
  return fixtureReports.find(r => path === reports + '/' + r.id);
}
async function read(path) {
  if (fixtureOnly) return fixtureResponse(path);
  const res = await fetch(new URL(prefix + path,api),{headers,redirect:'error'});
  assert.equal(res.status,200,path);
  return res.json();
}
const me = await read('/auth/me');
assert.equal(me.email,'growth-pilot@test.example');
const {students} = await read('/classes/' + classId + '/students');
assert.deepEqual(students.map(s => s.display_name).sort(),['Ava','Ben','Cleo','Drew','Em','Finn','Gia'].map(n => n + ' Example').sort());
const earlier = (await read(reports)).reports;
const errorMessages = [];
const plans = [], materials = [], saves = [];
const browser = await chromium.launch({executablePath:process.env.CHROME_BINARY || undefined,headless:true,
  args:['--disable-background-networking']});
try {
  const context = await browser.newContext({viewport:{width:1360,height:900}});
  const cors = {'access-control-allow-origin':app.origin,'access-control-allow-headers':'authorization,content-type,x-lulia-browser-task',
    'access-control-allow-methods':'GET,PUT,POST,OPTIONS'};
  await context.route('**/*',async route => {
    const req = route.request(), url = new URL(req.url());
    if (!local(url)) return route.abort();
    if (!url.pathname.startsWith(prefix + '/')) return route.continue();
    const path = url.pathname.slice(prefix.length);
    if (req.method() === 'OPTIONS') return route.fulfill({status:204,headers:cors});
    const body = req.postDataJSON();
    const json = data => route.fulfill({headers:cors,json:data});
    if (fixtureOnly && path === '/lulia/browser-coaching/quill-reports') return json({reports:quillReports});
    if (fixtureOnly && path === '/lulia/browser-coaching/' + classId && req.method() === 'POST') {
      assert.equal(body.reviewed,true);
      assert.deepEqual(body.fact, {source:'quill',method:'csv',skill:'Sentence fragments',dateFrom:'2026-11-01',
        dateTo:'2026-11-21',numerator:3,denominator:5,target:80});
      assert.doesNotMatch(JSON.stringify(body), /Canary|private-export/);
      const report = {id:crypto.randomUUID(),class_id:classId,class_name:'Math Pilot',fact:body.fact};
      quillReports.push(report);
      return json({item_id:report.id,status:'open'});
    }
    if (path === tasks + '/outcome') return json({recorded:true});
    if (path === tasks + '/plan') {
      plans.push(body);
      return json(body.growth_report_id && /worksheet/i.test(body.message)
        ? {steps:['make_material'],source:'growth_report',topic:'Divide whole numbers',format:'worksheet',directions:'Use a worked example.'}
        : {steps:['review_class_growth'],requested_provider:'ixl',reply:'Choose your class exports.'});
    }
    if (path === tasks + '/material') {
      materials.push(body);
      return json({thread_id:'22000000-0000-4000-a000-000000000001',assignment_id:'22000000-0000-4000-a000-000000000002',
        message:'The follow-up is ready.'});
    }
    if (path === '/lulia/today') return json({note:{headline:'Math Pilot',lines:[]},items:[],later:[]});
    if (path === '/dashboard/home') return json({stats:{},mastery:{},today:{schedule:[]},weekly_activity:[],upcoming:[]});
    if (path === '/lulia/ask/history') return json({messages:[]});
    if (path === '/next-week/focus') return json({source:'none',units:[],current_unit_id:null});
    if (path === reports && req.method() === 'POST') saves.push(body);
    if ([reports,library,practice,'/config','/auth/me','/classes/','/class-folders/' + classId,'/classes/' + classId + '/students'].includes(path) ||
        (fixtureOnly && ['/classes/' + emptyClass + '/students','/lulia/practice/' + emptyClass + '/growth-reports'].includes(path)) ||
        path.startsWith(reports + '/')) {
      if (fixtureOnly) return json(fixtureResponse(path,body));
      try {
        const response = await fetch(new URL(url.pathname + url.search,api),{method:req.method(),redirect:'error',
          headers:{...headers,'content-type':'application/json'},body:req.method() === 'POST' ? req.postData() : undefined});
        return route.fulfill({status:response.status,headers:cors,contentType:'application/json',body:await response.text()});
      } catch {
        return route.fulfill({status:503,headers:cors,json:{detail:'The local test API is unavailable.'}});
      }
    }
    return route.fulfill({status:404,headers:cors,json:{}});
  });
  await context.addInitScript(({origin,token}) => {
    if (location.origin === origin) localStorage.setItem('lulia.auth.token',token);
  },{origin:app.origin,token});
  const page = await context.newPage();
  page.on('pageerror',err => errorMessages.push(err.message));
  await page.goto(new URL('/dashboard',app).href);
  await page.getByRole('link',{name:'IXL class growth reports',exact:true}).waitFor();
  const open = page.getByRole('button',{name:/^Open Lulia\./});
  if (await open.isVisible()) await open.click();
  await page.getByRole('button',{name:'Work with a site'}).click();
  await page.locator('#browser-command').fill('Use my IXL Score Grid and MAP scores to make a growth plan for each learner.');
  await page.getByRole('button',{name:'Ask Lulia',exact:true}).click();
  const upload = page.getByRole('region',{name:'Import class results'});
  const ixl = ['Skill,Ava Example,Ben Example,Cleo Example,Drew Example,Em Example,F. Example,Gia Example',
    'Divide whole numbers,51,72,85,63,58,92,','Compare fractions,91,93,98,85,96,95,'].join('\n');
  const map = ['StudentFirstName,StudentLastName,StudentID,Subject,TestRITScore,TermName,TestStartDate',
    'Ava,Example,LocalOnly123,Mathematics,218,Fall 2026,2026-09-09','Em,Example,LocalOnly567,Mathematics,215,Fall 2026,2026-09-11',
    'Ava,Example,LocalOnly123,Reading,199,Fall 2026,2026-09-10'].join('\n');
  const file = (name,csv) => ({name,mimeType:'text/csv',buffer:Buffer.from(csv)});
  await upload.getByLabel('Choose IXL CSV').setInputFiles(file('local-only-grid.csv',ixl));
  await upload.getByLabel('MAP Growth RIT CSV (optional)').setInputFiles(file('local-only-map.csv',map));
  await upload.getByLabel('IXL period start').fill('2026-08-20');
  await upload.getByLabel('IXL period end').fill('2026-11-20');
  await upload.getByLabel('Assessment to include').selectOption({label:'Mathematics · Fall 2026'});
  await upload.getByRole('button',{name:'Review class plan'}).click();
  const finn = students.find(s => s.display_name === 'Finn Example');
  await page.getByRole('combobox',{name:/Match IXL.*F\. Example/i}).selectOption(finn.student_id);
  const report = page.getByRole('article',{name:'Class growth report'});
  await report.getByText(/6 of 7 learners with scored practice/).waitFor();
  await report.getByText(/RIT available for 2 of 7/).waitFor();
  await report.getByRole('region',{name:'Learners needing more evidence'}).getByText('Gia Example').waitFor();
  await report.getByLabel('Starting skill for Ava Example').selectOption('Compare fractions');
  await report.getByLabel('Practice goal for Ava Example').fill('Explain the comparison using a fraction strip on Friday.');
  assert.equal(saves.length,0);
  await page.getByRole('button',{name:'Save class growth report'}).click();
  await page.getByText('Saved to Math Pilot → Reports → IXL.',{exact:true}).waitFor();
  const index = (await read(reports)).reports;
  assert.equal(index.length,earlier.length+1);
  const saved = await read(reports + '/' + index[0].id);
  assert.equal(saved.reviewed_count,6);
  assert.equal(saves.length,1);
  assert.equal(plans.length,1);
  assert.doesNotMatch(JSON.stringify(saves),/Example|localonly|local-only/i);
  const ava = saved.students.find(s => s.student_name === 'Ava Example');
  assert.deepEqual([ava.score,ava.rit,ava.skill],[91,218,'Compare fractions']);
  await page.reload();
  await page.getByRole('region',{name:'Saved class growth reports'}).getByRole('button').first().click();
  await report.getByText(ava.goal).waitFor();
  await page.evaluate(() => {
    const open = window.open.bind(window);
    window.open = (...args) => {
      const popup = open(...args);
      popup.print = () => { popup.document.body.dataset.printRequested = 'true'; };
      return popup;
    };
  });
  const printable = page.waitForEvent('popup');
  await page.getByRole('button',{name:'Print report',exact:true}).click();
  const printed = await printable;
  await printed.locator('body[data-print-requested=true]').getByText(ava.goal).waitFor();
  assert.equal(await printed.getByRole('button').count(),0);
  await printed.close();
  await page.getByRole('button',{name:'Make a follow-up worksheet'}).click();
  await page.getByRole('link',{name:'Open material in Create'}).waitFor();
  assert.equal(plans.length,2);
  assert.equal(plans[1].growth_report_id,saved.id);
  assert.equal(materials.length,1);
  const modelInputs = JSON.stringify([...plans,...materials]);
  assert.doesNotMatch(modelInputs,/F\. Example|"rit"\s*:|RIT 218|localonly|local-only|fraction strip/i);
  for (const s of students) {
    assert.ok(!modelInputs.includes(s.student_id));
    assert.ok(!modelInputs.includes(s.display_name));
  }
  const priorTask = new URL(page.url()).searchParams.get('task');
  await page.locator('#browser-command').fill('Use a new IXL export for my class plans.');
  await page.getByRole('button',{name:'Ask Lulia',exact:true}).click();
  await page.waitForURL(url => url.pathname === '/dashboard/growth-reports' && url.searchParams.has('task') &&
    url.searchParams.get('task') !== priorTask);
  assert.equal(plans.length,3);
  await upload.waitFor();
  assert.equal(await upload.getByLabel('Choose IXL CSV').inputValue(),'');
  const later = ['Skill,Ava Example,Ben Example,Cleo Example,Drew Example,Em Example,Finn Example,Gia Example',
    'Divide whole numbers,62,83,90,,62,98,70','Compare fractions,99,94,96,77,83,100,66'].join('\n');
  await upload.getByLabel('Choose IXL CSV').setInputFiles(file('later-grid.csv',later));
  await upload.getByLabel('IXL period start').fill('2026-11-21');
  await upload.getByLabel('IXL period end').fill('2026-11-25');
  await upload.getByLabel('SmartScore target').fill('95');
  await upload.getByRole('button',{name:'Review class plan'}).click();
  await page.getByLabel('Compare with saved class goals').selectOption(saved.id);
  const progress = report.getByRole('region',{name:'Progress on saved class goals'});
  await progress.getByText(/5 of 6 earlier goals have a comparable score/).waitFor();
  await progress.getByText(ava.goal).waitFor();
  await progress.getByText(/Starting SmartScore 91 · New SmartScore 99/).waitFor();
  await progress.getByText(/No comparable score for this skill in the new export/).waitFor();
  await page.getByRole('button',{name:'Save class growth report'}).click();
  await page.getByText('Saved to Math Pilot → Reports → IXL.',{exact:true}).waitFor();
  const newest = (await read(reports)).reports[0];
  const comparison = await read(reports + '/' + newest.id);
  assert.equal(comparison.baseline_report_id,saved.id);
  assert.equal(comparison.followup_scores[ava.student_id],99);
  assert.equal(comparison.students.find(s => s.student_id === ava.student_id).skill,'Divide whole numbers');
  assert.equal(comparison.baseline_report.target,80);
  await page.reload();
  await page.getByRole('region',{name:'Saved class growth reports'}).getByRole('button').first().click();
  await progress.getByText(/Starting SmartScore 91 · New SmartScore 99/).waitFor();
  await page.goto(new URL('/classes/' + classId + '?tab=reports',app).href);
  const folderLink = page.getByRole('region',{name:'IXL reports'}).getByRole('link',{name:/Score Grid ·/}).first();
  const sharedHref = await folderLink.getAttribute('href');
  assert.equal(new URL(sharedHref,app).searchParams.get('report'),newest.id);
  await page.goto(new URL('/library',app).href);
  await page.getByText('Imported reports',{exact:true}).click();
  const libraryLink = page.getByRole('region',{name:'IXL reports'}).getByRole('link',{name:/Score Grid ·/}).first();
  assert.equal(await libraryLink.getAttribute('href'),sharedHref);
  await libraryLink.click();
  await progress.getByText(/Starting SmartScore 91 · New SmartScore 99/).waitFor();
  if (fixtureOnly) {
    await page.getByRole('combobox',{name:/^Change class/}).selectOption(emptyClass);
    await upload.getByLabel('Choose IXL CSV').setInputFiles(file('new-section.csv',ixl));
    await upload.getByRole('button',{name:'Add class list',exact:true}).click();
    await upload.getByRole('button',{name:'Add a student',exact:true}).click();
    await upload.getByRole('button',{name:'Save list',exact:true}).click();
    await upload.getByRole('button',{name:'Add class list',exact:true}).waitFor({state:'detached'});
    assert.match(await upload.getByLabel('Choose IXL CSV').inputValue(),/new-section.csv$/);
    await page.getByRole('combobox',{name:/^Change class/}).selectOption(classId);
    await page.waitForURL(url=>url.searchParams.get('class')===classId);
    assert.equal(await upload.getByLabel('Choose IXL CSV').inputValue(),'');
    await page.goto(new URL('/classes/' + classId + '?tab=reports&provider=quill&import=1', app).href);
    const quill = page.getByRole('region',{name:'Quill reports'});
    const rows = [80,30,40,65,100].map((score,i) => 'Canary ' + i + ',11/18/2026,Sentence fragments,' + score + '%,Language,Grammar');
    await quill.getByLabel('Choose a local CSV').setInputFiles(file('private-export.csv',
      ['Student,Date,Activity,Score,Standard,Tool', ...rows].join('\n')));
    await quill.getByLabel('From',{exact:true}).fill('2026-11-01');
    await quill.getByLabel('Through',{exact:true}).fill('2026-11-21');
    await quill.getByRole('button',{name:'Review this item'}).click();
    await quill.getByRole('button',{name:'Save reviewed Quill report'}).click();
    const receipt = quill.getByRole('link',{name:'Open saved report'});
    await receipt.waitFor();
    const exact = '/classes/' + classId + '?tab=reports&provider=quill&report=' + quillReports[0].id;
    assert.equal(await receipt.getAttribute('href'), exact);
    await receipt.click();
    await quill.getByText('Math Pilot · 3 of 5 learners scored below 80%.').waitFor();
    await page.goto(new URL('/library',app).href);
    await page.getByText('Imported reports',{exact:true}).click();
    const indexed = quill.getByRole('link',{name:/Quill export · Sentence fragments · Nov/});
    assert.equal(await indexed.getAttribute('href'), exact);
    await indexed.click();
    await quill.getByText('Math Pilot · 3 of 5 learners scored below 80%.').waitFor();
  }
  assert.deepEqual(errorMessages,[]);
  console.log('Passed class command, IXL and MAP matching, edited goals, follow-up coverage, save and reload, and worksheet handoff.',
    fixtureOnly ? 'Used in-memory report fixtures.' : 'Used Postgres persistence.');
} finally { await browser.close(); }
