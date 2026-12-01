import test from 'node:test';
import assert from 'node:assert/strict';
import { createBrowserTask, panelSnapshot } from '../src/lib/browserTask.mjs';
import { dashboardReturn, rememberBrowserReturn } from '../src/lib/browserReturn.mjs';
import { defaultClassroomCourse } from '../src/lib/integrationHandoff.mjs';

const fact = {source:'ixl', method:'csv', skill:'Comparing fractions', numerator:8, denominator:19,
  target:80, dateFrom:'2026-11-01', dateTo:'2026-11-20'};
const proposal = {topic:'Comparing fractions', directions:'Use number lines.', format:'exit_ticket', reply:'I can prepare that.'};

function pick(task, action = 'worksheet') {
  assert.equal(panelSnapshot(task.state()).videoChoicePending,true);
  return task.chooseVideo(action,task.state().taskId,task.state().foundVideo.video.url);
}

test('a YouTube command uses the chosen class to make one native worksheet without reading the tab', async () => {
  const calls = [];
  const video = {title:'How clouds form',url:'https://www.youtube.com/watch?v=abcdefghijk',grade_level:'3'};
  const task = createBrowserTask({classId:'third-grade',search:() => assert.fail('unexpected tab read'),api: async (path,body) => {
    calls.push({path,body});
    if (path.endsWith('/plan')) return {...proposal,topic:'Water cycle',steps:['make_video_worksheet']};
    if (path.endsWith('/video')) return {video,video_source_token:'checked'};
    return {thread_id:'t',assignment_id:'a',video,message:'Your video worksheet is in Create.'};
  }});
  await task.command('Find a video about the water cycle and make a worksheet for it.',{provider:'youtube'});
  await pick(task,'worksheet');
  assert.equal(calls[0].body.attached_provider,'youtube');
  assert.equal(calls.length,3);
  assert.equal(calls[1].path,'/api/v1/lulia/browser-tasks/third-grade/video');
  assert.equal(calls[2].path,'/api/v1/lulia/browser-tasks/third-grade/material');
  assert.deepEqual(calls[2].body,{operation_id:calls[1].body.operation_id,topic:'Water cycle',video_source_token:'checked',video_id:'abcdefghijk',
    directions:'Use number lines.',format:'worksheet',youtube_video:true});
  assert.deepEqual(task.state().material.video,video);
  assert.equal(task.state().phase, 'worksheet_pending');
  const {taskId} = task.state();
  task.worksheetProgress(taskId, 'a', {status:'complete'});
  assert.match(task.state().status, /ready/);
  const snapshot = panelSnapshot(task.state());
  assert.deepEqual(snapshot.worksheetVideo, {title:video.title,url:video.url,gradeFit:'Selected for grade 3'});
  assert.equal(snapshot.worksheetThreadId, 't');
  assert.equal(task.state().phase,'done');
});

test('the working indicator follows active planner, verification and generation steps', async () => {
  const snapshots = [];
  const task = createBrowserTask({classId:'science',changed:s => snapshots.push(panelSnapshot(s)),
    api:async path => path.endsWith('/plan') ? {...proposal,steps:['make_video_worksheet']} :
      {assignment_id:'a',thread_id:'th',video_source_token:'checked',video:{title:'Science',url:'https://www.youtube.com/watch?v=abcdefghijk'}}});
  assert.equal(panelSnapshot(task.state()).working,false);
  await task.command('Find a science video and make the worksheet.');
  await pick(task,'worksheet');
  for (const text of ['Planning','Finding a YouTube video','Preparing your worksheet']) {
    assert.ok(snapshots.some(s => s.working && s.status.includes(text)));
  }
  task.worksheetProgress(task.state().taskId,'a',{status:'failed'});
  assert.equal(panelSnapshot(task.state()).working,false);
  task.stop();
  assert.equal(panelSnapshot(task.state()).working,false);
});

