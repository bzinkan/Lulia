import test from 'node:test';
import assert from 'node:assert/strict';
import {gradePreview} from '../optioncGrades.mjs';
import {optioncRuntime} from '../optioncRuntime.mjs';

test('reviewed zero, replacement, duplicates, flags, missing and point mismatches remain distinct',()=>{
  const source={rows:[
    ['a','Ada North',0,20],['b','Ben Fox',19,20],['c','Cy Lane',9,10],
    ['d','Dana West',null,null],['e','Eli Reed',14,20],['f','Fin Cole',20,20],
    ['g','Gil Snow',18,20],['h','Gil Snow',19,20],
  ].map(([studentId,name,earned,possible])=>({studentId,name,earned,possible}))};
  const dest={points:20,rows:[
    ['North, Ada',''],['Ben Fox','12'],['Cy Lane',''],['Dana West',''],
    ['Eli Reed','EX'],['Fin Cole','20'],['Gil Snow',''],
  ].map(([name,before])=>({name,before,editable:true}))};
  const result=gradePreview(source,dest);
  assert.deepEqual(result.map(r=>r.action),['enter','replace','skip','skip','skip','unchanged','skip','skip']);
  assert.equal(result[0].earned,0);
  assert.equal(result[1].before,'12');
  assert.equal(result[4].reason,'Special grade in OptionC');
  dest.rows.push({name:'Ada North',before:'',editable:true});
  assert.equal(gradePreview(source,dest)[0].action,'skip');
});

test('only the exact reviewed, permitted, focused batch can write and each attempted row requires a readback',async()=>{
  const id='11111111-1111-4111-8111-111111111111',origin='https://nextgensms.optionc.com';
  const client={windowId:1,key:'class-1'},state={pair:client.key,attached:{id:'attach',origin,provider:'optionc',tabId:2}};
  const tab={id:2,url:origin+'/gradebook',active:true,status:'complete',windowId:1};
  let actual='',doc='a',writes=0;
  const api={storage:{session:{get:async key=>({[key]:state})}},windows:{get:async()=>({focused:true})},
    tabs:{get:async()=>tab,update:async(tabId,details)=>{assert.equal(details.url,tab.url);doc='b';}},
    scripting:{executeScript:async({func,args})=>{
      if(func.name==='siteIndicator')return [];
      if(args[1]==='write') {actual=String(args[2].earned);writes++;return [{documentId:doc,result:{ok:true}}];}
      return [{documentId:doc,result:{context:{section:'Math',term:'Q1'},grid:true,points:20,rows:[{name:'Ada North',before:actual,editable:true}]}}];
    }}};
  const scratch={optioncSource:{operationId:id,assignmentId:'a',revision:'r1',title:'Decimals',className:'Math',
    rows:[{studentId:'s',name:'Ada North',earned:0,possible:20}]}};
  const base={operationId:id,assignmentId:'a',revision:'r1',section:'Math',term:'Q1'};
  const invoke=(op,extra)=>optioncRuntime(api,state,client,scratch,{...base,op,...extra});
  const {nonce}=await invoke('preview');
  await assert.rejects(invoke('write',{studentId:'s',nonce}),/approv/i);
  scratch.optioncPermit={taskId:id,assignmentId:'a',revision:'r1',nonce,attachmentId:'attach',pair:state.pair,expiresAt:Date.now()+10000};
  tab.active=false;await assert.rejects(invoke('write',{studentId:'s',nonce}),/Return/);tab.active=true;
  actual='5';await assert.rejects(invoke('write',{studentId:'s',nonce}),/changed/);actual='';
  await invoke('write',{studentId:'s',nonce});
  assert.equal(writes,1);assert.equal(actual,'0');
  assert.deepEqual((await invoke('reload',{nonce})).statuses,[{studentId:'s',verified:true}]);
  await assert.rejects(invoke('write',{studentId:'s',nonce}),/Review/);assert.equal(writes,1);
});

