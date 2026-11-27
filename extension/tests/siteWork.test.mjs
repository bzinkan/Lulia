import test from 'node:test';
import assert from 'node:assert/strict';
import {classRecipientIndex,namedRecipientIndex,siteExecutor} from '../siteWork.mjs';
import {siteIndicator,sitePage} from '../sitePage.mjs';
import {sitePolicy} from '../sitePolicy.mjs';

// lessons.example stands for a public teaching site. RECORDS is a site of student records, where the
// stricter rules (the policy check deciding whether Lulia may read at all) still apply.
const RECORDS='app.schoology.com';
function world(host='lessons.example') {
  const sent=[], calls=[], receipts=new Map(), later=[];
  const scratch={}, attached={id:'attachment',tabId:10,origin:'https://'+host,mode:'resource',host};
  const client={key:'["lulia",1,"teacher","class"]',snapshot:{taskId:'task'},port:{}};
  const result={policy:{read:true,write:true},verified:false,doc:'doc-1',controls:[{ref:'c1',kind:'link',label:'Activities'}]};
  const tab={status:'complete',url:attached.origin+'/catalog'};
  const site=siteExecutor({api:{tabs:{update:async (id,update)=>calls.push({navigate:update.url}),get:async()=>tab,
      goBack:async()=>calls.push({back:true})}},
    schedule:(ms,run)=>later.push(run),
    checkPage:async (_tab,doc,key)=>{
      if (result.pause) throw Object.assign(new Error('Review this lesson'),{name:'SchoolPause'});
      if (doc) assert.equal(doc,result.doc); if (key) assert.equal(key,result.doc);
    },
    blockNavigation:async ()=>{ throw Object.assign(new Error('Blocked destination'),{name:'SchoolPause'}); },
    get:k=>receipts.get(k), put:(k,v)=>receipts.set(k,v), post:(_port,packet)=>sent.push(packet),
    async inject(_a,func,args,documentId,beforeExecute) {
      if (documentId && documentId!==result.doc) throw Error('Page changed');
      if (beforeExecute) await beforeExecute();
      if (func===sitePolicy) { calls.push({policy:args[1]}); return {...result.policy,documentId:result.doc}; }
      if (func===siteIndicator) { calls.push({indicator:args[2]}); return {ok:true}; }
      if (func.name==='openPage') {
        calls.push({open:args[1],data:args[2]});
        if (args[1]==='observe') return result.open ? {...result.open,documentId:result.doc,pageKey:result.doc} : {open:false,reason:'records'};
        if (result.openAct instanceof Error) throw result.openAct;
        return result.openAct || {changed:true};
      }
      if (func.name==='agentPage') {
        calls.push({agent:args[1]});
        if (result.agentError) throw new Error(result.agentError);
        if (args[1]==='observe') return {controls:result.agentControls || [],documentId:result.doc,pageKey:result.doc};
        return {changed:true};
      }
      assert.equal(func,sitePage);
      const mode=args[1];
      calls.push({mode});
      if (mode==='capabilities') return {available:result.available};
      if (mode==='observe') return {controls:result.controls,available:result.available,evidence:result.evidence,documentId:result.doc,pageKey:result.doc};
      if (mode==='readback') return {verified:result.verified,signal:result.signal};
      if (mode==='commit') return result.commit || {sent:true};
      if (args[2].action.kind==='open') return {navigate:attached.origin+'/activity'};
      if (args[2].action.kind==='fill') return {staged:true};
      return {preview:true,label:'Save activity',fields:['Activity title: Comparing fractions','Recipient: Drew Rowan'],
        material:'Comparing fractions',baseline:[],expected:['saved'],fromURL:attached.origin+'/activity'};
    }});
  const state={attached};
  async function act(action) {
    const work=scratch.site;
    return site.action(state,client,scratch,{revision:work.revision,sessionId:work.id,action});
  }
  return {site,state,client,scratch,result,sent,calls,act,later,tab};
}

