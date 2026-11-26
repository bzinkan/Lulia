import test from 'node:test';
import assert from 'node:assert/strict';
import { createBrowserTask } from '../src/lib/browserTask.mjs';
import { dashboardReturn, rememberBrowserReturn } from '../src/lib/browserReturn.mjs';
import { defaultClassroomCourse } from '../src/lib/integrationHandoff.mjs';

const fact = {source:'ixl', method:'csv', skill:'Comparing fractions', numerator:8, denominator:19,
  target:80, dateFrom:'2026-11-01', dateTo:'2026-11-20'};
const proposal = {topic:'Comparing fractions', directions:'Use number lines.', format:'exit_ticket', reply:'I can prepare that.'};

test('a YouTube command uses the chosen class to make one native worksheet without reading the tab', async () => {
  const calls = [];
  const video = {title:'How clouds form',url:'https://www.youtube.com/watch?v=abcdefghijk',grade_level:'3'};
  const task = createBrowserTask({classId:'third-grade',search:() => assert.fail('unexpected tab read'),api: async (path,body) => {
    calls.push({path,body});
    if (path.endsWith('/plan')) return {...proposal,topic:'Water cycle',steps:['make_video_worksheet']};
    return {thread_id:'t',assignment_id:'a',video,message:'Your video worksheet is in Create.'};
  }});
  await task.command('Find a video about the water cycle and make a worksheet for it.',{provider:'youtube'});
  assert.equal(calls[0].body.attached_provider,'youtube');
  assert.equal(calls.length,2);
  assert.equal(calls[1].path,'/api/v1/lulia/browser-tasks/third-grade/material');
  assert.deepEqual(calls[1].body,{operation_id:calls[1].body.operation_id,topic:'Water cycle',
    directions:'Use number lines.',format:'worksheet',youtube_video:true});
  assert.deepEqual(task.state().material.video,video);
  assert.equal(task.state().phase,'done');
});

test('a grade-specific video review pauses before creation and requires the current teacher choice', async () => {
  const calls = [];
  const review = {title:'How historians study conflict',url:'https://www.youtube.com/watch?v=abcdefghijk',
    grade_level:'7',reason:'This lesson discusses wartime civilian experiences.',token:'private-review-token'};
  const task = createBrowserTask({classId:'history',api:async (path,body) => {
    if (path.endsWith('/plan')) return {...proposal,steps:['make_video_worksheet']};
    calls.push(body);
    return body.video_review_token ? {thread_id:'t',assignment_id:'a',message:'Ready.'} : {video_review:review};
  }});
  await task.command('Find a YouTube history lesson and make a worksheet.');
  const pending = task.state().videoReview;
  assert.equal(task.state().phase,'review_video');
  assert.equal(task.state().material,null);
  assert.equal(pending.title,review.title);
  assert.ok(!JSON.stringify(task.state()).includes('private-review-token'));
  await task.retry();
  await task.decideVideo('old-review',true);
  assert.equal(calls.length,1);
  await Promise.all([task.decideVideo(pending.id,true),task.decideVideo(pending.id,true)]);
  assert.equal(calls.length,2);
  assert.deepEqual(calls[1],{...calls[0],video_review_token:review.token});
  assert.equal(task.state().phase,'done');
  assert.equal(task.state().videoReview,null);
});

test('declining a video or stopping an unsafe page creates no assignment or site history', async () => {
  let writes=0;
  const task = createBrowserTask({classId:'biology',api:async (path) => {
    if (path.endsWith('/plan')) return {...proposal,steps:['make_video_worksheet']};
    assert.ok(path.endsWith('/material'));
    writes++;
    return {video_review:{title:'Puberty explained',url:'https://www.youtube.com/watch?v=abcdefghijk',
      grade_level:'5',reason:'Review this health lesson.',token:'sensitive'}};
  }});
  await task.command('Find a video for this health lesson.');
  const id=task.state().videoReview.id;
  await task.decideVideo(id,false);
  await task.decideVideo(id,true);
  assert.equal(writes,1);
  assert.equal(task.state().material,null);
  assert.equal(task.state().videoReview,null);
  task.sourceSafetyStop({taskId:task.state().taskId,uncertain:true});
  assert.match(task.state().status,/check the teaching site/i);
});

test('find another keeps the selected class and command, skips previous sources and only approves the current review', async () => {
  const calls = [];
  const choices = ['one00000000','two00000000','end00000000'];
  const task = createBrowserTask({classId:'fifth-grade',api:async (path,body) => {
    calls.push({path,body});
    if (path.endsWith('/plan')) return {...proposal,steps:['make_video_worksheet']};
    const selected = choices[(body.excluded_video_ids || []).length];
    return body.video_review_token ? {assignment_id:'a',thread_id:'t',message:'Ready'} :
      {video_review:{title:'Health',url:'https://www.youtube.com/watch?v='+selected,grade_level:'5',reason:'Review.',token:selected}};
  }});
  await task.command('Make a fifth-grade health video worksheet.');
  const taskId = task.state().taskId;
  const first = task.state().videoReview.id;
  await task.decideVideo(first,false);
  assert.equal(task.state().phase,'video_skipped');
  await task.findAnotherVideo();
  await task.decideVideo(first,true);
  await task.decideVideo(task.state().videoReview.id,false);
  await task.findAnotherVideo();
  await task.decideVideo(task.state().videoReview.id,true);
  assert.equal(task.state().taskId,taskId);
  assert.equal(task.state().phase,'done');
  assert.equal(calls.filter(c=>c.path.endsWith('/plan')).length,1);
  assert.deepEqual(calls.slice(1).map(c=>c.body.excluded_video_ids || []),[[],choices.slice(0,1),choices.slice(0,2),choices.slice(0,2)]);
  assert.equal(new Set(calls.slice(1).map(c=>c.body.operation_id)).size,1);
  assert.ok(calls.slice(1).every(c=>c.path.includes('/fifth-grade/') && c.body.topic===proposal.topic));
  assert.equal(calls.at(-1).body.video_review_token,choices[2]);
});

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

test('a reviewed follow-up completes the command while keeping learner names, report items and scores out of the task',async () => {
  const calls = [];
  const task = createBrowserTask({classId:'class',api:async (path,body) => {
    calls.push({path,body}); return {...proposal,steps:['review_student_practice']};
  }});
  await task.command('Check the saved Quill growth goal with a new export.');
  const plan = {student_name:'Private Learner',skill:'Punctuation',provider:'quill',status:'prepared',
    baseline:{item:'Comma series',score:40},checks:[{score:76.5}]};
  await task.studentPlan(plan,true);
  assert.equal(task.state().phase,'practice_history');
  assert.equal(calls.length,1);
  assert.match(task.state().messages.at(-1).text,/Follow-up result saved/);
  assert.doesNotMatch(JSON.stringify([calls,task.state()]),/Private Learner|Comma series|76\.5/);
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