test('a video-only command returns a reviewed watch link without creating a worksheet', async () => {
  const calls = [], video = {title:'The water cycle',url:'https://www.youtube.com/watch?v=abcdefghijk',grade_level:'5'};
  const task = createBrowserTask({classId:'science',api:async (path,body) => {
    calls.push({path,body});
    if (path.endsWith('/plan')) return {...proposal,steps:['find_video'],video_language:'en'};
    assert.ok(path.endsWith('/science/video'));
    return body.video_review_token ? {video} : {video_review:{...video,reason:'Preview for this class.',token:'only-this-class'}};
  }});
  await task.command('Find a water cycle video.',{provider:'youtube'});
  assert.equal(panelSnapshot(task.state()).worksheetVideo,undefined);
  assert.equal(panelSnapshot(task.state()).working,false);
  await task.decideVideo(task.state().videoReview.id,true);
  assert.equal(calls.length,3);
  assert.deepEqual(calls[1].body,{topic:proposal.topic,operation_id:calls[2].body.operation_id,video_language:'en'});
  assert.equal(panelSnapshot(task.state()).videoFound,true);
  assert.deepEqual(panelSnapshot(task.state()).worksheetVideo,{url:video.url,title:video.title,gradeFit:'Selected for grade 5'});
  assert.equal(panelSnapshot(task.state()).worksheetThreadId,undefined);
  assert.equal(task.state().material,null);
  assert.equal(task.state().phase,'choose_video');
  await task.command('Find a different video.');
  assert.equal(panelSnapshot(task.state()).videoFound,undefined);
});

test('a follow-up worksheet can use the video just found without changing its source', async () => {
  const video = {title:'Water on Earth',url:'https://www.youtube.com/watch?v=abcdefghijk'};
  const id = async message => {
    let lastMessage;
    const task = createBrowserTask({classId:'science',api:async (path,body) => {
      if (path.endsWith('/plan')) {
        lastMessage = body.message;
        return {...proposal,steps:[body.message.includes('worksheet') ? 'make_video_worksheet' : 'find_video']};
      }
      if (path.endsWith('/video')) {
        return {video,video_source_token:'checked'};
      }
      return {thread_id:'t',assignment_id:'a',video};
    }});
    await task.command('Find a water cycle video.');
    await task.command(message);
    if (message === 'Make a worksheet for that video.') assert.equal(task.state().material.video.url,video.url);
    return lastMessage;
  };
  assert.equal(await id('Make a worksheet for that video.'),'Find a water cycle video.');
  for (const message of ['Make a worksheet from a different video.', 'Make a new science worksheet.']) {
    assert.equal(await id(message),message);
  }
});

test('only a request for the current video uses the watch tab as a source', async () => {
  const video = {title:'An attached lesson',url:'https://www.youtube.com/watch?v=attach00000'};
  const captured = [];
  const api = async (path,body) => {
    captured.push(body);
    if (path.endsWith('/plan')) return {...proposal,steps:[body.message.includes('slides')?'make_video_slides':'find_video']};
    if (path.endsWith('/video')) return {video,video_source_token:'checked'};
    return {video,assignment_id:crypto.randomUUID()};
  };
  const task = createBrowserTask({classId:'science',api});
  const context = {provider:'youtube',attachedVideoId:'attach00000'};
  await task.command('Make slides for this video.',context);
  assert.ok(captured[0].message.includes(video.url));
  assert.equal(captured[1].video_id,'attach00000');
  await task.command('Now find me a video on food webs.',context);
  assert.equal(captured[3].message,'Now find me a video on food webs.');
  assert.equal(captured[4].video_id,undefined);
});