test('teacher opt-in precedes inspection; navigation, staged field, exact preview, one confirmed write and positive readback',async()=>{
  const {site,state,client,scratch,result,sent,calls,act}=world();
  await site.begin(state,client,scratch);
  assert.equal(sent.length,0);
  await site.panel(state,client,scratch,{type:'workTab'});
  assert.equal(sent.at(-1).type,'siteObservation');
  const first=sent.at(-1);
  await act({kind:'open',ref:'c1'});
  assert.equal(calls.at(-1).navigate,'https://lessons.example/activity');
  result.doc='doc-2'; result.controls=[{ref:'c1',kind:'text',label:'Title'},{ref:'c2',kind:'button',label:'Save activity'}];
  await site.observe(state,client,scratch);
  assert.equal(await site.action(state,client,scratch,{...first,revision:first.observation.revision,action:{kind:'click',ref:'c2'}}),false);
  await act({kind:'fill',ref:'c1',value:'Comparing fractions'});
  await act({kind:'click',ref:'c2'});
  assert.equal(scratch.site.stage,'review');
  assert.equal(calls.some(x=>x.mode==='commit'),false);
  assert.ok(!JSON.stringify(sent).includes('Comparing fractions'));
  const confirm={type:'siteConfirm',nonce:scratch.site.nonce,confirmed:true};
  await site.panel(state,client,scratch,confirm);
  await assert.rejects(site.panel(state,client,scratch,confirm));
  assert.equal(scratch.site.stage,'sent');
  assert.ok(!sent.some(p=>p.status==='verified'));
  result.verified=true; result.signal='saved';
  await site.readback(state,client,scratch);
  assert.equal(sent.at(-1).status,'verified');
  assert.deepEqual(scratch.siteReceipt.trail,['Opened “Activities”','Prepared “Title”','Confirmed “Save activity”']);
  assert.match(scratch.siteReceipt.evidence,/new site notice included “saved”/i);
  assert.doesNotMatch(JSON.stringify(scratch.siteReceipt),/Drew Rowan/);
  assert.match(sent.at(-1).detail,/saved.*Comparing fractions/i);
  assert.doesNotMatch(JSON.stringify(sent),/Drew Rowan/);
  assert.equal(calls.filter(x=>x.mode==='commit').length,1);
  assert.equal(calls.at(-1).indicator,false);
});

test('arming before a command checks capabilities without sending a page observation or any evidence',async()=>{
  for (const [read,write] of [[true,true],[true,false],[false,false]]) {
    const {site,state,client,scratch,result,calls,sent}=world(RECORDS);
    result.policy={read,write,reason:write ? '' : 'Site restriction'};
    result.available={browse:true,search:true,change:true};
    await site.panel(state,client,scratch,{type:'workTab'});
    assert.deepEqual(scratch.siteCapabilities,{read,write,browse:read,search:read,change:write});
    assert.deepEqual(calls.filter(c=>c.mode).map(c=>c.mode),read ? ['capabilities'] : []);
    assert.deepEqual(sent,[]);
  }
});

test('pausing rejects late actions and resuming the same run observes the current tab afresh',async()=>{
  const {site,state,client,scratch,sent,act,calls,result}=world();
  scratch.siteArmed=true;
  result.agentControls=[{ref:'g123456789abcdef0',kind:'scroll',role:'scroll',label:'Scroll down',enabled:true}];
  await site.begin(state,client,scratch);
  const initial=sent.at(-1);
  assert.ok(initial.observation.controls.some(c=>c.kind==='scroll'));
  const bound={sessionId:initial.sessionId,revision:initial.observation.revision};
  await site.panel(state,client,scratch,{type:'sitePause',...bound});
  assert.equal(scratch.site.stage,'paused');
  const late={...bound,action:{kind:'scroll',ref:'g123456789abcdef0'}};
  assert.equal(await site.action(state,client,scratch,late),false);
  assert.equal(calls.filter(c=>c.agent==='act').length,0);
  await site.panel(state,client,scratch,{type:'siteResume',sessionId:initial.sessionId});
  assert.equal(sent.at(-1).sessionId,initial.sessionId);
  assert.notEqual(sent.at(-1).observation.revision,bound.revision);
  assert.equal(await act(late.action),true);
  assert.equal(calls.filter(c=>c.agent==='act').length,1);
});

test('resuming after submit reads the outcome without sending the same change twice',async()=>{
  const {site,state,client,scratch,result,sent,calls,act}=world();
  result.controls=[{ref:'c1',kind:'button',label:'Save activity'}];
  scratch.siteArmed=true;
  await site.begin(state,client,scratch);
  await act({kind:'click',ref:'c1'});
  await site.panel(state,client,scratch,{type:'siteConfirm',nonce:scratch.site.nonce,confirmed:true});
  const sessionId=scratch.site.id;
  await site.panel(state,client,scratch,{type:'sitePause',sessionId,revision:scratch.site.revision});
  result.verified=true;
  await site.panel(state,client,scratch,{type:'siteResume',sessionId});
  assert.equal(sent.at(-1).status,'verified');
  assert.equal(calls.filter(c=>c.mode==='commit').length,1);
});

