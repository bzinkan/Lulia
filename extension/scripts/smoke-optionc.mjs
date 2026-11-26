// Offline NextGen-shaped pages exercise the actual injected DOM adapter. Route
// every request before opening the page so no OptionC service is contacted.
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
import {optioncPage} from '../optioncPage.mjs';
const {chromium}=createRequire(import.meta.url)('playwright');
const origin='https://nextgensms.optionc.com';
const ctx=await chromium.launchPersistentContext('',{headless:true,executablePath:process.env.CHROME_BINARY || undefined,
  ignoreDefaultArgs:['--disable-extensions'],args:['--enable-unsafe-extension-debugging','--no-proxy-server',
    '--disable-background-networking','--host-resolver-rules=MAP * ~NOTFOUND']});
try {
  const page=await ctx.newPage();
  const select=(name,values,index=0)=>'<label>'+name+'<select>'+values.map((v,i)=>'<option '+(i===index?'selected':'')+'>'+v+'</option>').join('')+'</select></label>';
  const context=select('Class',['Grade 6 Math'])+select('Term',['Q1']);
  const interrupt=process.argv.includes('--interrupt-after-create');
  const pauseAfterScore=process.argv.includes('--pause-after-score');
  const destination=interrupt ? 'GRADE 6   math' : 'Mathematics 6 B';
  const canonical=destination.replace(/\s+/g,' ');
  let paired=false,created=false,creates=0,score='',saves=0;
  await ctx.route('**/*',async route=>{
    const u=new URL(route.request().url());
    if(u.protocol==='chrome-extension:') return route.continue();
    if(u.origin==='http://localhost' && u.pathname==='/dashboard')
      return route.fulfill({contentType:'text/html',body:'<main>Fictional Lulia class</main>'});
    if(u.origin!==origin || !['/dashboard','/teacher-tools','/academic/workspace','/classes','/picked','/gradebook','/create','/save'].includes(u.pathname)) return route.abort();
    const form=new URLSearchParams(route.request().postData() || '');
    if(route.request().method()==='POST') {
      if(u.pathname==='/create') { assert.equal(form.get('title'),'Decimals');assert.equal(form.get('points'),'20');created=true;creates++; }
      else if(u.pathname==='/save') {score=form.get('score');saves++;}
      return route.fulfill({contentType:'text/html',body:'<script>location.replace("/gradebook")</script>'});
    }
    let html='<h1>Home</h1><a href="/gradebook">Gradebook</a>';
    const gradeContext=paired ? select('Class',[destination])+select('Term',['Quarter 2']) : context;
    if(paired && u.pathname==='/dashboard') html='<nav><a href="/teacher-tools">Teacher Tools</a></nav>';
    if(u.pathname==='/teacher-tools') html='<nav><a href="/academic/workspace">Academic Workspace</a></nav>';
    if(u.pathname==='/academic/workspace') html='<nav><a href="/classes">My classes</a></nav>';
    if(u.pathname==='/classes') html='<label>Class<select onchange="location.href=this.value">'+
      '<option selected value="/classes">Grade 7 Math</option><option value="/other">Mathematics 6 A</option>'+
      (interrupt?'':'<option value="/ambiguous-a">Grade 6 MATH</option><option value="/ambiguous-b">grade 6   math</option>')+
      '<option value="/picked">'+destination+'</option></select></label>'+select('Term',['Former section period']);
    if(u.pathname==='/picked') html=select('Class',[destination])+
      '<label>Term<select onchange="location.href=this.value"><option selected value="">Select a term</option>'+
      '<option value="/other">Quarter 1</option><option value="/gradebook">Quarter 2</option></select></label>';
    if(u.pathname==='/gradebook') html=gradeContext+select('Assignment',created?['Decimals']:['Fractions'])+
      (created?'':'<a href="/create">New assignment</a>')+
      '<form action="/save" method="post"><table><tr><th>Student</th><th data-points-possible="20">Score</th></tr>'+
      '<tr><td>North, Ada</td><td><input type="number" name="score" value="'+score+'"></td></tr></table><button>Save grades</button></form>';
    if(u.pathname==='/create') html=gradeContext+'<form method="post" action="/create"><label>Assignment name<input name="title" required></label>'+
      '<label>Total points<input type="number" name="points" required></label>'+select('Category',['Classwork'])+
      '<label>Due date<input type="date" name="date" required></label><button>Save assignment</button></form>';
    return route.fulfill({contentType:'text/html',body:html});
  });
  const target={section:'Grade 6 Math',term:'Q1',title:'Decimals'};
  const invoke=(action,extra={})=>page.evaluate(({fn,origin,action,input})=>(0,eval)('('+fn+')')(origin,action,input),
    {fn:optioncPage.toString(),origin,action,input:{...target,...extra}});
  await page.goto(origin+'/dashboard');assert.deepEqual((await invoke('observe')).controls,['gradebook']);
  await Promise.all([page.waitForURL('**/gradebook'),invoke('navigate',{kind:'gradebook'})]);
  assert.equal((await invoke('observe')).missing,true);
  await Promise.all([page.waitForURL('**/create'),invoke('navigate',{kind:'addAssignment'})]);
  const {form}=await invoke('observe');assert.deepEqual(form.categories,['Classwork']);assert.equal(form.extra[0].type,'date');
  assert.equal(creates,0);assert.equal(saves,0);
  const create=invoke('create',{points:20,category:'Classwork',extra:{'Due date':'2026-12-01'}});
  await Promise.all([page.waitForURL('**/gradebook'),create]);
  assert.equal(creates,1);assert.equal((await invoke('observe')).grid,true);
  const changed=await invoke('write',{points:20,name:'North, Ada',before:'8',earned:0});
  assert.match(changed.error,/changed/);assert.equal(saves,0);
  await Promise.all([page.waitForEvent('framenavigated',f=>f===page.mainFrame() && f.url().endsWith('/save')),
    invoke('write',{points:20,name:'North, Ada',before:'',earned:0})]);
  await page.waitForURL('**/gradebook');
  await page.reload(); assert.equal(saves,1);assert.equal((await invoke('observe')).rows[0].before,'0');
  const wrong=await invoke('write',{section:'Grade 7 Math',points:20,name:'North, Ada',before:'0',earned:12});
  assert.match(wrong.error,/class|period/);assert.equal(saves,1);
  console.log('Offline OptionC assignment creation, guarded entry and persisted zero verified.');
  paired=true;created=false;creates=0;saves=0;score='';
  const cdp=await ctx.browser().newBrowserCDPSession();
  const {id}=await cdp.send('Extensions.loadUnpacked',{path:fileURLToPath(new URL('../',import.meta.url))});
  const dashboard=await ctx.newPage();await dashboard.goto('http://localhost/dashboard');
  const source={assignmentId:'11111111-1111-4111-8111-111111111111',className:'Grade 6 Math',section:'Grade 6 Math',period:'1',
    title:'Decimals',revision:'fixture',points:20,rows:[{studentId:'s1',name:'Ada North',earned:0,possible:20},
      {studentId:'s2',name:'Bea Lane',earned:null,possible:null}]};
  await dashboard.evaluate(({id,source,interrupt,pauseAfterScore})=>{
    window.receipts=[];window.nav=[];window.approved=null;window.interrupt=interrupt;
    window.port=chrome.runtime.connect(id,{name:'lulia.browser.v1'});
    port.onMessage.addListener(m=>{
      if(m.type==='ready') window.ready=true;
      if(m.type==='openTeachingResults') window.openedReceipt=m.operationId;
      if(m.type!=='teacherSiteRequest') return;
      let data;
      if(m.action==='optioncAuthorize' && window.approved && window.interrupt) {
        window.interrupt=false;
        return port.postMessage({type:'teacherSiteReply',id:m.id,error:'Fictional reconnect after creation'});
      }
      if(m.action==='optioncSource' || m.action==='optioncAuthorize') data={source,assignments:[],writesEnabled:true};
      if(m.action==='optioncAuthorize') window.approved={assignmentId:m.inputs.assignmentId,destinationKey:m.inputs.destinationKey,operationId:m.operationId};
      if(m.action==='optioncHistory') data=window.receipts.at(-1) || {outcome:null,rows:[],destinationKey:null};
      if(m.action==='optioncNavigate') {
        const {controls,links=[]}=m.inputs;
        const menu=links.find(link=>['teacher tools','academic workspace'].includes(link.label));
        const kind=menu?.kind ?? controls[0];nav.push({kind,label:menu?.label,controls});data={kind};
      }
      if(m.action==='optioncReceipt') {
        if (!window.approved || approved.destinationKey!==m.inputs.destinationKey || approved.assignmentId!==m.inputs.assignmentId ||
          approved.operationId!==m.operationId) return port.postMessage({type:'teacherSiteReply',id:m.id,error:'Unapproved fixture receipt'});
        receipts.push(m.inputs);data={saved:true};
        if (pauseAfterScore && m.inputs.outcome==='partial' && !window.releaseReceipt) {
          window.releaseReceipt=()=>port.postMessage({type:'teacherSiteReply',id:m.id,data});
          return;
        }
      }
      port.postMessage({type:'teacherSiteReply',id:m.id,data});
    });
    port.postMessage({type:'register',teacherId:'fictional',classId:'room-6',className:'Grade 6 Math',gradeLevel:'6',schoolSafety:1});
  },{id,source,interrupt,pauseAfterScore});
  await dashboard.waitForFunction(()=>window.ready);
  const other=await ctx.newPage();await other.goto('http://localhost/dashboard');
  await other.evaluate(id=>{
    window.operationIds=[];window.port=chrome.runtime.connect(id,{name:'lulia.browser.v1'});
    port.onMessage.addListener(m=>{
      if(m.type==='ready') window.ready=true;
      if(m.type==='teacherSiteRequest' && m.action==='optioncSource'){
        operationIds.push(m.operationId);
        port.postMessage({type:'teacherSiteReply',id:m.id,data:{source:null,assignments:[],classChoices:[{id:'room-6',label:'Grade 6 Math'}]}});
      }
    });
    port.postMessage({type:'register',teacherId:'fictional',classId:'room-5',className:'Grade 5 Science',gradeLevel:'5',schoolSafety:1});
  },id);await other.waitForFunction(()=>window.ready);
  const panel=await ctx.newPage();
  panel.on('pageerror',err=>console.error('Panel error:',err.message));
  await panel.goto('chrome-extension://'+id+'/sidepanel.html');
  try {await panel.waitForFunction(()=>document.querySelector('#class').options.length===3,null,{timeout:8000});}
  catch(error) {throw new Error('Class picker could not load: '+await panel.locator('#problem').textContent(),{cause:error});}
  await panel.locator('#class').selectOption(await panel.locator('#class option').evaluateAll(options=>options.find(o=>o.textContent.includes('Grade 5')).value));
  await page.goto(origin+'/dashboard');await page.bringToFront();
  const {targetInfos}=await cdp.send('Target.getTargets',{filter:[{type:'tab'}]});
  await cdp.send('Extensions.triggerAction',{id,targetId:targetInfos.find(t=>t.url===page.url()).targetId});
  // The extension page stands in for Chrome's side panel. Drive its events
  // without focusing a tab containing the panel, so the teaching tab stays active.
  await panel.bringToFront();await panel.waitForFunction(()=>!document.querySelector('#optioncGradeTask').hidden);
  await page.bringToFront();
  await panel.evaluate(()=>{
    Object.defineProperty(document,'hidden',{configurable:true,get:()=>false});
    document.querySelector('#command').value='Put my 6th grade Decimals assignment grades in.';
    document.querySelector('#ask').requestSubmit();
  });
  async function waitForAction(text) {
    try {await panel.waitForFunction(text=>[...document.querySelectorAll('#optioncActions button')].some(b=>b.textContent.includes(text)),text,{timeout:12000});}
    catch(error) {throw new Error('Missing action '+text+' · '+await panel.locator('#optioncGradeTask').innerText(),{cause:error});}
  }
  async function choosePanelOption(action,value) {
    await waitForAction(action);
    const options=await panel.locator('#optioncActions select option').allTextContents();
    assert.ok(options.includes(value),JSON.stringify(options));assert.ok(!options.includes('Former section period'));
    await panel.evaluate(value=>{
      const section=document.querySelector('#optioncActions select');section.value=value;
      document.querySelector('#optioncActions button').click();
    },value);
  }
  if(!interrupt) {
    await choosePanelOption('Use section','Grade 6 MATH');
    await waitForAction('Review again');
    assert.match(await panel.locator('#optioncStatus').innerText(),/multiple sections/);
    assert.equal(new URL(page.url()).pathname,'/classes');assert.equal(creates,0);assert.equal(saves,0);
    await panel.evaluate(()=>document.querySelector('#optioncActions button').click());
    await choosePanelOption('Use section',canonical);
  }
  await choosePanelOption('Use period','Quarter 2');
  await waitForAction('Review assignment and grades');
  assert.ok((await panel.locator('#optioncStatus').innerText()).includes(canonical+' · Quarter 2'));
  await panel.evaluate(()=>{
    document.querySelector('#optioncActions input[type=date]').value='2026-12-01';
    document.querySelector('#optioncActions button').click();
  });
  await waitForAction('Create assignment and enter');
  assert.equal(creates,0);assert.equal(saves,0);
  await panel.evaluate(()=>document.querySelector('#optioncActions button').click());
  if(interrupt) {
    await waitForAction('Review again');assert.equal(creates,1);assert.equal(saves,0);
    await panel.evaluate(()=>document.querySelector('#optioncActions button').click());
    await waitForAction('Approve and enter');assert.equal(creates,1);
    await panel.evaluate(()=>document.querySelector('#optioncActions button').click());
  }
  if(pauseAfterScore) {
    try {await dashboard.waitForFunction(()=>!!window.releaseReceipt);}
    catch(error) {throw new Error('Missing verified row before pause · '+await panel.locator('#optioncGradeTask').innerText()+
      ' · creates '+creates+' saves '+saves,{cause:error});}
    await panel.evaluate(()=>document.querySelector('#optioncPause').click());
    assert.equal(await panel.locator('#optioncPause').textContent(),'Resume');
    await dashboard.evaluate(()=>releaseReceipt());
    assert.equal(creates,1);assert.equal(saves,1);
    score='12'; // Teacher correction while paused in the fictional gradebook.
    await page.reload();
    await panel.evaluate(()=>document.querySelector('#optioncPause').click());
    await waitForAction('Approve and enter');
    assert.equal(score,'12');assert.equal(saves,1);
    assert.match(await panel.locator('#optioncActions').textContent(),/different score from the previously verified/);
    console.log('Paused after saving; a teacher correction survived Resume and requires a new preview.');
  } else {
    try {await panel.waitForFunction(()=>document.querySelector('#optioncStatus').textContent.includes('Saved in Lulia'),null,{timeout:20000});}
    catch(error) {throw new Error('Missing receipt · '+await panel.locator('#optioncGradeTask').innerText()+
      ' · creates '+creates+' saves '+saves+' · '+JSON.stringify(await dashboard.evaluate(()=>({approved,receipts}))),{cause:error});}
    assert.equal(creates,1);assert.equal(saves,1);assert.equal(score,'0');
    const result=await dashboard.evaluate(()=>({receipts,nav}));
    assert.deepEqual(result.receipts.at(-1).rows,[{studentId:'s1',status:'verified'},{studentId:'s2',status:'skipped'}]);
    assert.equal(result.receipts.at(-1).outcome,'verified');
    await panel.evaluate(()=>document.querySelector('#optioncActions button').click());
    await dashboard.waitForFunction(()=>window.openedReceipt===window.approved.operationId);
    assert.deepEqual(await other.evaluate(()=>operationIds),[await dashboard.evaluate(()=>approved.operationId)]);
    const menus=result.nav.filter(step=>step.label);
    assert.deepEqual(menus.map(step=>step.label),['teacher tools','academic workspace']);
    for(const step of menus) {assert.match(step.kind,/^link_[a-f0-9]{16}$/);assert.ok(step.controls.includes(step.kind));}
    console.log('Found the gradebook through Teacher Tools and Academic Workspace and used '+canonical+' in Quarter 2.');
    console.log(interrupt ? 'Interrupted after creation, resumed and verified without a duplicate assignment.' :
      'Real extension panel, paired dashboard, single approval and saved row receipt verified.');
  }
} finally {await ctx.close();}
