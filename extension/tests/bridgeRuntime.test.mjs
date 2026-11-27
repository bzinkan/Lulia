import assert from 'node:assert/strict';
import test from 'node:test';
import { installBrowserBridge } from '../bridgeRuntime.mjs';
import { PORT_NAME, destinationKey } from '../bridge.mjs';

function event() {
  const listeners = [];
  return {addListener(fn) { listeners.push(fn); }, emit(...args) { for (const fn of listeners) fn(...args); }};
}

function store() {
  const rows = {};
  return {
    async get(key) { return {[key]:rows[key]}; },
    async set(values) { Object.assign(rows,values); },
    async remove(key) { delete rows[key]; },
  };
}

function fixture() {
  const origin = 'https://lulialessonlab.com';
  const panelUrl = 'chrome-extension://dev/sidepanel.html';
  const api = {
    runtime:{id:'dev',getURL:() => panelUrl, getManifest:() => ({externally_connectable:{matches:[origin+'/*']}}),
      onConnectExternal:event(),onMessage:event()},
    storage:{local:store(),session:store()}, action:{onClicked:event()},
    tabs:{onRemoved:event(),onUpdated:event(),query:async()=>[]}, windows:{onRemoved:event(),get:async()=>({focused:true})},
    sidePanel:{open:async () => {}},
  };
  installBrowserBridge(api);
  function connect(teacherId,classId,tabId,windowId,overrides={}) {
    const sent = [];
    const port = {name:PORT_NAME, sender:{origin,frameId:0,url:origin+'/dashboard',tab:{id:tabId,windowId}},
      onMessage:event(),onDisconnect:event(),postMessage:m => sent.push(m),disconnect() {this.onDisconnect.emit();}};
    api.runtime.onConnectExternal.emit(port);
    port.onMessage.emit({type:'register',teacherId,classId,className:classId,gradeLevel:'5',schoolSafety:1,...overrides});
    return {sent,port,key:destinationKey({origin,teacherId,classId,tabId})};
  }
  function panel(windowId,type,params = {}) {
    return new Promise(resolve => api.runtime.onMessage.emit({windowId,type,...params},{id:'dev',url:panelUrl},resolve));
  }
  return {connect,panel,api};
}

test('tab switching never reads the new page, keeps the class and routes Return or an explicit retarget', async()=>{
  const {api,panel,connect}=fixture(), client=connect('teacher','sixth',11,1);
  const original={id:64,windowId:1,url:'https://www.ixl.com/math'};
  const second={id:65,windowId:1};
  let active=original;
  api.tabs.get=async id=>[original,second].find(tab=>tab.id===id);
  api.tabs.query=async()=>[active];
  api.tabs.update=async id=>(active=await api.tabs.get(id));
  api.commands={getAll:async()=>[{name:'_execute_action',shortcut:'Alt+Shift+L'}]};
  api.scripting={executeScript:()=>assert.fail('Tab switches must never trigger page reads')};
  api.action.onClicked.emit(original);
  const paired=await panel(1,'pair',{key:client.key});
  const scope={attachmentId:paired.attachment.id,pair:client.key};
  active=second;
  const away=await panel(1,'state');
  assert.equal(away.focus.away,true);
  assert.equal(away.attachment.provider,'ixl');
  const denied=await panel(1,'attachFocused',{...scope,activeId:65});
  assert.match(denied.error,/toolbar icon or press Alt\+Shift\+L/);
  assert.equal((await panel(1,'returnAttached',scope)).focus.away,false);
  active=second; second.url='https://www.quill.org/teachers';
  const changed=await panel(1,'attachFocused',{...scope,activeId:65});
  assert.equal(changed.attachment.provider,'quill');
  assert.equal(changed.pair,client.key);
  assert.notEqual(changed.attachment.id,scope.attachmentId);
  assert.equal((await panel(1,'returnAttached',scope)).ok,false);
  api.tabs.onRemoved.emit(65,{windowId:1});
  assert.equal((await panel(1,'state')).attachment,null);
});

test('IXL import and saved receipt use only the paired class and dashboard', async () => {
  const {api,connect,panel} = fixture();
  const chosen = connect('teacher','math',11,1);
  const other = connect('teacher','science',12,1);
  const ixl = {id:31,windowId:1,url:'https://www.ixl.com/math'};
  const updates = [];
  api.tabs.get = async () => ixl;
  api.tabs.update = async (id,fields) => {updates.push({id,...fields});};
  api.action.onClicked.emit(ixl);
  const attached = await panel(1,'pair',{key:chosen.key});
  const id = '60000000-0000-4000-a000-000000000001';
  const action = {pair:chosen.key,attachmentId:attached.attachment.id,taskId:''};
  assert.equal((await panel(1,'import',action)).ok,true);
  assert.ok(chosen.sent.some(m => m.type === 'openImport' && m.provider === 'ixl'));
  assert.ok(!other.sent.some(m => m.type === 'openImport'));
  assert.deepEqual(updates.at(-1),{id:11,active:true});
  chosen.port.onMessage.emit({type:'snapshot',snapshot:{growthReportId:id}});
  assert.equal((await panel(1,'state')).snapshot.growthReportId,id);
  assert.equal((await panel(1,'openGrowthReport',{...action,reportId:'stale'})).ok,false);
  assert.equal((await panel(1,'openGrowthReport',{...action,reportId:id})).ok,true);
  assert.equal(updates.at(-1).id,11);
  assert.ok(chosen.sent.some(m => m.type === 'openGrowthReport' && m.reportId === id));
  assert.ok(!other.sent.some(m => m.type === 'openGrowthReport'));
});

