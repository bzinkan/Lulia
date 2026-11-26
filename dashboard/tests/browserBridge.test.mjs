import assert from 'node:assert/strict';
import test from 'node:test';
import { createBrowserTask } from '../src/lib/browserTask.mjs';
import { connectBrowserBridge } from '../src/lib/browserBridge.mjs';
import { teacherSiteRequest } from '../src/lib/teacherSiteRequests.mjs';

test('an OptionC navigation request carries the offered menu captions and objective to the paired class', () => {
  const operationId = '12345678-1234-4234-9234-123456789abc';
  const kind = 'link_0123456789abcdef';
  const inputs = {controls:[kind], links:[{kind,label:'teacher tools'}], objective:'find_section'};
  const request = {operationId, action:'optioncNavigate', inputs:{...inputs, section:'local only', documentId:'local only'}};
  const posted = teacherSiteRequest((...args) => args, 'class-6', request);
  assert.deepEqual(posted, ['/api/v1/lulia/browser-tasks/class-6/teacher-sites/optionc/navigate', inputs, operationId]);
});

function connect(options = {}) {
  const sent = [];
  let receive, ended;
  const port = {
    postMessage:msg => sent.push(msg),
    onMessage:{addListener:fn => {receive=fn;}},
    onDisconnect:{addListener:fn => {ended=fn;}},
    disconnect:() => ended(),
  };
  const bridge = connectBrowserBridge({extensionIds:['a'.repeat(32)],teacherId:'teacher',classId:'class',
    className:'Math',gradeLevel:'5',...options},{connect:() => port});
  return {bridge,sent,receive};
}

test('opens only the saved report published by this paired dashboard', () => {
  const opened = [];
  const {bridge,receive} = connect({onGrowthReport:id => opened.push(id)});
  bridge.publish({growthReportId:'current-report'});
  receive({type:'openGrowthReport',reportId:'current-report'});
  receive({type:'ready',schoolSafety:1});
  receive({type:'openGrowthReport',reportId:'other-class-report'});
  receive({type:'openGrowthReport',reportId:'current-report'});
  assert.deepEqual(opened,['current-report']);
  bridge.close();
});

test('posting a browser command or resource requires the school safety handshake',() => {
  let updates = 0, count = 0;
  const {bridge,receive,sent} = connect({onCommand:() => count++,onResource:() => count++,onExtensionUpdateRequired:() => updates++});
  assert.equal(sent[0].gradeLevel,'5');
  assert.equal(sent[0].schoolSafety,1);
  receive({type:'command',text:'Make a worksheet'});
  receive({type:'ready'});
  receive({type:'resource',resource:{title:'An unchecked source'}});
  assert.equal(count,0);
  assert.equal(updates,1);
  assert.equal(sent.length,1);
  bridge.close();
});

test('only the paired, current review opens and a safety stop discards all page details',() => {
  let opened = 0;
  const stops = [];
  const {bridge,receive} = connect({onOpenVideoReview:() => opened++,onSourceSafetyStop:s => stops.push(s)});
  receive({type:'ready',schoolSafety:1});
  bridge.publish({taskId:'current',videoReviewPending:true});
  receive({type:'openVideoReview',taskId:'old'});
  receive({type:'openVideoReview',taskId:'current'});
  receive({type:'sourceSafetyStop',taskId:'old'});
  receive({type:'sourceSafetyStop',taskId:'current',host:'private.invalid',uncertain:true});
  assert.equal(opened,1);
  assert.deepEqual(stops,[{taskId:'current',uncertain:true}]);
  bridge.close();
});

test('worksheet retries require the current failed task and a paired port', () => {
  let count = 0;
  const {bridge,receive} = connect({onRetryWorksheet:() => count++});
  bridge.publish({taskId:'task',worksheetState:'failed'});
  receive({type:'retryWorksheet',taskId:'task'});
  receive({type:'ready',schoolSafety:1});
  receive({type:'retryWorksheet',taskId:'old'});
  receive({type:'retryWorksheet',taskId:'task'});
  bridge.publish({taskId:'task',worksheetState:'pending'});
  receive({type:'retryWorksheet',taskId:'task'});
  assert.equal(count,1);
  bridge.close();
});