test('a known unsent click never starts readback or recovers as a write attempt',async()=>{
  const {site,state,client,scratch,result,sent,calls,act}=world();
  result.controls=[{ref:'c1',kind:'button',label:'Save activity'}];
  result.commit={unsent:true}; result.verified=true; scratch.siteArmed=true;
  await site.begin(state,client,scratch);
  await act({kind:'click',ref:'c1'});
  await site.panel(state,client,scratch,{type:'siteConfirm',nonce:scratch.site.nonce,confirmed:true});
  assert.equal(sent.at(-1).status,'blocked');
  assert.match(sent.at(-1).detail,/before submission|was not sent/i);
  assert.ok(!calls.some(c=>c.mode==='readback'));
  scratch.siteArmed=true;
  await site.begin(state,client,scratch);
  assert.equal(sent.at(-1).type,'siteObservation');
});

test('a completed reading names the short instructional evidence actually sent to the planner in this observation',async()=>{
  const {site,state,client,scratch,result,sent,act}=world();
  scratch.siteArmed=true;
  result.evidence='Compare equivalent fractions using a common number line.';
  await site.begin(state,client,scratch);
  assert.equal(sent.at(-1).observation.evidence,result.evidence);
  await act({kind:'finish',outcome:'complete'});
  assert.match(scratch.siteReceipt.evidence,/page’s learning objective read “Compare equivalent fractions/);
  assert.doesNotMatch(JSON.stringify(sent.at(-1)),/common number line/);
});

test('capability inspection returns only executable control types and never collects choices or passages',async()=>{
  const origin='https://lessons.example';
  const control=(tagName,title,attrs={})=>({tagName,isConnected:true,
    getAttribute:key=>key==='aria-label' ? title : null,hasAttribute:()=>false,closest:()=>null,
    getClientRects:()=>[{}],matches:selector=>selector==='a[href]' ? tagName==='A' :
      selector.startsWith('button,') ? tagName==='BUTTON' : false,...attrs});
  const link=control('A','Activity library',{href:origin+'/library'});
  const privateSelect=control('SELECT','Students');
  Object.defineProperty(privateSelect,'options',{get:()=>assert.fail('Collected private options')});
  const save=control('BUTTON','Save activity');
  const search=control('INPUT','Find lessons',{name:'query',type:'search'});
  const form={method:'get',action:origin+'/find',querySelector:()=>null,elements:[search]};
  search.form=form;
  const elements=[link,privateSelect,save,search];
  const controlsOnly=selector=>{
    assert.ok(selector.startsWith('a[href],button,select,input,textarea'),'No content selectors during preflight');
    return elements;
  };
  globalThis.window={}; window.top=window; globalThis.location={origin,href:origin+'/course'};
  globalThis.getComputedStyle=()=>({visibility:'visible',opacity:'1'});
  globalThis.document={querySelector:()=>({querySelectorAll:controlsOnly}),querySelectorAll:controlsOnly};
  try {
    assert.deepEqual(await sitePage(origin,'capabilities',{}),{available:{browse:true,change:true,search:true}});
    form.elements.push(control('INPUT','Internal setting',{name:'setting',type:'hidden'}));
    assert.deepEqual(await sitePage(origin,'capabilities',{}),{available:{browse:true,change:true,search:false}});
    assert.equal(globalThis.__luliaSiteWork,undefined);
  } finally {
    for (const key of ['window','location','getComputedStyle','document','__luliaSiteWork']) delete globalThis[key];
  }
});

