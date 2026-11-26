import test from 'node:test';
import assert from 'node:assert/strict';
import {runInNewContext} from 'node:vm';
import {agentPage} from '../agentPage.mjs';

// Run the serialized function with no accessible DOM. These paths must return
// before any labels, URLs inside the document or screenshots could be read.
async function guarded(url,requestedOrigin,opts={}) {
  const window={}; window.top=opts.frame ? {}:window;
  const context={window,URL,location:new URL(url),__luliaSchoolSafety:{isCurrent:()=>false},
    document:new Proxy({visibilityState:'visible'},{get(obj,k){if(k in obj)return obj[k];assert.fail('Unexpected DOM read: '+String(k));}})};
  const injected=runInNewContext('('+agentPage.toString()+')',context);
  const result=await injected(requestedOrigin,'observe',{sessionId:'s',revision:'r'},opts.fingerprint);
  return JSON.parse(JSON.stringify(result));
}
test('the generic adapter never reads dedicated providers, login pages, a changed origin or a child frame',async()=>{
  for(const host of ['teacher.ixl.com','www.ixl.com.au','www.quill.org','teach.classdojo.com','nextgensms.optionc.com',
    'www.youtube.com','youtu.be','lulialessonlab.com']){
    const origin='https://'+host;
    assert.ok((await guarded(origin+'/catalog',origin)).error,host);
  }
  const origin='https://lessons.test';
  for(const path of ['/student/123','/SignIn','/users/01','/account','/checkout','/topics?next=https://elsewhere.test'])
    assert.ok((await guarded(origin+path,origin)).error,path);
  assert.ok((await guarded(origin+'/catalog','https://somewhere.test')).error);
  assert.ok((await guarded(origin+'/catalog',origin,{frame:true})).error);
  assert.deepEqual(await guarded(origin+'/catalog',origin,{fingerprint:'stale'}),{safetyChanged:true});
});

test('native editor pages use the reviewed form adapter and never offer a generic write action',async()=>{
  const window={};window.top=window;
  const form={getClientRects:()=>[{}],closest:()=>null,querySelector:()=>({})};
  const context={window,URL,location:new URL('https://lessons.test/activities/create'),
    document:{visibilityState:'visible',querySelectorAll:()=>[],forms:[form]}};
  const injected=runInNewContext('('+agentPage.toString()+')',context);
  const run=mode=>injected(context.location.origin,mode,{sessionId:'s',revision:'r'});
  assert.deepEqual(JSON.parse(JSON.stringify(await run('observe'))),{controls:[],hasSearchTopic:false,needsTakeover:false});
  assert.ok((await run('act')).error);
  context.document.forms=[];
  assert.ok((await run('observe')).error);
  context.document.forms=[form];
  context.document.querySelectorAll=()=>[form];
  assert.ok((await run('observe')).error,'visible password field');
  context.location=new URL('https://lessons.test/account/create');
  assert.ok((await run('observe')).error);
});