test('a teacher can create one saved presentation from the verified video', async () => {
  const video = {title:'Food webs',url:'https://www.youtube.com/watch?v=abcdefghijk',grade_level:'5',language:'English'};
  const calls = [], deck = crypto.randomUUID();
  const task = createBrowserTask({classId:'science',api:async (path,body) => {
    calls.push({path,body});
    if (path.endsWith('/plan')) return {...proposal,steps:[body.message.includes('slides') ? 'make_video_slides' : 'find_video']};
    if (path.endsWith('/video')) return {video,video_source_token:'private-checked-evidence'};
    return {video,assignment_id:deck,title:'Food webs in a forest',slide_count:5};
  }});
  await task.command('Find a food webs video.');
  const first = task.state().taskId;
  assert.equal(panelSnapshot(task.state()).videoChoicePending,true);
  await Promise.all([task.createVideoSlides(),task.createVideoSlides()]);
  assert.equal(task.state().taskId,first);
  assert.equal(calls.length,3);
  assert.ok(calls[2].path.endsWith('/science/video-slides'));
  assert.equal(calls[2].body.video_id,'abcdefghijk');
  assert.equal(calls[2].body.video_language,'English');
  assert.equal(calls[2].body.video_source_token,'private-checked-evidence');
  assert.equal(panelSnapshot(task.state()).videoSlidesId,deck);
  assert.equal(panelSnapshot(task.state()).canCreateVideoSlides,undefined);
  assert.doesNotMatch(JSON.stringify(task.state()),/private-checked-evidence/);
  assert.match(task.state().status,/slides.*ready/i);
  const restored = createBrowserTask({classId:'science',restore:{taskId:'deck-task',standaloneVideo:video,videoSlidesId:deck}});
  assert.equal(panelSnapshot(restored.state()).videoSlidesId,deck);
  assert.equal(panelSnapshot(restored.state()).videoFound,undefined);
});

test('combined creation publishes the confirmed source before generation and retains it on a failed attempt', async () => {
  const calls = [], outcomes = [], video = {title:'Forest food webs',url:'https://www.youtube.com/watch?v=abcdefghijk'};
  const task = createBrowserTask({classId:'class',onOutcome:(_id,outcome)=>outcomes.push(outcome),api:async (path,body) => {
    calls.push({path,body});
    if (path.endsWith('/plan')) return {...proposal,steps:['make_video_slides']};
    if (path.endsWith('/video')) return {video,video_source_token:'private-handoff'};
    assert.deepEqual(panelSnapshot(task.state()).worksheetVideo,video);
    assert.equal(panelSnapshot(task.state()).working,true);
    assert.match(task.state().status,/Creating teaching slides/);
    if (calls.length === 3) throw new Error('The slide writer is unavailable.');
    return {video,assignment_id:crypto.randomUUID()};
  }});
  await task.command('Find a food webs video and create teaching slides.');
  await pick(task,'slides');
  const failed = panelSnapshot(task.state());
  assert.deepEqual(failed.worksheetVideo,video);
  assert.equal(failed.retryVideoMaterial,true);
  assert.equal(failed.working,false);
  assert.deepEqual(outcomes,['failed']);
  await task.retry();
  assert.equal(calls.length,4);
  assert.equal(calls.filter(c=>c.path.endsWith('/video')).length,1);
  assert.deepEqual(calls[2],calls[3]);
  assert.deepEqual(outcomes,['failed','completed']);
  assert.equal(panelSnapshot(task.state()).retryVideoMaterial,undefined);
});

test('reloading after a lost material receipt resumes the original operation without searching or persisting evidence', async () => {
  const video = {title:'Energy transfer',url:'https://www.youtube.com/watch?v=abcdefghijk'};
  let original;
  const task = createBrowserTask({classId:'science',api:async (path,body) => {
    if (path.endsWith('/plan')) return {...proposal,steps:['make_video_slides']};
    if (path.endsWith('/video')) return {video,video_source_token:'private-evidence'};
    original = body;
    throw new Error('Connection lost after submitting.');
  }});
  await task.command('Find the video and make teaching slides.');
  await pick(task,'slides');
  const snapshot = task.state();
  const restore = {taskId:snapshot.taskId,standaloneVideo:video,pendingVideoMaterial:snapshot.pendingVideoMaterial};
  assert.doesNotMatch(JSON.stringify(restore),/private-evidence/);
  const calls = [];
  const recovered = createBrowserTask({classId:'science',restore,api:async (path,body) => {
    calls.push(path);
    const {video_source_token,...persisted} = original;
    assert.deepEqual(body,persisted);
    return {assignment_id:body.operation_id,video};
  }});
  assert.deepEqual(calls,[]);
  assert.equal(panelSnapshot(recovered.state()).retryVideoMaterial,true);
  assert.equal(panelSnapshot(recovered.state()).videoFound,undefined);
  await recovered.retry();
  assert.deepEqual(calls,['/api/v1/lulia/browser-tasks/science/video-slides']);
  assert.equal(panelSnapshot(recovered.state()).videoSlidesId,original.operation_id);
});

