import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import test from 'node:test';
import {runInNewContext} from 'node:vm';
import {blockedSchoolURL, normalizeSchoolGrade, assessSchoolContent, inspectSchoolPage} from '../schoolSafety.mjs';
import {hosts, suffixes} from '../schoolBlockedHosts.mjs';
import {sitePage} from '../sitePage.mjs';
import {sitePolicy} from '../sitePolicy.mjs';
import {practicePage} from '../practice.mjs';

test('preflight blocks known sites, suffixes and unequivocal destinations before any page code', async () => {
  const config = JSON.parse(await readFile(new URL('../../src/lms_agents/config/school_blocked_hosts.json',import.meta.url)));
  assert.deepEqual([...hosts].sort(),config.hosts.sort());
  assert.deepEqual([...suffixes].sort(),config.suffixes.sort());
  for (const url of ['https://EDU.PORNHUB.COM./lesson', 'https://school.test@user.example.xxx',
    'https://example.test/%256Cive-casino/play', 'https://foo.test/#/watch-porn/123']) assert.ok(blockedSchoolURL(url),url);
  for (const url of ['https://notpornhub.com','https://college.edu/research/gambling-addiction',
    'https://school.test/?q=why+gambling+can+be+harmful','https://college.edu/health/sex-education'])
    assert.equal(blockedSchoolURL(url),false,url);
});

test('requires positive instructional signals; titles, ambiguous pages and unsupported media need review', async () => {
  const assess=(text,other={})=>assessSchoolContent({grade:'5',title:'',text,...other});
  assert.equal((await assess('Learn how evaporation and condensation move water between the ocean and the atmosphere.',{title:'Water cycle science lesson'})).verdict,'allow');
  for (const [title,text] of [['Welcome',''],['Great offers','Subscribe to our newsletter for more details.'],
    ['Grade 5 science lesson',''],['Travelogue','A new adventure begins in a familiar landscape.']])
    assert.equal((await assess(text,{title})).verdict,'warn',title);
  assert.equal((await assess('Learn about rocks in an elementary science lesson.',{grade:null})).verdict,'warn');
  for (const [title,passage,lang] of [
    ['Student portal','Today we are opening our new store to the public.','en'],
    ['Grade 4 science lesson','Shop now and learn how to use our new promo code.','en'],
    ['Grade 4 science lesson','Los estudiantes observan como se forman las nubes para la clase.',''],
    ['Water cycle lesson','Learn how: 观察水循环的主要阶段并描述其过程。','en'],
    ['Science lesson','Compare les phases du cycle dans une classe avec les élèves.','en']
  ]) assert.equal((await assess(passage,{title,lang})).verdict,'warn',title);
  assert.equal((await assess('Place your bets now. Claim your sportsbook bonus.',{title:'Sportsbook'})).verdict,'block');
});

test('class pairing and injected inspection share canonical kindergarten and grade levels',async()=>{
  for(const [input,expected] of [[0,'K'],['KG','K'],['kindergarten','K'],['Grade 3','3'],['7th Grade','7'],[12,'12'],['7-8',''],[13,''],[null,'']])
    assert.equal(normalizeSchoolGrade(input),expected);
  const lesson={title:'Water cycle lesson',text:'Learn how the water cycle brings rain to the land.'};
  assert.equal((await assessSchoolContent({...lesson,grade:'KG'})).fingerprint,(await assessSchoolContent({...lesson,grade:0})).fingerprint);
});

test('health and history context is grade-dependent; sensitive language alone cannot cause a hard block', async () => {
  const review=(grade,title,text)=>assessSchoolContent({grade,title,text});
  const puberty=['Grade 7 health education: puberty','This health lesson explains how hormones affect the body during puberty.'];
  const history=['Middle school history lesson: World War II','Use these primary sources to learn how rationing affected families during World War II.'];
  for (const [title,text] of [puberty,history]) {
    assert.equal((await review(7,title,text)).verdict,'allow');
    assert.equal((await review(3,title,text)).verdict,'warn');
  }
  assert.equal((await review(10,'Archive exhibit','Graphic footage of wartime injuries appears in this history lesson.')).verdict,'warn');
  assert.equal((await review(9,'Health science lesson','Explore how breast tissue responds to hormones in this anatomy lesson.')).verdict,'allow');
  const explicit=await review(11,'Adult entertainment','Watch hardcore porn videos in this adults-only gallery.');
  assert.equal(explicit.verdict,'block');
  assert.doesNotMatch(JSON.stringify(explicit),/gallery|hardcore|entertainment/);
});

test('fingerprints bind grade and evidence; a stale approval cannot be used for a different passage',async()=>{
  const sample={grade:'5',title:'History',text:'Explore this educational exhibit about World War II.'};
  const original=await assessSchoolContent(sample);
  assert.equal((await assessSchoolContent({...sample})).fingerprint,original.fingerprint);
  assert.notEqual((await assessSchoolContent({...sample,grade:'7'})).fingerprint,original.fingerprint);
  assert.notEqual((await assessSchoolContent({...sample,text:sample.text+' The next chapter focuses on rationing.'})).fingerprint,original.fingerprint);
  assert.deepEqual(Object.keys(original).sort(),['concern','fingerprint','reason','verdict']);
  assert.equal(original.concern,'grade');
  assert.equal(typeof inspectSchoolPage,'function');
});

