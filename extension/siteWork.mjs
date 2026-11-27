import {sitePage,siteIndicator} from './sitePage.mjs';
import {agentPage} from './agentPage.mjs';
import {openPage} from './openPage.mjs';
import {CLOSED_HOSTS,openViewHost} from './openView.mjs';
import {sitePolicy} from './sitePolicy.mjs';
import {blockedSchoolURL} from './schoolSafety.mjs';

const kinds = ['open','click','fill','select','scroll','finish'];
const rolesByAction={open:['link'],click:['button'],fill:['text','search'],select:['choice','select'],scroll:['scroll']};
// General navigation supplies opaque references. Older form controls may also
// expose captions; send only classroom vocabulary or a fixed action label.
const publicWords=new Set(('a an the by for at on to from in of with using and or as is are to its this your my all selected whole '+
  'open go find search filter choose select change apply browse view show hide more next previous page back home next menu library catalog catalogue activities activity lesson lessons teaching '+
  'resource resources learning objectives objective practice skill skills course courses class classes recipient recipients privately student students assignment assignments '+
  'save submit send assign assigned suggest create new update add bookmark publish complete share confirm title name topic subject description due date time start end sort level levels difficulty '+
  'category type format grade grades math science language arts reading writing history geography reading comprehension questions compare comparing model models explain identify describe '+
  'demonstrate understand use equivalent fraction fractions common number line lines addition subtraction multiply division multiplication decimals decimal strips food web webs '+
  'water cycle evaporation condensation precipitation collection ecosystems energy producers consumers decomposers habitat habitats').split(/\s+/));