test('a discovered OptionC navigation link is scoped to its observation, document and task',async()=>{
  const id='11111111-1111-4111-8111-111111111111',origin='https://nextgensms.optionc.com';
  const client={windowId:1,key:'class-1'},state={pair:client.key,attached:{id:'attach',origin,provider:'optionc',tabId:2}};
  const kind='link_923456789abcdef0';
  let currentDoc='first',offered=[{kind,label:'teacher tools'}],navigations=0;
  const api={storage:{session:{get:async key=>({[key]:state})}},windows:{get:async()=>({focused:true})},
    tabs:{get:async()=>({id:2,url:origin+'/dashboard',active:true,status:'complete',windowId:1})},
    scripting:{executeScript:async({func,args,target})=>{
      if(func.name==='siteIndicator') return [];
      if(target.documentIds && !target.documentIds.includes(currentDoc)) throw new Error('Stale document');
      if(args[1]==='navigate') {assert.deepEqual(target.documentIds,[currentDoc]);navigations++;}
      return [{documentId:currentDoc,result:{controls:[],navigationLinks:offered}}];
    }}};
  const scratch={optioncSource:{operationId:id,assignmentId:'a',revision:'r1',title:'Decimals',className:'Math'}};
  const invoke=(op,extra={})=>optioncRuntime(api,state,client,scratch,{operationId:id,assignmentId:'a',revision:'r1',op,...extra});
  await assert.rejects(invoke('navigate',{kind,documentId:currentDoc}));
  const observed=await invoke('observe');
  assert.deepEqual(observed.navigationLinks,offered);
  await assert.rejects(invoke('navigate',{kind}));
  await assert.rejects(invoke('navigate',{kind:'link_aaaaaaaaaaaaaaaa',documentId:currentDoc}));
  assert.equal(navigations,0);
  await invoke('navigate',{kind,documentId:observed.documentId});
  await assert.rejects(invoke('navigate',{kind,documentId:observed.documentId}));
  assert.equal(navigations,1);
  await invoke('observe');currentDoc='second';
  await assert.rejects(invoke('navigate',{kind,documentId:observed.documentId}));
  offered=[];await invoke('observe');
  await assert.rejects(invoke('navigate',{kind,documentId:currentDoc}));
  assert.equal(navigations,1);
});

import { reviewedFillPlan } from '../../dashboard/src/lib/readerGradeFill.mjs';

test('Reader fills only unique empty scores by default and flags numeric replacements for review', () => {
  const copied = 'Lulia scores\tFractions\t10\tGrade 6 Math\tmath\t9\tclass-a\treader-fill\n'
    + 'Maya Flint\t0\nSam Grove\t8\nEve Moss\t6\nBen Reed\t5\nJo North\t4\nChris Green\t5\nPam Ray\t5\nRay, Pam\t2';
  const page = {
    classes:['Grade 6 Math'], assignments:['Fractions'], possible:10, manual:true,
    rows:[{name:'Flint, Maya',editable:true,before:''},{name:'Sam Grove',editable:true,before:'0'},
      {name:'Eve Moss',editable:false,before:''},{name:'Ben Reed',editable:true,before:'EX'},
      {name:'Jo North',editable:true,before:''},{name:'North, Jo',editable:true,before:''},
      {name:'Pam Ray',editable:true,before:''}],
  };
  const plan = reviewedFillPlan(copied,page);
  assert.deepEqual(plan.ready.map(row=>[row.name,row.score,row.index]),[['Maya Flint','0',0]]);
  assert.deepEqual(plan.replacements.map(row=>[row.before,row.score]),[['0','8']]);
  assert.deepEqual(plan.skips.map(row=>row.reason),['Locked or exempt','Check existing grade','Duplicate','No match','Duplicate','Duplicate']);
  for (const delta of [{classes:['Grade 6 Science']},{classes:['Grade 5 Math']},{assignments:['Fractions 2']},
    {possible:0},{possible:20},{manual:false},{assignments:['Fractions','Fractions']},{classes:['Grade 6 Math','Grade 6 Math']}]) assert.ok(reviewedFillPlan(copied,{...page,...delta}).error);
  assert.ok(reviewedFillPlan(copied.replace('reader-fill','reader-paused'), page).error);
  assert.ok(reviewedFillPlan(copied.replace('\treader-fill',''),page).error);
});

test('Reader recognizes OptionC term labels and dated titles without dropping the section or guessing a class', () => {
  const copied = 'Lulia scores\tDecimals\t5\tGrade 6 Math\tmath\t9\tclass-a\treader-fill\nFinch, Alex\t0';
  const page = { manual: true, possible: 5, classes: ['Math 6 - Trimester 2'], assignments: ['12/15/2026 Decimals'],
    rows: [{ name: 'Alex Finch', editable: true, before: '' }] };
  for (const label of ['Grade 6 Math', '6th Grade Mathematics', 'Math 6', 'Math Grade 6']) {
    assert.equal(reviewedFillPlan(copied.replace('Grade 6 Math', label), page).ready[0].score, '0');
  }
  for (const label of ['Math 6A', 'Math 6 - Section 2', 'Math 6 - Trimester 1', 'Math 7', 'Science 6', 'Math']) {
    assert.ok(reviewedFillPlan(copied.replace('Grade 6 Math', label), page).error);
  }
  assert.ok(reviewedFillPlan(copied, { ...page, classes: ['Math 6','Math 7'] }).error);
  assert.ok(reviewedFillPlan(copied, { ...page, classChoice: 'Math 7' }).error);
  assert.ok(reviewedFillPlan(copied, { ...page, assignments: ['12/15/2026 Decimals 2'] }).error);
});

const report = 'Lulia scores\tCell lab\t10\t6th Grade Science\tscience\t9\tac31f628-57ee-41ad-9562-f2bb2171a452\treader-fill';
const scores = report + '\nLee Bell\t8';
const target = { manual: true, possible: 10, classes: ['Life Science B - Trimester 2'],
  assignments: ['12/08/2026 Lab slides'], rows: [{ name: 'Bell, Lee', editable: true, before: '' }] };

