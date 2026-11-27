import assert from 'node:assert/strict';
import test from 'node:test';
import {createBrowserTask,panelSnapshot} from '../src/lib/browserTask.mjs';

function setup({step,save,pendingSiteResult,liveSiteResult,continuation=false} = {}) {
  const sent = [], calls = [], stops = [],resumes=[];
  const task = createBrowserTask({classId:'fixture',pendingSiteResult,liveSiteResult,siteBridge:() => ({
    beginSiteWork:async () => true,siteAction:async packet => {sent.push(packet); return true;},
    recoverSiteWork:async()=>true,holdSite:async(type,packet)=>{resumes.push({type,packet});return true;},
    stopSiteWork:(...args) => stops.push(args),
  }),api:async (path,body) => {
    calls.push({path,body});
    if (path.endsWith('/plan')) return {steps:body.site_work_run_id ? ['make_material'] :
      continuation ? ['work_on_site','make_material'] : ['work_on_site'],topic:'Equivalent fractions',format:'worksheet'};
    if (path.endsWith('/step')) return step ? step(body) : {action:{kind:'click',ref:'c1'}};
    if (path.endsWith('/results')) return save ? save(body) : body;
    if (path.endsWith('/progress')) return {};
    if (path.endsWith('/material')) return {assignment_id:'material',thread_id:'thread'};
    throw new Error('Unexpected API call');
  }});
  const sessionId = crypto.randomUUID();
  const packet = () => ({taskId:task.state().taskId,sessionId,observation:{host:'school.example',revision:crypto.randomUUID(),
    controls:[{ref:'c1',kind:'button',label:'Open curriculum',privateInput:'local value'}],rawPageText:'private'}});
  return {task,packet,sessionId,sent,calls,stops,resumes};
}

test('ordinary site command waits for a terminal receipt, saves once, then continues using its scoped result',async () => {
  const {task,packet,sessionId,sent,calls} = setup({continuation:true});
  await task.command('Open the curriculum and make a worksheet.',{hasSiteAttachment:true});
  const first = packet();
  await task.siteObservation(first);
  await task.siteObservation(first);
  await task.siteObservation({...first,sessionId:crypto.randomUUID()});
  assert.equal(sent.length,1);
  assert.ok(!JSON.stringify(calls).includes('private'));
  task.siteReviewedPassage({taskId:first.taskId,resource:{title:'Fraction strips',host:'school.example',excerpt:'Two fourths equal one half.'}});
  const receipt = {taskId:first.taskId,sessionId,host:'school.example',status:'verified',detail:'Activity assigned.'};
  await task.siteOutcome({...receipt,host:'elsewhere.example'});
  assert.equal(calls.length,2);
  await task.siteOutcome(receipt);
  await task.siteOutcome(receipt);
  assert.deepEqual(calls.map(c => c.path.split('/').at(-1)),['plan','step','results','plan','material']);
  assert.equal(calls[3].body.site_work_run_id,sessionId);
  assert.equal(calls[4].body.resource.excerpt,'Two fourths equal one half.');
  assert.equal(task.state().phase,'done');
});

test('armed command carries scoped semantic controls, then pause discards a pending decision',async () => {
  let decide;
  const {task,packet,calls,sent}=setup({step:()=>new Promise(resolve=>{decide=resolve;})});
  await task.command('Find food webs in my teaching tab',{siteArmed:true,hasSiteAttachment:true});
  assert.equal(calls[0].body.site_armed,true);
  const observed=packet();const ref='g0123456789abcdef';
  observed.observation.controls=[{ref,kind:'scroll',role:'scroll',label:'Scroll down',enabled:true,
    bbox:{x:0,y:0,w:10,h:10,privateText:'secret'},relevance:1,href:'private'}];
  observed.observation.topicMatched=false;
  const response=task.siteObservation(observed);
  await task.siteProgress({...observed,type:'sitePaused'});
  decide({action:{kind:'scroll',ref}});
  await response;
  assert.equal(sent.length,0);assert.equal(task.state().phase,'site_held');
  const body=calls.find(c=>c.path.endsWith('/step')).body;
  assert.equal(body.run_id,observed.sessionId);assert.equal(body.observation.topicMatched,false);
  assert.deepEqual(body.observation.controls[0].bbox,{x:0,y:0,w:10,h:10});
  assert.equal(body.observation.controls[0].href,undefined);
});

test('a compound material waits for a same-site reviewed passage from an older worker',async () => {
  const {task,packet,calls}=setup({continuation:true});
  await task.command('Find the activity and make a worksheet.',{siteArmed:true,hasSiteAttachment:true});
  const observed=packet();await task.siteObservation(observed);
  await task.siteOutcome({...observed,host:'school.example',status:'complete',detail:'Reviewed the activity.'});
  assert.equal(task.state().phase,'find_resource');
  assert.equal(await task.resource({host:'other.example',title:'Other site',excerpt:'Unrelated'}),false);
  assert.ok(!calls.some(call=>call.path.endsWith('/material')));
  await task.resource({host:'school.example',title:'Food webs',excerpt:'An owl eats mice and shrews.'});
  assert.equal(calls.at(-1).body.resource.excerpt,'An owl eats mice and shrews.');
});

