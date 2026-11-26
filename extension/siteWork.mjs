import {sitePage,siteIndicator} from './sitePage.mjs';
import {sitePolicy} from './sitePolicy.mjs';
import {blockedSchoolURL} from './schoolSafety.mjs';

const kinds = ['open','click','fill','select','finish'];
const rolesByAction={open:['link'],click:['button'],fill:['text','search'],select:['choice','select']};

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

export function siteExecutor({api,inject,post,get,put,checkPage,blockNavigation}) {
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
      Date.now()>=work.startedAt && Date.now()-work.startedAt<600000;
  }
  function end(scratch,client,status,detail) {
    const work=scratch.site;
    if (work?.stage==='sent' && ['uncertain','stopped'].includes(status)) {
      status='uncertain'; detail='The change was sent and its outcome is unconfirmed. Check the teaching site before trying again.';
    }
    if (work) void inject(work.tab,siteIndicator,[work.origin,work.id,false],work.doc).catch(()=>{});
    if (work && client?.key===work.pair && client.snapshot.taskId===work.taskId) {
      scratch.siteReceipt={status,detail,evidence:work.receiptEvidence || '',trail:work.trail};
      emit(client,work,status,detail);
    }
    delete scratch.site; delete scratch.sitePending; scratch.siteArmed=false; scratch.info=detail;
  }
  async function rules(attached,scratch,first=false) {
    let fresh=await inject(attached,sitePolicy,[attached.origin,true]);
    const linksKey=JSON.stringify(fresh.policyLinks || []);
    if (fresh.policyLinks?.length && (first || linksKey!==scratch.checkedPolicy)) {
      const permitted=fresh.policyLinks.length<=2 && fresh.policyLinks.every(value=>{
        const u=new URL(value);
        return u.origin===attached.origin && !u.username && !u.password && !u.search && !u.hash && !blockedSchoolURL(u.href) &&
          /\/(?:terms(?:[-_](?:of[-_](?:use|service)|and[-_]conditions))?|(?:automation|site|acceptable[-_]use)(?:[-_]policy)?)(?:\.html?)?\/?$/i.test(u.pathname);
      });
      if (permitted) fresh=await inject(attached,sitePolicy,[attached.origin,fresh.policyLinks],fresh.documentId);
      else fresh={...fresh,read:false,write:false,reason:'Lulia could not check the linked site policy. Use the teaching site directly.',source:''};
    }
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
  async function observe(state,client,scratch,first=false) {
    const work=scratch.site;
    if (!valid(state,client,work)) return;
    const policy=await rules(state.attached,scratch,first);
    work.policy=policy;
    rememberCapabilities(scratch,policy);
    if (!work.policy.read) return end(scratch,client,'blocked',work.policy.reason);
    const revision=crypto.randomUUID();
    await inject(state.attached,siteIndicator,[work.origin,work.id,true],policy.documentId);
    const observed=await inject(state.attached,sitePage,[work.origin,'observe',{sessionId:work.id,revision}],policy.documentId);
    work.revision=revision; work.doc=observed.documentId; work.pageKey=observed.pageKey; work.stage='planning';
    if (!work.doc) throw new Error('Reattach the teaching tab to continue.');
    const controls=observed.controls.filter(c=>work.policy.write || observed.readOnlyRefs?.includes(c.ref));
    work.controls=controls;
    const observation={host:work.host,revision,controls,capabilities:kinds.filter(k=>
      k==='finish' || controls.some(c=>rolesByAction[k].includes(c.kind)))};
    const evidence=scratch.evidence?.doc===work.doc && scratch.evidence.pageKey===work.pageKey ? scratch.evidence.text : observed.evidence;
    if (evidence) observation.evidence=evidence.slice(0,800);
    await checkPage(state.attached,work.doc,work.pageKey);
    rememberCapabilities(scratch,policy,observed.available);
    if (work.opening) { rememberStep(work,'Opened “'+work.opening+'”'); delete work.opening; }
    // Keep the evidence from this observation in the local receipt only.
    const excerpt=observation.evidence?.replace(/\s+/g,' ').trim() || '';
    const source=scratch.evidence?.doc===work.doc && scratch.evidence.pageKey===work.pageKey ? 'Your reviewed passage' : 'The page’s learning objective';
    work.readEvidence=excerpt ? source+' read “'+(excerpt.length>160 ? excerpt.slice(0,159).trimEnd()+'…' : excerpt)+'”.' : '';
    post(client.port,{type:'siteObservation',taskId:work.taskId,sessionId:work.id,observation});
    scratch.info=work.policy.reason || 'Lulia is working with the visible teaching controls.';
  }
  async function begin(state,client,scratch) {
    if (!client?.snapshot.taskId || state.attached?.mode!=='resource') return false;
    if (scratch.site && valid(state,client,scratch.site)) return true;
    scratch.sitePending=client.snapshot.taskId;
    if (!scratch.siteArmed) {
      scratch.info='Choose Work on this tab to let Lulia use its visible controls.';
      return true;
    }
    const scope=JSON.parse(client.key);
    const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify([scope[0],scope[2],scope[3],client.snapshot.taskId])));
    const guard='browser.site.'+Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,'0')).join('');
    const work={id:crypto.randomUUID(),pair:client.key,taskId:client.snapshot.taskId,attachment:state.attached.id,origin:state.attached.origin,
      teacherRequest:client.snapshot.messages?.findLast(m=>m.role==='user')?.text || '',
      host:state.attached.host,tab:state.attached,steps:0,trail:[],stage:'starting',policy:{read:true,write:true},guard,at:Date.now(),startedAt:Date.now()};
    scratch.site=work; delete scratch.sitePending; delete scratch.siteReceipt;
    try {
      await checkPage(state.attached);
      if (await get(guard)) { end(scratch,client,'uncertain','A write was already attempted for this task. Check the site before starting another.'); return true; }
      await observe(state,client,scratch,true);
    }
    catch (err) { if (!safetyPause(scratch,err)) end(scratch,client,'blocked','The teaching tab could not be inspected. Reattach it to continue.'); }
    return true;
  }
  async function readback(state,client,scratch) {
    const work=scratch.site;
    if (!valid(state,client,work) || work.stage!=='sent') return;
    let result;
    try { result=await inject(state.attached,sitePage,[work.origin,'readback',{...work.preview,sessionId:work.id}]); }
    catch (err) { if (safetyPause(scratch,err)) return; }
    if (result?.verified) {
      const {material,expected}=work.preview;
      const detail=material && expected.length===1 ? 'The teaching site confirmed it '+expected[0]+' “'+material+'”.' :
        'The teaching site confirmed the reviewed change.';
      work.receiptEvidence=result.signal && expected.includes(result.signal)
        ? 'A new site notice included “'+result.signal+'” after submission.'
        : 'A new site confirmation matched the change you approved.';
      return end(scratch,client,'verified',detail);
    }
    if (Date.now()-work.sentAt>8000) end(scratch,client,'uncertain','The site has not confirmed this change. Check the teaching site before trying again.');
  }
  async function handle(state,client,scratch,action,result) {
    const work=scratch.site;
    const control=work.controls.find(c=>c.ref===action.ref);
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
      work.opening=action.kind==='fill' || action.kind==='select' ? 'Search results' : label;
      work.stage='navigating'; work.target=url.href; work.at=Date.now();
      await api.tabs.update(state.attached.tabId,{url:url.href,active:true});
      return;
    }
    if (result.choose || result.preview) {
      if (!work.policy.write) return end(scratch,client,'blocked',work.policy.reason);
      if (result.choose && result.namedRecipient) {
        const index=namedRecipientIndex(work.teacherRequest,result.options);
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
        baseline:result.baseline || [],expected:result.expected || [],fromURL:result.fromURL};
      scratch.info=result.choose ? 'Choose the intended recipient or class here. Its name stays in Chrome.' : 'Review the exact change before sending it to this site.';
      return;
    }
    if (result.staged) rememberStep(work,label==='Choose recipient or class privately' ? 'Chose the recipient in Chrome' : 'Prepared “'+label+'”');
    else if (result.changed) rememberStep(work,'Opened “'+label+'”');
    await observe(state,client,scratch);
  }
  async function action(state,client,scratch,msg) {
    const work=scratch.site;
    if (!valid(state,client,work) || work.id!==msg.sessionId || work.revision!==msg.revision || work.stage!=='planning') return false;
    try { await checkPage(state.attached,work.doc,work.pageKey); }
    catch (err) {
      if (!safetyPause(scratch,err)) end(scratch,client,'stopped','The page changed. Start again on the current page.');
      return true;
    }
    const a=msg.action;
    if (!a || !kinds.includes(a.kind) || ++work.steps>24 || Date.now()-work.at>600000) {
      end(scratch,client,'blocked','The site task reached its limit. Review the site and start another task.'); return false;
    }
    if (a.kind==='finish') {
      const blocked=a.outcome==='blocked';
      if (!blocked) work.receiptEvidence=work.readEvidence;
      end(scratch,client,blocked?'blocked':'complete',blocked ? work.policy.reason || 'The visible site controls cannot complete this request.' :
        'Finished reviewing the teaching site.');
      return true;
    }
    if (!work.controls.some(c=>c.ref===a.ref)) return false;
    work.stage='acting';
    try {
      // Policy controls are enforced again at the interaction boundary in the document.
      const result=await inject(state.attached,sitePage,[work.origin,'act',{sessionId:work.id,revision:work.revision,action:a,readOnly:!work.policy.write}],work.doc,undefined,work.pageKey);
      await handle(state,client,scratch,a,result);
    } catch (err) {
      if (safetyPause(scratch,err)) return true;
      end(scratch,client,'blocked',work.policy.reason || 'The visible control changed or could not complete this action. Review the site.');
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
      const policy=await rules(state.attached,scratch,true);
      const surface=policy.read ? await inject(state.attached,sitePage,[state.attached.origin,'capabilities',{}],policy.documentId) : null;
      rememberCapabilities(scratch,policy,surface?.available);
      scratch.siteArmed=true;
      scratch.info=policy.reason || '';
      return;
    }
    if (msg.type==='siteStop') { end(scratch,client,scratch.site?.stage==='sent'?'uncertain':'stopped','Stopped work on the attached teaching tab.'); return; }
    const work=scratch.site;
    if (!valid(state,client,work) || work.nonce!==msg.nonce) throw new Error('This site review changed.');
    try { await checkPage(state.attached,work.doc,work.pageKey); }
    catch (err) { safetyPause(scratch,err); throw err; }
    const data={sessionId:work.id,revision:work.revision,action:work.action};
    if (msg.type==='siteChoose' && work.stage==='private') {
      if (!Number.isInteger(msg.index) || !work.preview.options[msg.index]) throw new Error('Choose an option from the teaching site.');
      const result=await inject(state.attached,sitePage,[work.origin,'choose',{...data,index:msg.index}],work.doc,undefined,work.pageKey);
      await handle(state,client,scratch,work.action,result);
    } else if (msg.type==='siteConfirm' && work.stage==='review' && msg.confirmed===true) {
      await allow(state.attached,scratch,'write');
      if (!work.policy.write || await get(work.guard)) throw new Error('This change is no longer available.');
      let committed;
      try {
        committed=await inject(state.attached,sitePage,[work.origin,'commit',data],work.doc,async ()=>{
          await put(work.guard,{at:Date.now()});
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
  return {begin,action,panel,end,readback,observe,valid,allow};
}
