// All requests are intercepted in a fresh profile. The fictional origin is never contacted.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import {agentPage} from '../agentPage.mjs';
const {chromium}=createRequire(import.meta.url)('playwright');
const masks=JSON.parse(readFileSync(new URL('../../src/lms_agents/config/browser_navigation_icons.json',import.meta.url)));
const origin='https://resources.test';
const browser=await chromium.launch({executablePath:process.env.CHROME_BINARY || undefined,
  args:['--disable-background-networking','--no-proxy-server','--host-resolver-rules=MAP * ~NOTFOUND']});
try {
  const page=await browser.newPage({viewport:{width:640,height:480}});
  const icons={menu:'<path d="M3 5h18 M3 12h18 M3 19h18"/>',search:'<circle cx="10" cy="10" r="7"/><path d="M15 15L21 21"/>',
    grid:'<rect x="2" y="2" width="8" height="8"/><rect x="13" y="2" width="8" height="8"/><rect x="2" y="13" width="8" height="8"/><rect x="13" y="13" width="8" height="8"/>',
    forward:'<polyline points="8,4 16,12 8,20"/>',back:'<path d="M16 4 L8 12 L16 20"/>'};
  const svg=body=>'<svg width="24" height="24" viewBox="0 0 24 24">'+body+'</svg>';
  const nav=Object.entries(icons).map(([k,v])=>'<a id="'+k+'" href="/library/'+k+'">'+svg(v)+'</a>');
  const unsafe='<a href="/catalog/odd">'+svg('<path d="M2 2L2 6L7 3L8 22L13 1L19 13Z"/>')+'</a>'+
    '<a href="/resources/leak">'+svg('<text>Fictional Learner</text><path d="M3 5h18 M3 12h18 M3 19h18"/>')+'</a>'+
    '<a href="/student/record">Lessons</a><a href="/deleteLesson">Videos</a><a href="https://example.invalid/catalog">Topics</a>';
  const html=reverse=>'<nav>'+(reverse?[...nav].reverse():nav).join('')+unsafe+
    '<a id="named" href="/catalog/library">'+svg('<use href="#icon-library"/>')+'</a></nav><main><h1>Resource catalog</h1>'+
    '<details><summary>Filters</summary><p>Subjects available</p></details>'+
    '<div role="tablist"><button id="lessons" type="button" role="tab" aria-controls="lp" aria-selected="false">Lessons</button></div>'+
    '<div role="tabpanel" id="lp" aria-labelledby="lessons" hidden>Teaching materials</div>'+
    '<form role="search" action="/search"><label>Search<input type="search" name="q"></label></form>'+
    '<form action="/catalog"><label>Subject<select name="subject"><option value="">All</option><option value="science">Science</option></select></label></form>'+
    '<form action="/save" method="post"><label>Search<input name="q" type="search"></label><button>Send</button></form>'+
    '<button onclick="window.wrote=true" aria-controls="lp" aria-expanded="false">Topics</button>'+
    '<form id="save-form" method="post" action="/save"></form><button form="save-form" aria-expanded="false" aria-controls="lp">Activities</button>'+
    '<section aria-label="Student records"><nav aria-label="Tools"><a href="/catalog/teacher">Overview</a></nav></section>'+
    '<section data-private><a href="/lessons/private">Water Cycle with Fictional Learner</a></section>'+
    '<div style="height:650px"></div><article><a href="/lessons/water-cycle">'+(reverse?'Explore the Water Cycle with Fictional Learner':'Water Cycle Lab with Fictional Learner')+'</a></article></main>'+
    '<script>lessons.addEventListener("click",()=>{lessons.setAttribute("aria-selected","true");lp.hidden=false})</script>';
  let reverse=false;
  await page.route('**/*',r=>new URL(r.request().url()).origin===origin?r.fulfill({contentType:'text/html',body:html(reverse)}):r.abort());
  await page.addInitScript({content:'globalThis.testAgent=('+agentPage.toString()+')'});
  const data={sessionId:'fiction',revision:'r',command:'Find a lesson about the water cycle for my class'};
  const call=(mode,extra={},fingerprint)=>page.evaluate(({mode,extra,fingerprint,data,origin})=>
    globalThis.testAgent(origin,mode,{...data,...extra},fingerprint),{mode,extra,fingerprint,data,origin});
  const observe=()=>call('observe'),act=(kind,ref,extra={})=>call('act',{action:{kind,ref,...extra}});
  for (const layout of [false,true]) {
    reverse=layout;await page.goto(origin+'/home');
    let obs=await observe();
    const find=(name,role)=>obs.controls.find(c=>c.label===name && (!role || role===c.role));
    assert.ok(obs.needsTakeover); assert.doesNotMatch(JSON.stringify(obs),/Fictional Learner|\/lessons|student\/record|example\.invalid/);
    assert.deepEqual(obs.controls.filter(c=>c.visual).map(c=>c.visual.mask).sort(),Object.values(masks).sort());
    assert.ok(obs.controls.every(c=>/^g[a-f0-9]{16}$/.test(c.ref) && Object.values(c.bbox).every(n=>Number.isInteger(n) && n>=0 && n<=10)));
    const grid=obs.controls.find(c=>c.visual?.mask===masks.grid);
    assert.deepEqual(await act('open',grid.ref),{navigate:origin+'/library/grid'});
    const lib=find('Library');assert.ok(lib);
    const observedAgain=await observe();assert.equal(observedAgain.controls.find(c=>c.label==='Library').ref,lib.ref);
    assert.equal(find('Activities'),undefined);assert.equal(find('Overview'),undefined);
    await page.locator('#forward').evaluate(el=>el.style.position='relative');
    await page.locator('#forward').evaluate(el=>el.style.left='2px');
    assert.ok((await act('open',obs.controls.find(c=>c.visual?.mask===masks.forward).ref)).error);
    await page.locator('#named').evaluate(el=>el.href='/save');assert.ok((await act('open',lib.ref)).error);
    await page.locator('#menu svg').evaluate(el=>el.innerHTML='<text>Fictional Learner</text>');
    assert.ok((await act('open',obs.controls.find(c=>c.visual?.mask===masks.menu).ref)).error);
    obs=await observe();assert.equal(obs.controls.filter(c=>c.kind==='search').length,1);
    assert.deepEqual(await act('fill',find('Search site').ref),{navigate:origin+'/search?q=water+cycle'});
    assert.ok((await act('fill',find('Search site').ref,{value:'Fictional Learner'})).error);
    const filter=find('Select filter'),option=filter.options.find(o=>o.label==='Science');
    assert.deepEqual(await act('select',filter.ref,{option:option.ref}),{navigate:origin+'/catalog?subject=science'});
    assert.deepEqual(await act('click',find('Filters').ref),{changed:true});obs=await observe();
    assert.deepEqual(await act('click',find('Lessons','tab').ref),{changed:true});assert.equal(await page.locator('#lp').isVisible(),true);
    obs=await observe();assert.equal(find('Matching resource'),undefined);
    for(let i=0;i<5 && !find('Matching resource');i++){assert.deepEqual(await act('scroll',find('Scroll down').ref),{changed:true});obs=await observe();}
    const match=find('Matching resource');assert.ok(match.relevance);
    assert.deepEqual(await act('open',match.ref),{navigate:origin+'/lessons/water-cycle'});
    await call('observe',{revision:'new'});assert.ok((await act('open',match.ref)).error);
    assert.deepEqual(await call('observe',{},'expired'),{safetyChanged:true});
    assert.equal(await page.evaluate(()=>!!window.wrote),false);
  }
  console.log('Verified two layouts, all five canonical visual stencils, icon navigation, topic search, filter, disclosure, tabs, scrolling and stale controls.');
} finally {await browser.close();}