test('stopping during a model call invalidates its page action and prevents a queued follow-up',async () => {
  let resolve;
  const {task,packet,sent,stops,calls} = setup({continuation:true,step:() => new Promise(r => {resolve=r;})});
  await task.command('Review the course and make a worksheet.');
  const first = packet();
  const waiting = task.siteObservation(first);
  task.stop();
  resolve({action:{kind:'click',ref:'c1'}});
  await waiting;
  assert.equal(stops.length,1);
  assert.equal(sent.length,0);
  await task.siteOutcome({...first,host:first.observation.host,status:'stopped',detail:'Teacher stopped this task.'});
  assert.equal(calls.filter(c => c.path.endsWith('/material')).length,0);
});

test('a lost save response retries only the result and retains its idempotent key and evidence signature',async () => {
  let tries = 0;
  const {task,packet,sent,calls} = setup({step:() => ({action:{kind:'finish'},summary:'Two fraction resources.',
    recommendation:'Compare two representations.',summary_token:'signed-summary'}),save:body => {
    if (++tries === 1) throw new Error('Lost response');
    return body;
  }});
  await task.command('Review the fraction resources.');
  const first = packet();
  await task.siteObservation(first);
  await task.siteOutcome({...first,status:'complete',host:first.observation.host,detail:'Reviewed the page.'});
  assert.equal(task.state().phase,'site_save_error');
  await task.retrySiteSave();
  const saves = calls.filter(c => c.path.endsWith('/results'));
  assert.deepEqual(saves[0].body,saves[1].body);
  assert.equal(saves[0].body.summary_token,'signed-summary');
  assert.equal(sent.length,1);
  assert.equal(task.state().phase,'done');
});

test('a safety stop invalidates an outstanding page action and drops stale receipts without writing a site result',async () => {
  let resolve;
  const writes = [];
  const {task,packet,sent,stops,calls} = setup({continuation:true,step:() => new Promise(r => {resolve=r;}),
    pendingSiteResult:{read:() => null,write:value => writes.push(value)}});
  await task.command('Review the course and make a worksheet.');
  const first = packet();
  const waiting = task.siteObservation(first);
  task.sourceSafetyStop({taskId:first.taskId});
  resolve({action:{kind:'click',ref:'c1'}});
  await waiting;
  await task.siteOutcome({...first,host:'unreviewed.invalid',status:'stopped',detail:'Restricted'});
  assert.equal(task.state().phase,'stopped');
  assert.doesNotMatch(JSON.stringify(task.state()),/unreviewed|Restricted/);
  assert.deepEqual(sent,[]);
  assert.deepEqual(stops,[]);
  assert.deepEqual(writes,[]);
  assert.deepEqual(calls.map(c => c.path.split('/').at(-1)),['plan','step']);
});

test('reopening the dashboard recovers an unsaved receipt without restarting work on the teaching site',async () => {
  let stored = null;
  const pendingSiteResult = {read:() => stored,write:v => { stored=v; }};
  const first = setup({pendingSiteResult,save:() => {throw new Error('Offline');}});
  await first.task.command('Save the activity.');
  const observed = first.packet();
  await first.task.siteObservation(observed);
  await first.task.siteOutcome({...observed,host:observed.observation.host,status:'verified',detail:'Activity saved.'});
  first.task.dispose();
  assert.equal(stored.run_id,observed.sessionId);
  const reload = setup({pendingSiteResult});
  await reload.task.restoreSiteResult();
  assert.equal(reload.calls.length,1);
  assert.ok(reload.calls[0].path.endsWith('/results'));
  assert.equal(reload.task.state().siteResult.run_id,observed.sessionId);
  assert.equal(reload.sent.length,0);
  assert.equal(stored,null);
});