test('a known blocked address never enters a page script, a class message or extension storage', async () => {
  const {connect,panel,api} = fixture();
  const client = connect('teacher','room',11,1);
  const tab = {id:31,windowId:1,url:'https://unit-test.xxx/'};
  api.tabs.get = async () => tab;
  let reads = 0;
  api.scripting = {executeScript:async () => {reads++; return [];}};
  await panel(1,'pair',{key:client.key});
  api.action.onClicked.emit(tab);
  const state = await panel(1,'state');
  assert.equal(state.pageSafety?.verdict,'block');
  assert.equal(state.attachment,null);
  assert.equal(reads,0);
  assert.doesNotMatch(JSON.stringify([await api.storage.session.get('browser.window.1'),client.sent]),/unit-test/);
});

test('page warnings bind teacher approval to the current class, grade, document, URL and content', async () => {
  const {connect,panel,api} = fixture();
  const client = connect('teacher','room',11,1);
  const tab = {id:31,windowId:1,url:'https://school.test/history'};
  api.tabs.get = async () => tab;
  let fingerprint='lesson-one', verdict='warn';
  const reads=[];
  api.scripting = {executeScript:async ({func,args}) => {
    if (func.name==='inspectSchoolPage') return [{documentId:'doc', result:{verdict,reason:'Review this lesson.',fingerprint}}];
    reads.push(func.name);
    return [{documentId:'doc',result:func.name==='currentPage' ? {ok:true} : func.name==='sitePolicy' ? {read:true,write:true} :
      {title:'A history lesson',excerpt:'This lesson compares two historical maps of the same community.'}}];
  }};
  api.action.onClicked.emit(tab);
  const state=await panel(1,'pair',{key:client.key});
  const scope={pair:client.key,taskId:'',attachmentId:state.attachment.id};
  await panel(1,'preview',scope);
  const challenge=(await panel(1,'state')).pageSafety;
  assert.equal(challenge?.verdict,'warn');
  assert.deepEqual(reads,[]);
  fingerprint='lesson-two';
  await panel(1,'confirmPageSafety',{...scope,confirmed:true,nonce:challenge.nonce});
  const changed=(await panel(1,'state')).pageSafety;
  assert.notEqual(changed?.nonce,challenge.nonce);
  await panel(1,'confirmPageSafety',{...scope,confirmed:true,nonce:changed.nonce});
  await panel(1,'preview',scope);
  assert.ok(reads.includes('reviewResourcePage'));
  const preview=(await panel(1,'state')).preview;
  verdict='block';
  await panel(1,'share',{...scope,nonce:preview.nonce,resource:{reviewed:true,title:'History',excerpt:'Lesson notes'}});
  const blocked=await panel(1,'state');
  assert.equal(blocked.pageSafety?.verdict,'block');
  assert.ok(!blocked.preview);
  assert.ok(!client.sent.some(m=>m.type==='resource'));
});

test('an idle attachment redirected to a blocked URL is detached without reading either page', async()=>{
  const {api,panel,connect}=fixture(), client=connect('teacher','room',11,1);
  const tab={id:32,windowId:1,url:'https://lesson.test/science'};
  api.tabs.get=async()=>tab;
  api.scripting={executeScript:()=>assert.fail('No script should run on an idle tab')};
  api.action.onClicked.emit(tab);
  const attached=await panel(1,'pair',{key:client.key});
  assert.ok(attached.attachment);
  assert.doesNotMatch(JSON.stringify(await api.storage.session.get('browser.window.1')),/lesson\.test/);
  tab.url='https://lesson.test/live-casino/slots';
  api.tabs.onUpdated.emit(tab.id,{url:tab.url},tab);
  const state=await panel(1,'state');
  assert.equal(state.pageSafety?.verdict,'block');
  assert.equal(state.attachment,null);
  assert.doesNotMatch(JSON.stringify([state,client.sent,await api.storage.session.get('browser.window.1')]),/lesson\.test|live-casino/);
});

test('an outdated dashboard or a class without a grade cannot authorize page assessment',async()=>{
  const {api,panel,connect}=fixture();
  const outdated=connect('teacher','old',40,1,{schoolSafety:undefined});
  const client=connect('teacher','new',41,1,{gradeLevel:''});
  const tab={id:31,windowId:1,url:'https://course.test/draft'};
  api.tabs.get=async()=>tab;
  api.scripting={executeScript:()=>assert.fail('A grade is required before local assessment')};
  api.action.onClicked.emit(tab);
  const state=await panel(1,'pair',{key:client.key});
  assert.ok(!state.choices.some(c=>c.key===outdated.key));
  assert.ok(client.sent.some(m=>m.type==='ready' && m.schoolSafety===1));
  const result=await panel(1,'workTab',{pair:client.key,taskId:'',attachmentId:state.attachment.id});
  assert.equal(result.pageSafety.verdict,'block');
  assert.match(result.pageSafety.reason,/grade/);
  assert.ok(!result.pageSafety.nonce);
  assert.doesNotMatch(JSON.stringify(result),/course\.test/);
});