test('Different readable labels require two independent decisions', async () => {
  const { compareFillTarget } = await import('../../dashboard/src/lib/readerGradeFill.mjs');
  const comparison = compareFillTarget(scores, target);
  assert.equal(comparison.blocked, null);
  assert.equal(comparison.classState, 'needsConfirmation');
  assert.equal(comparison.assignmentState, 'needsConfirmation');
  assert.equal(comparison.source.classId, 'ac31f628-57ee-41ad-9562-f2bb2171a452');
  assert.equal(comparison.target.assignment, '12/08/2026 Lab slides');
});

test('Ambiguous targets cannot be approved even when points agree', () => {
  for (const delta of [{manual:false}, {possible:20}, {possible:0}, {classes:[]}, {classes:['A','B']},
    {classes:['Science...']}, {classChoice:'Science C'}, {assignments:['Lab…']}, {assignments:[]},
    {assignments:['Lab','Lab']}, {assignments:['Select assignment']}]) {
    assert.ok(reviewedFillPlan(scores, {...target,...delta}, {classConfirmed:true,assignmentConfirmed:true}).error);
  }
  for (const raw of [scores.replace('reader-fill','reader-paused'),scores.replace('\t10\t','\t1e1\t')]) {
    assert.ok(reviewedFillPlan(raw,target,{classConfirmed:true,assignmentConfirmed:true}).error);
  }
});

test('Class approval cannot approve an assignment and a second paste starts again', () => {
  const one = reviewedFillPlan(scores, target);
  assert.equal(one.pending, 'class');
  assert.equal(one.matched, 1);
  assert.equal(one.ready, undefined);
  const cls = { classConfirmed:true };
  assert.equal(reviewedFillPlan(scores,target,cls).pending,'assignment');
  assert.equal(reviewedFillPlan(scores,target,{assignmentConfirmed:true}).pending,'class');
  const both = {...cls,assignmentConfirmed:true};
  assert.equal(reviewedFillPlan(scores,target,both).ready.length,1);
  assert.equal(reviewedFillPlan(scores,target).pending,'class');
  assert.match(reviewedFillPlan(scores,{...target,rows:[]},both).error,/student/i);
  assert.equal(reviewedFillPlan(scores,{...target,classes:['Science 6']}).pending,'assignment');
  assert.equal(reviewedFillPlan(scores,{...target,assignments:['Cell lab']},cls).ready.length,1);
});

test('Only unique editable numeric differences become choices, including zero in either direction', () => {
  const rows = ['', '8','0','10.0','','7','EX','4','12','1','1','1'].map((before,i) =>
    ({name:'Student '+i, before, editable:i!==4}));
  const values = ['9','9','7','10','8','0','2','','8','11','-1','NaN'];
  const raw = [report,...rows.map(({name},i) => name+'\t'+values[i])].join('\n');
  const plan = reviewedFillPlan(raw,{...target,rows},{classConfirmed:true,assignmentConfirmed:true});
  assert.deepEqual(plan.ready.map(r=>r.index),[0]);
  assert.deepEqual(plan.replacements.map(r=>[r.index,r.before,r.score]),[[1,'8','9'],[2,'0','7'],[5,'7','0']]);
  assert.deepEqual(plan.unchanged.map(r=>r.index),[3]);
  assert.deepEqual(plan.skips.map(r=>r.reason),['Locked or exempt','Check existing grade','Check score',
    'Check existing grade','Check score','Check score','Check score']);
  const allFilled = reviewedFillPlan(scores, {...target,rows:[{...target.rows[0],before:'9'}]},
    {classConfirmed:true, assignmentConfirmed:true});
  assert.equal(allFilled.ready.length,0);
  assert.equal(allFilled.replacements[0].before,'9');
});

test('Preflight rejects expired, stale or unapproved replacements before touching any box', async () => {
  const {validateSelected} = await import('../../dashboard/src/lib/readerGradeFill.mjs');
  const box = {isConnected:true,value:'7'};
  const page = {...target,stamp:'A',rows:[{name:'Bell, Lee',editable:true,box,before:'7'}]};
  const decisions = {classConfirmed:true,assignmentConfirmed:true};
  const review = reviewedFillPlan(scores,page,decisions);
  const snapshot = {page,raw:scores,decisions,review,expires:1000};
  const selected = new Set(review.replacements);
  assert.equal(validateSelected(snapshot,page,selected,999).writes.length,1);
  assert.equal(validateSelected(snapshot,page,selected,1000).writes.length,0);
  assert.equal(validateSelected(snapshot,page,new Set([{...review.replacements[0]}]),500).writes.length,0);
  assert.equal(validateSelected(snapshot,{...page,stamp:'B'},selected,500).writes.length,0);
  for (const change of [{before:'5'},{editable:false},{box:{...box}},{name:'Other'}]) {
    const current = {...page,rows:[{...page.rows[0],...change}]};
    assert.equal(validateSelected(snapshot,current,selected,500).writes.length,0);
  }
  assert.equal(box.value,'7');
});