test('reopening a live site run restores observed activity, checks the original command and resumes a fresh revision',async()=>{
  const command='Review the meadow and create a worksheet.';
  let pointer=null,first;
  const lastRevision=crypto.randomUUID();
  const liveSiteResult={read:()=>pointer,write:value=>{pointer=value;},status:async()=>({
    run_id:first.sessionId,state:'paused',last_revision:lastRevision,steps:8,
    activity:[{kind:'open',label:'Library',outcome:'observed'}]})};
  first=setup({liveSiteResult,continuation:true});
  await first.task.command(command,{siteArmed:true,hasSiteAttachment:true});
  const firstPage=first.packet();await first.task.siteObservation(firstPage);
  assert.deepEqual(Object.keys(pointer).sort(),['followUp','requestHash','sessionId','taskId']);
  assert.equal(pointer.followUp,true);
  first.task.dispose();
  assert.deepEqual(first.stops,[]);
  const reload=setup({liveSiteResult,continuation:true});
  await reload.task.reconnectSite();
  assert.equal(reload.task.state().phase,'site_recover_command');
  assert.deepEqual(panelSnapshot(reload.task.state()).siteActivity,['Opened “Library”']);
  await reload.task.command('Different instruction');
  assert.deepEqual(reload.resumes,[]);
  await reload.task.command(command);
  assert.equal(reload.resumes[0].type,'resumeSiteWork');
  assert.equal(reload.resumes[0].packet.sessionId,first.sessionId);
  const fresh={...firstPage,observation:{...firstPage.observation,revision:crypto.randomUUID()}};
  await reload.task.siteProgress({...fresh,type:'siteResumed'});
  assert.equal(reload.calls[0].body.expected_revision,lastRevision);
  await reload.task.siteObservation(fresh);
  const step=reload.calls.find(c=>c.path.endsWith('/step'));
  assert.equal(step.body.run_id,first.sessionId);
  assert.equal(step.body.history[0].kind,'open');
  reload.task.siteReviewedPassage({taskId:firstPage.taskId,resource:{host:fresh.observation.host,title:'Food webs',excerpt:'Owls eat mice.'}});
  await reload.task.siteOutcome({...fresh,host:fresh.observation.host,status:'complete',detail:'Reviewed the resource.'});
  assert.equal(reload.calls.at(-1).body.resource.excerpt,'Owls eat mice.');
  assert.equal(pointer,null);
});

test('the real page of a public teaching site reaches the planner by named fields, and its steps are remembered here',async () => {
  const steps=[];
  const link={ref:'p00000000000000a1',kind:'link',role:'link',label:'Food webs lesson',enabled:true,zone:'main',onscreen:true,
    to:'/lessons/food-webs',element:'a DOM node',href:'https://school.example/lessons/food-webs?session=secret'};
  const search={ref:'p00000000000000a2',kind:'search',role:'searchbox',label:'Search lessons',enabled:true,zone:'header',onscreen:true};
  const {task,packet,calls,sent}=setup({step:body=>{
    steps.push(body);
    return steps.length===1 ? {action:{kind:'fill',ref:search.ref,value:'food webs'}} : {action:{kind:'open',ref:link.ref}};
  }});
  await task.command('Find a food web lesson in my teaching tab',{siteArmed:true,hasSiteAttachment:true});
  const view=(title,unchanged)=>{
    const observed=packet();
    observed.observation.open={stamp:'local only',page:{title,path:'/catalog',headings:['Science'],text:'Lessons about food webs.',html:'<main>'},
      controls:[link,search],elsewhere:[{label:'Moon phases with cookies',host:'spaceplace.example',href:'https://spaceplace.example/x'}]};
    if (unchanged) observed.observation.unchanged=true;
    return observed;
  };
  await task.siteObservation(view('Science lessons'));
  const first=steps[0].observation;
  assert.deepEqual(first.open.page,{title:'Science lessons',path:'/catalog',text:'Lessons about food webs.',headings:['Science']});
  assert.deepEqual(first.open.controls[0],{ref:link.ref,kind:'link',role:'link',label:'Food webs lesson',enabled:true,zone:'main',
    onscreen:true,to:'/lessons/food-webs'});
  assert.deepEqual(first.open.elsewhere,[{label:'Moon phases with cookies',host:'spaceplace.example'}]);
  assert.doesNotMatch(JSON.stringify(calls),/DOM node|session=secret|local only|<main>|spaceplace\.example\/x/);
  assert.equal(steps[0].trail,undefined);
  assert.deepEqual(sent.at(-1).action,{kind:'fill',ref:search.ref,value:'food webs'});

  await task.siteObservation(view('Results for food webs'));
  assert.deepEqual(steps[1].trail,[{kind:'fill',label:'Search lessons',value:'food webs',outcome:'observed',page:'Results for food webs'}]);
  assert.deepEqual(sent.at(-1).action,{kind:'open',ref:link.ref});

  // A step that did nothing is passed on as such.
  await task.siteObservation(view('Results for food webs',true));
  assert.equal(steps[2].observation.unchanged,true);
  assert.equal(steps[2].trail.at(-1).outcome,'unchanged');
  assert.deepEqual(task.state().siteActivity.slice(-1),['Opened “Food webs lesson” · No page change observed']);
});

test('a step the planner names must be on the page that was sent',async () => {
  const {task,packet,sent}=setup({step:()=>({action:{kind:'open',ref:'p00000000000000ff'}})});
  await task.command('Find a food web lesson in my teaching tab',{siteArmed:true,hasSiteAttachment:true});
  const observed=packet();
  observed.observation.open={page:{title:'Science',path:'/'},controls:[{ref:'p00000000000000a1',kind:'link',role:'link',label:'Lessons',
    enabled:true,zone:'main',onscreen:true}]};
  await task.siteObservation(observed);
  assert.equal(sent.length,0);
  assert.equal(task.state().phase,'site_paused');
});