test('an expired source handoff rechecks the same video before creating teaching slides', async () => {
  const video = {title:'Food webs',url:'https://www.youtube.com/watch?v=abcdefghijk'};
  const calls = [];
  const task = createBrowserTask({classId:'class',api:async (path,body) => {
    if (path.endsWith('/plan')) return {...proposal,steps:[body.message.includes('slides') ? 'make_video_slides' : 'find_video']};
    if (path.endsWith('/video')) return {video,video_source_token:body.video_id ? 'fresh' : 'expired'};
    calls.push(body);
    if (body.video_source_token === 'expired') throw new Error('This saved video has expired or its class or language changed. Find the video again.');
    return {video,assignment_id:crypto.randomUUID()};
  }});
  await task.command('Find a food web video.');
  await task.createVideoSlides();
  assert.equal(calls.length,2);
  assert.deepEqual(calls[0],{...calls[1],video_source_token:'expired'});
  assert.equal(calls[1].video_source_token,'fresh');
  assert.equal(calls[1].video_id,'abcdefghijk');
  assert.ok(panelSnapshot(task.state()).videoSlidesId);
});

test('slides for a newly found video wait for class review and require a native deck id', async () => {
  const video = {title:'Food webs',url:'https://www.youtube.com/watch?v=abcdefghijk',grade_level:'3'};
  let approved = false;
  const task = createBrowserTask({classId:'class',api:async (path,body) => {
    if (path.endsWith('/plan')) return {...proposal,steps:['make_video_slides']};
    if (path.endsWith('/class/video')) {
      if (!body.video_review_token) return {video_review:{...video,token:'review',reason:'Review hunting footage.'}};
      approved = true;
      return {video,video_source_token:'checked'};
    }
    assert.ok(path.endsWith('/class/video-slides'));
    return {video,title:'Food webs',slide_count:5,assignment_id:'https://wrong.example/'};
  }});
  await task.command('Find a food web video and make slides with questions.');
  assert.equal(panelSnapshot(task.state()).canCreateVideoSlides,undefined);
  assert.equal(task.state().phase,'review_video');
  await task.decideVideo(task.state().videoReview.id,true);
  await pick(task,'slides');
  assert.equal(approved,true);
  assert.equal(task.state().phase,'error');
  assert.equal(panelSnapshot(task.state()).videoSlidesId,undefined);
});

test('worksheet completion, retry and billing use the recorded assignment outcome', async () => {
  const video = {title:'Water on Earth',url:'https://www.youtube.com/watch?v=abcdefghijk'};
  const events = [], calls = [];
  const task = createBrowserTask({classId:'science',onOutcome:(id,result)=>events.push([id,result]),
    api:async (path, body) => {
      calls.push({path, body});
      if (path.endsWith('/plan')) return {...proposal,topic:'Water cycle',steps:['make_video_worksheet'],
        video_id:'abcdefghijk',video_language:'en'};
      if (path.endsWith('/video')) return {video,video_source_token:'checked'};
      return {thread_id:'thread',assignment_id:'assignment',video};
    }});
  await task.command('Make a video worksheet.');
  await pick(task,'worksheet');
  const {taskId} = task.state();
  assert.equal(calls.at(-1).body.video_id,'abcdefghijk');
  assert.equal(calls.at(-1).body.video_language,'en');
  assert.equal(task.state().phase,'worksheet_pending');
  assert.deepEqual(events,[]);
  task.worksheetProgress('old','assignment',{status:'complete'});
  task.worksheetProgress(taskId,'other',{status:'failed'});
  assert.equal(task.state().phase,'worksheet_pending');
  task.worksheetProgress(taskId,'assignment',{status:'generating',stage_label:'Checking the answer key'});
  assert.match(task.state().status,/Checking the answer key/);
  task.worksheetProgress(taskId,'assignment',{status:'failed'});
  task.worksheetProgress(taskId,'assignment',{status:'complete'});
  assert.deepEqual(events,[[taskId,'failed']]);
  assert.equal(panelSnapshot(task.state()).worksheetState,'failed');
  assert.equal(task.state().material.video,video);
  await Promise.all([task.retryWorksheet(),task.retryWorksheet()]);
  assert.equal(calls.length,5);
  assert.ok(calls[3].body.message.includes(video.url));
  const second = task.state().taskId;
  assert.notEqual(second,taskId);
  task.worksheetProgress(taskId,'assignment',{status:'failed'});
  task.worksheetProgress(second,'assignment',{status:'complete'});
  assert.deepEqual(events,[[taskId,'failed'],[second,'completed']]);
  assert.equal(panelSnapshot(task.state()).worksheetState,'ready');
});