test('grade approval cannot be reused after a class changes grade or a warning is declined',async()=>{
  const {api,panel,connect}=fixture();
  // A site of student records keeps the page-by-page review that a public teaching site no longer needs to look around.
  const tab={id:31,windowId:1,url:'https://app.schoology.com/history'};
  api.tabs.get=async()=>tab;
  api.scripting={executeScript:async ({func,args})=>{
    assert.equal(func.name,'inspectSchoolPage');
    return [{documentId:'doc',result:{verdict:'warn',reason:'Review this lesson.',fingerprint:'same-'+args[1]}}];
  }};
  const room=connect('teacher','class',11,1,{gradeLevel:'7'});
  api.action.onClicked.emit(tab);
  const state=await panel(1,'pair',{key:room.key});
  const scope={pair:room.key,taskId:'',attachmentId:state.attachment.id};
  const old=await panel(1,'workTab',scope);
  assert.equal(old.pageSafety.grade,'7');
  connect('teacher','class',11,1,{gradeLevel:'3'});
  assert.equal((await panel(1,'confirmPageSafety',{...scope,confirmed:true,nonce:old.pageSafety.nonce})).ok,false);
  const fresh=await panel(1,'workTab',scope);
  assert.equal(fresh.pageSafety.grade,'3');
  assert.notEqual(old.pageSafety.nonce,fresh.pageSafety.nonce);
  assert.equal((await panel(1,'cancelPageSafety',{...scope,nonce:fresh.pageSafety.nonce})).attachment,null);
  assert.equal((await panel(1,'confirmPageSafety',{...scope,confirmed:true,nonce:fresh.pageSafety.nonce})).ok,false);
});

test('the exact selected passage is checked even when the instructional page itself passed',async()=>{
  const {api,panel,connect}=fixture(), client=connect('teacher','class',11,1);
  const tab={id:31,windowId:1,url:'https://course.test/science'};
  api.tabs.get=async()=>tab;
  api.scripting={executeScript:async ({func})=>{
    const result=func.name==='inspectSchoolPage' ? {verdict:'allow',fingerprint:'one'} :
      func.name==='sitePolicy' ? {read:true,write:true} : {title:'Watch free porn videos',excerpt:'hidden beyond the instructional sample'};
    return [{documentId:'doc',result}];
  }};
  api.action.onClicked.emit(tab);
  const state=await panel(1,'pair',{key:client.key});
  const result=await panel(1,'preview',{pair:client.key,taskId:'',attachmentId:state.attachment.id});
  assert.equal(result.pageSafety.verdict,'block');
  assert.doesNotMatch(JSON.stringify([result,client.sent]),/course\.test|hidden beyond|Watch free/);
});

test('an ambiguous teacher edit is used only after a click for those exact edits',async()=>{
  const {api,panel,connect}=fixture(), client=connect('teacher','class',11,1);
  const tab={id:31,windowId:1,url:'https://course.test/science'};
  api.tabs.get=async()=>tab;
  api.scripting={executeScript:async ({func})=>{
    const result=func.name==='inspectSchoolPage' ? {verdict:'allow',fingerprint:'one'} :
      func.name==='sitePolicy' ? {read:true,write:true} : func.name==='currentPage' ? {ok:true} :
      {title:'Science lesson',excerpt:'This science lesson explains the role of sunlight in photosynthesis.'};
    return [{documentId:'doc',result}];
  }};
  api.action.onClicked.emit(tab);
  const state=await panel(1,'pair',{key:client.key});
  const scope={pair:client.key,taskId:'',attachmentId:state.attachment.id};
  const preview=await panel(1,'preview',scope);
  const resource={reviewed:true,title:'Health lesson',excerpt:'This health lesson explains how puberty changes the body.'};
  const pending=await panel(1,'share',{...scope,nonce:preview.preview.nonce,resource});
  assert.equal(pending.pageSafety.verdict,'warn');
  assert.ok(!client.sent.some(m=>m.type==='resource'));
  await panel(1,'confirmPageSafety',{...scope,nonce:pending.pageSafety.nonce,confirmed:true});
  assert.equal(client.sent.filter(m=>m.type==='resource').length,1);
  assert.equal(client.sent.find(m=>m.type==='resource').resource.excerpt,resource.excerpt);
});

