import test from 'node:test';
import assert from 'node:assert/strict';
import { createBrowserTask } from '../src/lib/browserTask.mjs';
import { dashboardReturn, rememberBrowserReturn } from '../src/lib/browserReturn.mjs';
import { defaultClassroomCourse } from '../src/lib/integrationHandoff.mjs';

const fact = {source:'ixl', method:'csv', skill:'Comparing fractions', numerator:8, denominator:19,
  target:80, dateFrom:'2026-11-01', dateTo:'2026-11-20'};
const proposal = {topic:'Comparing fractions', directions:'Use number lines.', format:'exit_ticket', reply:'I can prepare that.'};

test('a whole-class import opens one review and continues only with the saved report in that task', async () => {
  let opened;
  const calls = [], reportId = crypto.randomUUID();
  const task = createBrowserTask({classId:'class',openClassGrowth:id => {opened=id;},api:async (path,body) => {
    calls.push({path,body});
    if (path.endsWith('/material')) return {assignment_id:'a',thread_id:'t'};
    return {...proposal,source:'growth_report',steps:body.growth_report_id ? ['make_material'] : ['review_class_growth','make_material']};
  }});
  await task.command('Use my IXL and MAP exports for every student and make a reteach worksheet.');
  assert.equal(opened,task.state().taskId);
  assert.equal(task.state().phase,'review_class_growth');
  await task.classGrowthSaved(reportId,crypto.randomUUID());
  assert.equal(calls.length,1);
  await task.classGrowthSaved(reportId,opened);
  await task.classGrowthSaved(reportId,opened);
  assert.equal(calls[1].body.reviewed_for_request,'review_class_growth');
  assert.equal(calls[1].body.growth_report_id,reportId);
  assert.equal(calls.length,3);
  assert.equal(task.state().phase,'done');
});

test('a growth-only class can finish its report without sharing it with the material planner', async () => {
  const calls = [];
  const task = createBrowserTask({classId:'c',shareClassGrowth:false,api:async (path,body) => {
    calls.push({path,body});
    return {...proposal,steps:['review_class_growth','make_material']};
  }});
  await task.command('Review an IXL grid and make a worksheet.');
  await task.classGrowthSaved(crypto.randomUUID(),task.state().taskId);
  assert.match(task.state().status,/Report saved.*unavailable/);
  assert.equal(calls.length,1);
  await task.command('Open another report.');
  assert.equal(calls[1].body.growth_report_id,null);
});

test('a class report alone finishes without a second planning call or external write',async () => {
  let calls = 0;
  const task = createBrowserTask({classId:'class',api:async () => {calls++; return {...proposal,steps:['review_class_growth']};}});
  await task.command('Plan practice for each learner with the IXL Score Grid.');
  await task.classGrowthSaved(crypto.randomUUID(), task.state().taskId);
  assert.equal(calls,1);
  assert.match(task.state().status,/saved in Lulia/);
  task.reset();
  assert.equal(task.state().growthReportId,null);
});

test('a request for Algebra B cannot auto-draft in the sole linked Algebra A; resuming requires a new choice', async () => {
  const linked = [{id:'a',name:'Algebra A'}], active = [...linked,{id:'b',name:'Algebra B'}];
  const material = {thread_id:'th',assignment_id:'assignment'};
  const task = createBrowserTask({classId:'class',restore:{material},api:async () => ({
    ...proposal,steps:['prepare_classroom'],requested_course:'Algebra B',
  })});
  await task.command('Prepare this for Algebra B.');
  const live = task.state();
  assert.equal(live.phase,'prepare_classroom');
  assert.equal(defaultClassroomCourse(linked,active,live.requestedCourse,live.requireCourseChoice),'');
  assert.equal(defaultClassroomCourse(active,active,live.requestedCourse,live.requireCourseChoice),'b');
  assert.equal(defaultClassroomCourse(active,[...active,{id:'c',name:'Algebra B'}],live.requestedCourse,true),'');
  assert.equal(defaultClassroomCourse(linked,[{id:'a',name:'New course name'}],'Algebra A',true),'');
  const restored = createBrowserTask({classId:'class',restore:{material,classroom:true,requireCourseChoice:true}}).state();
  assert.equal(restored.requestedCourse,'');
  assert.equal(defaultClassroomCourse(linked,active,restored.requestedCourse,restored.requireCourseChoice),'');
  assert.equal(defaultClassroomCourse(linked,null,'',false),'a');
});

test('waits for reviewed evidence, creates once, then pauses at the Classroom preview', async () => {
  const calls = [];
  const task = createBrowserTask({classId:'c', api: async (path, body) => {
    calls.push({path, body});
    if (path.endsWith('/plan')) return {...proposal, steps:body.fact ? ['make_material','prepare_classroom'] : ['review_export','make_material','prepare_classroom']};
    return {thread_id:'th', assignment_id:'a', message:'Making your exit ticket.'};
  }});
  await task.command('Use my IXL export and prepare a Classroom assignment.');
  assert.equal(task.state().phase, 'review_export');
  await task.evidence(fact);
  assert.equal(task.state().phase, 'prepare_classroom');
  assert.equal(task.state().material.assignment_id, 'a');
  assert.equal(calls.filter(c => c.path.endsWith('/material')).length, 1);
  assert.equal(calls.some(c => c.path.includes('publish')), false);
  assert.equal(calls[1].body.fact.denominator, 19);
});

test('a stopped search cannot apply a result or make an artifact', async () => {
  let release;
  const task = createBrowserTask({classId:'c', api:() => new Promise(r => { release=r; })});
  const pending = task.command('Find a resource');
  task.stop();
  release({...proposal,steps:['find_resource','make_material']});
  await pending;
  assert.equal(task.state().phase,'stopped');
  assert.equal(task.state().material,null);
});