test('only a ready native worksheet can open student slides from its standard Export menu', async () => {
  const assignment = crypto.randomUUID();
  const task = createBrowserTask({classId:'science',api:async path => path.endsWith('/plan')
    ? {...proposal,student_slides:true,steps:['make_video_worksheet']}
    : {assignment_id:assignment,thread_id:'t',video_source_token:'checked',video:{title:'Energy transfer',url:'https://www.youtube.com/watch?v=abcdefghijk'}}});
  await task.command('Make student fillable slides from a food webs video.');
  await pick(task,'worksheet');
  assert.equal(panelSnapshot(task.state()).worksheetAssignmentId,undefined);
  task.worksheetProgress(task.state().taskId,assignment,{status:'complete'});
  assert.equal(panelSnapshot(task.state()).worksheetAssignmentId,assignment);
  assert.match(task.state().status,/Export menu/);
});

test('a restored video worksheet checks its saved assignment before showing a result', () => {
  const video = {title:'The water cycle',url:'https://www.youtube.com/watch?v=abcdefghijk'};
  const task = createBrowserTask({classId:'science',restore:{taskId:'t',material:{video,thread_id:'th',assignment_id:'a'}}});
  assert.equal(task.state().phase,'worksheet_pending');
  assert.equal(panelSnapshot(task.state()).videoFound,undefined);
  task.worksheetProgress('t','a',{status:'failed'});
  assert.equal(task.state().phase,'worksheet_failed');
});

test('an old generating worksheet remains a read-only status check and can still finish', () => {
  const events = [], assignment_id = crypto.randomUUID();
  const task = createBrowserTask({classId:'science',onOutcome:(id,result)=>events.push(result),
    restore:{taskId:'old',material:{thread_id:'create-thread',assignment_id,
      video:{title:'Water cycle',url:'https://www.youtube.com/watch?v=abcdefghijk'}}}});
  task.worksheetProgress('old',assignment_id,{status:'generating',created_at:'2024-06-01T12:00:00+00:00',stage_label:'Writing the questions'});
  const delayed = panelSnapshot(task.state());
  assert.equal(delayed.worksheetState,'delayed');
  assert.equal(delayed.working,false);
  assert.equal(delayed.worksheetThreadId,'create-thread');
  assert.equal(delayed.worksheetAssignmentId,undefined);
  assert.deepEqual(events,[]);
  task.worksheetProgress('old',assignment_id,undefined);
  assert.equal(task.state().worksheetState,'delayed');
  task.worksheetProgress('old',assignment_id,{status:'complete'});
  assert.equal(panelSnapshot(task.state()).worksheetAssignmentId,assignment_id);
  assert.deepEqual(events,['completed']);
});

test('a restored standalone video keeps a watch link without requesting navigation', () => {
  const video = {title:'The water cycle',url:'https://www.youtube.com/watch?v=abcdefghijk'};
  const task = createBrowserTask({classId:'science',restore:{taskId:'t',standaloneVideo:video}});
  assert.deepEqual(panelSnapshot(task.state()).worksheetVideo,video);
  assert.equal(panelSnapshot(task.state()).videoFound,undefined);
  assert.equal(panelSnapshot(task.state()).worksheetThreadId,undefined);
  const tampered = createBrowserTask({classId:'science',restore:{taskId:'t',standaloneVideo:{...video,url:'https://invalid.example/'}}});
  assert.equal(panelSnapshot(tampered.state()).worksheetVideo,undefined);
});

