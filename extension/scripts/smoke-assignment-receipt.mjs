// A fresh, offline browser follows a normal form POST, loses its original document,
// then verifies the saved classroom assignment on a read-only GET.
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {sitePage} from '../sitePage.mjs';
const {chromium}=createRequire(import.meta.url)('playwright');
const browser=await chromium.launch({executablePath:process.env.CHROME_BINARY || undefined,
  args:['--disable-background-networking','--no-proxy-server','--host-resolver-rules=MAP * ~NOTFOUND']});
try {
  const origin='https://classes.test',page=await browser.newPage();
  let posts=0,showSaved=false,wrongClass=false,extra=false;
  await page.route('**/*',route=>{
    const request=route.request(),url=new URL(request.url());
    if(url.origin!==origin)return route.abort();
    if(url.pathname==='/assign' && request.method()==='POST'){
      posts++;const data=new URLSearchParams(request.postData());
      assert.equal(data.get('recipient'),'five');
      return route.fulfill({contentType:'text/html',body:'<script>location.replace("/assignments")</script>'});
    }
    if(url.pathname!=='/assignments' || request.method()!=='GET')return route.abort();
    return route.fulfill({contentType:'text/html',body:'<main><form action="/assign" method="post">'+
      '<label>Activity title<input type="text" name="title" value="Food web investigation"></label>'+
      '<label>Class<select name="recipient"><option value="four">Grade Four Science</option><option value="five">Grade Five Science</option></select></label>'+
      '<button>Save</button></form><div role="status">'+(posts?'Assigned!':'')+'</div>'+
      '<table><caption>Assigned activities</caption><tr><th>Activity</th><th>Class</th></tr>'+
      '<tr><td>Food web investigation</td><td>Other Science Class</td></tr>'+
      (showSaved?'<tr><td>Food web investigation</td><td>'+(wrongClass?'Grade Four Science':'Grade Five Science')+'</td></tr>':'')+(extra?'<tr><td>Food web investigation</td><td>Extra Class</td></tr>':'')+'</table></main>'});
  });
  const sessionId='8a72e697-8bc0-44d6-9eac-2020285e435a',revision='r';
  await page.addInitScript({content:'window.fixtureSitePage=('+sitePage.toString()+')'});
  const call=(mode,data={})=>page.evaluate(({origin,mode,data})=>window.fixtureSitePage(origin,mode,data),
    {origin,mode,data:{sessionId,revision,...data}});
  await page.goto(origin+'/assignments');
  async function prepare(){
    const {controls}=await call('observe');
    const choose=controls.find(c=>c.kind==='select'),submit=controls.find(c=>c.label==='Save');
    const action={kind:'select',ref:choose.ref};
    const choices=await call('act',{action});
    assert.equal(choices.choose,true);assert.equal(choices.classChoice,true);
    assert.equal(controls.some(c=>c.options?.some(o=>o.label.includes('Grade Five Science'))),false);
    assert.equal((await call('choose',{action,index:1,expectedLabel:'Grade Five Science'})).staged,true);
    const submitAction={kind:'click',ref:submit.ref};
    return {submitAction,preview:await call('act',{action:submitAction})};
  }
  const {submitAction,preview}=await prepare();
  assert.equal(preview.assignment.version,1);assert.deepEqual(preview.expected,['assigned']);
  assert.doesNotMatch(JSON.stringify(preview.assignment),/food|science|grade|other class/i);
  assert.deepEqual(Object.keys(preview.assignment).sort(),['before','material','targets','version']);
  assert.ok([preview.assignment.material,...preview.assignment.targets,...preview.assignment.before].every(value=>/^[0-9a-f]{64}$/.test(value)));
  assert.equal(posts,0);
  await Promise.all([page.waitForEvent('framenavigated',f=>f===page.mainFrame() && f.url()===origin+'/assign'),call('commit',{action:submitAction}).catch(()=>{})]);
  await page.waitForURL(origin+'/assignments');await page.waitForLoadState();
  const recovery={expected:['assigned'],assignment:preview.assignment};
  assert.equal(posts,1);assert.equal(page.url(),origin+'/assignments');assert.deepEqual(await call('readback',recovery),{verified:false},'toast without matching assignment');
  showSaved=true;wrongClass=true;await page.reload();
  assert.equal((await call('readback',recovery)).verified,false,'same title for a different class');
  wrongClass=false;extra=true;await page.reload();
  assert.equal((await call('readback',recovery)).verified,false,'an additional recipient was not approved');
  extra=false;await page.reload();
  assert.deepEqual(await call('readback',recovery),{verified:true,assignment:true,signal:'assigned'});
  assert.deepEqual(await call('readback',recovery),{verified:true,assignment:true,signal:'assigned'});
  const duplicate=await prepare();assert.ok(duplicate.preview.error);assert.equal(posts,1);
  console.log('Class assignment verified after an interrupted response and reload, with no false toast confirmations or duplicate submissions.');
} finally {await browser.close();}