test('slides are offered only for a confirmed source on the paired current task', () => {
  let count = 0;
  const {bridge,receive} = connect({onCreateVideoSlides:() => count++});
  bridge.publish({taskId:'lesson',canCreateVideoSlides:true});
  receive({type:'createVideoSlides',taskId:'lesson'});
  receive({type:'ready',schoolSafety:1});
  receive({type:'createVideoSlides',taskId:'previous'});
  receive({type:'createVideoSlides',taskId:'lesson'});
  bridge.publish({taskId:'deck',videoReviewPending:true});
  receive({type:'createVideoSlides',taskId:'deck'});
  assert.equal(count,1);
  bridge.close();
});

test('the separate report-only bridge can receive the reviewed fixture and cannot start a browser task',() => {
  const reads = [];
  const {bridge,receive} = connect({onReading:r => reads.push(r),onCommand:() => assert.fail()});
  receive({type:'reading',raw:'pending fixture'});
  receive({type:'ready'});
  receive({type:'command',text:'Make a worksheet'});
  receive({type:'reading',raw:'reviewed fixture'});
  assert.deepEqual(reads,['pending fixture','reviewed fixture']);
  bridge.close();
});

function twoCopies(t, onCommand, handlers = {}) {
  const ids = ['a'.repeat(32), 'b'.repeat(32)];
  const copies = new Map();
  const actions = [];
  const replies = {search:'searched', preparePractice:'practicePrepared', beginSiteWork:'siteWorkStarted',
    showProviderSteps:'providerStepsShown'};
  const bridge = connectBrowserBridge({extensionIds:ids, teacherId:'teacher', classId:'class', onCommand, ...handlers}, {
    connect(id) {
      const copy = { accepts:true };
      const port = {
        onMessage:{addListener(listener) { copy.receive = listener; }},
        onDisconnect:{addListener(listener) { copy.disconnect = listener; }},
        disconnect() { copy.disconnect(); },
        postMessage(message) {
          if (replies[message.type]) {
            actions.push([id, message.type]);
            copy.receive({type:replies[message.type], id:message.id, ok:copy.accepts});
          }
        },
      };
      copies.set(id, copy);
      return port;
    },
  });
  t.after(() => bridge.close());
  for (const copy of copies.values()) copy.receive({type:'ready', schoolSafety:1});
  return {bridge, ids, copies, actions};
}

test('two copies keep an accepted panel command on its originating port through planning', async t => {
  let finishPlanning;
  const plan = new Promise(resolve => { finishPlanning = resolve; });
  let completion;
  const {bridge, ids:[unpacked, store], copies, actions} = twoCopies(t, (...args) => { completion = task.command(...args); });
  const task = createBrowserTask({classId:'class', api:() => plan,
    changed:next => bridge.publish(next), search:query => bridge.search(query)});
  copies.get(store).receive({type:'command', text:'Find fraction strips'});
  const accepted = completion;
  copies.get(unpacked).receive({type:'command', text:'Another request while planning'});
  finishPlanning({steps:['find_resource'], query:'fraction strips'});
  await accepted;
  assert.deepEqual(actions, [[store, 'search']]);

  copies.get(store).accepts = false;
  assert.equal(await bridge.preparePractice(), false);
  assert.equal(await bridge.beginSiteWork(task.state().taskId), false);
  assert.deepEqual(actions.slice(1), [[store, 'preparePractice'], [store, 'beginSiteWork']]);

  // Showing a saved plan is an independent dashboard action.
  assert.equal(await bridge.showProviderSteps({provider:'ixl'}), true);
  assert.deepEqual(actions.at(-1), [unpacked, 'showProviderSteps']);
  copies.get(unpacked).accepts = false;
  copies.get(store).accepts = true;
  await task.command('Find a resource from the dashboard');
  assert.deepEqual(actions.slice(-2), [[unpacked, 'search'], [store, 'search']]);
});

