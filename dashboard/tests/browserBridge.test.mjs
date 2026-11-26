import assert from 'node:assert/strict';
import test from 'node:test';
import { connectBrowserBridge } from '../src/lib/browserBridge.mjs';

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