test('form confirmation includes all recipients and aborts when field handlers alter the reviewed submission',async()=>{
  const origin='https://lessons.example';
  const form={action:origin+'/assign',method:'post',elements:[],querySelector:()=>null,reportValidity:()=>true};
  let clicks=0, onChange=()=>{};
  const field=(tagName,type,name,title)=>({tagName,type,name,form,isConnected:true,
    getAttribute:key=>key==='aria-label' ? title : null,getClientRects:()=>[{}],closest:()=>null,
    matches:s=>tagName==='BUTTON' && s.startsWith('button,'),dispatchEvent(event){if(event.type==='change') onChange();}});
  const recipient=field('SELECT','select-multiple','recipients','Recipients'); recipient.multiple=true;
  const selected=[{label:'Drew Rowan',value:'one'},{label:'Taylor Jones',value:'two'}];
  recipient.selectedOptions=selected;
  const title=field('INPUT','text','title','Activity title'); title.value='';
  const button=field('BUTTON','submit','assign','Assign'); button.click=()=>{clicks++;};
  form.elements=[recipient,title,button];
  globalThis.window={}; window.top=window;
  globalThis.location={origin,href:origin+'/form'};
  globalThis.getComputedStyle=()=>({visibility:'visible',opacity:'1'});
  globalThis.document={querySelectorAll:()=>[],getElementById:()=>null};
  const data={sessionId:'test',revision:'first',action:{kind:'click',ref:'c1'}};
  const refs=new Map([['c1',{el:button,kind:'button',localLabel:'Assign'}],['c2',{el:title,kind:'text',localLabel:'Activity title'}]]);
  try {
    for(const update of ['unchanged','recipient','staged','destination']) {
      recipient.selectedOptions=selected; form.action=origin+'/assign'; title.value='';
      globalThis.__luliaSiteWork={id:'test',revision:'first',staged:new Map(),refs};
      await sitePage(origin,'act',{...data,action:{kind:'fill',ref:'c2',value:'Fraction strips'}});
      const preview=await sitePage(origin,'act',data);
      assert.equal(preview.material,'Fraction strips');
      assert.ok(preview.fields.join(' ').includes('Taylor Jones'));
      onChange=()=>setTimeout(()=>{
        if(update==='recipient') recipient.selectedOptions=[{label:'Drew Rowan',value:'different-account'},selected[1]];
        if(update==='staged') title.value='Replacement activity';
        if(update==='destination') form.action=origin+'/other';
      },0);
      const result=await sitePage(origin,'commit',data);
      if(update==='unchanged') assert.equal(result.sent,true);
      else assert.equal(result.possiblySent,true,update);
      assert.equal(clicks,1,update);
    }
    for (const titleText of ['Practice for Drew Rowan','Visit lessons.example','https://lessons.example/material']) {
      globalThis.__luliaSiteWork={id:'test',revision:'first',staged:new Map(),refs};
      await sitePage(origin,'act',{...data,action:{kind:'fill',ref:'c2',value:titleText}});
      assert.equal((await sitePage(origin,'act',data)).material,'',titleText);
    }
  } finally {
    for (const key of ['window','location','getComputedStyle','document','__luliaSiteWork']) delete globalThis[key];
  }
});

test('site restrictions and stop invalidate the pending step; finish alone cannot prove a change',async()=>{
  const {site,state,client,scratch,result,sent,act}=world(RECORDS);
  scratch.siteArmed=true; result.policy={read:false,write:false,reason:'Automated access prohibited',source:'https://lessons.example/terms'};
  await site.begin(state,client,scratch);
  assert.equal(sent.at(-1).status,'blocked');
  assert.ok(!sent.some(p=>p.type==='siteObservation'));
  scratch.checkedPolicy=false; delete scratch.siteRules;
  scratch.siteArmed=true; result.policy={read:true,write:true};
  await site.begin(state,client,scratch);
  const prev=scratch.site;
  await site.panel(state,client,scratch,{type:'siteStop'});
  assert.equal(await site.action(state,client,scratch,{sessionId:prev.id,revision:prev.revision,action:{kind:'open',ref:'c1'}}),false);
  scratch.siteArmed=true;
  await site.begin(state,client,scratch);
  await act({kind:'finish',outcome:'blocked'});
  assert.equal(sent.at(-1).status,'blocked');
});

test('a changed page cannot complete the previous observation or confirm its change',async()=>{
  const {site,state,client,scratch,result,sent,act,calls}=world();
  scratch.siteArmed=true;
  await site.begin(state,client,scratch);
  result.pause=true;
  await act({kind:'finish',outcome:'complete'});
  assert.equal(scratch.site.stage,'schoolReview');
  assert.ok(!sent.some(p=>p.type==='siteResult'));
  assert.ok(!calls.some(c=>c.mode==='commit'));
});