test('losing the originating port blocks pending actions even if the same extension reconnects', async t => {
  t.mock.timers.enable({apis:['setTimeout']});
  const {bridge, ids:[, store], copies, actions} = twoCopies(t, () => bridge.publish({taskId:'owned'}));
  const origin = copies.get(store);
  origin.receive({type:'command', text:'Find a resource'});
  origin.disconnect();
  t.mock.timers.tick(5000);
  const replacement = copies.get(store);
  assert.notEqual(replacement, origin);
  replacement.receive({type:'ready', schoolSafety:1});
  assert.equal(await bridge.search('fractions'), false);
  assert.equal(await bridge.preparePractice(), false);
  assert.equal(await bridge.beginSiteWork('owned'), false);
  assert.deepEqual(actions, []);
});

test('a second paired copy cannot supply page data or a result for the originating task', t => {
  const sources = [];
  const {bridge, ids:[other, owner], copies} = twoCopies(t, () => bridge.publish({taskId:'owned'}), {
    onResource:resource => sources.push(resource.title),
    onSitePractice:result => sources.push(result.practice),
    onSourceSafetyStop:() => sources.push('site stopped'),
  });
  copies.get(owner).receive({type:'command', text:'Find a resource'});
  for (const id of [other, owner]) {
    const copy = copies.get(id);
    copy.receive({type:'resource', resource:{title:'Fraction strips'}});
    copy.receive({type:'sitePractice', result:{taskId:'owned', status:'verified', host:'example.org',
      practice:'Fractions', receiptId:'receipt'}});
    copy.receive({type:'sourceSafetyStop', taskId:'owned'});
    if (id === other) assert.deepEqual(sources, []);
  }
  assert.deepEqual(sources, ['Fraction strips','Fractions','site stopped']);
});

test('only the originating YouTube command can authorize opening its video',()=>{
  const request='12345678-1234-4234-9234-123456789abc';
  const {bridge,sent,receive}=connect({onCommand:()=>bridge.publish({taskId:'new',working:true})});
  receive({type:'ready',schoolSafety:1});
  receive({type:'command',attachedProvider:'youtube',text:'Find food webs',videoRequestId:request});
  assert.equal(sent.at(-1).videoRequestId,request);
  bridge.publish({taskId:'new',videoFound:true});
  assert.equal(sent.at(-1).videoRequestId,request);
  bridge.publish({taskId:'another',videoFound:true});
  assert.equal(sent.at(-1).videoRequestId,undefined);
  bridge.close();
});

test('same-task video choices require the rendered source and preserve navigation ownership for the next result',()=>{
  const changes=[];
  const {bridge,receive,sent}=connect({onChooseVideo:(choice,task,url)=>{
    changes.push([choice,task,url]); bridge.publish({taskId:task,working:true});
  }});
  const taskId='search', videoUrl='https://www.youtube.com/watch?v=WaterCycleA', newGrant='1e67b410-ff84-42b0-aa79-16096991d983';
  receive({type:'ready',schoolSafety:1});
  bridge.publish({taskId,videoChoicePending:true,worksheetVideo:{title:'Water cycle',url:videoUrl}});
  receive({type:'chooseVideo',taskId,choice:'worksheet',videoUrl:videoUrl.slice(0,-1)+'B'});
  receive({type:'chooseVideo',taskId:'old',choice:'slides',videoUrl});
  receive({type:'chooseVideo',taskId,choice:'invalid',videoUrl});
  assert.deepEqual(changes,[]);
  receive({type:'chooseVideo',taskId,choice:'another',videoUrl,videoRequestId:newGrant});
  receive({type:'chooseVideo',taskId,choice:'slides',videoUrl});
  assert.deepEqual(changes,[['another',taskId,videoUrl]]);
  assert.equal(sent.at(-1).videoRequestId,newGrant);
  bridge.close();
});
