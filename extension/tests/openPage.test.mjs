import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';
import {openPage} from '../openPage.mjs';
import {CLOSED_HOSTS,STAY_OFF_HOSTS,STUDENT_DATA_HOSTS,openViewHost} from '../openView.mjs';

const config=name=>JSON.parse(readFileSync(new URL('../../src/lms_agents/config/'+name,import.meta.url),'utf8'));

// Run the serialized function with a document that fails on any read. Every refusal below has to
// come back before a name, a heading or a word of the page could be read.
async function guarded(url,requestedOrigin,{frame=false,hidden=false,mode='observe',data={}}={}) {
  const window={}; window.top=frame ? {}:window;
  const context={window,URL,location:new URL(url),
    document:new Proxy({visibilityState:hidden?'hidden':'visible'},{get(obj,k){if(k in obj)return obj[k];assert.fail('Unexpected DOM read: '+String(k));}})};
  const injected=runInNewContext('('+openPage.toString()+')',context);
  return JSON.parse(JSON.stringify(await injected(requestedOrigin,mode,{sessionId:'s',revision:'r',closedHosts:CLOSED_HOSTS,...data})));
}

test('the real-page reader reads nothing on a site with its own workflow, a records site, a frame or a hidden tab',async()=>{
  for (const host of ['teacher.ixl.com','www.quill.org','teach.classdojo.com','nextgensms.optionc.com','www.youtube.com','lulialessonlab.com',
    'classroom.google.com','school.instructure.com','app.schoology.com','sis.powerschool.com']) {
    const origin='https://'+host;
    assert.deepEqual(await guarded(origin+'/catalog',origin),{open:false,reason:'unavailable'},host);
    assert.deepEqual(await guarded(origin+'/catalog',origin,{mode:'act'}),{stale:true},host);
  }
  const origin='https://lessons.test';
  assert.equal((await guarded(origin+'/catalog','https://elsewhere.test')).open,false);
  assert.equal((await guarded(origin+'/catalog',origin,{frame:true})).open,false);
  assert.equal((await guarded(origin+'/catalog',origin,{hidden:true})).open,false);
  assert.equal((await guarded('http://lessons.test/catalog','http://lessons.test')).open,false);
  assert.equal((await guarded(origin+'/catalog',origin,{data:{sessionId:''}})).open,false);
  // The caller always says which sites are closed, but the reader does not depend on being told.
  assert.equal((await guarded('https://www.ixl.com/math','https://www.ixl.com',{data:{closedHosts:[]}})).open,false);
});

test('an address that names student records is declined before the page is read',async()=>{
  const origin='https://lessons.test';
  const document={visibilityState:'visible',documentElement:{clientWidth:1200,clientHeight:800},
    querySelectorAll(){assert.fail('The page was read');},querySelector(){assert.fail('The page was read');}};
  for (const path of ['/students','/teacher/students/42','/gradebook','/class/7/roster','/rosters/','/course/2/submissions','/attendance','/learners/all']) {
    const window={};window.top=window;
    const injected=runInNewContext('('+openPage.toString()+')',{window,URL,location:new URL(origin+path),document,innerWidth:1200,innerHeight:800});
    assert.deepEqual(JSON.parse(JSON.stringify(await injected(origin,'observe',{sessionId:'s',revision:'r',closedHosts:CLOSED_HOSTS}))),
      {open:false,reason:'address'},path);
  }
});

test('a step is refused when the page was not read in this session, or has changed since',async()=>{
  const origin='https://lessons.test';
  const run=async(prior,data)=>{
    const window={};window.top=window;
    const context={window,URL,location:new URL(origin+'/catalog'),innerWidth:1200,innerHeight:800,
      document:{visibilityState:'visible',documentElement:{clientWidth:1200,clientHeight:800}}};
    if (prior) context.__luliaOpenPage=prior;
    const injected=runInNewContext('('+openPage.toString()+')',context);
    return JSON.parse(JSON.stringify(await injected(origin,'act',{sessionId:'s',revision:'r',closedHosts:[],action:{kind:'click',ref:'p00000000000000a1'},...data})));
  };
  const read={sessionId:'s',revision:'r',href:origin+'/catalog',ids:new WeakMap(),entries:new Map()};
  assert.deepEqual(await run(null),{stale:true});
  assert.deepEqual(await run({...read,sessionId:'another'}),{stale:true});
  assert.deepEqual(await run({...read,revision:'earlier'}),{stale:true});
  assert.deepEqual(await run({...read,href:origin+'/elsewhere'}),{stale:true});
  assert.deepEqual(await run(read),{stale:true});                        // nothing with that reference was offered
  // Going back is offered only as a link to follow, never as a press.
  const back={...read,entries:new Map([['p00000000000000a1',{back:true}]])};
  assert.deepEqual(await run(back),{stale:true});
  assert.deepEqual(await run(back,{action:{kind:'open',ref:'p00000000000000a1'}}),{back:true});
});

test('the extension and the server agree on which sites never get the real-page view',()=>{
  assert.deepEqual(STUDENT_DATA_HOSTS,config('student_data_hosts.json'));
  assert.deepEqual(STAY_OFF_HOSTS,config('open_view_off_hosts.json'));
  assert.deepEqual(CLOSED_HOSTS,[...STUDENT_DATA_HOSTS,...STAY_OFF_HOSTS]);
  for (const host of ['www.khanacademy.org','phet.colorado.edu','lessons.test','127.0.0.1']) assert.equal(openViewHost(host),true,host);
  for (const host of ['classroom.google.com','docs.google.com','canvas.instructure.com','www.ixl.com','quill.org','www.youtube.com',
    'teach.classdojo.com','lulialessonlab.com','',undefined]) assert.equal(openViewHost(host),false,String(host));
  assert.equal(openViewHost('notgoogle.com'),true);
});

test('the reader ships with the extension and asks for no new permission',()=>{
  const manifest=JSON.parse(readFileSync(new URL('../manifest.json',import.meta.url),'utf8'));
  assert.deepEqual(manifest.permissions,['activeTab','scripting','storage','sidePanel']);
  assert.equal(manifest.host_permissions,undefined);
  const build=readFileSync(new URL('../scripts/build-store.mjs',import.meta.url),'utf8');
  for (const file of ['openPage.mjs','openView.mjs']) assert.ok(build.includes("'"+file+"'"),file);
});