test('retrying a blocked Next Week handoff keeps the completed material and resumes the pending step', async () => {
  let plans = 0, made = 0, available = false;
  const task = createBrowserTask({classId:'c', stage:() => available, api:async path => {
    if (path.endsWith('/plan')) { plans++; return {...proposal,steps:['make_material','stage_next_week']}; }
    made++;
    return {thread_id:'t',assignment_id:'a',message:'Creating it.'};
  }});
  await task.command('Make this material and add it to Next Week.');
  assert.equal(task.state().phase,'error');
  available = true;
  await task.retry();
  assert.equal(task.state().phase,'done');
  assert.equal(plans,1);
  assert.equal(made,1);
});

test('sign-in returns to the browser task only once and ignores an external return URL', () => {
  const values = new Map();
  const store = {getItem:k => values.get(k),setItem:(k,v) => values.set(k,v),removeItem:k => values.delete(k)};
  rememberBrowserReturn('?browser=1&return=https://outside.example',store);
  assert.equal(dashboardReturn('/dashboard',store),'/dashboard?browser=1');
  assert.equal(dashboardReturn('/dashboard',store),'/dashboard');
  rememberBrowserReturn('?report=extension',store);
  values.set('lulia.browser.signin',JSON.stringify({mode:'report',at:Date.now()-600001}));
  assert.equal(dashboardReturn('/dashboard',store),'/dashboard');
});

test('a share yields curriculum content solely after review and the requested task continues', async () => {
  let reviewed, note;
  const task = createBrowserTask({classId:'c', search:async () => true, stage: s => {note=s;return true;},
    api:async (path, body) => {
      if (!path.endsWith('/plan')) return {thread_id:'t',assignment_id:'a',message:'Making it.'};
      reviewed = body.resource;
      return {...proposal, query:'fractions', steps:reviewed ? ['make_material','stage_next_week'] : ['find_resource','make_material','stage_next_week']};
    }});
  await task.command('Find a fraction resource, make an exit ticket and add it to Next Week.');
  assert.equal(task.state().phase,'find_resource');
  await task.resource({title:'Fractions',excerpt:'Compare equal wholes.',host:'course.example'});
  assert.equal(reviewed.reviewed,true);
  assert.match(note,/Comparing fractions/);
  assert.equal(task.state().phase,'done');
});

test('an assignment can continue into Create only once, after the site verifies it', async () => {
  const events = [], plans = [];
  let release, made = 0;
  const task = createBrowserTask({classId:'c',preparePractice:async () => true,
    recordUse:(...event) => events.push(event),api:async (path, body) => {
      if (path.endsWith('/material')) { made++; return {assignment_id:'a',thread_id:'th'}; }
      plans.push(body);
      if (body.reviewed_for_request) await new Promise(resolve => { release = resolve; });
      return {...proposal,source:'practice',steps:['assign_site_practice','make_material']};
    }});
  await task.command('Assign this activity and make a follow-up.');
  const receipt = {host:'course.example',receiptId:crypto.randomUUID(),taskId:task.state().taskId,practice:'Ratios'};
  await task.siteResult({...receipt,status:'uncertain'});
  assert.equal(task.state().phase,'practice_unconfirmed');
  assert.equal(plans.length,1);
  assert.equal(events.length,0);
  const done = task.siteResult({...receipt,status:'verified'});
  await task.siteResult({...receipt,status:'verified'});
  release(); await done;
  await task.siteResult({...receipt,status:'uncertain'});
  assert.deepEqual(events,[['site','practice_verified',receipt.receiptId,receipt.host]]);
  assert.equal(plans[1].reviewed_practice,'Ratios');
  assert.equal(plans[1].practice_outcome,'verified');
  assert.equal(made,1);
  assert.equal(task.state().phase,'done');
  task.stop();
  await task.siteResult({...receipt,status:'verified'});
  assert.equal(task.state().phase,'stopped');
});

test('reusing a saved plan sends the instructional goal and its status, and attributes only related materials', async () => {
  const plans = [], events = [];
  const task = createBrowserTask({classId:'c',recordUse:(...event) => events.push(event),api:async (path,body) => {
    if (path.endsWith('/material')) return {assignment_id:'a',thread_id:'th'};
    plans.push(body);
    return {...proposal,source:plans.length === 1 ? 'practice' : 'none',steps:['make_material']};
  }});
  await task.usePlan({student_name:'Synthetic Learner',student_id:'private-roster-id',practice_ref:'exact provider title',
    provider:'quill',status:'teacher_reported',skill:'Sentence combining'});
  await task.command('Make an unrelated worksheet on the water cycle.');
  assert.equal(plans[0].reviewed_practice,'Sentence combining');
  assert.equal(plans[0].practice_outcome,'teacher_reported');
  assert.doesNotMatch(JSON.stringify(plans),/Synthetic Learner|private-roster-id|exact provider title/);
  assert.deepEqual(events.map(e => e.slice(0,2)),[['quill','material_created']]);
});

test('hosted provider commands carry the attached tool into individual review', async () => {
  const requests = [];
  const task = createBrowserTask({classId:'c',api:async (path,body) => {
    requests.push(body); return {...proposal,steps:['review_student_practice']};
  }});
  await task.command('What practice should I suggest?',{provider:'ixl'});
  assert.equal(requests[0].attached_provider,'ixl');
  await task.studentPlan({skill:'Ratios',provider:'ixl',status:'prepared'});
  assert.equal(requests.length,1);
  assert.equal(task.state().phase,'practice_history');
  assert.equal(task.state().practice.status,'prepared');
});