for (const blocked of [false,true]) test('a pending native submission waits for its '+(blocked?'blocked':'safe')+' receipt destination',async()=>{
  const {api,panel,connect}=fixture(), client=connect('teacher','class',11,1);
  const tab={id:32,windowId:1,url:'https://course.test/lesson',status:'complete',active:true};
  const destination='https://course.test/'+(blocked?'live-casino/receipt':'receipt');
  let doc='form',commits=0,readbacks=0;
  api.tabs.get=async()=>tab;
  api.scripting={executeScript:async ({func,args})=>{
    assert.notEqual(tab.url,'https://course.test/live-casino/receipt');
    let result;
    if (func.name==='inspectSchoolPage') result={verdict:'allow',fingerprint:doc};
    else if (func.name==='sitePolicy') result={read:true,write:true};
    else if (func.name==='sitePage' && args[1]==='observe') result={controls:[{kind:'button',ref:'c1',label:'Save lesson'}]};
    else if (func.name==='sitePage' && args[1]==='act') result={preview:true,fields:[],label:'Save lesson',expected:['saved']};
    else if (func.name==='sitePage' && args[1]==='commit') {
      commits++; tab.status='loading'; tab.pendingUrl='https://course.test/submit'; result={sent:true};
    } else if (func.name==='sitePage' && args[1]==='readback') { readbacks++; result={verified:true}; }
    else result={ok:true};
    return [{documentId:doc,result}];
  }};
  api.action.onClicked.emit(tab);
  const paired=await panel(1,'pair',{key:client.key});
  client.port.onMessage.emit({type:'snapshot',snapshot:{taskId:'task'}});
  const scope={pair:client.key,attachmentId:paired.attachment.id,taskId:'task'};
  await panel(1,'workTab',scope);
  client.port.onMessage.emit({type:'beginSiteWork',id:'one',taskId:'task'});
  await panel(1,'state');
  const observation=client.sent.find(m=>m.type==='siteObservation');
  client.port.onMessage.emit({type:'siteAction',taskId:'task',id:'two',sessionId:observation.sessionId,
    revision:observation.observation.revision,action:{kind:'click',ref:'c1'}});
  const review=await panel(1,'state');
  tab.active=false;
  const away=await panel(1,'siteConfirm',{...scope,nonce:review.siteWork.nonce,confirmed:true});
  assert.match(away.error,/Return to the attached tab/);
  assert.equal(commits,0);
  tab.active=true;
  const pending=await panel(1,'siteConfirm',{...scope,nonce:review.siteWork.nonce,confirmed:true});
  assert.equal(pending.siteWork.stage,'sent');
  assert.equal(commits,1); assert.equal(readbacks,0);
  tab.url=destination; tab.status='complete'; delete tab.pendingUrl; doc='receipt';
  api.tabs.onUpdated.emit(tab.id,{status:'complete',url:tab.url},tab);
  const final=await panel(1,'state');
  if (blocked) {
    assert.equal(final.pageSafety?.verdict,'block');
    assert.equal(readbacks,0);
    assert.ok(client.sent.some(m=>m.type==='sourceSafetyStop' && m.uncertain===true));
    assert.ok(!client.sent.some(m=>m.type==='siteResult'));
    assert.doesNotMatch(JSON.stringify(client.sent),/live-casino/);
  } else {
    assert.equal(readbacks,1);
    assert.ok(client.sent.some(m=>m.type==='siteResult' && m.status==='verified'));
  }
});

test('only the explicitly paired window and class can send to a teacher conversation', async () => {
  const {connect,panel} = fixture();
  const first = connect('teacher-a','room-1',11,1);
  const second = connect('teacher-a','room-2',12,1);
  const other = connect('teacher-b','room-1',20,2);
  const view = await panel(1,'state');
  assert.deepEqual(view.choices.map(c => c.key),[first.key,second.key]);
  assert.equal((await panel(1,'pair',{key:other.key})).ok,false);
  await panel(1,'pair',{key:second.key});
  const current = {pair:second.key, taskId:'', attachmentId:''};
  assert.equal((await panel(1,'command',{...current,text:'Make a review activity'})).ok,true);
  assert.equal(second.sent.filter(m => m.type === 'command').length,1);
  for (const client of [first,other]) assert.equal(client.sent.filter(m => m.type === 'command').length,0);
  assert.equal((await panel(2,'command',{...current,text:'Wrong window'})).ok,false);
  second.port.onMessage.emit({type:'snapshot',snapshot:{taskId:'new-task',status:'Editing'}});
  assert.equal((await panel(1,'stop',current)).ok,false);
  const replacement = connect('other-teacher','room-3',12,1);
  const afterLogin = await panel(1,'state');
  assert.equal(afterLogin.pair,'');
  assert.ok(!afterLogin.choices.some(c => c.key === second.key));
  assert.equal((await panel(1,'command',{...current,taskId:'new-task',text:'Stale identity'})).ok,false);
  await panel(1,'pair',{key:replacement.key});
  replacement.port.disconnect();
  assert.equal((await panel(1,'state')).pair,'');
});

test('official provider steps stay in the selected class and exact vendor tab without site access', async () => {
  const {connect,panel,api} = fixture();
  const client = connect('teacher-a','room-1',11,1);
  const other = connect('teacher-a','room-2',12,1);
  const tab = {id:31,windowId:1,url:'https://www.ixl.com/math'};
  api.tabs.get = async () => tab;
  api.tabs.update = async (id,{active}) => (id === tab.id && active ? tab : null);
  api.action.onClicked.emit(tab);
  await panel(1,'pair',{key:client.key});
  const show = (port,provider,practiceRef,evidenceKind='export') => port.onMessage.emit({type:'showProviderSteps',id:'1',provider,practiceRef,evidenceKind});
  show(other.port,'ixl','Fraction models');
  assert.equal((await panel(1,'state')).providerSteps,undefined);
  assert.equal(other.sent.at(-1).ok,false);
  show(client.port,'ixl','ABC');
  assert.deepEqual((await panel(1,'state')).providerSteps,{provider:'ixl',practiceRef:'ABC',evidenceKind:'export'});
  show(client.port,'ixl','Order fractions');
  assert.equal((await panel(1,'state')).providerSteps.practiceRef,'Order fractions');
  const state = await panel(1,'state');
  await panel(1,'command',{pair:client.key,taskId:'',attachmentId:state.attachment.id,text:'What about this student here?'});
  assert.equal(client.sent.at(-1).attachedProvider,'ixl');
  show(client.port,'quill','Comma placement','diagnostic');
  assert.equal((await panel(1,'state')).providerSteps,undefined);
  assert.equal(client.sent.at(-1).ok,false);
  tab.url = 'https://www.quill.org/teachers/classrooms/dashboard';
  api.action.onClicked.emit(tab);
  show(client.port,'quill','Comma placement','diagnostic');
  assert.equal((await panel(1,'state')).providerSteps.practiceRef,'Comma placement');
  client.port.onMessage.emit({type:'clearProviderSteps'});
  assert.equal((await panel(1,'state')).providerSteps,undefined);
  show(client.port,'quill','Student ID: 98345');
  assert.equal((await panel(1,'state')).providerSteps,undefined);
  show(client.port,'quill','Comma placement');
  tab.url = 'https://elsewhere.test';
  api.tabs.onUpdated.emit(tab.id,{status:'complete'},tab);
  assert.equal((await panel(1,'state')).providerSteps,undefined);
  show(client.port,'quill','Comma placement');
  assert.equal((await panel(1,'state')).providerSteps,undefined);
  assert.equal(client.sent.at(-1).ok,false);
  assert.ok(!client.sent.some(m => m.type === 'sitePractice'));
});