test('a misleading Terms label cannot make the reader fetch a prohibited policy destination',async()=>{
  for (const host of [RECORDS,'lessons.example']) {
    const {site,state,client,scratch,result,sent,calls}=world(host);
    result.policy.policyLinks=[state.attached.origin+'/live-casino/terms'];
    if (host!==RECORDS) result.open=realPage();
    scratch.siteArmed=true;
    await site.begin(state,client,scratch);
    // Neither kind of site makes the reader fetch that address or repeat it.
    assert.ok(!calls.some(c=>Array.isArray(c.policy)));
    assert.doesNotMatch(JSON.stringify(sent),/live-casino/);
    if (host===RECORDS) {
      assert.equal(sent.at(-1).status,'blocked');
      assert.ok(!calls.some(c=>c.mode==='observe'));
    } else {
      // A public teaching site can still be looked at; nothing may be submitted there.
      assert.equal(sent.at(-1).type,'siteObservation');
      assert.deepEqual([scratch.site.policy.read,scratch.site.policy.write],[true,false]);
    }
  }
});

test('a linked policy response is classified locally before its restrictions can be used',async()=>{
  const origin='https://school.test',url=origin+'/terms';
  globalThis.window={}; window.top=window; globalThis.location={origin,pathname:'/lessons'};
  const priorFetch=globalThis.fetch;
  const link={href:url,innerText:'Terms',getClientRects:()=>[1],closest:()=>null};
  globalThis.document={querySelectorAll:s=>s==='a[href]' ? [link] : []};
  const calls=[];
  globalThis.__luliaSchoolSafety={isCurrent:()=>true,permitsURL:u=>u===url,
    assessText:async (_title,body)=>{calls.push(body);return {verdict:'block'};}};
  globalThis.fetch=async ()=>new Response('Locally screened policy fixture',{status:200,headers:{'content-type':'text/plain'}});
  try {
    const result=await sitePolicy(origin,[url],'fingerprint');
    assert.equal(result.read,false);
    assert.equal(calls.length,1);
    assert.doesNotMatch(JSON.stringify(result),/screened policy fixture/);
    globalThis.__luliaSchoolSafety.assessText=async ()=>({verdict:'warn',concern:'grade'});
    globalThis.fetch=async ()=>new Response('Automated access is prohibited.',{headers:{'content-type':'text/plain'}});
    const explicit=await sitePolicy(origin,[url],'fingerprint');
    assert.equal(explicit.read,false);
    assert.equal(explicit.source,url);
    assert.match(explicit.reason,/restricts automated access/);
  } finally {
    globalThis.fetch=priorFetch; delete globalThis.window; delete globalThis.document; delete globalThis.location; delete globalThis.__luliaSchoolSafety;
  }
});

test('visible policy checks distinguish permission, writing and access',async()=>{
  const origin='https://lessons.example';
  globalThis.window={}; window.top=window;
  globalThis.location={origin,pathname:'/portal'};
  let line='';
  globalThis.document={querySelectorAll:()=>[{getClientRects:()=>[{}],closest:()=>null,get innerText(){return line;}}]};
  try {
    for (const [sentence,read,write] of [
      ['Automated submissions are prohibited.',true,false],['No automated access or submissions.',false,false],
      ['Automated access is not prohibited.',true,true],['Automated access is allowed at no more than ten requests per minute.',true,true],
    ]) {
      line=sentence;
      const policy=await sitePolicy(origin,false);
      assert.equal(policy.read,read); assert.equal(policy.write,write);
    }
  } finally {delete globalThis.window; delete globalThis.document; delete globalThis.location;}
});

test('stop after sending a write records uncertainty and stale class or expired previews cannot confirm',async()=>{
  const {site,state,client,scratch,result,sent,calls,act}=world();
  result.controls=[{ref:'c1',kind:'button',label:'Save activity'}]; scratch.siteArmed=true;
  await site.begin(state,client,scratch);
  await act({kind:'click',ref:'c1'});
  const confirm={type:'siteConfirm',nonce:scratch.site.nonce,confirmed:true};
  await assert.rejects(site.panel(state,{...client,key:'other class'},scratch,confirm));
  scratch.site.reviewAt-=700000;
  await assert.rejects(site.panel(state,client,scratch,confirm));
  assert.equal(scratch.site.stage,'paused');
  await site.panel(state,client,scratch,{type:'siteResume',sessionId:scratch.site.id});
  await act({kind:'click',ref:'c1'});
  await site.panel(state,client,scratch,{...confirm,nonce:scratch.site.nonce});
  await site.panel(state,client,scratch,{type:'siteStop'});
  assert.equal(sent.at(-1).status,'uncertain');
  assert.match(sent.at(-1).detail,/sent.*unconfirmed/);
  assert.equal(calls.filter(c=>c.mode==='commit').length,1);
});