test('a multi-step video task finishes when worksheet and Classroom work are both ready', async () => {
  const video = {title:'Water on Earth',url:'https://www.youtube.com/watch?v=abcdefghijk'};
  const events = [];
  const task = createBrowserTask({classId:'science',onOutcome:(_id,outcome) => events.push(outcome),
    api:async path => path.endsWith('/plan') ? {...proposal,steps:['make_video_worksheet','prepare_classroom']} :
      {assignment_id:'a',thread_id:'t',video_source_token:'checked',video}});
  await task.command('Make a worksheet and prepare it for Classroom.');
  await pick(task,'worksheet');
  assert.equal(task.state().phase,'prepare_classroom');
  task.worksheetProgress(task.state().taskId,'a',{status:'complete'});
  assert.equal(task.state().phase,'prepare_classroom');
  assert.deepEqual(events,[]);
  await task.published('https://classroom.google.com/test');
  assert.deepEqual(events,['completed']);
});

test('restored video materials appear only on the task that produced them', async () => {
  const video = {title:'The water cycle',url:'https://www.youtube.com/watch?v=abcdefghijk'};
  const restore = {taskId:'first', material:{thread_id:'old-sheet',assignment_id:'a',video}};
  const api = async () => ({...proposal,steps:[]});
  const task = createBrowserTask({classId:'science',restore,api});
  assert.deepEqual(panelSnapshot(task.state()).worksheetVideo,video);
  await task.command('What does this class need next?');
  assert.equal(panelSnapshot(task.state()).worksheetVideo, undefined);
  assert.equal(panelSnapshot(task.state()).worksheetThreadId, undefined);
  assert.equal(task.state().material.thread_id, 'old-sheet');
  const newer = createBrowserTask({classId:'science',api,restore:{...restore,
    taskId:task.state().taskId,materialTaskId:'first'}});
  assert.equal(panelSnapshot(newer.state()).worksheetVideo, undefined);
});