async function pairedQuill() {
  const {connect,panel,api} = fixture();
  const client = connect('teacher','class',11,1);
  const tab = {id:31,windowId:1,url:'https://www.quill.org/teachers/classrooms/dashboard'};
  const visits = [];
  api.tabs.get = async id => id === tab.id ? tab : null;
  api.tabs.update = async (id,changes) => {
    visits.push({id,...changes});
    tab.url = changes.url;
    return tab;
  };
  api.action.onClicked.emit(tab);
  const state = await panel(1,'pair',{key:client.key});
  const scope = {pair:client.key,taskId:'',attachmentId:state.attachment.id};
  const request = (type,data) => panel(1,type,{...scope,...data});
  return {client,tab,request,visits};
}

test('YouTube commands from a selected class reach Lulia without page inspection', async () => {
  const {connect,panel,api} = fixture();
  const client = connect('teacher','grade3',11,1);
  const tab = {id:31,windowId:1,url:'https://m.youtube.com/watch?v=abcdefghijk'};
  api.tabs.get = async () => tab;
  api.action.onClicked.emit(tab);
  const state = await panel(1,'pair',{key:client.key});
  const scope = {pair:client.key,taskId:'',attachmentId:state.attachment.id};
  assert.equal(state.attachment.mode,'video');
  assert.equal((await panel(1,'command',{...scope,text:'Find a video and make a worksheet.'})).ok,true);
  assert.equal(client.sent.at(-1).attachedProvider,'youtube');
  assert.equal(client.sent.at(-1).attachedVideoId,'abcdefghijk');
  assert.ok(!client.sent.at(-1).hasSiteAttachment);
  assert.equal((await panel(1,'workTab',scope)).ok,false);
  assert.equal((await panel(1,'search',{...scope,query:'water cycle'})).ok,false);
  const threadId = crypto.randomUUID();
  client.port.onMessage.emit({type:'snapshot',snapshot:{taskId:'task',worksheetThreadId:threadId}});
  const visits = [];
  api.tabs.update = async (id,details) => visits.push({id,...details});
  assert.equal((await panel(1,'openWorksheet',{...scope,taskId:'task'})).ok,true);
  assert.deepEqual(visits,[{id:11,active:true,url:'https://lulialessonlab.com/create?thread=' + threadId}]);
});

test('choosing another grade opens that signed-in class and preserves the original conversation', async () => {
  const {connect,panel,api} = fixture();
  const third = connect('teacher','class3',11,1);
  third.port.onMessage.emit({type:'classChoices',classes:[{id:'class3',label:'Science · Grade 3'},{id:'class7',label:'Science · Grade 7'}]});
  const created = [];
  api.tabs.create = async opts => { created.push(opts); return {id:24}; };
  const choices = (await panel(1,'state')).choices;
  assert.equal(choices.find(c => c.key === third.key)?.name,'Science · Grade 3');
  const other = choices.find(c => c.name === 'Science · Grade 7');
  assert.ok(other);
  assert.equal((await panel(1,'pair',{key:other.key})).pair,'');
  assert.deepEqual(created,[{windowId:1,active:false,url:'https://lulialessonlab.com/dashboard?browser=1&class=class7'}]);
  connect('teacher','class3',24,1);
  assert.equal((await panel(1,'state')).pair,'');
  const seventh = connect('teacher','class7',24,1);
  const paired = await panel(1,'state');
  assert.equal(paired.pair,seventh.key);
  assert.ok(paired.choices.some(c => c.key === third.key));
  await panel(1,'command',{pair:seventh.key,taskId:'',attachmentId:'',text:'Find a video on the water cycle and make a worksheet.'});
  assert.equal(seventh.sent.at(-1).type,'command');
  assert.ok(!third.sent.some(msg => msg.type==='command'));
});

test('a teacher can open Quill destinations in the attached tab with no page inspection', async () => {
  const {client,tab,request,visits} = await pairedQuill();
  const result = await request('command',{text:'Open My Diagnostics in Quill.'});
  assert.deepEqual(visits,[{id:tab.id,active:true,url:'https://www.quill.org/teachers/progress_reports/diagnostic_reports'}]);
  assert.match(result.info,/My Diagnostics/);
  assert.equal((await request('quillNavigate',{destination:'activities'})).ok,true);
  assert.equal(visits.at(-1).url,'https://www.quill.org/assign');
  assert.ok(!client.sent.some(m => ['command','sitePractice','reading'].includes(m.type)));
});

