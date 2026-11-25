import test from 'node:test';
import assert from 'node:assert/strict';
import { createBrowserTask } from '../src/lib/browserTask.mjs';
import { dashboardReturn, rememberBrowserReturn } from '../src/lib/browserReturn.mjs';
import { defaultClassroomCourse } from '../src/lib/integrationHandoff.mjs';

const fact = {source:'ixl', method:'csv', skill:'Comparing fractions', numerator:8, denominator:19,
  target:80, dateFrom:'2026-11-01', dateTo:'2026-11-20'};
const proposal = {topic:'Comparing fractions', directions:'Use number lines.', format:'exit_ticket', reply:'I can prepare that.'};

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
