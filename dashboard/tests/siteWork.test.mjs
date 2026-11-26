import assert from 'node:assert/strict';
import test from 'node:test';
import {createBrowserTask} from '../src/lib/browserTask.mjs';

function setup({step,save,pendingSiteResult,continuation=false} = {}) {
  const sent = [], calls = [], stops = [];
  const task = createBrowserTask({classId:'fixture',pendingSiteResult,siteBridge:() => ({
    beginSiteWork:async () => true,siteAction:async packet => {sent.push(packet); return true;},
    stopSiteWork:(...args) => stops.push(args),
  }),api:async (path,body) => {
    calls.push({path,body});
    if (path.endsWith('/plan')) return {steps:body.site_work_run_id ? ['make_material'] :
      continuation ? ['work_on_site','make_material'] : ['work_on_site'],topic:'Equivalent fractions',format:'worksheet'};
    if (path.endsWith('/step')) return step ? step(body) : {action:{kind:'click',ref:'c1'}};
    if (path.endsWith('/results')) return save ? save(body) : body;
    if (path.endsWith('/material')) return {assignment_id:'material',thread_id:'thread'};
    throw new Error('Unexpected API call');
  }});
  const sessionId = crypto.randomUUID();
  const packet = () => ({taskId:task.state().taskId,sessionId,observation:{host:'school.example',revision:crypto.randomUUID(),
    controls:[{ref:'c1',kind:'button',label:'Open curriculum',privateInput:'local value'}],rawPageText:'private'}});
  return {task,packet,sessionId,sent,calls,stops};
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
  const receipt = {taskId:first.taskId,sessionId,host:'school.example',status:'verified',detail:'Activity assigned.'};
  await task.siteOutcome({...receipt,host:'elsewhere.example'});
  assert.equal(calls.length,2);
  await task.siteOutcome(receipt);
  await task.siteOutcome(receipt);
  assert.deepEqual(calls.map(c => c.path.split('/').at(-1)),['plan','step','results','plan','material']);
  assert.equal(calls[3].body.site_work_run_id,sessionId);
  assert.equal(task.state().phase,'done');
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