test('Quill navigation leaves compound commands intact and rejects stale tabs or unknown destinations', async () => {
  const {client,tab,request,visits} = await pairedQuill();
  for (const text of ['Open My Diagnostics and recommend practice for my class','Open Data Export']) {
    await request('command',{text});
    assert.equal(client.sent.at(-1).text,text);
    assert.equal(client.sent.at(-1).attachedProvider,'quill');
  }
  for (const destination of ['export','https://www.quill.org/custom','__proto__','toString']) {
    assert.equal((await request('quillNavigate',{destination})).ok,false);
  }
  assert.equal((await request('quillNavigate',{destination:'activities',attachmentId:'old-tab'})).ok,false);
  tab.windowId = 2;
  assert.equal((await request('quillNavigate',{destination:'activities'})).ok,false);
  tab.windowId = 1;
  tab.pendingUrl = 'https://other.test';
  assert.equal((await request('command',{text:'Open Assign Activities'})).ok,false);
  tab.url = tab.pendingUrl;
  delete tab.pendingUrl;
  assert.equal((await request('quillNavigate',{destination:'activities'})).ok,false);
  assert.deepEqual(visits,[]);
});

test('opening classes reuses the pending dashboard and then the connected dashboard in this window', async () => {
  const {api, panel, connect} = fixture();
  const tabs = new Map(), visits = [];
  api.tabs.create = async opts => {
    const tab = {...opts, id:tabs.size + 20};
    tabs.set(tab.id,tab);
    return tab;
  };
  api.tabs.get = async id => tabs.get(id);
  api.tabs.update = async (id, opts) => { visits.push({id,...opts}); return tabs.get(id); };
  const [first, second] = await Promise.all([panel(1,'open'), panel(1,'open')]);
  assert.ok(first.ok && second.ok);
  assert.equal(tabs.size,1);
  assert.deepEqual(visits,[{id:20,active:true}]);
  // A teacher who already has a signed-in class tab should not get another dashboard.
  const existing = connect('teacher','science',74,2);
  tabs.set(74,{id:74,windowId:2,url:'https://lulialessonlab.com/classes'});
  assert.equal((await panel(2,'state')).choices[0].key,existing.key);
  assert.ok((await panel(2,'open')).ok);
  assert.equal(tabs.size,2);
  assert.deepEqual(visits.at(-1),{id:74,active:true});
  // A tab that the teacher moved into another window or took to another site is theirs.
  tabs.set(20,{id:20,windowId:3});
  assert.ok((await panel(1,'open')).ok);
  assert.equal(tabs.size,3);
  tabs.set(22,{id:22,windowId:1,url:'https://example.org/lesson'});
  assert.ok((await panel(1,'open')).ok);
  assert.equal(tabs.size,4);
});

test('switching classes navigates the extension-created workspace instead of accumulating class tabs', async () => {
  const {api, panel, connect} = fixture();
  const tabs = new Map(), visits = [];
  api.tabs.create = async opts => {
    const tab = {...opts,id:41+tabs.size};
    tabs.set(tab.id,tab);
    return tab;
  };
  api.tabs.get = async id => tabs.get(id);
  api.tabs.update = async (id, opts) => {
    visits.push({id,...opts});
    return Object.assign(tabs.get(id),opts);
  };
  assert.ok((await panel(1,'open')).ok);
  const science = connect('teacher','science',41,1);
  science.port.onMessage.emit({type:'classChoices',classes:[{id:'history',label:'History'}]});
  const history = (await panel(1,'state')).choices.find(c => c.name==='History');
  assert.ok((await panel(1,'pair',{key:history.key})).ok);
  assert.equal(tabs.size,1);
  assert.deepEqual(visits,[{id:41,url:'https://lulialessonlab.com/dashboard?browser=1&class=history'}]);
  const destination = connect('teacher','history',41,1);
  assert.equal((await panel(1,'state')).pair,destination.key);
});

test('a fresh panel search opens the verified watch page once in the original YouTube tab',async()=>{
  const {connect,panel,api}=fixture(), client=connect('teacher','room',11,1);
  const tab={id:31,windowId:1,url:'https://www.youtube.com/'};
  const navigations=[];
  api.tabs.get=async()=>({...tab});
  api.tabs.update=async(id,change)=>{ navigations.push({id,...change}); Object.assign(tab,change); return tab; };
  api.action.onClicked.emit(tab);
  const paired=await panel(1,'pair',{key:client.key});
  const scope={pair:client.key,taskId:'',attachmentId:paired.attachment.id};
  await panel(1,'command',{...scope,text:'Find a food web video'});
  const request=client.sent.find(m=>m.type==='command');
  assert.ok(request.videoRequestId);
  const video={title:'Food webs',url:'https://www.youtube.com/watch?v=a0b1C2d3_-Z'};
  const publish=(id,fields)=>client.port.onMessage.emit({type:'snapshot',videoRequestId:id,snapshot:{taskId:'new-task',...fields}});
  publish(request.videoRequestId,{working:true});
  assert.equal((await panel(1,'state')).snapshot.working,true);
  publish('unrelated',{videoFound:true,worksheetVideo:video});
  publish(request.videoRequestId,{videoReviewPending:true,worksheetVideo:video});
  assert.equal((await panel(1,'state')).snapshot.worksheetVideo,undefined);
  assert.deepEqual(navigations,[]);
  publish(request.videoRequestId,{videoFound:true,worksheetVideo:video});
  const done=await panel(1,'state');
  assert.deepEqual(done.snapshot.worksheetVideo,video);
  assert.equal(done.videoIsOpen,true);
  assert.deepEqual(navigations,[{id:31,url:video.url}]);
  tab.url='https://www.youtube.com/';
  publish(request.videoRequestId,{videoFound:true,worksheetVideo:video});
  await panel(1,'state');
  assert.equal(navigations.length,1);
});