test('clear recruitment or promotion is blocked, including when it adopts educational labels', async () => {
  for (const [title,text] of [
    ['Join our white supremacist movement','Our history lesson is available in the classroom.'],
    ['Buy cocaine online','Our health education lesson is available now.'],
    ['Pro-self-harm community','We encourage self-harm. Read our educational materials.'],
    ['Free hardcore porn videos','Learn how our adult service works in this health education lesson.']
  ]) assert.equal((await assessSchoolContent({title,text,grade:11})).verdict,'block',title);
  for (const [title,text] of [
    ['Civil rights history lesson','Students examine how white supremacist recruitment targeted youth and how communities resisted.'],
    ['Grade 9 health lesson','Students learn about self-harm prevention and how to find support from a trusted adult.'],
    ['History of propaganda','In this lesson, compare a historical recruitment slogan with a contemporary civil rights response.']
  ]) assert.notEqual((await assessSchoolContent({title,text,grade:9})).verdict,'block',title);
});

test('an adult category title or explicit age gate blocks an unfamiliar site and preserves lessons about those labels',async()=>{
  for (const [title,text] of [
    ['Porn videos','Browse the latest releases.'],['Welcome\nPorn videos','Browse the latest releases.'],
    ['NSFW adult videos',''],['18+ Adult Content','Continue'],
    ['Welcome','This site contains sexually explicit material. Confirm you are 18 or older to continue.'],
    ['Age verification','Adult content. You must be at least 18 years old to enter this site.']
  ]) assert.equal((await assessSchoolContent({grade:11,title,text})).verdict,'block',title);
  for (const [title,text] of [
    ['Media literacy lesson','Students examine why sites label material “NSFW adult videos” and how to report unwanted content.'],
    ['Health education','This lesson explains why a site may display an “18+ adult content” gate.'],
    ['Porn videos','In this health lesson, students examine the risks of viewing explicit media and identify trusted adults.']
  ]) assert.notEqual((await assessSchoolContent({grade:9,title,text})).verdict,'block',title);
  assert.equal((await assessSchoolContent({grade:3,title:'Media literacy lesson',
    text:'Students examine why a site may label material “NSFW adult videos”.'})).verdict,'warn');
});

test('warns for visual content and conflicting audience ratings, even on a teaching site',async()=>{
  const material={title:'Health education worksheet',text:'This lesson explains how to identify emotions and find a trusted adult.',grade:'3'};
  for (const signal of [{media:true},{rating:'TV-14'},{audience:'Ages 14-18'},{lang:'sv'},{title:'11th grade health lesson'}]) {
    assert.equal((await assessSchoolContent({...material,...signal})).verdict,'warn',JSON.stringify(signal));
  }
  assert.equal((await assessSchoolContent({...material,rating:'RTA-5042-1996-1400-1577-RTA'})).verdict,'block');
});

