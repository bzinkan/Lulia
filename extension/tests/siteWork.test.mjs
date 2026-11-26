import test from 'node:test';
import assert from 'node:assert/strict';
import {namedRecipientIndex,siteExecutor} from '../siteWork.mjs';
import {siteIndicator,sitePage} from '../sitePage.mjs';
import {sitePolicy} from '../sitePolicy.mjs';

function world() {
  const sent=[], calls=[], receipts=new Map();
  const scratch={}, attached={id:'attachment',tabId:10,origin:'https://lessons.example',mode:'resource',host:'lessons.example'};
  const client={key:'["lulia",1,"teacher","class"]',snapshot:{taskId:'task'},port:{}};
  const result={policy:{read:true,write:true},verified:false,doc:'doc-1',controls:[{ref:'c1',kind:'link',label:'Activities'}]};
  const site=siteExecutor({api:{tabs:{update:async (id,update)=>calls.push({navigate:update.url})}},
    get:k=>receipts.get(k), put:(k,v)=>receipts.set(k,v), post:(_port,packet)=>sent.push(packet),
    async inject(_a,func,args,documentId) {
      if (documentId && documentId!==result.doc) throw Error('Page changed');
      if (func===sitePolicy) return {...result.policy,documentId:result.doc};
      if (func===siteIndicator) { calls.push({indicator:args[2]}); return {ok:true}; }
      assert.equal(func,sitePage);
      const mode=args[1];
      calls.push({mode});
      if (mode==='observe') return {controls:result.controls,documentId:result.doc};
      if (mode==='readback') return {verified:result.verified};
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
  return {site,state,client,scratch,result,sent,calls,act};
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
  result.verified=true;
  await site.readback(state,client,scratch);
  assert.equal(sent.at(-1).status,'verified');
  assert.match(sent.at(-1).detail,/saved.*Comparing fractions/i);
  assert.doesNotMatch(JSON.stringify(sent),/Drew Rowan/);
  assert.equal(calls.filter(x=>x.mode==='commit').length,1);
  assert.equal(calls.at(-1).indicator,false);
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
      else assert.equal(result.unsent,true,update);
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
  const {site,state,client,scratch,result,sent,act}=world();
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
  const created=scratch.site.startedAt;
  scratch.site.startedAt=created-700000;
  await assert.rejects(site.panel(state,client,scratch,confirm));
  scratch.site.startedAt=created;
  await site.panel(state,client,scratch,confirm);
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
