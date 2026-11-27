import { attachmentFor, destinationKey, PORT_NAME, safeResource, snapshotForPanel, teacherPage } from './bridge.mjs';
import { LULIA_ORIGIN, READING_KIND, READING_VERSION, luliaOrigin, fixtureExpired } from './handoff.mjs';
import { searchResourcePage, reviewResourcePage } from './resources.mjs';
import { readReportPage } from './reportPage.mjs';
import { practicePage } from './practice.mjs';
import { siteExecutor } from './siteWork.mjs';
import { agentPage } from './agentPage.mjs';
import { openPage } from './openPage.mjs';
import { openViewHost } from './openView.mjs';
import { sitePolicy } from './sitePolicy.mjs';
import { assertWorkingTarget, updateTabMarker } from './tabTarget.mjs';
import { sitePage,siteIndicator } from './sitePage.mjs';
import {optioncRuntime} from './optioncRuntime.mjs';
import { blockedSchoolURL, inspectSchoolPage, assessSchoolContent, normalizeSchoolGrade } from './schoolSafety.mjs';

const windowKey = id => 'browser.window.' + id;
const reportKey = id => 'browser.report.' + id;
const text = (v, max) => typeof v === 'string' ? v.trim().slice(0,max) : '';
function watchIdOf(value) {
  if (!value) return null;
  let page;
  try { page = new URL(value); } catch { return null; }
  if (!['https://www.youtube.com','https://m.youtube.com','https://youtube.com'].includes(page.origin) ||
      page.username || page.password || page.pathname !== '/watch') return null;
  const id = page.searchParams.get('v');
  return id && /^[\w-]{11}$/.test(id) ? id : null;
}
function sameYouTubePage(first, second) {
  return first === second || (!!watchIdOf(first) && watchIdOf(first) === watchIdOf(second));
}
const EMPTY = {messages:[], taskId:'', status:''};
const SCHOOL_BLOCK = 'Lulia can’t work with this page. Choose another teaching resource.';
const digest = async value => Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',
  new TextEncoder().encode(value))),byte=>byte.toString(16).padStart(2,'0')).join('');

class SchoolPause extends Error {
  constructor(message) { super(message); this.name='SchoolPause'; }
}

// Also used as the protected no-read operation before reusing a previous observation.
function currentPage(origin, fingerprint) {
  return {ok:location.origin===origin && globalThis.__luliaSchoolSafety?.isCurrent(fingerprint)};
}
const QUILL_ORIGIN = 'https://www.quill.org';
const QUILL_PAGES = new Map([
  ['diagnostics',{label:'My Diagnostics',path:'/teachers/progress_reports/diagnostic_reports'}],
  ['activities',{label:'Assign Activities',path:'/assign'}],
]);