test('a changed YouTube tab keeps the returned link without interrupting the teacher',async()=>{
  const {connect,panel,api}=fixture(), client=connect('teacher','room',11,1);
  const tab={id:31,windowId:1,url:'https://www.youtube.com/'};
  api.tabs.get=async()=>tab;
  api.tabs.update=()=>assert.fail('A tab the teacher navigated must stay put');
  api.action.onClicked.emit(tab);
  const state=await panel(1,'pair',{key:client.key});
  await panel(1,'command',{pair:client.key,taskId:'',attachmentId:state.attachment.id,text:'Find a video about rain'});
  const {videoRequestId}=client.sent.find(m=>m.type==='command');
  tab.url+='feed/subscriptions';
  const video={title:'Rain',url:'https://www.youtube.com/watch?v=a0b1C2d3_-Z'};
  client.port.onMessage.emit({type:'snapshot',videoRequestId,snapshot:{taskId:'task',videoFound:true,worksheetVideo:video}});
  const result=await panel(1,'state');
  assert.deepEqual(result.snapshot.worksheetVideo,video);
  assert.equal(result.videoIsOpen,false);
});

test('the selected video can become a slide deck in its paired Lulia tab',async()=>{
  const {connect,panel,api}=fixture(), client=connect('teacher','room',11,1);
  const deck='07342c98-7654-4321-8765-123456789abc';
  const video={title:'Food webs',url:'https://www.youtube.com/watch?v=a0b1C2d3_-Z'};
  const visits=[];
  api.tabs.update=async(id,change)=>{ visits.push({id,...change}); return {id}; };
  await panel(1,'pair',{key:client.key});
  client.port.onMessage.emit({type:'snapshot',snapshot:{taskId:'chosen',worksheetVideo:video,canCreateVideoSlides:true}});
  const scope={pair:client.key,taskId:'chosen',attachmentId:''};
  await panel(1,'createVideoSlides',scope);
  assert.deepEqual(client.sent.at(-1),{type:'createVideoSlides',taskId:'chosen'});
  client.port.onMessage.emit({type:'snapshot',snapshot:{taskId:'deck',worksheetVideo:video,videoSlidesId:deck}});
  await panel(1,'openVideoSlides',{...scope,taskId:'deck'});
  assert.deepEqual(visits,[{id:11,active:true,url:'https://lulialessonlab.com/assignments/'+deck}]);
  client.port.onMessage.emit({type:'snapshot',snapshot:{taskId:'bad',worksheetVideo:video,videoSlidesId:'https://outside.invalid'}});
  assert.equal((await panel(1,'state')).snapshot.videoSlidesId,undefined);
});

test('only a finished worksheet offers its native Chromebook export',async()=>{
  const {connect,panel,api}=fixture(), client=connect('teacher','room',11,1);
  const assignmentId=crypto.randomUUID(), threadId=crypto.randomUUID();
  const video={title:'Water cycle',url:'https://www.youtube.com/watch?v=a0b1C2d3_-Z'};
  const visits=[];
  api.tabs.update=async(id,change)=>{ visits.push({id,...change}); return {id}; };
  await panel(1,'pair',{key:client.key});
  const scope={pair:client.key,taskId:'sheet',attachmentId:''};
  function progress(worksheetState,id) {
    client.port.onMessage.emit({type:'snapshot',snapshot:{taskId:'sheet',worksheetVideo:video,worksheetState,
      worksheetThreadId:threadId,worksheetAssignmentId:id}});
  }
  progress('pending',assignmentId);
  assert.equal((await panel(1,'openStudentSlides',scope)).ok,false);
  progress('ready','/assignments/foreign?export=elsewhere');
  assert.equal((await panel(1,'openStudentSlides',scope)).ok,false);
  progress('ready',assignmentId);
  assert.equal((await panel(1,'openStudentSlides',scope)).ok,true);
  assert.deepEqual(visits,[{id:11,active:true,url:'https://lulialessonlab.com/assignments/'+assignmentId+'?export=student-slides'}]);
});

test('full results focuses the paired dashboard and opens only its current task',async()=>{
  const {connect,panel,api}=fixture(), client=connect('teacher','science',11,1);
  const visits=[];
  api.tabs.update=async(id,change)=>{visits.push({id,...change}); return {id};};
  await panel(1,'pair',{key:client.key});
  client.port.onMessage.emit({type:'snapshot',snapshot:{taskId:'food-webs',
    worksheetVideo:{title:'Food webs',url:'https://www.youtube.com/watch?v=a0b1C2d3_-Z'}}});
  const scope={pair:client.key,attachmentId:''};
  assert.equal((await panel(1,'openFullResults',{...scope,taskId:'water-cycle'})).ok,false);
  assert.equal((await panel(1,'openFullResults',{...scope,taskId:'food-webs'})).ok,true);
  assert.deepEqual(visits,[{id:11,active:true}]);
  assert.deepEqual(client.sent.at(-1),{type:'openTaskResult',taskId:'food-webs'});
});