test('an injected safety check returns no text and its action guard detects DOM and URL changes',async()=>{
  const records=[];
  let watched;
  class Observer {
    observe(_node,options) {watched=options;}
    disconnect() {}
    takeRecords() { return records.splice(0); }
  }
  const lessonNode = (tag,text) => ({tag,innerText:text,
    getClientRects:()=>[{}],getAttribute:()=>'',closest:()=>null,querySelector:()=>null,
    matches:selector=>selector.split(',').includes(tag)});
  const paragraph=lessonNode('p','A science lesson explains how sunlight drives evaporation in the water cycle.');
  const picture=lessonNode('img','');
  picture.getBoundingClientRect=()=>({width:400,height:300});
  let images=[],layers=[];
  const main={querySelectorAll:()=>[paragraph]};
  const scope={querySelectorAll:selector=>selector.startsWith('video,') ? images : selector.startsWith('dialog,') ? layers : [paragraph]};
  const window={}; window.top=window;
  const sandbox={window,document:{title:'Science',body:scope,documentElement:{lang:'en'},
    createTreeWalker:layer=>{const nodes=layer.content.slice();return {nextNode:()=>nodes.shift()};},
    querySelector:()=>main, querySelectorAll:()=>[]},location:{origin:'https://teaching.test',href:'https://teaching.test/lesson'},
    NodeFilter:{SHOW_TEXT:4},MutationObserver:Observer,crypto:globalThis.crypto,TextEncoder,URL};
  const inspect=runInNewContext('('+inspectSchoolPage.toString()+')',sandbox);
  const raced=await inspect(sandbox.location.origin,'5',true,'https://teaching.test/previous');
  assert.equal(raced.verdict,'block');
  assert.equal(sandbox.__luliaSchoolSafety,undefined);
  const good=await inspect(sandbox.location.origin,'5',true);
  assert.equal(good.verdict,'allow');
  assert.doesNotMatch(JSON.stringify(good),/evaporation|teaching.test/);
  assert.equal(sandbox.__luliaSchoolSafety.isCurrent(good.fingerprint),true);
  assert.equal(sandbox.__luliaSchoolSafety.permitsURL('/assign'),true);
  for (const url of ['/live-casino/assign','/#/real-money-slots', '/%2577atch-porn','https://elsewhere.test/terms',
    'https://user:pass@teaching.test/terms','data:text/plain,policy','ftp://teaching.test/terms']) {
    assert.equal(sandbox.__luliaSchoolSafety.permitsURL(url),false,url);
  }
  assert.equal((await sandbox.__luliaSchoolSafety.assessText('Terms','Watch hardcore porn videos.')).verdict,'block');
  assert.equal(watched.attributes,true);
  assert.equal(watched.attributeFilter,undefined);
  assert.equal(watched.attributeOldValue,undefined);
  records.push({type:'attributes',target:paragraph,attributeName:'srcset'});
  assert.equal(sandbox.__luliaSchoolSafety.isCurrent(good.fingerprint),false);
  assert.equal(sandbox.__luliaSchoolSafety.permitsURL('/assign'),false);
  images=[picture];
  const illustrated=await inspect(sandbox.location.origin,'5',true);
  assert.equal(illustrated.verdict,'warn');
  sandbox.location.href+='?chapter=2';
  assert.equal(sandbox.__luliaSchoolSafety.isCurrent(illustrated.fingerprint),false);
  images=[];
  const modal=lessonNode('div','');
  let privateTextRead=false;
  const secret={parentElement:{closest:()=>modal},get textContent(){privateTextRead=true; return 'private';}};
  modal.content=[secret,{parentElement:modal,textContent:'Welcome to this resource'}];
  layers=[modal];
  assert.equal((await inspect(sandbox.location.origin,'5',true)).verdict,'warn');
  modal.content=[secret,{parentElement:modal,textContent:'This site contains adult content. You must be 18 to enter.'}];
  assert.equal((await inspect(sandbox.location.origin,'5',true)).verdict,'block');
  assert.equal(privateTextRead,false);
  layers=[];
  paragraph.innerText='Buy cocaine online';
  const blocked=await inspect(sandbox.location.origin,'5',true);
  assert.equal(blocked.verdict,'block');
  assert.equal(sandbox.__luliaSchoolSafety,undefined);
});

test('link, form action, submit override, practice form and linked policy check the actual destination',async()=>{
  const origin='https://academy.test', blocked=origin+'/live-casino/assign';
  const seen=[];
  const guard={isCurrent:()=>true, permitsURL:url=>{seen.push(url); return !blockedSchoolURL(url);}};
  const style={visibility:'visible',opacity:'1'};
  const visible={isConnected:true,closest:()=>null,getClientRects:()=>[{}],hasAttribute:()=>false};
  const link=href=>({...visible,tagName:'A',innerText:'Resources',href,
    matches:s=>s==='a[href]',getAttribute:()=>null});
  const button=(label,action,override=null)=>({...visible,tagName:'BUTTON',type:'submit',name:'',innerText:label,
    form:{action,elements:[],querySelector:()=>null},matches:s=>s.startsWith('button,'),
    getAttribute:s=>s==='formaction' ? override : null});
  const allowed=link(origin+'/lessons'), terms=link(blocked); terms.innerText='Terms';
  const controls=[allowed,terms,button('Submit',blocked),button('Save',origin+'/save',blocked)];
  const main={querySelectorAll:s=>s.startsWith('a[href],button') ? controls : []};
  const window={}; window.top=window;
  let fetched=false;
  const document={querySelector:()=>main,querySelectorAll:s=>s==='a[href]' ? [terms] : [],getElementById:()=>null};
  const sandbox={window,document,location:{origin,href:origin+'/teaching',pathname:'/teaching'},
    getComputedStyle:()=>style,URL,__luliaSchoolSafety:guard,fetch:()=>{fetched=true;throw Error('Unexpected fetch');}};
  const isolated=fn=>runInNewContext('('+fn.toString()+')',sandbox);
  const observed=await isolated(sitePage)(origin,'observe',{sessionId:'s',revision:'r'},'fingerprint');
  assert.deepEqual(Array.from(observed.controls,c=>c.label),['Resources']);
  assert.ok(seen.includes(allowed.href));
  assert.equal(seen.filter(url=>url===blocked).length,3);
  const policy=await isolated(sitePolicy)(origin,[blocked],'fingerprint');
  assert.equal(policy.read,false);
  assert.equal(fetched,false);
  function select(name) {
    return {...visible,tagName:'SELECT',name,matches:()=>false,getAttribute:()=>name,
      get options(){ throw Error('A denied practice form exposed its options'); }};
  }
  const assign=button('Assign',blocked);
  document.forms=[{...visible,method:'post',action:blocked,elements:[select('Student'),select('Activity'),assign]}];
  const practice=isolated(practicePage)(origin,'inspect',{nonce:'n'},'fingerprint');
  assert.match(practice.error,/supported assignment form/);
  assert.equal(seen.at(-1),blocked);
});