// Match only a complete request to open a named page. A request for analysis,
// an assignment or a second step goes to the existing class conversation.
function quillNavigationRequest(command) {
  if (typeof command !== 'string' || command.length > 800) return null;
  const match = /^(?:quill,\s*)?(?:please\s+)?(?:open|go to|take me to)\s+(?:the\s+)?(?:quill(?:’s|'s)?\s+)?(.+?)(?:\s+(?:in|on)\s+quill)?[.!?]?$/i.exec(command.trim());
  if (!match) return null;
  const title = match[1].toLowerCase().replace(/\s+/g,' ');
  for (const [id,page] of QUILL_PAGES) if (title === page.label.toLowerCase()) return id;
  return null;
}

// Chrome can suspend the worker. Persist only tab bindings and an expiring fixture source pointer.
// Results, resource previews, task messages and raw report cells are never put into Chrome storage.
export function installBrowserBridge(api) {
  const dashboards = new Map();
  const receivers = new Map();
  const teacherSiteRequests = new Map();
  function requestTeacherSite(client,msg) {
    const id = crypto.randomUUID();
    return new Promise((resolve,reject)=>{
      const timer = setTimeout(()=>finish(null,'Reconnect Lulia and check the saved result.'),45000);
      function finish(data,error) {
        clearTimeout(timer);
        teacherSiteRequests.delete(id);
        if (error) reject(new Error(error)); else resolve(data);
      }
      teacherSiteRequests.set(id,{client,finish});
      const {type:action,operationId,pair,taskId,attachmentId,windowId,nonce,...inputs}=msg;
      if (!post(client.port,{type:'teacherSiteRequest',id,action,operationId,inputs}))
        finish(null,'Reconnect the selected class in Lulia.');
    });
  }
  const transient = new Map();
  let queue = Promise.resolve();
  function run(op) {
    const next = queue.then(op);
    queue = next.catch(() => {});
    return next;
  }
  const get = async key => (await api.storage.session.get(key))[key];
  async function put(key, value) {
    const win = key.startsWith('browser.window.') ? Number(key.slice('browser.window.'.length)) : null;
    const prior = win === null ? null : await get(key);
    // A teacher can attach an unknown site before choosing a class. Session storage
    // only needs an opaque tab binding; never retain the site's URL or hostname.
    if (key.startsWith('browser.window.') && value?.attached?.mode === 'resource' && value.attached.origin) {
      const {tabId,id,mode,origin}=value.attached;
      value={...value,attached:{tabId,id,mode,originKey:await digest(id+origin)}};
    }
    await api.storage.session.set({[key]:value});
    if (win !== null && (prior?.attached?.tabId !== value?.attached?.tabId || prior?.markGroup !== value?.markGroup))
      await updateTabMarker(api,win,prior?.attached?.tabId,value?.attached?.tabId,value?.markGroup).catch(()=>{});
  }
  const dev = () => api.runtime.getManifest().externally_connectable.matches.includes('http://localhost/*');
  async function view(windowId) {
    const state=(await get(windowKey(windowId))) || {};
    const stored=state.attached;
    if (!stored) return state;
    const tab=await api.tabs.get(stored.tabId).catch(()=>null);
    if (blockedSchoolURL(tab?.url) || blockedSchoolURL(tab?.pendingUrl)) {
      await deny(windowId,state,SCHOOL_BLOCK,true); return {...state,attached:null,schoolBlocked:true};
    }
    const live=attachmentFor(tab?.url || tab?.pendingUrl,dev());
    if (!live && tab?.status==='loading' && !tab.url && !tab.pendingUrl) {
      const last=transient.get(windowId)?.attached;
      return {...state,attached:last?.id===stored.id ? last : null};
    }
    const left=tab?.windowId!==windowId || !live || live.mode!==stored.mode ||
      (stored.originKey ? await digest(stored.id+live.origin)!==stored.originKey : live.origin!==stored.origin);
    if (left) {
      stopSource(windowId,state,true);
      await put(windowKey(windowId),{...state,attached:null});
      return {...state,attached:null};
    }
    const attached=stored.originKey ? {...live,tabId:stored.tabId,id:stored.id} : stored;
    local(windowId).attached=attached;
    return {...state,attached};
  }
  async function openFoundVideo(client, snapshot, requestId) {
    const scratch = local(client.windowId);
    const request = scratch.videoRequest;
    if (!snapshot.videoFound || !request || request.id !== requestId || request.pair !== client.key) return;
    const url = snapshot.worksheetVideo.url;
    if (request.seen.has(url) || (request.taskId && request.taskId !== snapshot.taskId)) return;
    request.seen.add(url);
    request.taskId = snapshot.taskId;
    const state = await view(client.windowId);
    if (state.pair !== client.key || state.schoolBlocked || state.attached?.id !== request.attachmentId ||
        state.attached.tabId !== request.tabId || state.attached.provider !== 'youtube') return;
    const tab = await api.tabs.get(request.tabId).catch(() => null);
    // A subsequent candidate can replace the last one shown by this search. If
    // the teacher has navigated to a different page, leave the watch link in the panel.
    if (!tab || tab.windowId !== client.windowId || !sameYouTubePage(tab.url,request.expectedUrl) ||
        (tab.pendingUrl && !sameYouTubePage(tab.pendingUrl,tab.url))) {
      delete scratch.videoRequest;
      return;
    }
    if (!sameYouTubePage(tab.url,url) && !await api.tabs.update(request.tabId,{url}).catch(() => null)) {
      delete scratch.videoRequest;
      return;
    }
    request.expectedUrl = url;
  }
  function videoNavigationRequest(client, attached, tab, previousUrl) {
    if (attached?.provider !== 'youtube' || !tab || tab.windowId !== client.windowId ||
        attachmentFor(tab.url,dev())?.origin !== attached.origin ||
        (tab.pendingUrl && !sameYouTubePage(tab.pendingUrl,tab.url)) ||
        (previousUrl && !sameYouTubePage(tab.url,previousUrl))) return null;
    return {id:crypto.randomUUID(),pair:client.key,tabId:tab.id,attachmentId:attached.id,
      expectedUrl:tab.url,seen:new Set(previousUrl ? [previousUrl] : [])};
  }
  function connected(windowId) { return [...dashboards.values()].filter(client => client.windowId === windowId); }
  // Chrome hides tab URLs until a site grants access. Connected ports and the
  // tab this extension opened let us reuse Lulia without the tabs permission.
  async function dashboardTab(tabId, windowId, origin) {
    if (!Number.isInteger(tabId)) return null;
    const tab = await api.tabs.get(tabId).catch(() => null);
    if (!tab || tab.windowId !== windowId) return null;
    const address = tab.pendingUrl || tab.url;
    if (address && !address.startsWith(origin + '/')) return null;
    return tab;
  }
  function classChoices(windowId) {
    const clients = connected(windowId);
    const unopened = new Map();
    const open = new Set(clients.map(c => destinationKey({...c,tabId:null})));
    for (const c of clients) {
      for (const [classId,name] of c.classes) {
        const key = destinationKey({...c,tabId:null,classId});
        if (!open.has(key)) unopened.set(key,{key,name,tabId:null});
      }
    }
    return [...clients.map(c => ({key:c.key,name:c.classes.get(c.classId) || c.name,tabId:c.tabId})),...unopened.values()];
  }
  function local(windowId) {
    if (!transient.has(windowId)) transient.set(windowId, {matches:[], info:''});
    return transient.get(windowId);
  }
  function post(port, packet) { try { port.postMessage(packet); return true; } catch { return false; } }
  function stopSource(windowId,state,idleEvent=false) {
    const scratch=local(windowId), client=dashboards.get(state.pair);
    const usingSource=scratch.site || scratch.sitePending || scratch.practice || scratch.nextPage ||
      scratch.preview || scratch.evidence || scratch.searchDocument || scratch.sourceCommand || scratch.sourceTask===client?.snapshot.taskId;
    if (client && (!idleEvent || usingSource)) post(client.port,{type:'sourceSafetyStop',taskId:client.snapshot.taskId,
      uncertain:!!scratch.site?.sentAt || scratch.practice?.stage==='sent'});
    if (scratch.site?.pointer) void put(scratch.site.pointer,null).catch(()=>{});
    for (const key of Object.keys(scratch)) delete scratch[key];
    scratch.matches=[];
    transient.delete(windowId);
  }
  async function deny(windowId,state,reason=SCHOOL_BLOCK,idleEvent=false) {
    stopSource(windowId,state,idleEvent);
    local(windowId).pageSafety={verdict:'block',reason};
    await put(windowKey(windowId),{...state,attached:null,schoolBlocked:true});
  }
  async function inspect(attached, documentId, readback=false) {
    const tab=await api.tabs.get(attached.tabId);
    const state=await get(windowKey(tab.windowId)) || {};
    const client=dashboards.get(state.pair), scratch=local(tab.windowId);
    if (blockedSchoolURL(tab.url) || blockedSchoolURL(tab.pendingUrl)) {
      await deny(tab.windowId,state); throw new SchoolPause(SCHOOL_BLOCK);
    }
    if (!client || state.attached?.id!==attached.id) throw new Error('Reattach this page and select the class.');
    const waitForNavigation=()=>{ throw new Error('Waiting for the teaching site to finish its response.'); };
    if (readback && (tab.status==='loading' || tab.pendingUrl && tab.pendingUrl!==tab.url)) return waitForNavigation();
    const unavailable=async ()=>{
      const reason='Lulia could not check this page. Reattach the current teaching page to try again.';
      await deny(tab.windowId,state,reason); throw new SchoolPause(reason);
    };
    if (tab.pendingUrl && tab.pendingUrl!==tab.url || attachmentFor(tab.url,dev())?.origin!==attached.origin) return unavailable();
    const target={tabId:tab.id,...(documentId && {documentIds:[documentId]})};
    const grade=client.gradeLevel;
    if (!grade) {
      const reason='Set the grade for this class in Lulia and reconnect the class to check this page.';
      stopSource(tab.windowId,state);
      local(tab.windowId).pageSafety={verdict:'block',reason};
      throw new SchoolPause(reason);
    }
    const [check]=await api.scripting.executeScript({target,func:inspectSchoolPage,args:[attached.origin,grade,true,tab.url]}).catch(()=>[]);
    const decision=check?.result;
    if (decision?.verdict==='block') {
      const current=readback && await api.tabs.get(attached.tabId).catch(()=>null);
      if (current && !blockedSchoolURL(current.url) && !blockedSchoolURL(current.pendingUrl) &&
          (current.url!==tab.url || current.status==='loading' || current.pendingUrl && current.pendingUrl!==current.url)) return waitForNavigation();
      await deny(tab.windowId,state); throw new SchoolPause(SCHOOL_BLOCK);
    }
    if (!['allow','warn'].includes(decision?.verdict) || !decision.fingerprint || !check.documentId)
      return readback ? waitForNavigation() : unavailable();
    const key=JSON.stringify([client.key,grade,attached.id,check.documentId,decision.fingerprint]);
    return {key,grade,decision,doc:check.documentId,scratch,state,tab};
  }
  function requireReview(check, decision=check.decision, edited=false) {
    const {scratch,grade}=check;
    const key=edited ? JSON.stringify([check.key,decision.fingerprint]) : check.key;
    const grant=edited ? scratch.editedGrant : scratch.pageGrant;
    if (decision.verdict==='allow' || grant===key) return;
    if (scratch.pageSafety?.key!==key) {
      scratch.pageSafety={verdict:'warn',reason:decision.reason,grade,nonce:crypto.randomUUID(),
        key,pageKey:check.key,edited};
      delete scratch.resumeSafety;
    }
    throw new SchoolPause(decision.reason);
  }
  async function inject(attached, func, args, documentId, beforeExecute, expectedPageKey) {
    if (!attached) throw new Error('Click the Lulia toolbar icon on a teaching resource first.');
    if (func===siteIndicator && args[2]===false) {
      // A single-page site can leave its allowed path without replacing the document.
      // Cleanup only removes this session's own badge and isolated-world refs.
      const tab=await api.tabs.get(attached.tabId).catch(()=>null);
      if (!tab || blockedSchoolURL(tab.url) || blockedSchoolURL(tab.pendingUrl)) return {ok:true};
      const target={tabId:attached.tabId,...(documentId && {documentIds:[documentId]})};
      await api.scripting.executeScript({target,func,args}); return {ok:true};
    }
    const current = await api.tabs.get(attached.tabId);
    if (blockedSchoolURL(current.url) || blockedSchoolURL(current.pendingUrl)) {
      await deny(current.windowId,await get(windowKey(current.windowId)) || {}); throw new SchoolPause(SCHOOL_BLOCK);
    }
    const context = attachmentFor(current.url, dev());
    if (!context || context.mode !== attached.mode || context.origin !== attached.origin) {
      throw new Error('Open a permitted teaching resource and click the Lulia toolbar icon again.');
    }
    // Looking around a public teaching site needs no page-by-page review. A blocked page is still refused by
    // the inspection below, and what goes into class material is reviewed when it is used (Brian, 2026-11-27).
    // It applies only while the teacher has Lulia working on this tab, never to taking a passage or sending a form.
    const working=local(current.windowId);
    const browsing=attached.mode==='resource' && openViewHost(attached.host) && !!(working.site || working.siteLooking) &&
      (func===openPage || func===agentPage || func===sitePolicy || func===siteIndicator ||
       (func===sitePage && ['observe','capabilities'].includes(args[1])));
    const checked=await inspect(attached,documentId,args[1]==='readback');
    if (!browsing) requireReview(checked);
    if (!browsing && expectedPageKey && checked.key!==expectedPageKey) throw new Error('This page changed. Review the current page again.');
    const target = {tabId:attached.tabId,documentIds:[checked.doc]};
    if (beforeExecute) {
      await assertWorkingTarget(api,{windowId:current.windowId,tabId:attached.tabId,origin:attached.origin,
        attachmentId:attached.id,pair:checked.state.pair});
      await beforeExecute();
    }
    // The moment-to-moment guard would trip on Lulia's own click. While browsing, only the policy reader keeps it.
    const guard=browsing && func!==sitePolicy ? [] : [checked.decision.fingerprint];
    const [result] = await api.scripting.executeScript({target,func,args:[...args,...guard]});
    if (beforeExecute && result?.result?.safetyChanged) return {unsent:true};
    if (result?.result?.safetyChanged || func===currentPage && !result?.result?.ok) {
      const changed=await inspect(attached);
      if (!browsing) requireReview(changed);
      throw new Error('The page changed during its safety check. Review it again.');
    }
    if (!result?.result || result.result.error) throw new Error(result?.result?.error || 'The resource could not be read. Reattach its tab.');
    let title='',body='';
    if ((func===sitePage || func===agentPage) && args[1]==='observe') {
      title=result.result.controls?.flatMap(c=>[c.label,...(c.options || []).map(o=>o.label)]).join(' ') || '';
      body=result.result.evidence || '';
    } else if (func===openPage && args[1]==='observe' && result.result.open) {
      title=[result.result.page.title,...result.result.page.headings].join('\n');
      body=result.result.page.text+' '+result.result.controls.map(c=>c.label).join(' ');
    } else if (func===sitePage && result.result.material) {
      title=result.result.material;
    } else if (func===reviewResourcePage) {
      title=result.result.title; body=result.result.excerpt;
    } else if (func===searchResourcePage) {
      title=result.result.matches?.filter(m=>!blockedSchoolURL(m.url)).map(m=>m.title).join(' ') || '';
      body=result.result.filters?.flatMap(f=>f.options.map(o=>o.label)).join(' ') || '';
    } else if (func===practicePage && args[1]==='review') title=result.result.practice;
    if (title || body) {
      const exact=await assessSchoolContent({title,text:body,grade:checked.grade});
      if (exact.verdict==='block') { await deny(current.windowId,checked.state); throw new SchoolPause(SCHOOL_BLOCK); }
      // Terse controls have no independent lesson context. Always enforce an actual
      // content or age concern, and let the page decision cover a lack of context.
      if (!browsing && exact.verdict==='warn' && (func===reviewResourcePage || exact.concern!=='context') &&
          !(checked.decision.verdict==='warn' && checked.decision.reason===exact.reason))
        requireReview(checked,exact,true);
    }
    return {...result.result,documentId:result.documentId,pageKey:checked.key};
  }
  function validateSelection(state, client, msg) {
    if (!client || client.key !== msg.pair || state.pair !== msg.pair) throw new Error('Choose the current Lulia class again.');
    if (msg.taskId !== client.snapshot.taskId) throw new Error('This task changed. Review the current conversation first.');
    if ((state.attached?.id || '') !== msg.attachmentId) throw new Error('The attached tab changed. Try again.');
  }
  async function navigateQuill(windowId, attached, destination) {
    const page = QUILL_PAGES.get(destination);
    if (!page || attached?.mode !== 'export' || attached.provider !== 'quill') {
      throw new Error('Choose a listed page on the attached Quill tab.');
    }
    const tab = await api.tabs.get(attached.tabId).catch(() => null);
    const live = attachmentFor(tab?.url,dev());
    if (tab?.windowId !== windowId || live?.origin !== attached.origin || live?.provider !== 'quill' ||
        (tab.pendingUrl && attachmentFor(tab.pendingUrl,dev())?.origin !== attached.origin)) {
      throw new Error('Click the Lulia toolbar icon on your Quill tab again.');
    }
    await api.tabs.update(attached.tabId,{active:true,url:QUILL_ORIGIN + page.path});
    local(windowId).info = 'Opening ' + page.label + ' in Quill.' +
      (attached.origin === QUILL_ORIGIN ? '' : ' Click the Lulia toolbar icon there to attach the new site.');
  }
  const site = siteExecutor({api,inject,post,get,put,prepareSource:async(attached,scratch,doc,pageKey)=>{
    const passage=await inject(attached,reviewResourcePage,[attached.origin],doc,undefined,pageKey);
    scratch.preview={...passage,nonce:crypto.randomUUID()};
  },requireTarget:(state,client)=>assertWorkingTarget(api,{
    windowId:client.windowId,tabId:state.attached.tabId,origin:state.attached.origin,attachmentId:state.attached.id,pair:client.key}),
  blockNavigation:async attached=>{
    const tab=await api.tabs.get(attached.tabId);
    await deny(tab.windowId,await get(windowKey(tab.windowId)) || {}); throw new SchoolPause(SCHOOL_BLOCK);
  },schedule:(ms,later)=>setTimeout(()=>void run(later).catch(()=>{}),ms),
  checkPage:async (attached,documentId,expectedKey,browsing=false) => {
    const checked=await inspect(attached,documentId);
    if (browsing) return;
    requireReview(checked);
    if (expectedKey && checked.key!==expectedKey) throw new Error('The page changed. Review the teaching site again.');
  }});
  async function preparePractice(windowId, state, client) {
    if (!client?.snapshot.taskId || state.attached?.mode !== 'resource') throw new Error('Start a Lulia task and attach a permitted assignment form.');
    await site.allow(state.attached,local(windowId),'write');
    const scope = JSON.parse(client.key);
    const guardSource = JSON.stringify([scope[0],scope[2],scope[3],client.snapshot.taskId]);
    const digest = await crypto.subtle.digest('SHA-256',new TextEncoder().encode(guardSource));
    const guard = 'browser.practice.' + Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2,'0')).join('');
    const attempted = await get(guard);
    if (attempted) {
      // A worker restart can outlive the attached document. Recover only an uncertainty notice.
      if (attempted.receiptId && attempted.host && !local(windowId).practice) {
        post(client.port,{type:'sitePractice',result:{status:'uncertain',host:attempted.host,practice:'',
          receiptId:attempted.receiptId,taskId:client.snapshot.taskId}});
      }
      throw new Error('This task already attempted an assignment. Check the teaching tool before starting another task.');
    }
    const nonce = crypto.randomUUID();
    const options = await inject(state.attached,practicePage,[state.attached.origin,'inspect',{nonce}]);
    if (!options.documentId) throw new Error('Reattach this assignment form.');
    const scratch = local(windowId);
    delete scratch.siteReceipt;
    scratch.practice = {pair:client.key,taskId:client.snapshot.taskId,attachmentId:state.attached.id,host:state.attached.host,guard,nonce,
      documentId:options.documentId,pageKey:options.pageKey,at:Date.now(),stage:'choose',students:options.students,activities:options.activities,verb:options.verb};
    scratch.info = 'Choose one student and one activity to review.';
  }
  function activePractice(state, client, step) {
    return step && state.attached?.mode === 'resource' && state.attached.id === step.attachmentId &&
      client?.key === step.pair && client.snapshot.taskId === step.taskId && Date.now() - step.at < 300000;
  }
  function reportPractice(step, status) {
    const client = dashboards.get(step.pair);
    if (client?.snapshot.taskId !== step.taskId || step.reported === status || step.reported === 'verified') return;
    if (post(client.port,{type:'sitePractice',result:{status,host:step.host,practice:status === 'verified' ? step.selection.practice : '',
      receiptId:step.receiptId,taskId:step.taskId}})) {
      step.reported = status;
      if (status === 'verified') void put(step.guard,true).catch(() => {});
    }
  }
  function discardPractice(scratch) {
    if (scratch?.practice?.stage === 'sent') reportPractice(scratch.practice,'uncertain');
    if (scratch) delete scratch.practice;
  }
  function resetWindow(windowId) {
    const scratch=transient.get(windowId);
    if (scratch?.site) site.end(scratch,dashboards.get(scratch.site.pair),scratch.site.stage==='sent' ? 'uncertain' : 'stopped',
      'The attached teaching task changed. Check the site for any change already submitted.');
    discardPractice(scratch);
    transient.delete(windowId);
  }
  async function readPractice(state, client, scratch) {
    const step = scratch.practice;
    if (!activePractice(state,client,step) || step.stage !== 'sent') return;
    let verified = false;
    try {
      const result = await inject(state.attached,practicePage,[state.attached.origin,'readback',step.selection]);
      if (result.documentId && result.documentId !== step.documentId) {
        step.responseDocument ||= result.documentId;
        verified = result.documentId === step.responseDocument && result.verified === true;
      }
    } catch (error) { if (error instanceof SchoolPause) return; }
    if (verified) {
      reportPractice(step,'verified');
      scratch.info = 'The teaching site shows the selected student and practice as ' + (step.verb === 'Suggest' ? 'suggested.' : 'assigned.');
      scratch.siteReceipt={status:'verified',detail:step.selection.practice,
        evidence:'The new assignment list matched the student and practice you reviewed.',trail:[]};
      delete scratch.practice;
    } else {
      reportPractice(step,'uncertain');
      scratch.info = 'Lulia could not verify the assignment. Check the teaching site before assigning again.';
    }
  }
  async function panelState(windowId) {
    const state = await view(windowId);
    const client = dashboards.get(state.pair);
    const choices = classChoices(windowId);
    const attached = state.attached;
    const [activeTab] = await api.tabs.query({windowId,active:true});
    const focus = {away:!!attached && activeTab?.id !== attached.tabId, activeId:activeTab?.id,
      grouped:!!state.markGroup, dashboard:connected(windowId).some(c=>c.tabId===activeTab?.id)};
    if (focus.away && activeTab?.url && !blockedSchoolURL(activeTab.url)) {
      const provider=attachmentFor(activeTab.url,dev())?.provider;
      focus.activeSite=({youtube:'YouTube',ixl:'IXL',quill:'Quill',optionc:'OptionC',classdojo:'ClassDojo'})[provider] ||
        (focus.dashboard?'Lulia':undefined);
    }
    const scratch = local(windowId);
    if (scratch.site && client?.snapshot.taskId && !site.valid(state,client,scratch.site)) site.end(scratch,client,'stopped','The site task changed. Start a new task.');
    if (scratch.site?.stage==='sent') await site.readback(state,client,scratch);
    if (['navigating','paginating'].includes(scratch.site?.stage) && Date.now()-scratch.site.at>30000) {
      await site.pause(state,client,scratch,'takeover');
    }
    const step = scratch.practice;
    const active = activePractice(state,client,step);
    if (step && !active) discardPractice(scratch);
    if (active && step.stage === 'sent' && !step.reported && Date.now() - step.sentAt > 10000) await readPractice(state,client,scratch);
    const pending = scratch.practice;
    if (scratch!==local(windowId)) return panelState(windowId);
    const practice = pending && {nonce:pending.nonce,stage:pending.stage,verb:pending.verb,reported:pending.reported,
      students:pending.students,activities:pending.activities,student:pending.selection?.student,activity:pending.selection?.practice};
    const work = client && scratch.site;
    const siteWork = work ? {stage:work.stage,sessionId:work.id,revision:work.revision,startedAt:work.startedAt,
      updatedAt:work.updatedAt,detail:work.detail,reason:work.reason,needsTakeover:work.needsTakeover,
      nonce:work.nonce,label:work.preview?.label,fields:work.preview?.fields,
      options:work.preview?.options,material:work.preview?.material,opening:work.opening,trail:work.trail} : null;
    const safety = scratch.pageSafety || (state.schoolBlocked && {verdict:'block',reason:SCHOOL_BLOCK});
    if (attached && api.action.setBadgeText) {
      const needsChoice=safety || ['paused','schoolReview','review','passage','private'].includes(work?.stage) ||
        scratch.optioncPreview && !scratch.optioncWorking || client?.snapshot.videoChoicePending;
      const badge=needsChoice?'WAIT':work || scratch.optioncWorking || client?.snapshot.working?'RUN':'ON';
      const marker=attached.id+badge;
      if (marker!==scratch.badge) {
        await api.action.setBadgeText({tabId:attached.tabId,text:badge}).catch(()=>{});
        scratch.badge=marker;
      }
    }
    if (safety) return {ok:true,choices,focus,pair:client?.key || '',snapshot:{...EMPTY,taskId:client?.snapshot.taskId || ''},
      attachment:attached ? {id:attached.id,mode:attached.mode} : null, matches:[],filters:[],info:'',
      pageSafety:{verdict:safety.verdict,reason:safety.reason,nonce:safety.nonce,grade:safety.grade}};
    let videoIsOpen = false;
    const video = client?.snapshot.worksheetVideo;
    if (video && attached?.provider === 'youtube') {
      const tab = await api.tabs.get(attached.tabId).catch(() => null);
      const id = watchIdOf(video.url);
      videoIsOpen = tab?.windowId === windowId && watchIdOf(tab.url) === id && (!tab.pendingUrl || watchIdOf(tab.pendingUrl) === id);
    }
    return {ok:true, choices, focus, videoIsOpen, pair:client?.key || '', connectingClass:state.pendingClass?.name, snapshot:client?.snapshot || EMPTY,practice,siteWork,
      pageSafety:null, optioncWorking:!!scratch.optioncWorking, optioncReview:!!scratch.optioncPreview && !scratch.optioncWorking,
      siteArmed:!!scratch.siteArmed,sitePolicy:scratch.sitePolicy,
      siteCapabilities:attached?.mode==='resource' && client ? scratch.siteCapabilities : null,
      siteReceipt:attached?.mode==='resource' && client ? scratch.siteReceipt : null,
      providerSteps:client && attached?.mode === 'export' ? scratch.providerSteps : undefined,
      attachment: attached ? {id:attached.id, mode:attached.mode, host:attached.host, provider:attached.provider} : null,
      matches:client ? scratch.matches.map(({title}) => title) : [], filters:client ? scratch.filters || [] : [],
      query:client ? scratch.query || '' : '', info:scratch.info,
      preview:client && scratch.preview ? {title:scratch.preview.title,excerpt:scratch.preview.excerpt,nonce:scratch.preview.nonce} : null};
  }
  async function search(windowId, state, client, query, followedSearch = false, filters = {}) {
    const scratch = local(windowId);
    scratch.matches = []; scratch.filters = []; delete scratch.preview;
    if (!client || state.attached?.mode !== 'resource') throw new Error('Attach a permitted teaching resource and choose its Lulia class first.');
    await site.allow(state.attached,scratch,'read');
    const result = await inject(state.attached, searchResourcePage, [state.attached.origin, query, filters]);
    scratch.matches = result.matches.filter(match=>!blockedSchoolURL(match.url));
    scratch.searchDocument = result.documentId; scratch.searchPage=result.pageKey;
    scratch.filters = result.filters || [];
    scratch.query = query;
    scratch.info = result.matches.length ? 'Choose a result to open in the attached tab.' : 'No matching resource was visible. Open the resource yourself or try another topic.';
    if (result.unique && scratch.matches.length===1) {
      const match = scratch.matches[0];
      if (match.search && followedSearch) {
        scratch.matches = [];
        scratch.info = 'The site returned no matching teaching resource. Try another topic.';
        return;
      }
      await navigate(windowId, state, client, match, query);
    }
  }
  async function navigate(windowId, state, client, match, query) {
    const scratch = local(windowId);
    if (new URL(match.url).origin !== state.attached.origin || blockedSchoolURL(match.url))
      throw new Error('This destination is unavailable. Choose another teaching resource.');
    await site.allow(state.attached,scratch,'read');
    const checked=await inject(state.attached,currentPage,[state.attached.origin],scratch.searchDocument);
    if (checked.pageKey!==scratch.searchPage) throw new Error('The page changed. Find the resource again.');
    scratch.nextPage = {attachmentId:state.attached.id, pair:client.key, taskId:client.snapshot.taskId,
      url:match.url, search:match.search, query, at:Date.now()};
    await api.tabs.update(state.attached.tabId, {url:match.url, active:true});
    scratch.matches = []; scratch.filters = []; delete scratch.preview;
    scratch.info = match.search ? 'Looking through the site’s search results…' : 'Opened ' + match.title + '. Preparing the passage for your review.';
  }
  async function receiveFixture(client) {
    const key = reportKey(client.tabId);
    const request = await get(key);
    if (!request) return;
    if (fixtureExpired(request.at, Date.now())) { await api.storage.session.remove(key); return; }
    if (request.to !== client.key || !receivers.has(client.key) || (await view(client.windowId)).pair!==client.key) return;
    await api.storage.session.remove(key);
    const attachment = request.attached;
    const tab = await api.tabs.get(attachment.tabId);
    if (attachmentFor(tab.url, dev())?.mode !== 'fixture' || !request.pageKey) return;
    const out = await inject(attachment,readReportPage,[null],request.documentId,undefined,request.pageKey);
    if (!out?.table || out.documentId !== request.documentId) return;
    const {pageKey,documentId,...reading}=out;
    post(receivers.get(client.key), {type:'reading', raw:{...reading, kind:READING_KIND, version:READING_VERSION,
      provider:attachment.provider, host:attachment.host, readAt:Date.now()}});
  }
  async function fromPanel(msg) {
    const windowId = msg.windowId;
    if (!Number.isInteger(windowId)) throw new Error('The browser window is unavailable.');
    const state = await view(windowId);
    const client = dashboards.get(state.pair);
    const scratch = local(windowId);
    if (msg.type === 'state') return panelState(windowId);
    if (['attachFocused','returnAttached','markGroup'].includes(msg.type)) {
      if ((state.attached?.id || '') !== (msg.attachmentId || '') || (client?.key || '') !== (msg.pair || ''))
        throw new Error('The tab or class changed. Review the current target.');
      if (msg.type === 'markGroup') {
        if (msg.enabled === true && !await api.permissions.contains({permissions:['tabGroups']}))
          throw new Error('Chrome needs tab group access to label the working tab.');
        await put(windowKey(windowId),{...state,markGroup:msg.enabled === true});
      } else if (msg.type === 'returnAttached' && state.attached) {
        await api.tabs.update(state.attached.tabId,{active:true});
      } else if (msg.type === 'attachFocused') {
        const [target] = await api.tabs.query({windowId,active:true});
        if (!target || target.id !== msg.activeId) throw new Error('The active tab changed. Choose it again.');
        if (!target.url) {
          const shortcuts = await api.commands.getAll();
          const shortcut = shortcuts.find(c=>c.name==='_execute_action')?.shortcut;
          throw new Error('To attach this tab, click the Lulia toolbar icon'+(shortcut ? ' or press '+shortcut : '')+'.');
        }
        if (!blockedSchoolURL(target.url) && !attachmentFor(target.url,dev()) && !connected(windowId).some(c=>c.tabId===target.id))
          throw new Error('Choose a teaching website to attach. This tab is unavailable.');
        await attach(target,state);
      }
    } else if (msg.type === 'pair') {
      if (msg.forClassTask) validateSelection(state,client,msg);
      const choice = classChoices(windowId).find(c => c.key === msg.key);
      if (!choice) throw new Error('Choose a class from the signed-in Lulia dashboard.');
      if (state.pair !== msg.key) {
        resetWindow(windowId);
        if (state.pair && state.attached) state.attached = {...state.attached,id:crypto.randomUUID()};
      }
      if (choice.tabId === null) {
        const [origin,,teacherId,classId] = JSON.parse(choice.key);
        if (state.pendingClass?.choice !== choice.key) {
          const url = origin + '/dashboard?browser=1&class=' + encodeURIComponent(classId);
          const owned = state.workspace;
          const signedIn = connected(windowId).find(c =>
            c.tabId === owned?.tabId && c.origin === origin && c.teacherId === teacherId);
          const existing = signedIn && await dashboardTab(signedIn.tabId,windowId,origin);
          const tab = existing ? await api.tabs.update(existing.id,{url}) : await api.tabs.create({windowId,active:false,url});
          const key = destinationKey({origin,teacherId,classId,tabId:tab.id});
          await put(windowKey(windowId),{...state,pair:null,workspace:{tabId:tab.id,origin},
            pendingClass:{choice:choice.key,key,tabId:tab.id,name:choice.name}});
        }
      } else await put(windowKey(windowId), {...state,pair:msg.key,pendingClass:null});
    } else if (msg.type === 'open') {
      const pending = state.pendingClass && {tabId:state.pendingClass.tabId,origin:JSON.parse(state.pendingClass.key)[0]};
      const candidates = [client, pending, ...connected(windowId), state.workspace];
      for (const candidate of candidates) {
        if (!candidate || !await dashboardTab(candidate.tabId,windowId,candidate.origin)) continue;
        if (await api.tabs.update(candidate.tabId,{active:true}).catch(() => null)) return panelState(windowId);
      }
      const {luliaOrigin:remembered} = await api.storage.local.get('luliaOrigin');
      const origin = luliaOrigin(remembered, dev()) ? remembered : LULIA_ORIGIN;
      const tab = await api.tabs.create({windowId,url:origin + '/dashboard?browser=1'});
      await put(windowKey(windowId),{...state,workspace:{tabId:tab.id,origin}});
    } else {
      validateSelection(state, client, msg);
      if (msg.type==='openQuillReport') {
        if (state.attached?.provider!=='quill' || !msg.reportId || msg.reportId!==client.snapshot.quillReportId)
          throw new Error('Reopen the saved Quill report for this class.');
        if (!await dashboardTab(client.tabId,windowId,client.origin)) throw new Error('Reconnect this class in Lulia.');
        post(client.port,{type:msg.type,reportId:msg.reportId});
        await api.tabs.update(client.tabId,{active:true});
        return panelState(windowId);
      }
      if (msg.type==='openTeachingResults' || msg.type==='openSiteResult') {
        const receipt=scratch.teachingReceipt;
        if (msg.type==='openTeachingResults' ? !receipt || receipt.provider!==msg.provider || receipt.id!==msg.operationId ||
            receipt.pair!==client.key : !msg.siteResultId || msg.siteResultId!==client.snapshot.siteResultId)
          throw new Error('Reopen the saved result for this class.');
        if (!await dashboardTab(client.tabId,windowId,client.origin)) throw new Error('Reconnect this class in Lulia.');
        post(client.port,msg.type==='openTeachingResults' ? {type:msg.type,taskId:msg.taskId,operationId:receipt.id,provider:receipt.provider} :
          {type:msg.type,taskId:msg.taskId,siteResultId:msg.siteResultId});
        await api.tabs.update(client.tabId,{active:true});
        return panelState(windowId);
      }
      if (msg.type==='optioncPage') return optioncRuntime(api,state,client,scratch,msg);
      if (['dojoSource','dojoConfirm','optioncSource','optioncNavigate','optioncAuthorize','optioncHistory','optioncReceipt','optioncStop'].includes(msg.type)) {
        const provider=msg.type.startsWith('dojo') ? 'classdojo' : 'optionc';
        if (state.schoolBlocked || state.attached?.provider !== provider || !msg.operationId)
          throw new Error('Reattach the teaching site and choose the correct class.');
        if (msg.type==='optioncAuthorize') {
          const preview=scratch.optioncPreview;
          if (!preview || preview.nonce!==msg.nonce || preview.id!==msg.operationId || preview.attachmentId!==state.attached.id ||
              preview.pair!==client.key || preview.assignmentId!==msg.assignmentId || preview.revision!==msg.revision ||
              preview.expiresAt<Date.now()) throw new Error('Review the current OptionC batch first.');
          msg={...msg,destinationKey:preview.destinationKey};
        }
        const result=await requestTeacherSite(client,msg);
        const current=await view(windowId);
        if (dashboards.get(client.key)!==client || current.pair!==client.key || current.attached?.id!==state.attached.id)
          throw new Error('The class or tab changed. Open the classroom task again.');
        if (msg.type==='optioncSource' && result.source)
          scratch.optioncSource={...result.source,operationId:msg.operationId};
        if (msg.type==='dojoConfirm' || msg.type==='optioncReceipt' ||
            (msg.type==='optioncHistory' && result.outcome==='verified'))
          scratch.teachingReceipt={id:msg.operationId,pair:client.key,provider};
        if (msg.type==='optioncAuthorize' && result.writesEnabled && result.source?.revision===msg.revision) {
          scratch.optioncSource={...result.source,operationId:msg.operationId};
          scratch.optioncPermit={taskId:msg.operationId,revision:msg.revision,assignmentId:msg.assignmentId,
            attachmentId:state.attached.id,pair:state.pair,nonce:msg.nonce,expiresAt:Date.now()+300000,source:result.source};
        }
        return {...result,ok:true};
      }
      const quillDestination = msg.type === 'command' && state.attached?.mode === 'export' && state.attached.provider === 'quill'
        ? quillNavigationRequest(msg.text) : null;
      if (msg.type==='confirmPageSafety' || msg.type==='cancelPageSafety') {
        const warning=scratch.pageSafety;
        if (warning?.verdict!=='warn' || !warning.nonce || warning.nonce!==msg.nonce) throw new Error('This review expired. Check the current page.');
        if (msg.type==='cancelPageSafety') {
          stopSource(windowId,state);
          local(windowId).info='Stopped. Choose another teaching resource when you’re ready.';
          await put(windowKey(windowId),{...state,attached:null});
          return panelState(windowId);
        }
        if (msg.confirmed!==true) throw new Error('Review this page before continuing.');
        const checked=await inspect(state.attached);
        if (checked.key!==warning.pageKey) {
          delete scratch.pageSafety; delete scratch.resumeSafety;
          requireReview(checked);
          throw new Error('This page changed. Start the action again.');
        }
        if (warning.edited) scratch.editedGrant=warning.key; else scratch.pageGrant=checked.key;
        delete scratch.pageSafety;
        const resume=scratch.resumeSafety; delete scratch.resumeSafety;
        scratch.info='Page reviewed for the selected class. You can continue.';
        if (resume) {
          try { await resume(); }
          catch (err) {
            if (err instanceof SchoolPause && scratch.pageSafety?.verdict==='warn') scratch.resumeSafety=resume;
            throw err;
          }
        }
        else if (scratch.site?.stage==='schoolReview') await site.observe(state,client,scratch);
      } else if (msg.type==='openVideoReview' && client.snapshot.videoReviewPending) {
        await api.tabs.update(client.tabId,{active:true});
        post(client.port,{type:'openVideoReview',taskId:client.snapshot.taskId});
      } else if (msg.type === 'quillNavigate' || quillDestination) {
        await navigateQuill(windowId,state.attached,quillDestination || msg.destination);
      } else if (msg.type === 'retryWorksheet' && client.snapshot.worksheetState === 'failed' && client.snapshot.worksheetVideo) {
        post(client.port,{type:'retryWorksheet',taskId:client.snapshot.taskId});
      } else if (msg.type === 'openFullResults' && client.snapshot.worksheetVideo && !state.schoolBlocked && !scratch.pageSafety) {
        await api.tabs.update(client.tabId,{active:true});
        if (!post(client.port,{type:'openTaskResult',taskId:client.snapshot.taskId})) throw new Error('Reconnect Lulia to open this result.');
      } else if (msg.type === 'retryVideoMaterial' && client.snapshot.retryVideoMaterial && !state.schoolBlocked && !scratch.pageSafety) {
        if (!post(client.port,{type:'retryVideoMaterial',taskId:client.snapshot.taskId})) throw new Error('Reconnect Lulia to retry.');
      } else if (msg.type === 'chooseVideo') {
        if (state.schoolBlocked || scratch.pageSafety || !client.snapshot.videoChoicePending ||
            msg.videoUrl !== client.snapshot.worksheetVideo?.url || !['another','worksheet','slides'].includes(msg.choice))
          throw new Error('This choice has changed. Choose the video currently shown.');
        let navigation;
        if (msg.choice === 'another' && state.attached?.provider === 'youtube') {
          const tab = await api.tabs.get(state.attached.tabId).catch(() => null);
          navigation = videoNavigationRequest(client,state.attached,tab,msg.videoUrl);
        }
        delete scratch.videoRequest;
        if (!post(client.port,{type:'chooseVideo',choice:msg.choice,videoUrl:msg.videoUrl,taskId:client.snapshot.taskId,
          ...(navigation && {videoRequestId:navigation.id})})) throw new Error('Reconnect Lulia to choose this video.');
        if (navigation) scratch.videoRequest = navigation;
        return {...await panelState(windowId),commandSent:true};
      } else if (msg.type === 'createVideoSlides' && !client.snapshot.videoChoicePending && client.snapshot.canCreateVideoSlides && !state.schoolBlocked && !scratch.pageSafety) {
        if (!post(client.port,{type:'createVideoSlides',taskId:client.snapshot.taskId})) throw new Error('Reconnect Lulia to make your slides.');
        return {...await panelState(windowId),commandSent:true};
      } else if ((msg.type === 'openWorksheet' && client.snapshot.worksheetThreadId) ||
                 (msg.type === 'openVideoSlides' && client.snapshot.videoSlidesId) ||
                 (msg.type === 'openStudentSlides' && client.snapshot.worksheetAssignmentId)) {
        if (state.workspace?.tabId === client.tabId) {
          await put(windowKey(windowId),{...state,workspace:{tabId:client.tabId,origin:client.origin}});
        }
        let path = '/create?thread=' + encodeURIComponent(client.snapshot.worksheetThreadId);
        if (msg.type === 'openVideoSlides') path = '/assignments/' + client.snapshot.videoSlidesId;
        if (msg.type === 'openStudentSlides') path = '/assignments/' + client.snapshot.worksheetAssignmentId + '?export=student-slides';
        await api.tabs.update(client.tabId,{active:true,url:client.origin + path});
      } else if (msg.type === 'command') {
        if (state.schoolBlocked || scratch.pageSafety?.verdict==='block') throw new SchoolPause(SCHOOL_BLOCK);
        if (state.attached?.mode==='resource') {
          // A command for a tab the teacher set Lulia to work on, on a public teaching site, is a request to
          // look around. Using a page as a source is still reviewed when the passage is taken.
          const first=await inspect(state.attached);
          if (!(scratch.siteArmed && openViewHost(state.attached.host))) requireReview(first);
        }
        const command = text(msg.text, 800);
        let attachedProvider = null;
        let videoRequest;
        let attachedVideoId;
        delete scratch.videoRequest;
        if (['ixl','quill','youtube'].includes(state.attached?.provider)) {
          const tab = await api.tabs.get(state.attached.tabId).catch(() => null);
          const live = attachmentFor(tab?.url,dev());
          if (live?.origin === state.attached.origin && live.provider === state.attached.provider) {
            attachedProvider = live.provider;
            if (live.provider === 'youtube' && tab.windowId === windowId && (!tab.pendingUrl || tab.pendingUrl === tab.url)) {
              attachedVideoId = watchIdOf(tab.url);
              videoRequest = videoNavigationRequest(client,state.attached,tab,
                client.snapshot.videoChoicePending && client.snapshot.worksheetVideo?.url);
            }
          }
        }
        const ordinary=state.attached?.mode==='resource';
        if (!command || !post(client.port, {type:'command', text:command,attachedProvider,
          ...(videoRequest && {videoRequestId:videoRequest.id}), ...(attachedVideoId && {attachedVideoId}),
          ...(ordinary ? {hasSiteAttachment:true,siteArmed:!!scratch.siteArmed} : {})})) throw new Error('Reconnect Lulia to send this command.');
        if (videoRequest) scratch.videoRequest = videoRequest;
        if (ordinary) scratch.sourceCommand=true;
        return {...await panelState(windowId),commandSent:true};
      } else if (['workTab','sitePause','siteResume','siteTakeover','siteStop','siteChoose','siteConfirm'].includes(msg.type)) {
        if (msg.type==='workTab' && state.attached?.mode==='resource') {
          // A blocked page stops here. On a public teaching site, looking around needs no review of each page.
          const first=await inspect(state.attached);
          if (!openViewHost(state.attached.host)) requireReview(first);
        }
        await site.panel(state,client,scratch,msg);
      } else if (msg.type === 'stop') {
        resetWindow(windowId);
        post(client.port, {type:'stop'});
      } else if (msg.type === 'search') {
        await search(windowId, state, client, msg.query, false, msg.filters || {});
      } else if (msg.type === 'preparePractice') {
        await preparePractice(windowId,state,client);
      } else if (['reviewPractice','confirmPractice','checkPractice','cancelPractice'].includes(msg.type)) {
        const step = scratch.practice;
        if (!activePractice(state,client,step) || step.nonce !== msg.nonce) throw new Error('The assignment preview expired. Review it again.');
        if (msg.type === 'cancelPractice' && step.stage !== 'sent') {
          delete scratch.practice;
          scratch.info = 'Practice preview closed.';
        } else if (msg.type === 'reviewPractice' && step.stage === 'choose' && Number.isInteger(msg.studentIndex) && Number.isInteger(msg.activityIndex)) {
          const indices = {studentIndex:msg.studentIndex,activityIndex:msg.activityIndex,nonce:step.nonce};
          const result = await inject(state.attached,practicePage,[state.attached.origin,'review',indices],step.documentId,undefined,step.pageKey);
          step.indices = indices;
          step.selection = {student:result.student,practice:result.practice,verb:result.verb};
          step.stage = 'review';
          delete step.students; delete step.activities;
          scratch.info = '';
        } else if (msg.type === 'confirmPractice' && msg.confirmed === true && step.stage === 'review') {
          await site.allow(state.attached,scratch,'write');
          if (await get(step.guard)) throw new Error('An assignment was already attempted for this task.');
          // Reserve before the write. A disconnect, lost response or service worker restart cannot replay it.
          step.receiptId = crypto.randomUUID();
          try {
            const result = await inject(state.attached,practicePage,[state.attached.origin,'submit',step.indices],step.documentId,async ()=>{
              await put(step.guard,{host:step.host,receiptId:step.receiptId});
              step.stage='sent'; step.sentAt=Date.now();
            },step.pageKey);
            if (result.unsent) {
              await put(step.guard,null); delete scratch.practice;
              await inject(state.attached,currentPage,[state.attached.origin]);
              scratch.info='The page changed before submission. Review the assignment again.';
              return panelState(windowId);
            }
            step.selection.baseline = result.baseline === true;
            step.selection.referrer = result.referrer;
            scratch.info = 'Checking the teaching site for the assignment…';
          } catch (error) {
            if (error instanceof SchoolPause) throw error;
            if (step.stage!=='sent') throw error;
            scratch.info = 'Lulia could not confirm submission. Check the site before trying again.';
            reportPractice(step,'uncertain');
          }
        } else if (msg.type === 'checkPractice' && step.stage === 'sent') {
          await readPractice(state,client,scratch);
        } else throw new Error('This assignment step was already used. Check the current preview.');
      } else if (msg.type === 'choose') {
        const candidate = scratch.matches[msg.index];
        if (!candidate || candidate.title !== msg.title || new URL(candidate.url).origin !== state.attached?.origin) throw new Error('Find the resource again before opening it.');
        await navigate(windowId, state, client, candidate, scratch.query);
      } else if (msg.type === 'preview' && state.attached?.mode === 'resource') {
        await site.allow(state.attached,scratch,'read');
        const result = await inject(state.attached, reviewResourcePage, [state.attached.origin]);
        scratch.preview = {...result, nonce:crypto.randomUUID()};
        scratch.info = 'Review or edit this instructional text. Remove student names and private details before sharing.';
      } else if (msg.type === 'share' && scratch.preview && msg.nonce === scratch.preview.nonce && state.attached?.mode === 'resource') {
        const resource = safeResource({...msg.resource, host:state.attached.host}, state.attached.origin);
        if (!resource) throw new Error('Enter a resource title and instructional passage. Remove student names, email addresses and IDs.');
        const check=await inspect(state.attached,scratch.preview.documentId);
        requireReview(check);
        if (check.key!==scratch.preview.pageKey) {
          delete scratch.preview; throw new Error('The reviewed page changed. Select the passage again.');
        }
        const edited=await assessSchoolContent({title:resource.title,text:resource.excerpt,grade:check.grade});
        if (edited.verdict==='block') { await deny(windowId,state); throw new SchoolPause(SCHOOL_BLOCK); }
        if (!['allow','warn'].includes(edited.verdict)) throw new Error('Lulia could not check this passage.');
        // The original source is already covered by its page review. Changed text gets its own decision.
        if (resource.title!==scratch.preview.title || resource.excerpt!==scratch.preview.excerpt || check.decision.verdict!=='warn')
          requireReview(check,edited,true);
        const last=await inject(state.attached,currentPage,[state.attached.origin],scratch.preview.documentId);
        if (last.pageKey!==check.key) { delete scratch.preview; throw new Error('The passage changed. Select the current passage again.'); }
        scratch.evidence={doc:scratch.preview.documentId,pageKey:check.key,text:resource.excerpt.slice(0,800)};
        const work=scratch.site;
        if (site.valid(state,client,work)) {
          if (!post(client.port,{type:'siteReviewedPassage',taskId:work.taskId,sessionId:work.id,resource}))
            throw new Error('Reconnect Lulia to share this resource.');
          work.sourceReviewed=true;
          if (work.stage==='passage') {
            post(client.port,{type:'siteContinued',taskId:work.taskId,sessionId:work.id,revision:work.revision});
            work.stage='planning';
          }
          if (work.stage==='planning') await site.observe(state,client,scratch);
        }
        else if (!post(client.port, {type:'resource',resource})) throw new Error('Reconnect Lulia to share this resource.');
        delete scratch.preview;
        scratch.info = 'Resource shared with your Lulia conversation.';
      } else if (msg.type === 'import' && state.attached?.mode === 'export') {
        if (!post(client.port,{type:'openImport',provider:state.attached.provider})) throw new Error('Reconnect your Lulia class to open the importer.');
        await api.tabs.update(client.tabId, {active:true});
      } else if (msg.type === 'openGrowthReport' && state.attached?.provider === 'ixl' &&
                 client.snapshot.growthReportId && msg.reportId === client.snapshot.growthReportId) {
        if (!post(client.port,{type:'openGrowthReport',reportId:msg.reportId})) throw new Error('Reconnect your Lulia class to open the saved report.');
        await api.tabs.update(client.tabId,{active:true});
      } else if (msg.type === 'report' && state.attached?.mode === 'fixture') {
        const source = await api.tabs.get(state.attached.tabId);
        if (attachmentFor(source.url, dev())?.mode !== 'fixture') throw new Error('Reattach the fictional fixture tab.');
        const sourceDoc = await inject(state.attached,currentPage,[state.attached.origin]);
        if (!sourceDoc?.ok || !sourceDoc.documentId) throw new Error('Reattach the fictional fixture tab.');
        await put(reportKey(client.tabId), {to:client.key, at:Date.now(), attached:state.attached, documentId:sourceDoc.documentId,pageKey:sourceDoc.pageKey});
        if (receivers.has(client.key)) await receiveFixture(client);
        else post(client.port, {type:'openReport'});
        await api.tabs.update(client.tabId, {active:true});
      } else throw new Error('This action is unavailable for the attached tab.');
    }
    return panelState(windowId);
  }

  async function attach(tab,state) {
    if (blockedSchoolURL(tab.url) || blockedSchoolURL(tab.pendingUrl)) return deny(tab.windowId,state,SCHOOL_BLOCK,true);
    const context = attachmentFor(tab.url, dev());
    const selected = connected(tab.windowId).find(c => c.tabId === tab.id);
    if (selected) {
      if (state.pair !== selected.key) {
        resetWindow(tab.windowId);
        if (state.pair && state.attached) state.attached={...state.attached,id:crypto.randomUUID()};
      }
      await put(windowKey(tab.windowId), {...state,pair:selected.key,pendingClass:null});
    } else {
      resetWindow(tab.windowId);
      const attached = context ? {...context, tabId:tab.id, id:crypto.randomUUID()} : null;
      await put(windowKey(tab.windowId), {...state,attached,schoolBlocked:false});
    }
  }
  api.action.onClicked.addListener(tab => {
    if (!Number.isInteger(tab.id) || !Number.isInteger(tab.windowId)) return;
    // Both the toolbar and the registered _execute_action shortcut grant activeTab here.
    api.sidePanel.open({windowId:tab.windowId}).catch(() => {});
    void run(async () => attach(tab,await view(tab.windowId))).catch(() => {});
  });

  api.runtime.onConnectExternal.addListener(port => {
    const sender = port.sender;
    const origin = sender?.origin;
    if (port.name !== PORT_NAME || !teacherPage(sender, dev())) {port.disconnect(); return;}
    let client;
    let report = false;
    let closed = false;
    const tabId = sender.tab.id, windowId = sender.tab.windowId;
    port.onMessage.addListener(msg => {
      // A panel request can hold the worker queue while the paired dashboard
      // calls the API. Settle only the request belonging to this registered port.
      if (msg.type==='teacherSiteReply') {
        const pending=teacherSiteRequests.get(msg.id);
        if (!closed && client && !report && pending?.client===client && dashboards.get(client.key)===client)
          pending.finish(msg.data,msg.error);
        return;
      }
      void run(async () => {
        if (closed) return;
        if (!client) {
          if (msg.type !== 'register' || !text(msg.teacherId, 100) || !text(msg.classId, 100)) return port.disconnect();
          if (msg.report!==true && msg.schoolSafety!==1) {
            post(port,{type:'scopeEnded'}); return port.disconnect();
          }
          const key = destinationKey({origin,tabId,teacherId:msg.teacherId,classId:msg.classId});
          client = {key,port,tabId,windowId,origin,teacherId:String(msg.teacherId),classId:String(msg.classId),
            name:text(msg.className,100) || 'Selected class',gradeLevel:normalizeSchoolGrade(msg.gradeLevel),classes:new Map(),snapshot:EMPTY};
          report = msg.report === true;
          if (report) {
            receivers.set(key, port);
            await receiveFixture(client);
          } else {
            // An authenticated identity/class transition can briefly overlap the old
            // React connection. Retire that destination before advertising the new one.
            for (const [priorKey, prior] of dashboards) {
              if (prior.tabId !== tabId || priorKey === key) continue;
              dashboards.delete(priorKey);
              post(prior.port,{type:'scopeEnded'});
              const receiver = receivers.get(priorKey);
              if (receiver) {
                receivers.delete(priorKey);
                post(receiver,{type:'scopeEnded'});
              }
            }
            const old=dashboards.get(key);
            if (old && old.gradeLevel!==client.gradeLevel && (await get(windowKey(windowId)))?.pair===key)
              stopSource(windowId,{pair:key});
            dashboards.set(key, client);
            await api.storage.local.set({luliaOrigin:origin});
            const state = await view(windowId);
            if (state.pendingClass?.key === key) {
              await put(windowKey(windowId),{...state,pair:key,pendingClass:null});
            } else if (state.pair && state.pair !== key && JSON.parse(state.pair)[1] === tabId) {
              await api.storage.session.remove(reportKey(tabId));
              await put(windowKey(windowId), {...state,pair:null,attached:state.attached && {...state.attached,id:crypto.randomUUID()}});
              resetWindow(windowId);
            }
          }
          post(port, {type:'ready',schoolSafety:1}); return;
        }
        if (report || dashboards.get(client.key) !== client) return;
        if (msg.type === 'classChoices' && Array.isArray(msg.classes)) {
          client.classes = new Map(msg.classes.filter(c => text(c?.id,100) && text(c?.label,160))
            .map(c => [text(c.id,100),text(c.label,160)]));
        } else if (msg.type === 'snapshot') {
          const next = snapshotForPanel(msg.snapshot);
          if (next.taskId !== client.snapshot.taskId && (await view(windowId)).pair === client.key &&
              !(local(windowId).site?.pair===client.key && local(windowId).site.taskId===next.taskId)) {
            const former=local(windowId);
            const armed=former.siteArmed && !former.site;
            const priorGrant=former.pageGrant;
            const sourceCommand=former.sourceCommand;
            const videoRequest=former.videoRequest;
            const gradeNotice=former.pageSafety?.verdict==='block' ? former.pageSafety : null;
            resetWindow(windowId);
            if (videoRequest && msg.videoRequestId === videoRequest.id && (!videoRequest.taskId || next.taskId === videoRequest.taskId))
              local(windowId).videoRequest=videoRequest;
            if (armed) local(windowId).siteArmed=true;
            if (priorGrant) local(windowId).pageGrant=priorGrant;
            if (sourceCommand) local(windowId).sourceTask=next.taskId;
            if (gradeNotice) local(windowId).pageSafety=gradeNotice;
          }
          client.snapshot = next;
          if (next.videoFound) await openFoundVideo(client,next,msg.videoRequestId);
        } else if (['beginSiteWork','resumeSiteWork','siteAction','stopSiteWork','pauseSiteWork','observeSiteAgain'].includes(msg.type)) {
          const state=await view(windowId), scratch=local(windowId);
          const current=state.pair===client.key && msg.taskId===client.snapshot.taskId;
          let ok=false;
          if (current) {
            if (msg.type==='beginSiteWork') ok=await site.begin(state,client,scratch,msg.resumeSessionId);
            else if (msg.type==='resumeSiteWork') {
              const work=scratch.site;
              if (work?.stage==='paused' && work.id===msg.sessionId && work.reconnecting && text(msg.command,4000)) {
                work.teacherRequest=text(msg.command,4000);
                await site.panel(state,client,scratch,{type:'siteResume',sessionId:work.id}); ok=true;
              }
            }
            else if (msg.type==='siteAction') ok=await site.action(state,client,scratch,msg);
            else if (['pauseSiteWork','observeSiteAgain'].includes(msg.type)) {
              const work=scratch.site;
              if (work && work.id===msg.sessionId && work.stage==='planning' && work.revision===msg.revision) {
                if (msg.type==='observeSiteAgain') await site.observe(state,client,scratch);
                else await site.pause(state,client,scratch,['takeover','step_limit'].includes(msg.reason)?msg.reason:'checkpoint');
                ok=true;
              }
            } else if (!msg.sessionId || msg.sessionId===scratch.site?.id) {
              site.end(scratch,client,scratch.site?.stage==='sent' ? 'uncertain' : 'stopped','Stopped work on this site.'); ok=true;
            }
          }
        if (msg.type!=='stopSiteWork') post(port,{type:msg.type==='beginSiteWork' ? 'siteWorkStarted' : 'siteActionAccepted',id:msg.id,ok});
        } else if (msg.type === 'showProviderSteps' || msg.type === 'clearProviderSteps') {
          const state = await view(windowId);
          let ok = false;
          if (state.pair === client.key) {
            const scratch = local(windowId);
            delete scratch.providerSteps;
            if (msg.type === 'showProviderSteps' && state.attached?.mode === 'export' &&
                state.attached.provider === msg.provider && ['ixl','quill'].includes(msg.provider) &&
                ['export','diagnostic'].includes(msg.evidenceKind) && typeof msg.practiceRef === 'string' &&
                msg.practiceRef.trim() && msg.practiceRef.length <= 160 &&
                !/[\r\n@]|\b(?:student|learner)\s*(?:name|id|number|#|:)|\b\d{3}-\d{2}-\d{4}\b/i.test(msg.practiceRef)) {
              const tab = await api.tabs.get(state.attached.tabId).catch(() => null);
              const context = attachmentFor(tab?.url,dev());
              if (context?.mode === 'export' && context.provider === msg.provider && context.origin === state.attached.origin) {
                const focused = await api.tabs.update(tab.id,{active:true}).catch(() => null);
                const current = attachmentFor(focused?.url,dev());
                if (current?.mode === 'export' && current.provider === msg.provider && current.origin === context.origin) {
                  scratch.providerSteps = {provider:msg.provider,practiceRef:msg.practiceRef.trim(),evidenceKind:msg.evidenceKind};
                  ok = true;
                }
              }
            }
          }
          if (msg.type === 'showProviderSteps') post(port,{type:'providerStepsShown',id:msg.id,ok});
        } else if (msg.type === 'preparePractice') {
          const state = await view(windowId);
          if (state.pair !== client.key || msg.taskId !== client.snapshot.taskId) return post(port,{type:'practicePrepared',id:msg.id,ok:false});
          try { await preparePractice(windowId,state,client); post(port,{type:'practicePrepared',id:msg.id,ok:true}); }
          catch (e) { local(windowId).info = e.message; post(port,{type:'practicePrepared',id:msg.id,ok:false}); }
        } else if (msg.type === 'search') {
          const state = await view(windowId);
          if (state.pair !== client.key) return post(port,{type:'searched',id:msg.id,ok:false});
          try { await search(windowId, state, client, msg.query); post(port,{type:'searched',id:msg.id,ok:true}); }
          catch (e) {
            const pending=e instanceof SchoolPause && local(windowId).pageSafety?.verdict==='warn';
            if (pending) local(windowId).resumeSafety=()=>search(windowId,state,client,msg.query);
            local(windowId).info = e.message; post(port,{type:'searched',id:msg.id,ok:pending});
          }
        }
      }).catch(() => { try { port.disconnect(); } catch {} });
    });
    port.onDisconnect.addListener(() => {
      closed = true;
      for (const pending of teacherSiteRequests.values()) if (pending.client===client)
        pending.finish(null,'The paired Lulia class disconnected. Reopen the result before retrying.');
      void run(async () => {
        if (!client) return;
        if (report && receivers.get(client.key) === port) receivers.delete(client.key);
        if (dashboards.get(client.key) === client) {
          const state=await view(windowId),scratch=local(windowId);
          if (state.pair===client.key && scratch.site?.pair===client.key) {
            await site.pause(state,client,scratch,'reconnect');
          } else if (state.pair===client.key) resetWindow(windowId);
          dashboards.delete(client.key);
        }
      }).catch(() => {});
    });
  });
  api.runtime.onMessage.addListener((msg, sender, reply) => {
    if (['sitePageStop','siteIndicatorActive'].includes(msg.type) && sender.id===api.runtime.id && sender.frameId===0 && sender.tab) {
      run(async()=>{
        const state=await view(sender.tab.windowId), scratch=local(sender.tab.windowId), client=dashboards.get(state.pair);
        if (scratch.optioncWorking===msg.sessionId && client && state.attached?.provider==='optionc' &&
            state.attached.tabId===sender.tab.id && sender.origin===state.attached.origin) {
          if (msg.type==='sitePageStop') {
            await optioncRuntime(api,state,client,scratch,{operationId:msg.sessionId,op:'stop'});
            await requestTeacherSite(client,{type:'optioncStop',operationId:msg.sessionId});
          }
          return true;
        }
        if (!site.valid(state,client,scratch.site) || scratch.site.id!==msg.sessionId || state.attached?.tabId!==sender.tab.id ||
            sender.origin!==state.attached.origin) return false;
        if (msg.type==='sitePageStop') await site.panel(state,client,scratch,{type:'siteStop'});
        return msg.type==='sitePageStop' || scratch.site?.stage!=='paused';
      }).then(reply,()=>reply(false)); return true;
    }
    if (sender.id !== api.runtime.id || sender.url !== api.runtime.getURL('sidepanel.html')) return false;
    run(async () => {
      try { return await fromPanel(msg); }
      catch (error) {
        if (!(error instanceof SchoolPause)) throw error;
        const scratch=local(msg.windowId);
        if (scratch.pageSafety?.verdict==='warn' && ['command','workTab','preview','share','search','preparePractice','reviewPractice','report'].includes(msg.type)) {
          scratch.resumeSafety=()=>fromPanel(msg);
        }
        return panelState(msg.windowId);
      }
    }).then(reply, e => reply({ok:false, error:e.message || 'Open Lulia and try again.'}));
    return true;
  });
  api.tabs.onActivated?.addListener(({windowId,tabId})=>{
    void run(async()=>{
      const scratch=transient.get(windowId);
      if (!scratch?.site || scratch.site.tab.tabId===tabId) return;
      const state=await view(windowId);
      await site.pause(state,dashboards.get(state.pair),scratch,'tab');
    }).catch(()=>{});
  });
  api.tabs.onRemoved.addListener((tabId, {windowId}) => {
    void run(async () => {
      await api.storage.session.remove(reportKey(tabId));
      const state = await get(windowKey(windowId)) || {};
      const closedWorkspace = state.workspace?.tabId === tabId;
      if (closedWorkspace) delete state.workspace;
      if (state.attached?.tabId === tabId || state.pendingClass?.tabId === tabId || (state.pair && JSON.parse(state.pair)[1] === tabId)) {
        if (state.attached?.tabId === tabId) delete state.attached;
        if (state.pendingClass?.tabId === tabId) delete state.pendingClass;
        if (state.pair && JSON.parse(state.pair)[1] === tabId) delete state.pair;
        resetWindow(windowId);
        await put(windowKey(windowId),state);
      } else if (closedWorkspace) await put(windowKey(windowId),state);
    }).catch(() => {});
  });
  api.tabs.onUpdated.addListener((tabId, change, tab) => {
    if (!change.status && !change.url) return;
    void run(async () => {
      const binding=await get(windowKey(tab.windowId));
      if (binding?.workspace?.tabId === tabId) {
        const address = change.url || tab.pendingUrl || tab.url;
        const left = address ? !address.startsWith(binding.workspace.origin + '/')
          : change.status === 'loading' && binding.workspace.loaded;
        if (left) delete binding.workspace;
        else if (change.status === 'complete') binding.workspace.loaded = true;
        await put(windowKey(tab.windowId),binding);
      }
      if (binding?.attached?.tabId!==tabId) return;
      if (blockedSchoolURL(change.url || tab.url) || blockedSchoolURL(tab.pendingUrl)) {
        await deny(tab.windowId,binding,SCHOOL_BLOCK,true); return;
      }
      const scratch = transient.get(tab.windowId);
      if (scratch && (change.status==='loading' || change.url)) {
        delete scratch.siteCapabilities;
        delete scratch.preview; delete scratch.evidence; delete scratch.searchDocument;
        scratch.matches=[]; scratch.filters=[];
        delete scratch.pageGrant; delete scratch.editedGrant; delete scratch.pageSafety; delete scratch.resumeSafety;
      }
      const step = scratch?.nextPage;
      const state = await view(tab.windowId);
      if (!step && !scratch?.providerSteps && !scratch?.practice && !scratch?.site) return;
      if (state.attached?.tabId !== tabId) return;
      const context = attachmentFor(change.url || tab.url,dev());
      if (scratch.site) {
        const work=scratch.site, client=dashboards.get(state.pair);
        if (!site.valid(state,client,work) || context?.origin!==work.origin || context?.mode!=='resource') {
          site.end(scratch,client,work.stage==='sent' ? 'uncertain' : 'stopped',work.stage==='navigating' && work.openView && work.opening
            ? 'Lulia opened “'+work.opening+'”. It is on another address of this site, so click the Lulia icon there to keep working.'
            : 'The tab left the attached teaching site.');
        } else if (change.status==='complete' && ['navigating','paginating'].includes(work.stage)) {
          try { await site.observe(state,client,scratch); }
          catch (err) {
            if (err instanceof SchoolPause) { if (scratch.site) scratch.site.stage='schoolReview'; }
            else site.end(scratch,client,'blocked','The destination could not be inspected. Reattach the teaching tab.');
          }
        } else if (change.status==='complete' && work.stage==='sent') {
          await site.readback(state,client,scratch);
        } else if (change.url && change.url===work.turnURL) {
          delete work.turnURL;
        } else if ((change.status==='loading' || change.url) && !['navigating','paginating','paused','sent'].includes(work.stage)) {
          let followed=false;
          try { followed=await site.ownStep(state,client,scratch,change); }
          catch (err) { if (err instanceof SchoolPause && scratch.site) { scratch.site.stage='schoolReview'; followed=true; } }
          if (!followed) { await site.pause(state,client,scratch,'takeover'); return; }
        }
      }
      if (scratch.providerSteps && (context?.mode !== 'export' || context.origin !== state.attached.origin)) delete scratch.providerSteps;
      if (scratch.practice) {
        const navigation = change.status === 'loading' || !!change.url;
        const leftSite = context?.mode !== 'resource' || context.origin !== state.attached.origin;
        if (leftSite || (navigation && (scratch.practice.stage !== 'sent' || scratch.practice.responseDocument))) {
          const sent = scratch.practice.stage === 'sent';
          discardPractice(scratch);
          scratch.info = sent ? 'The tab changed before Lulia could verify the assignment. Check the site.' : 'The form changed. Prepare the practice again.';
        } else if (change.status === 'complete' && scratch.practice.stage === 'sent') {
          await readPractice(state,dashboards.get(state.pair),scratch);
        }
      }
      if (change.status !== 'complete') return;
      if (!step) return;
      delete scratch.nextPage;
      const client = dashboards.get(state.pair);
      if (step.url !== tab.url || state.attached.id !== step.attachmentId || client?.key !== step.pair ||
          client.snapshot.taskId !== step.taskId || Date.now() - step.at > 60000) return;
      if (step.search) await search(tab.windowId, state, client, step.query, true);
      else {
        await site.allow(state.attached,scratch,'read');
        const result = await inject(state.attached, reviewResourcePage, [state.attached.origin]);
        scratch.preview = {...result,nonce:crypto.randomUUID()};
        scratch.info = 'Review the passage and remove any student details before using it in Lulia.';
      }
    }).catch(() => { local(tab.windowId).info = 'The resource changed or could not be read. Attach it again to continue.'; });
  });
  api.windows.onRemoved.addListener(id => {
    resetWindow(id);
    void run(async () => {
      await api.storage.session.remove(windowKey(id));
      await api.storage.session.remove('browser.tabGroup.'+id);
    }).catch(() => {});
  });
}