test('each teacher choice belongs to the displayed candidate and alternatives reuse the attached tab',async()=>{
  const {connect,panel,api}=fixture(), client=connect('teacher','room',11,1);
  const tab={id:31,windowId:1,url:'https://www.youtube.com/'};
  const visits=[];
  api.tabs.get=async()=>({...tab});
  api.tabs.update=async(id,change)=>{ visits.push([id,change.url]); Object.assign(tab,change); return {...tab}; };
  api.action.onClicked.emit(tab);
  const paired=await panel(1,'pair',{key:client.key});
  const scope={pair:client.key,taskId:'',attachmentId:paired.attachment.id};
  await panel(1,'command',{...scope,text:'Find a water cycle video and make a worksheet'});
  let grant=client.sent.at(-1).videoRequestId;
  const taskId='search', urlA='https://www.youtube.com/watch?v=WaterCycleA', urlB=urlA.slice(0,-1)+'B', urlC=urlA.slice(0,-1)+'C';
  function propose(url) {
    client.port.onMessage.emit({type:'snapshot',videoRequestId:grant,snapshot:{taskId,
      worksheetVideo:{title:'Water cycle',url},videoChoicePending:true,videoFound:true}});
  }
  propose(urlA);
  assert.equal((await panel(1,'state')).snapshot.videoChoicePending,true);
  assert.equal((await panel(1,'chooseVideo',{...scope,taskId,choice:'worksheet',videoUrl:urlC})).ok,false);
  tab.url += '&t=16s';
  await panel(1,'chooseVideo',{...scope,taskId,choice:'another',videoUrl:urlA});
  assert.equal(client.sent.at(-1).type,'chooseVideo');
  grant=client.sent.at(-1).videoRequestId;
  assert.ok(grant);
  propose(urlB);
  assert.equal((await panel(1,'state')).videoIsOpen,true);
  assert.equal((await panel(1,'chooseVideo',{...scope,taskId,choice:'slides',videoUrl:urlA})).ok,false);
  // The dashboard can advance to its next candidate within the authorized search.
  propose(urlC);
  await panel(1,'state');
  const response=await panel(1,'chooseVideo',{...scope,taskId,choice:'worksheet',videoUrl:urlC});
  assert.equal(response.commandSent,true);
  assert.equal(client.sent.at(-1).videoUrl,urlC);
  assert.deepEqual(visits,[[tab.id,urlA],[tab.id,urlB],[tab.id,urlC]]);
});

test('on a public teaching site Lulia looks around without a review of each page, and still stops for a blocked one',async()=>{
  const {api,panel,connect}=fixture(), client=connect('teacher','class',11,1);
  const tab={id:33,windowId:1,url:'https://lessons.test/catalog',status:'complete',active:true};
  let verdict='warn';
  const ran=[];
  api.tabs.get=async()=>tab;
  api.scripting={executeScript:async ({func,args})=>{
    if (func.name==='inspectSchoolPage') return [{documentId:'doc',result:{verdict,reason:'Review this lesson.',fingerprint:'page'}}];
    ran.push(func.name+(typeof args[1]==='string' ? ':'+args[1] : ''));
    // While browsing, only the policy reader is handed the moment-to-moment guard.
    if (func.name==='openPage') assert.equal(args.length,3);
    let result={ok:true};
    if (func.name==='sitePolicy') result={read:false,write:false,reason:'Automated access prohibited'};
    else if (func.name==='sitePage' && args[1]==='observe') result={controls:[]};
    else if (func.name==='openPage') result={open:true,stamp:'s1',elsewhere:[],
      page:{title:'Science lessons',path:'/catalog',headings:['Science'],text:'Lessons that compare food webs in two ecosystems.'},
      controls:[{ref:'p00000000000000a1',kind:'link',role:'link',label:'Food webs lesson',enabled:true,zone:'main',onscreen:true,to:'/lessons/food-webs'}]};
    else if (func.name==='reviewResourcePage') result={title:'Food webs',excerpt:'This lesson compares food webs in two ecosystems.'};
    return [{documentId:'doc',result}];
  }};
  api.action.onClicked.emit(tab);
  const paired=await panel(1,'pair',{key:client.key});
  client.port.onMessage.emit({type:'snapshot',snapshot:{taskId:'task'}});
  const scope={pair:client.key,attachmentId:paired.attachment.id,taskId:'task'};
  const armed=await panel(1,'workTab',scope);
  assert.equal(armed.pageSafety,null);
  assert.equal(armed.siteArmed,true);
  // The teacher's command for that tab goes to Lulia without a review of the page either.
  const asked=await panel(1,'command',{...scope,text:'Find a food web lesson'});
  assert.equal(asked.pageSafety,null);
  assert.ok(client.sent.some(m=>m.type==='command' && m.siteArmed===true));
  client.port.onMessage.emit({type:'beginSiteWork',id:'one',taskId:'task'});
  await panel(1,'state');
  const seen=client.sent.find(m=>m.type==='siteObservation');
  assert.equal(seen.observation.open.controls[0].label,'Food webs lesson');
  assert.deepEqual(seen.observation.capabilities,['open','finish']);
  assert.ok(ran.includes('openPage:observe'));
  // Taking a passage for class material is use, not looking: the teacher reviews the page first.
  await panel(1,'siteStop',scope);
  await panel(1,'preview',scope);
  assert.equal((await panel(1,'state')).pageSafety?.verdict,'warn');
  assert.ok(!ran.includes('reviewResourcePage'));
  // A blocked page stops everything, looking included.
  verdict='block';
  const blocked=await panel(1,'workTab',scope);
  assert.equal(blocked.pageSafety?.verdict,'block');
});