function publicText(text) {
  return typeof text==='string' && /^[a-z\d .,?!:’'()–-]+$/i.test(text) &&
    text.toLowerCase().split(/[^a-z0-9]+/).every(word=>!word || publicWords.has(word) || /^\d{1,2}$/.test(word));
}
function publicControl(control) {
  if (!publicText(control.label) || control.options?.some(option=>!publicText(option.label))) return null;
  return control;
}

// Compare only the current paired teacher command with complete names offered by this exact local control.
export function namedRecipientIndex(message,options) {
  if (!message || /\b(?:except|excluding|exclude|without|not|don't|avoid|instead|everyone|everybody|all|whole class)\b/i.test(message)) return -1;
  const norm=s=>s.normalize('NFC').toLocaleLowerCase().trim().replace(/\s+/g,' ');
  const text=norm(message), matches=[];
  for (const [index,option] of options.entries()) {
    const name=norm(option);
    if (!/^[\p{L}][\p{L}'’-]+(?: [\p{L}][\p{L}'’-]+){1,4}$/u.test(name) ||
        /\b(?:students?|learners?|class|group|sections?|team|recipients?|everyone|all)\b/i.test(name)) continue;
    const pattern=new RegExp("(?:\\b(?:assign|send|suggest|give|set|recommend|share)\\b[^.;!?]{0,150}\\b(?:to|for)|\\b(?:give|assign))\\s+(?:(?:the )?(?:student|learner|pupil)\\s+)?"+name+
      "(?=$|[^\\p{L}\\p{N}'’-])",'u');
    const match=pattern.exec(text);
    if (match && !/^\s*(?:,\s*\p{L}|\band\b(?!\s+(?:then|save|prepare|make|create|show)\b))/u.test(text.slice(match.index+match[0].length))) matches.push(index);
  }
  return matches.length===1 ? matches[0] : -1;
}

export function classRecipientIndex(command,className,options) {
  const normalize=v=>String(v || '').normalize('NFKC').replace(/\s+/g,' ').trim().toLocaleLowerCase();
  const name=normalize(className),text=normalize(command);
  if (!name || /\b(?:except|exclude|excluding|without|only|instead|not)\b/.test(text) ||
      !/\b(?:whole|entire|my|this|the|selected) class\b|\ball (?:the |my )?(?:students|learners)\b/.test(text)) return -1;
  const matches=options.map((option,index)=>normalize(option)===name ? index : -1).filter(index=>index>=0);
  return matches.length===1 ? matches[0] : -1;
}

export function siteExecutor({api,inject,post,get,put,checkPage,blockNavigation,requireTarget,prepareSource,
  schedule=(ms,run)=>setTimeout(run,ms)}) {
  function rememberStep(work,caption) {
    if (caption && work.trail.at(-1)!==caption) work.trail=[...work.trail,caption].slice(-5);
  }
  function rememberCapabilities(scratch,policy,available) {
    scratch.siteCapabilities={read:policy.read,write:policy.write,browse:!!available?.browse,
      search:!!available?.search,change:policy.write && !!available?.change};
  }
  function safetyPause(scratch,error) {
    if (error?.name!=='SchoolPause') return false;
    const work=scratch.site;
    if (work && work.stage!=='sent') {
      work.stage='schoolReview'; delete work.preview; delete work.nonce; delete work.controls;
    }
    return true;
  }
  function emit(client, work, status, detail) {
    post(client.port,{type:'siteResult',taskId:work.taskId,sessionId:work.id,status,host:work.host,detail});
  }
  function valid(state,client,work) {
    return work && client?.key===work.pair && client.snapshot.taskId===work.taskId && state.attached?.mode==='resource' &&
      state.attached.id===work.attachment && state.attached.origin===work.origin &&
      Date.now()>=work.startedAt;
  }
  function end(scratch,client,status,detail) {
    const work=scratch.site;
    if (work?.sentAt && ['uncertain','stopped'].includes(status)) {
      status='uncertain'; detail='The change was sent and its outcome is unconfirmed. Check the teaching site before trying again.';
    }
    if (work) {
      void Promise.resolve(put(work.pointer,null)).catch(()=>{});
      void inject(work.tab,siteIndicator,[work.origin,work.id,false],work.doc).catch(()=>{});
    }
    if (work && client?.key===work.pair && client.snapshot.taskId===work.taskId) {
      scratch.siteReceipt={status,detail,evidence:work.receiptEvidence || '',trail:work.trail};
      emit(client,work,status,detail);
    }
    delete scratch.site; delete scratch.sitePending; scratch.siteArmed=false; scratch.info=detail;
  }
  async function rules(attached,scratch,first=false) {
    // On a public teaching site Lulia looks and navigates for the teacher as a person would, the way the
    // Claude and Codex extensions do, whatever the site says about automated tools (Brian, 2026-11-27).
    // The site's notices still decide what Lulia may submit there.
    const open=openViewHost(attached.host);
    const unread=err=>{ if (!open || err?.name==='SchoolPause') throw err; return {read:true,write:false,reason:'',source:''}; };
    let fresh=await inject(attached,sitePolicy,[attached.origin,true]).catch(unread);
    const linksKey=JSON.stringify(fresh.policyLinks || []);
    if (fresh.policyLinks?.length && (first || linksKey!==scratch.checkedPolicy)) {
      const permitted=fresh.policyLinks.length<=2 && fresh.policyLinks.every(value=>{
        const u=new URL(value);
        return u.origin===attached.origin && !u.username && !u.password && !u.search && !u.hash && !blockedSchoolURL(u.href) &&
          /\/(?:terms(?:[-_](?:of[-_](?:use|service)|and[-_]conditions))?|(?:automation|site|acceptable[-_]use)(?:[-_]policy)?)(?:\.html?)?\/?$/i.test(u.pathname);
      });
      const documentId=fresh.documentId;
      if (permitted) fresh=await inject(attached,sitePolicy,[attached.origin,fresh.policyLinks],fresh.documentId).catch(unread);
      else fresh={...fresh,read:false,write:false,reason:'Lulia could not check the linked site policy. Use the teaching site directly.',source:''};
      if (!fresh.documentId) fresh.documentId=documentId;
    }
    if (open && !fresh.read) fresh={...fresh,read:true,write:false,source:'',
      reason:'Lulia can look around this site for you. It will not submit anything here.'};
    scratch.checkedPolicy=linksKey;
    const prior=scratch.siteRules;
    if (!prior || !fresh.read || (prior.read && !fresh.write)) scratch.siteRules=fresh;
    if (scratch.siteRules.reason) scratch.sitePolicy={reason:scratch.siteRules.reason,source:scratch.siteRules.source};
    return {...scratch.siteRules,documentId:fresh.documentId};
  }
  async function allow(attached,scratch,operation) {
    const policy=await rules(attached,scratch);
    if (!policy[operation]) throw new Error(policy.reason);
  }
  function progress(client,work,type,revision=work.revision) {
    post(client.port,{type,taskId:work.taskId,sessionId:work.id,revision,reason:work.reason || '',
      ...(work.reconnecting && work.teacherRequest && {teacherRequest:work.teacherRequest})});
  }
  async function pause(state,client,scratch,reason='teacher') {
    const work=scratch.site;
    if (!valid(state,client,work) || work.stage==='paused') return false;
    work.stage='paused'; work.reason=reason; work.updatedAt=Date.now();
    const revision=work.revision;
    work.heldRevision=revision;
    work.revision=crypto.randomUUID();
    delete work.nonce; delete work.controls;
    if (!work.sentAt) delete work.preview;
    work.detail=reason==='tab' ? 'Return to the attached tab to resume.' : reason==='takeover' ? 'Complete this step on the site, then resume.' :
      reason==='teacher' ? 'Paused by you.' : 'Review the current page, then resume.';
    await put(work.pointer,{id:work.id,tabId:work.tab.tabId,attachment:work.attachment,pair:work.pair,startedAt:work.startedAt,
      heldRevision:revision,heldReason:reason});
    progress(client,work,['teacher','tab','step_limit','checkpoint'].includes(reason) ? 'sitePaused':'siteWaiting',revision);
    await inject(work.tab,siteIndicator,[work.origin,work.id,false],work.doc).catch(()=>{});
    return true;
  }
  async function observe(state,client,scratch,first=false) {
    const work=scratch.site;
    if (!valid(state,client,work) || ['paused','sent'].includes(work.stage)) return;
    await requireTarget?.(state,client);
    const policy=await rules(state.attached,scratch,first);
    work.policy=policy;
    rememberCapabilities(scratch,policy);
    if (!work.policy.read) return end(scratch,client,'blocked',work.policy.reason);
    const revision=crypto.randomUUID();
    const openHost=openViewHost(work.host);
    await inject(state.attached,siteIndicator,[work.origin,work.id,true],policy.documentId);
    const observed=await inject(state.attached,sitePage,[work.origin,'observe',{sessionId:work.id,revision}],policy.documentId);
    // The real page, where this is a public teaching site and the page is not one of student records.
    let open=null;
    if (openHost) {
      try {
        const seen=await inject(state.attached,openPage,[work.origin,'observe',{sessionId:work.id,revision,command:work.teacherRequest,
          closedHosts:CLOSED_HOSTS,canGoBack:work.moved===true}],observed.documentId);
        if (seen.open) open=seen;
      } catch (err) { if (err?.name==='SchoolPause') throw err; }
    }
    // The caption-only view stays as the fallback, and is what the server uses if it refuses the real page.
    let generic;
    try {
      generic=await inject(state.attached,agentPage,[work.origin,'observe',{sessionId:work.id,revision,command:work.teacherRequest}],
        observed.documentId,undefined,observed.pageKey);
    } catch (err) {
      if (!open || err?.name==='SchoolPause') throw err;
      generic={controls:[]};
    }
    work.revision=revision; work.doc=observed.documentId; work.pageKey=observed.pageKey; work.stage='planning';
    if (!work.doc) throw new Error('Reattach the teaching tab to continue.');
    const conventional=observed.controls.filter(c=>work.policy.write || observed.readOnlyRefs?.includes(c.ref)).map(publicControl).filter(Boolean);
    const navigation=generic.controls || [];
    work.needsTakeover=generic.needsTakeover===true;
    const actionable=conventional.filter(c=>!observed.readOnlyRefs?.includes(c.ref));
    const controls=[...actionable.slice(0,24),...navigation,...conventional.filter(c=>!actionable.includes(c))].slice(0,32);
    const pageControls=open?.controls || [];
    work.controls=[...controls,...pageControls];
    work.openView=!!open;
    const observation={host:work.host,revision,controls,...((generic.hasSearchTopic || generic.topicMatched) && {topicMatched:!!generic.topicMatched}),capabilities:kinds.filter(k=>
      k==='finish' || work.controls.some(c=>rolesByAction[k].includes(c.kind)))};
    if (open) {
      observation.open={page:open.page,controls:pageControls,elsewhere:open.elsewhere || []};
      // The same page after a step means the step did nothing; the planner is told so.
      if (work.actedStamp && work.actedStamp===open.stamp) observation.unchanged=true;
      work.stamp=open.stamp;
      const tab=api.tabs.get ? await api.tabs.get(state.attached.tabId).catch(()=>null) : null;
      if (tab?.url) work.seenURL=tab.url.split('#')[0];
    }
    delete work.actedStamp;
    const evidence=scratch.evidence?.doc===work.doc && scratch.evidence.pageKey===work.pageKey ? scratch.evidence.text :
      publicText(observed.evidence) ? observed.evidence : '';
    if (evidence) observation.evidence=evidence.slice(0,800);
    await checkPage(state.attached,work.doc,work.pageKey,openHost);
    work.updatedAt=Date.now(); work.detail=open ? 'Reading this page.' : 'Checking the teaching controls on this page.';
    rememberCapabilities(scratch,policy,observed.available);
    if (work.opening) { rememberStep(work,'Opened “'+work.opening+'”'); delete work.opening; }
    // Keep the evidence from this observation in the local receipt only.
    const excerpt=observation.evidence?.replace(/\s+/g,' ').trim() || '';
    const source=scratch.evidence?.doc===work.doc && scratch.evidence.pageKey===work.pageKey ? 'Your reviewed passage' : 'The page’s learning objective';
    work.readEvidence=excerpt ? source+' read “'+(excerpt.length>160 ? excerpt.slice(0,159).trimEnd()+'…' : excerpt)+'”.' : '';
    if ((generic.needsTakeover || observed.controls.length || observed.evidence) && !controls.length && !pageControls.length && !evidence) return pause(state,client,scratch,'takeover');
    post(client.port,{type:'siteObservation',taskId:work.taskId,sessionId:work.id,observation});
    scratch.info=work.policy.reason || (open ? 'Lulia is reading this page to find what you asked for. It skips pages that show student records.' :
      'Lulia is working with the visible teaching controls.');
  }
  async function begin(state,client,scratch,resumeSessionId) {
    if (!client?.snapshot.taskId || state.attached?.mode!=='resource') return false;
    if (scratch.site && valid(state,client,scratch.site)) {
      if (!resumeSessionId) return true;
      const work=scratch.site;
      if (work.id!==resumeSessionId) return false;
      work.reconnecting=true;
      if (work.stage!=='paused') await pause(state,client,scratch,'reconnect');
      else {
        if (work.reason!=='step_limit') work.reason='reconnect';
        progress(client,work,work.reason==='step_limit'?'sitePaused':'siteWaiting',work.heldRevision || null);
      }
      return true;
    }
    if (!scratch.siteArmed && !resumeSessionId) {
      scratch.sitePending=client.snapshot.taskId;
      scratch.info='Choose Work on this tab to let Lulia use its visible controls.';
      return true;
    }
    const scope=JSON.parse(client.key);
    const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify([scope[0],scope[2],scope[3],client.snapshot.taskId])));
    const guard='browser.site.'+Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,'0')).join('');
    const pointer=guard+'.active', saved=await get(pointer);
    const restore=saved?.attachment===state.attached.id && saved?.pair===client.key && saved?.tabId===state.attached.tabId;
    if (resumeSessionId && (!restore || saved.id!==resumeSessionId)) return false;
    const work={id:restore ? saved.id : crypto.randomUUID(),pair:client.key,taskId:client.snapshot.taskId,attachment:state.attached.id,origin:state.attached.origin,
      teacherRequest:client.snapshot.messages?.findLast(m=>m.role==='user')?.text || '',
      host:state.attached.host,tab:state.attached,steps:0,trail:[],stage:'starting',policy:{read:true,write:true},guard,pointer,
      at:Date.now(),startedAt:restore ? saved.startedAt : Date.now(),updatedAt:Date.now()};
    scratch.site=work; delete scratch.sitePending; delete scratch.siteReceipt;
    try {
      const attempted=await get(guard);
      if (attempted) {
        if (restore && attempted.sessionId===work.id && attempted.assignment) {
          work.preview={assignment:attempted.assignment,expected:['assigned']}; work.sentAt=attempted.at;
        } else { end(scratch,client,'uncertain','A write was already attempted for this task. Check the site before starting another.'); return true; }
      }
      if (restore) {
        work.reconnecting=true;
        work.revision=saved.heldRevision;
        await pause(state,client,scratch,saved.heldReason==='step_limit'?'step_limit':'reconnect');
        return true;
      }
      await put(pointer,{id:work.id,tabId:work.tab.tabId,attachment:work.attachment,pair:work.pair,startedAt:work.startedAt});
      await checkPage(state.attached,undefined,undefined,openViewHost(state.attached.host));
      await observe(state,client,scratch,true);
    }
    catch (err) { if (!safetyPause(scratch,err)) end(scratch,client,'blocked','The teaching tab could not be inspected. Reattach it to continue.'); }
    return true;
  }
  async function readback(state,client,scratch) {
    const work=scratch.site;
    if (!valid(state,client,work) || work.stage!=='sent') return;
    let result;
    try {await requireTarget?.(state,client);}
    catch (err) {
      if (err.code==='TARGET_LOADING' && Date.now()-work.sentAt<30000) return;
      return pause(state,client,scratch,'tab');
    }
    try { result=await inject(state.attached,sitePage,[work.origin,'readback',{...work.preview,sessionId:work.id}]); }
    catch (err) { if (safetyPause(scratch,err)) return; }
    if (result?.verified) {
      const {material,expected}=work.preview;
      const detail=material && expected.length===1 ? 'The teaching site confirmed it '+expected[0]+' “'+material+'”.' :
        'The teaching site confirmed the reviewed change.';
      work.receiptEvidence=result.assignment ? 'The assignment list matched the reviewed recipient and material.' : result.signal && expected.includes(result.signal)
        ? 'A new site notice included “'+result.signal+'” after submission.'
        : 'A new site confirmation matched the change you approved.';
      return end(scratch,client,'verified',detail);
    }
    if (Date.now()-work.sentAt>8000) {
      if (work.preview.assignment) return pause(state,client,scratch,'verification');
      end(scratch,client,'uncertain','The site has not confirmed this change. Check the teaching site before trying again.');
    }
  }
  async function handle(state,client,scratch,action,result) {
    const work=scratch.site;
    const control=work.controls.find(c=>c.ref===action.ref);
    if (result.error) throw new Error(result.error);
    const label=control?.label || 'the page';
    if (result.pageTurn) {
      work.opening=label;
      work.stage='paginating'; work.at=Date.now();
      let turn;
      try { turn=await inject(state.attached,sitePage,[work.origin,'turnPage',{sessionId:work.id,revision:work.revision,action}],work.doc,undefined,work.pageKey); }
      catch (err) { if (err?.name==='SchoolPause') throw err; return; } // Full navigation can detach the execution; the tab-complete event resumes.
      if (!turn.changed) return end(scratch,client,'blocked','The teaching site did not show a new page. Check its pagination controls.');
      work.turnURL=turn.url;
      await observe(state,client,scratch);
      return;
    }
    if (result.navigate) {
      const url=new URL(result.navigate);
      if (blockedSchoolURL(url.href)) return blockNavigation(state.attached);
      if (url.origin!==work.origin) throw new Error('This link leaves the attached site.');
      await requireTarget?.(state,client);
      work.opening=action.kind==='fill' || action.kind==='select' ? 'Search results' : label;
      work.stage='navigating'; work.target=url.href; work.at=Date.now();
      await api.tabs.update(state.attached.tabId,{url:url.href,active:true});
      return;
    }
    if (result.choose || result.preview) {
      if (!work.policy.write) return end(scratch,client,'blocked',work.policy.reason);
      if (result.choose && (result.namedRecipient || result.classChoice)) {
        const index=result.classChoice ? classRecipientIndex(work.teacherRequest,client.name,result.options) :
          namedRecipientIndex(work.teacherRequest,result.options);
        if (index>=0) {
          const selected=await inject(state.attached,sitePage,[work.origin,'choose',{sessionId:work.id,revision:work.revision,
            action,index,expectedLabel:result.options[index]}],work.doc,undefined,work.pageKey);
          await handle(state,client,scratch,action,selected);
          return;
        }
      }
      work.stage=result.choose ? 'private' : 'review';
      work.nonce=crypto.randomUUID(); work.action=action;
      work.preview={label:result.label,fields:result.fields || [],options:result.options || [],material:result.material || '',
        baseline:result.baseline || [],expected:result.expected || [],fromURL:result.fromURL,assignment:result.assignment};
      work.reviewAt=Date.now();
      progress(client,work,'siteWaiting');
      scratch.info=result.choose ? 'Choose the intended recipient or class here. Its name stays in Chrome.' : 'Review the exact change before sending it to this site.';
      return;
    }
    if (result.staged) rememberStep(work,label==='Choose recipient or class privately' ? 'Chose the recipient in Chrome' : 'Prepared “'+label+'”');
    else if (result.changed) rememberStep(work,action.kind==='scroll' ? label : 'Opened “'+label+'”');
    await observe(state,client,scratch);
  }
  // A step on the real page: a link is followed by address, anything else is pressed, typed or chosen in the
  // page. Either can replace the page, so the tab's own events (or a short wait) decide when to look again.
  async function openStep(state,client,scratch,a,control) {
    const work=scratch.site, mark=Date.now();
    work.stage='paginating'; work.at=mark; work.actedAt=mark; work.actedStamp=work.stamp;
    const caption=a.kind==='fill' ? 'Searched for “'+String(a.value || '').slice(0,60)+'”' : a.kind==='scroll' ? control.label :
      a.kind==='select' ? 'Chose from “'+control.label+'”' : 'Pressed “'+control.label+'”';
    let result;
    try {
      result=await inject(state.attached,openPage,[work.origin,'act',{sessionId:work.id,revision:work.revision,action:a,closedHosts:CLOSED_HOSTS}],work.doc);
    } catch (err) {
      if (err?.name==='SchoolPause') throw err;
      rememberStep(work,caption); work.moved=true;
      schedule(1500,()=>settled(state,client,scratch,mark));
      return;
    }
    if (result.back) {
      work.moved=true; work.opening='the previous page'; work.stage='navigating'; work.at=Date.now();
      const at=work.at;
      await api.tabs.goBack(state.attached.tabId);
      schedule(1500,()=>settled(state,client,scratch,at));
      return;
    }
    if (result.navigate) { work.moved=true; return handle(state,client,scratch,a,result); }
    if (result.url) { work.turnURL=result.url; work.seenURL=result.url.split('#')[0]; work.moved=true; }
    if (!result.stale) rememberStep(work,caption);
    await observe(state,client,scratch);
  }
  // No page load followed a step (an in-page change, or a click that did nothing): look again now.
  async function settled(state,client,scratch,mark) {
    const work=scratch.site;
    if (!work || work.at!==mark || !['navigating','paginating'].includes(work.stage) || !valid(state,client,work)) return;
    const tab=api.tabs.get ? await api.tabs.get(state.attached.tabId).catch(()=>null) : null;
    if (tab && tab.status!=='complete') return;
    try { await observe(state,client,scratch); }
    catch (err) { if (!safetyPause(scratch,err)) await pause(state,client,scratch,'takeover'); }
  }
  // The tab moved while Lulia was planning. Within a few seconds of Lulia's own step that is the site
  // finishing what the step began, not the teacher taking over: follow it instead of pausing.
  async function ownStep(state,client,scratch,change) {
    const work=scratch.site;
    if (!work?.openView || !work.actedAt || Date.now()-work.actedAt>8000 || work.stage!=='planning') return false;
    if (change.status==='loading') { work.stage='navigating'; work.at=Date.now(); return true; }
    const base=String(change.url || '').split('#')[0];
    if (!base || base===work.seenURL) return true;
    work.seenURL=base;
    await observe(state,client,scratch);
    return true;
  }
  async function action(state,client,scratch,msg) {
    const work=scratch.site;
    if (!valid(state,client,work) || work.id!==msg.sessionId || work.revision!==msg.revision || work.stage!=='planning') return false;
    try { await requireTarget?.(state,client); await checkPage(state.attached,work.doc,work.pageKey,openViewHost(work.host)); }
    catch (err) {
      if (!safetyPause(scratch,err)) await pause(state,client,scratch,'takeover');
      return true;
    }
    const a=msg.action;
    if (!a || !kinds.includes(a.kind)) return false;
    work.steps++; work.updatedAt=Date.now();
    if (a.kind==='finish') {
      const blocked=a.outcome==='blocked';
      if (blocked && work.needsTakeover) return pause(state,client,scratch,'takeover');
      if (!blocked && prepareSource && !work.sourceReviewed &&
          /\b(?:make|create|build|prepare|generate)\b[^.!?]{0,80}\b(?:work\s?sheet|slides|presentation)\b/i.test(work.teacherRequest)) {
        try {
          await prepareSource(state.attached,scratch,work.doc,work.pageKey);
          work.stage='passage';work.detail='Review the teaching passage for your class material.';
          progress(client,work,'siteWaiting');return true;
        } catch(err) {
          if (!safetyPause(scratch,err)) await pause(state,client,scratch,'takeover');
          return true;
        }
      }
      if (!blocked) work.receiptEvidence=work.readEvidence;
      end(scratch,client,blocked?'blocked':'complete',blocked ? work.policy.reason || 'The visible site controls cannot complete this request.' :
        'Finished reviewing the teaching site.');
      return true;
    }
    const control=work.controls.find(c=>c.ref===a.ref);
    if (!control || control.enabled===false || !rolesByAction[a.kind].includes(control.kind)) return false;
    work.stage='acting';
    work.detail=control.label;
    try {
      if (a.ref.startsWith('p')) { await openStep(state,client,scratch,a,control); return true; }
      // Policy controls are enforced again at the interaction boundary in the document.
      const actor=a.ref.startsWith('g') ? agentPage : sitePage;
      // The page adapter searches with the teacher's locally checked topic.
      const action=actor===agentPage && control.kind==='search' ? {kind:a.kind,ref:a.ref} : a;
      const result=await inject(state.attached,actor,[work.origin,'act',{sessionId:work.id,revision:work.revision,action,readOnly:!work.policy.write}],work.doc,undefined,work.pageKey);
      await handle(state,client,scratch,a,result);
    } catch (err) {
      if (safetyPause(scratch,err)) return true;
      await pause(state,client,scratch,'takeover');
      scratch.info=err.message || scratch.info;
    }
    return true;
  }
  async function panel(state,client,scratch,msg) {
    if (msg.type==='workTab') {
      if (state.attached?.mode!=='resource') throw new Error('Attach an ordinary teaching site first.');
      if (scratch.site) return;
      delete scratch.siteReceipt;
      if (scratch.sitePending===client.snapshot.taskId) { scratch.siteArmed=true; await begin(state,client,scratch); return; }
      // Choosing Work on this tab is the teacher's go-ahead to look at this site.
      scratch.siteLooking=true;
      let policy, surface;
      try {
        policy=await rules(state.attached,scratch,true);
        surface=policy.read ? await inject(state.attached,sitePage,[state.attached.origin,'capabilities',{}],policy.documentId) : null;
      } finally { delete scratch.siteLooking; }
      rememberCapabilities(scratch,policy,surface?.available);
      scratch.siteArmed=true;
      scratch.info=policy.reason || '';
      return;
    }
    if (msg.type==='siteStop') {
      if (msg.sessionId && msg.sessionId!==scratch.site?.id) throw new Error('This site task changed.');
      end(scratch,client,scratch.site?.sentAt?'uncertain':'stopped','Stopped work on the attached teaching tab.'); return;
    }
    const work=scratch.site;
    if (!valid(state,client,work) || (msg.sessionId && msg.sessionId!==work.id) ||
        (msg.revision && msg.revision!==work.revision)) throw new Error('This site task changed.');
    if (['sitePause','siteTakeover'].includes(msg.type)) return pause(state,client,scratch,msg.type==='siteTakeover'?'takeover':'teacher');
    if (msg.type==='siteResume') {
      if (work.stage!=='paused') throw new Error('This task is already running.');
      if (work.reconnecting && !work.teacherRequest && !work.sentAt) throw new Error('Enter the original instruction in Lulia to resume this task.');
      await requireTarget?.(state,client);
      progress(client,work,['teacher','tab','checkpoint','step_limit'].includes(work.reason)?'siteResumed':'siteContinued',work.heldRevision || null);
      work.reconnecting=false;work.reason=''; work.detail='Checking the current page.'; work.updatedAt=Date.now();
      if (work.sentAt) {work.stage='sent'; return readback(state,client,scratch);}
      work.stage='starting'; return observe(state,client,scratch,true);
    }
    if (work.nonce!==msg.nonce) throw new Error('This site review changed.');
    if (Date.now()-work.reviewAt>300000) {
      await pause(state,client,scratch,'takeover');
      throw new Error('This site review expired. Resume with a fresh preview.');
    }
    await requireTarget?.(state,client);
    try { await checkPage(state.attached,work.doc,work.pageKey); }
    catch (err) { safetyPause(scratch,err); throw err; }
    const data={sessionId:work.id,revision:work.revision,action:work.action};
    if (msg.type==='siteChoose' && work.stage==='private') {
      if (!Number.isInteger(msg.index) || !work.preview.options[msg.index]) throw new Error('Choose an option from the teaching site.');
      const result=await inject(state.attached,sitePage,[work.origin,'choose',{...data,index:msg.index}],work.doc,undefined,work.pageKey);
      progress(client,work,'siteContinued');
      await handle(state,client,scratch,work.action,result);
    } else if (msg.type==='siteConfirm' && work.stage==='review' && msg.confirmed===true) {
      await allow(state.attached,scratch,'write');
      if (!work.policy.write || await get(work.guard)) throw new Error('This change is no longer available.');
      progress(client,work,'siteContinued');
      let committed;
      try {
        committed=await inject(state.attached,sitePage,[work.origin,'commit',data],work.doc,async ()=>{
          await put(work.guard,{at:Date.now(),sessionId:work.id,assignment:work.preview.assignment || null});
          work.stage='sent'; work.sentAt=Date.now();
        },work.pageKey);
      }
      catch (err) {
        if (safetyPause(scratch,err)) throw err;
        if (work.stage!=='sent') throw err;
        /* A successful navigation can interrupt the injected click; only the site can confirm it. */
      }
      if (committed?.unsent) {
        await put(work.guard,null);
        work.stage='starting';
        try { await checkPage(state.attached); }
        catch (err) { if (safetyPause(scratch,err)) throw err; }
        return end(scratch,client,'blocked','The reviewed form changed before submission. Review the teaching site and start a fresh request.');
      }
      if (committed?.baseline) work.preview.baseline=committed.baseline;
      rememberStep(work,'Confirmed “'+work.preview.label+'”');
      await readback(state,client,scratch);
    } else throw new Error('This site action was already used.');
  }
  return {begin,action,panel,end,readback,observe,valid,allow,pause,ownStep};
}