test('a private chooser may preselect only one full explicit local recipient',()=>{
  const options=['All students','Drew Rowan','Taylor Jones'];
  assert.equal(namedRecipientIndex('Assign the practice to Drew Rowan.',options),1);
  for (const request of ['Assign to Drew','Assign to all students','Assign to everyone except Drew Rowan',
    'Assign to Drew Rowan and Taylor Jones','Assign to Drew Rowanson',"Use Drew Rowan's report to assign practice",
    'Assign to Drew Rowan and another student',"Assign to Drew Rowan's class"]) assert.equal(namedRecipientIndex(request,options),-1);
  assert.equal(namedRecipientIndex('Assign to Drew Rowan',['Drew Rowan','Drew Rowan']),-1);
});

test('whole class requires one native section matching the selected Lulia class',()=>{
  const command='Assign this lesson to the whole class';
  assert.equal(classRecipientIndex(command,'Grade 6 Science',['All students','Grade 6 Science']),1);
  for (const choices of [['All students'],['Grade 6 Science','Grade 6  Science']])
    assert.equal(classRecipientIndex(command,'Grade 6 Science',choices),-1);
  assert.equal(classRecipientIndex(command+' except absentees','Grade 6 Science',['Grade 6 Science']),-1);
});

test('legacy read-only captions cannot expose a name on a general navigation target',async()=>{
  const {site,state,client,scratch,result,sent}=world();
  result.controls=[{ref:'c1',kind:'link',label:'Water Cycle Lab with Fictional Learner'}];
  result.agentControls=[{ref:'g123456789abcdef0',kind:'link',label:'Matching resource',enabled:true}];
  scratch.siteArmed=true;await site.begin(state,client,scratch);
  assert.deepEqual(sent.at(-1).observation.controls.map(c=>c.label),['Matching resource']);
  assert.doesNotMatch(JSON.stringify(sent),/Fictional Learner/);
});

test('a restarted worker adopts only the original teacher, attachment and run',async()=>{
  const {site,state,client,scratch,sent,calls}=world();
  scratch.siteArmed=true;await site.begin(state,client,scratch);
  const original=scratch.site.id;
  const restored={};
  assert.equal(await site.begin(state,client,restored,crypto.randomUUID()),false);
  assert.equal(await site.begin({...state,attached:{...state.attached,id:'new tab'}},client,restored,original),false);
  assert.equal(await site.begin(state,client,restored,original),true);
  assert.equal(restored.site.id,original);assert.equal(restored.site.stage,'paused');
  assert.equal(calls.filter(c=>c.agent==='observe').length,1);
  assert.ok(sent.at(-1).type==='siteWaiting');
  await site.panel(state,client,restored,{type:'siteStop',sessionId:original});
  assert.equal(await site.begin(state,client,{},original),false);
});

test('a visible non-submitting Next page control changes the observed contents; same caption on a submit still needs review',async()=>{
  const origin='https://lessons.example';
  const nav={getAttribute:()=> 'Pagination',querySelector:()=>null};
  const heading={isConnected:true,tagName:'H2',innerText:'First activity',getAttribute:()=>null,querySelector:()=>null,
    closest:()=>null,getClientRects:()=>[{}]};
  let clicks=0;
  const button={isConnected:true,tagName:'BUTTON',type:'button',name:'',form:null,innerText:'Next page',
    getAttribute:()=>null,getClientRects:()=>[{}],querySelector:()=>null,
    closest:s=>s.startsWith('nav,') ? nav : null,
    matches:s=>s.startsWith('button,'),
    click(){clicks++;heading.innerText='Second activity';}};
  const main={querySelectorAll:()=>[heading,button]};
  globalThis.window={}; window.top=window;
  globalThis.location={origin,href:origin+'/library'};
  globalThis.getComputedStyle=()=>({visibility:'visible',opacity:'1'});
  globalThis.document={querySelector:s=>s.includes('aria-busy') ? null : main,querySelectorAll:()=>[],getElementById:()=>null,body:main};
  const data={sessionId:'test',revision:'first',action:{kind:'click',ref:'c1'}};
  globalThis.__luliaSiteWork={id:'test',revision:'first',staged:new Map(),refs:new Map([
    ['c1',{el:button,kind:'button',localLabel:'Next page',label:'Next page'}],
  ])};
  try {
    assert.deepEqual(await sitePage(origin,'act',data),{pageTurn:true});
    assert.equal((await sitePage(origin,'turnPage',data)).changed,true);
    assert.equal(clicks,1);
    button.form={action:origin+'/save',elements:[],querySelector:()=>null}; button.type='submit';
    assert.equal((await sitePage(origin,'act',data)).preview,true);
    assert.equal(clicks,1);
  } finally {
    for (const key of ['window','location','getComputedStyle','document','__luliaSiteWork']) delete globalThis[key];
  }
});