test('a grade-specific video review pauses before creation and requires the current teacher choice', async () => {
  const calls = [];
  const review = {title:'How historians study conflict',url:'https://www.youtube.com/watch?v=abcdefghijk',
    grade_level:'7',reason:'This lesson discusses wartime civilian experiences.',token:'private-review-token'};
  const task = createBrowserTask({classId:'history',api:async (path,body) => {
    if (path.endsWith('/plan')) return {...proposal,steps:['make_video_worksheet']};
    calls.push(body);
    if (path.endsWith('/video')) return body.video_review_token ? {video:{title:review.title,url:review.url},video_source_token:'approved'} : {video_review:review};
    return {thread_id:'t',assignment_id:'a',video:{title:review.title,url:review.url}};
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
  await pick(task);
  assert.equal(calls.length,3);
  assert.deepEqual(calls[1],{...calls[0],video_review_token:review.token});
  assert.equal(calls[2].video_source_token,'approved');
  assert.equal(task.state().phase,'worksheet_pending');
  assert.equal(task.state().videoReview,null);
});

test('declining a video or stopping an unsafe page creates no assignment or site history', async () => {
  let writes=0;
  const task = createBrowserTask({classId:'biology',api:async (path) => {
    if (path.endsWith('/plan')) return {...proposal,steps:['make_video_worksheet']};
    assert.ok(path.endsWith('/video'));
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
    if (path.endsWith('/material')) return {assignment_id:'a',thread_id:'t',video:{title:'Health',url:'https://www.youtube.com/watch?v='+body.video_id}};
    return body.video_review_token ? {video_source_token:'approved',video:{title:'Health',url:'https://www.youtube.com/watch?v='+selected}} :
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
  await pick(task);
  assert.equal(task.state().taskId,taskId);
  assert.equal(task.state().phase,'worksheet_pending');
  assert.equal(calls.filter(c=>c.path.endsWith('/plan')).length,1);
  assert.deepEqual(calls.filter(c=>c.path.endsWith('/video')).map(c=>c.body.excluded_video_ids || []),[[],choices.slice(0,1),choices.slice(0,2),choices.slice(0,2)]);
  assert.equal(new Set(calls.slice(1).map(c=>c.body.operation_id)).size,1);
  assert.ok(calls.slice(1).every(c=>c.path.includes('/fifth-grade/') && c.body.topic===proposal.topic));
  assert.equal(calls.at(-2).body.video_review_token,choices[2]);
  assert.equal(calls.at(-1).body.video_id,choices[2]);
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
  assert.equal(values.size,0);
  values.set('lulia.browser.signin',JSON.stringify({mode:'report',at:Date.now()}));
  assert.equal(dashboardReturn('/dashboard',store),'/dashboard');
  values.set('lulia.browser.signin',JSON.stringify({mode:'browser',at:Date.now()-600001}));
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

test('a search pauses a combined request before writing, and rejects stale and repeated choices', async () => {
  const videos = ['first000001','second00002','third000003'].map(id => ({title:id,url:'https://www.youtube.com/watch?v='+id}));
  const calls = [];
  const api = async(path,body) => {
    calls.push({path,body});
    if (path.endsWith('/plan')) return {...proposal,topic:'Water cycle',steps:['make_video_worksheet']};
    if (path.endsWith('/video')) {
      const skip=body.excluded_video_ids || [];
      const video = videos.find(v => !skip.includes(v.title));
      return {video,video_source_token:'checked-'+video.title};
    }
    return {video:videos[2],assignment_id:crypto.randomUUID(),thread_id:'thread'};
  };
  const task = createBrowserTask({classId:'science',api});
  await task.command('Find a water cycle video and make a worksheet.');
  const {taskId}=task.state();
  assert.equal(panelSnapshot(task.state()).videoChoicePending,true);
  assert.equal(calls.length,2);
  await task.chooseVideo('another',taskId,videos[0].url);
  await task.chooseVideo('worksheet',taskId,videos[0].url);
  assert.deepEqual(calls.at(-1).body.excluded_video_ids,[videos[0].title]);
  await task.command('No, find another.');
  assert.deepEqual(calls.at(-1).body.excluded_video_ids,videos.slice(0,2).map(v=>v.title));
  assert.equal(task.state().foundVideo.video.url,videos[2].url);
  await Promise.all([task.chooseVideo('worksheet',taskId,videos[2].url),task.chooseVideo('slides',taskId,videos[2].url)]);
  assert.equal(calls.filter(c=>c.path.endsWith('/material')).length,1);
  assert.equal(calls.filter(c=>c.path.endsWith('/video-slides')).length,0);
  assert.equal(calls.at(-1).body.video_source_token,'checked-'+videos[2].title);
  assert.equal(calls.at(-1).body.directions,proposal.directions);
});

test('a rejected video stays excluded when the dashboard reloads between candidates', async () => {
  const initial = {title:'Water cycle',url:'https://www.youtube.com/watch?v=first000001'};
  const alternative = {title:'Water cycle animation',url:'https://www.youtube.com/watch?v=second00002'};
  let lookup;
  const task = createBrowserTask({classId:'science',api:async path => {
    if (path.endsWith('/plan')) return {...proposal,steps:['make_video_worksheet']};
    if (lookup) throw new Error('Unexpected lookup.');
    if (!task.state().videoSelection.excluded.length) return {video:initial,video_source_token:'private'};
    await new Promise(resolve => {lookup=resolve;});
    return {video:alternative,video_source_token:'another-private-token'};
  }});
  await task.command('Find a water cycle video and make a worksheet.');
  const id=task.state().taskId;
  const pending = task.command('Find me a shorter one.');
  const saved = structuredClone(task.state().videoSelection);
  assert.deepEqual(saved.excluded,['first000001']);
  assert.doesNotMatch(JSON.stringify(saved),/private/);
  task.dispose();
  lookup();
  await pending;
  const requests=[];
  const restored=createBrowserTask({classId:'science',restore:{taskId:id,videoSelection:saved},api:async(path,body)=>{
    requests.push({path,body});
    return path.endsWith('/video') ? {video:alternative,video_source_token:'checked'} : {video:alternative,thread_id:'t',assignment_id:'a'};
  }});
  await restored.chooseVideo('worksheet',id,initial.url);
  assert.equal(requests.length,0);
  await restored.command('Find another, under four minutes please.');
  assert.deepEqual(requests[0].body.excluded_video_ids,['first000001']);
  assert.match(requests[0].body.topic,/under four minutes/);
  await restored.chooseVideo('worksheet',id,initial.url);
  assert.equal(requests.length,1);
  assert.equal(restored.state().phase,'choose_video');
  await restored.command('That one works, make a worksheet.');
  assert.equal(requests.length,2);
  assert.equal(requests[1].body.video_id,'second00002');
  assert.equal(restored.state().phase,'worksheet_pending');
});

test('a five-minute notice applies only to the confirmed material operation', async () => {
  const video={title:'Water cycle',url:'https://www.youtube.com/watch?v=first000001'};
  let finish;
  const task=createBrowserTask({classId:'science',api:async(path)=>{
    if (path.endsWith('/plan')) return {...proposal,steps:['find_video']};
    if (path.endsWith('/video')) return {video,video_source_token:'checked'};
    await new Promise(resolve=>{finish=resolve});
    return {video,assignment_id:crypto.randomUUID()};
  }});
  await task.command('Find a water cycle video.');
  assert.equal(task.state().pendingVideoMaterial,null);
  const saving=pick(task,'slides');
  await new Promise(resolve=>setImmediate(resolve));
  const {taskId,pendingVideoMaterial}=task.state();
  assert.ok(pendingVideoMaterial.startedAt <= Date.now());
  task.materialDelayed(taskId,crypto.randomUUID());
  assert.doesNotMatch(task.state().status,/longer/);
  task.materialDelayed(taskId,pendingVideoMaterial.operationId);
  assert.match(task.state().status,/slides.*five minutes/);
  assert.equal(panelSnapshot(task.state()).working,true);
  finish();
  await saving;
  task.materialDelayed(taskId,pendingVideoMaterial.operationId);
  assert.ok(task.state().status.includes('ready'));
});

test('replayed rejected video or warning never becomes eligible for a material', async () => {
  const video={title:'Water cycle',url:'https://www.youtube.com/watch?v=first000001'};
  let withWarning = false;
  let writes = 0;
  const task=createBrowserTask({classId:'science',api:async(path)=>{
    if (path.endsWith('/plan')) return {...proposal,steps:['make_video_slides']};
    if (!path.endsWith('/video')) { writes++; return {}; }
    return withWarning ? {video_review:{...video,reason:'Preview this scene.',grade_level:'5',token:'held'}} : {video,video_source_token:'checked'};
  }});
  await task.command('Find a water cycle video and make slides.');
  const id=task.state().taskId;
  await pick(task,'another');
  assert.equal(task.state().phase,'error');
  assert.equal(task.state().foundVideo,null);
  withWarning=true;
  await task.command('Find another.');
  assert.equal(task.state().phase,'error');
  assert.equal(task.state().videoReview,null);
  await task.chooseVideo('slides',id,video.url);
  assert.equal(writes,0);
});

test('restored candidate creates exactly the selected material, rechecks the source server-side and keeps classroom steps', async () => {
  const video={title:'Water cycle',url:'https://www.youtube.com/watch?v=first000001',language:'English'};
  const original=createBrowserTask({classId:'science',api:async path=>path.endsWith('/plan')
    ? {...proposal,steps:['make_video_worksheet','prepare_classroom'],requested_course:'Science'}
    : {video,video_source_token:'private'}});
  await original.command('Find a water cycle video and prepare the worksheet for Classroom.');
  const before=original.state();
  const restore={taskId:before.taskId,standaloneVideo:before.foundVideo.video,videoSelection:before.videoSelection};
  assert.doesNotMatch(JSON.stringify(restore),/private/);
  const calls=[];
  const restored=createBrowserTask({classId:'science',restore,api:async(path,body)=>{
    calls.push({path,body});
    return {video,thread_id:'t',assignment_id:'a'};
  }});
  assert.equal(panelSnapshot(restored.state()).videoFound,undefined);
  await restored.command('Yes.');
  assert.equal(calls.length,1);
  assert.ok(calls[0].path.endsWith('/material'));
  assert.equal(calls[0].body.video_id,'first000001');
  assert.equal(calls[0].body.video_source_token,undefined);
  assert.equal(restored.state().phase,'prepare_classroom');
  assert.equal(restored.state().requestedCourse,'Science');
});