const realPage=(stamp='s1',extra=[])=>({open:true,stamp,elsewhere:[{label:'Moon phases with cookies',host:'spaceplace.example'}],
  page:{title:'Science lessons',path:'/catalog',headings:['Science'],text:'Lessons that compare food webs in two ecosystems.'},
  controls:[{ref:'p00000000000000a1',kind:'link',role:'link',label:'Food webs lesson',enabled:true,zone:'main',onscreen:true,to:'/lessons/food-webs'},
    {ref:'p00000000000000a2',kind:'button',role:'disclosure',label:'Subjects',enabled:true,zone:'nav',onscreen:true,state:'collapsed'},
    {ref:'p00000000000000a3',kind:'search',role:'searchbox',label:'Search lessons',enabled:true,zone:'header',onscreen:true},...extra]});

test('on a public teaching site the real page goes to the planner, and its steps run in the page',async()=>{
  const {site,state,client,scratch,result,sent,calls,act}=world();
  scratch.siteArmed=true; result.open=realPage();
  await site.begin(state,client,scratch);
  const first=sent.at(-1).observation;
  assert.deepEqual(first.open.controls.map(c=>c.label),['Food webs lesson','Subjects','Search lessons']);
  assert.equal(first.open.page.title,'Science lessons');
  assert.deepEqual(first.open.elsewhere,[{label:'Moon phases with cookies',host:'spaceplace.example'}]);
  // The caption list is still sent, for the server to fall back on.
  assert.deepEqual(first.controls.map(c=>c.ref),['c1']);
  assert.deepEqual(first.capabilities,['open','click','fill','finish']);
  assert.equal(first.unchanged,undefined);
  assert.match(scratch.info,/reading this page/);
  // The reader is told the teacher's request and the sites it must never read.
  const asked=calls.find(c=>c.open==='observe').data;
  assert.ok(asked.closedHosts.includes('instructure.com'));
  assert.equal(asked.canGoBack,false);

  // A press that changes the page in place: look again, and remember the new address so its event is not a surprise.
  result.openAct={changed:true,url:'https://lessons.example/catalog?subject=science'}; result.open=realPage('s2');
  await act({kind:'click',ref:'p00000000000000a2'});
  assert.equal(scratch.site.turnURL,'https://lessons.example/catalog?subject=science');
  assert.equal(sent.at(-1).type,'siteObservation');
  assert.equal(sent.at(-1).observation.unchanged,undefined);
  assert.deepEqual(scratch.site.trail,['Pressed “Subjects”']);
  assert.equal(calls.filter(c=>c.open==='observe').at(-1).data.canGoBack,true);

  // The same page after a step means the step did nothing, and the planner is told.
  result.openAct={changed:false};
  await act({kind:'fill',ref:'p00000000000000a3',value:'food webs'});
  assert.equal(sent.at(-1).observation.unchanged,true);
  assert.equal(scratch.site.trail.at(-1),'Searched for “food webs”');

  // A link is followed by its address, on this site only.
  result.openAct={navigate:'https://lessons.example/lessons/food-webs'};
  await act({kind:'open',ref:'p00000000000000a1'});
  assert.equal(calls.at(-1).navigate,'https://lessons.example/lessons/food-webs');
  assert.equal(scratch.site.stage,'navigating');
});

test('a step that replaces the page waits for the tab, and looks again if no load comes',async()=>{
  const {site,state,client,scratch,result,sent,act,later,tab}=world();
  scratch.siteArmed=true; result.open=realPage();
  await site.begin(state,client,scratch);
  const before=sent.length;
  result.openAct=new Error('The page went away under the script');
  await act({kind:'fill',ref:'p00000000000000a3',value:'food webs'});
  assert.equal(scratch.site.stage,'paginating');
  assert.equal(sent.length,before);
  assert.equal(later.length,1);
  // A load is under way: its own event will look again, so the timer does nothing.
  tab.status='loading';
  await later[0]();
  assert.equal(sent.length,before);
  // No load came after all.
  tab.status='complete'; result.open=realPage('s2');
  await later[0]();
  assert.equal(sent.at(-1).type,'siteObservation');
  assert.equal(scratch.site.stage,'planning');
  // The timer is spent once the page has been read again.
  await later[0]();
  assert.equal(sent.filter(p=>p.type==='siteObservation').length,2);
});

test('going back uses the tab history, and the tab moving right after Lulia\'s own step is followed, not paused',async()=>{
  const {site,state,client,scratch,result,sent,calls,act}=world();
  scratch.siteArmed=true;
  result.open=realPage('s1',[{ref:'p00000000000000a9',kind:'link',role:'back',label:'Back to the previous page',enabled:true,zone:'page',onscreen:true}]);
  await site.begin(state,client,scratch);
  // Before Lulia has done anything, a moving tab is the teacher's doing.
  assert.equal(await site.ownStep(state,client,scratch,{status:'loading'}),false);
  result.openAct={back:true};
  await act({kind:'open',ref:'p00000000000000a9'});
  assert.deepEqual(calls.at(-1),{back:true});
  assert.equal(scratch.site.stage,'navigating');
  await site.observe(state,client,scratch);
  const count=sent.filter(p=>p.type==='siteObservation').length;
  // The site finishing what the step began: a late load is waited for, a new address is read, the same one is not.
  assert.equal(await site.ownStep(state,client,scratch,{url:'https://lessons.example/catalog#top'}),true);
  assert.equal(sent.filter(p=>p.type==='siteObservation').length,count);
  assert.equal(await site.ownStep(state,client,scratch,{url:'https://lessons.example/results?q=food'}),true);
  assert.equal(sent.filter(p=>p.type==='siteObservation').length,count+1);
  assert.equal(await site.ownStep(state,client,scratch,{status:'loading'}),true);
  assert.equal(scratch.site.stage,'navigating');
  // Long after the step, a moving tab is the teacher again.
  await site.observe(state,client,scratch);
  scratch.site.actedAt=Date.now()-9000;
  assert.equal(await site.ownStep(state,client,scratch,{status:'loading'}),false);
});

test('a records site never gets the real-page reader, and a records page falls back to captions',async()=>{
  const closed=world(RECORDS);
  closed.scratch.siteArmed=true; closed.result.open=realPage();
  await closed.site.begin(closed.state,closed.client,closed.scratch);
  assert.ok(!closed.calls.some(c=>c.open));
  assert.equal(closed.sent.at(-1).observation.open,undefined);

  const {site,state,client,scratch,result,sent,calls}=world();
  scratch.siteArmed=true; result.agentControls=[{ref:'g123456789abcdef0',kind:'link',role:'link',label:'Lessons',enabled:true}];
  await site.begin(state,client,scratch);                       // the reader declines this page
  assert.ok(calls.some(c=>c.open==='observe'));
  assert.equal(sent.at(-1).observation.open,undefined);
  assert.deepEqual(sent.at(-1).observation.controls.map(c=>c.ref),['c1','g123456789abcdef0']);
  assert.match(scratch.info,/visible teaching controls/);
});

test('the real page still works where the caption reader refuses the address',async()=>{
  const {site,state,client,scratch,result,sent}=world();
  scratch.siteArmed=true; result.open=realPage(); result.agentError='The available teaching controls changed.';
  await site.begin(state,client,scratch);
  assert.equal(sent.at(-1).type,'siteObservation');
  assert.equal(sent.at(-1).observation.open.controls.length,3);
  // Without the real page, that refusal still stops the task as before.
  const plain=world();
  plain.scratch.siteArmed=true; plain.result.agentError='The available teaching controls changed.';
  await plain.site.begin(plain.state,plain.client,plain.scratch);
  assert.equal(plain.sent.at(-1).status,'blocked');
});

test('a site that restricts automated tools can still be looked at on a public teaching site, never submitted to',async()=>{
  const {site,state,client,scratch,result,sent}=world();
  result.policy={read:false,write:false,reason:'Automated access prohibited',source:'https://lessons.example/terms'};
  result.available={browse:true,search:true,change:true};
  await site.panel(state,client,scratch,{type:'workTab'});
  assert.deepEqual(scratch.siteCapabilities,{read:true,write:false,browse:true,search:true,change:false});
  assert.match(scratch.info,/will not submit anything/);
  assert.equal(scratch.siteLooking,undefined);
  result.open=realPage();
  await site.begin(state,client,scratch);
  assert.equal(sent.at(-1).type,'siteObservation');
  assert.equal(scratch.site.policy.write,false);
});
