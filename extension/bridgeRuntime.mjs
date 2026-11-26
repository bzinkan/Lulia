import { attachmentFor, destinationKey, PORT_NAME, safeResource, snapshotForPanel, teacherPage } from './bridge.mjs';
import { LULIA_ORIGIN, READING_KIND, READING_VERSION, luliaOrigin, fixtureExpired } from './handoff.mjs';
import { searchResourcePage, reviewResourcePage } from './resources.mjs';
import { readReportPage } from './reportPage.mjs';
import { practicePage } from './practice.mjs';
import { siteExecutor } from './siteWork.mjs';
import { siteIndicator } from './sitePage.mjs';

const windowKey = id => 'browser.window.' + id;
const reportKey = id => 'browser.report.' + id;
const text = (v, max) => typeof v === 'string' ? v.trim().slice(0,max) : '';
const EMPTY = {messages:[], taskId:'', status:''};

// Chrome can suspend the worker. Persist only tab bindings and an expiring fixture source pointer.
// Results, resource previews, task messages and raw report cells are never put into Chrome storage.
export function installBrowserBridge(api) {
  const dashboards = new Map();
  const receivers = new Map();
  const transient = new Map();
  let queue = Promise.resolve();
  function run(op) {
    const next = queue.then(op);
    queue = next.catch(() => {});
    return next;
  }
  const get = async key => (await api.storage.session.get(key))[key];
  const put = (key, value) => api.storage.session.set({[key]:value});
  const dev = () => api.runtime.getManifest().externally_connectable.matches.includes('http://localhost/*');
  async function view(windowId) { return (await get(windowKey(windowId))) || {}; }
  function connected(windowId) { return [...dashboards.values()].filter(client => client.windowId === windowId); }
  function local(windowId) {
    if (!transient.has(windowId)) transient.set(windowId, {matches:[], info:''});
    return transient.get(windowId);
  }
  function post(port, packet) { try { port.postMessage(packet); return true; } catch { return false; } }
  async function inject(attached, func, args, documentId) {
    if (!attached) throw new Error('Click the Lulia toolbar icon on a teaching resource first.');
    if (func===siteIndicator && args[2]===false) {
      // A single-page site can leave its allowed path without replacing the document.
      // Cleanup only removes this session's own badge and isolated-world refs.
      const target={tabId:attached.tabId,...(documentId && {documentIds:[documentId]})};
      await api.scripting.executeScript({target,func,args}); return {ok:true};
    }
    const current = await api.tabs.get(attached.tabId);
    const context = attachmentFor(current.url, dev());
    if (!context || context.mode !== attached.mode || context.origin !== attached.origin) {
      throw new Error('Open a permitted teaching resource and click the Lulia toolbar icon again.');
    }
    const target = {tabId:attached.tabId};
    if (documentId) target.documentIds = [documentId];
    const [result] = await api.scripting.executeScript({target, func, args});
    if (!result?.result || result.result.error) throw new Error(result?.result?.error || 'The resource could not be read. Reattach its tab.');
    return {...result.result,documentId:result.documentId};
  }
  function validateSelection(state, client, msg) {
    if (!client || client.key !== msg.pair || state.pair !== msg.pair) throw new Error('Choose the current Lulia class again.');
    if (msg.taskId !== client.snapshot.taskId) throw new Error('This task changed. Review the current conversation first.');
    if ((state.attached?.id || '') !== msg.attachmentId) throw new Error('The attached tab changed. Try again.');
  }
  const site = siteExecutor({api,inject,post,get,put});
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
    scratch.practice = {pair:client.key,taskId:client.snapshot.taskId,attachmentId:state.attached.id,host:state.attached.host,guard,nonce,
      documentId:options.documentId,at:Date.now(),stage:'choose',students:options.students,activities:options.activities,verb:options.verb};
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
    } catch { /* The original tab may have left its permitted origin. */ }
    if (verified) {
      reportPractice(step,'verified');
      scratch.info = 'The teaching site shows the selected student and practice as ' + (step.verb === 'Suggest' ? 'suggested.' : 'assigned.');
      delete scratch.practice;
    } else {
      reportPractice(step,'uncertain');
      scratch.info = 'Lulia could not verify the assignment. Check the teaching site before assigning again.';
    }
  }
  async function panelState(windowId) {
    const state = await view(windowId);
    const client = dashboards.get(state.pair);
    const choices = connected(windowId).map(c => ({key:c.key, name:c.name, tabId:c.tabId}));
    const attached = state.attached;
    const scratch = local(windowId);
    if (scratch.site && !site.valid(state,client,scratch.site)) site.end(scratch,client,'stopped','The site task expired or changed. Start a new task.');
    if (scratch.site?.stage==='sent') await site.readback(state,client,scratch);
    if (['navigating','paginating'].includes(scratch.site?.stage) && Date.now()-scratch.site.at>30000) {
      site.end(scratch,client,'blocked','The selected page did not finish loading. Open the teaching site to continue.');
    }
    const step = scratch.practice;
    const active = activePractice(state,client,step);
    if (step && !active) discardPractice(scratch);
    if (active && step.stage === 'sent' && !step.reported && Date.now() - step.sentAt > 10000) await readPractice(state,client,scratch);
    const pending = scratch.practice;
    const practice = pending && {nonce:pending.nonce,stage:pending.stage,verb:pending.verb,
      students:pending.students,activities:pending.activities,student:pending.selection?.student,activity:pending.selection?.practice};
    const work = client && scratch.site;
    const siteWork = work ? {stage:work.stage,nonce:work.nonce,label:work.preview?.label,fields:work.preview?.fields,options:work.preview?.options} : null;
    return {ok:true, choices, pair:client?.key || '', snapshot:client?.snapshot || EMPTY,practice,siteWork,
      siteArmed:!!scratch.siteArmed,sitePolicy:scratch.sitePolicy,
      providerSteps:client && attached?.mode === 'export' ? scratch.providerSteps : null,
      attachment: attached ? {id:attached.id, mode:attached.mode, host:attached.host, provider:attached.provider} : null,
      matches:client ? scratch.matches.map(({title}) => title) : [], filters:client ? scratch.filters || [] : [],
      query:client ? scratch.query || '' : '', info:scratch.info,
      preview:client ? scratch.preview || null : null};
  }
  async function search(windowId, state, client, query, followedSearch = false, filters = {}) {
    const scratch = local(windowId);
    scratch.matches = []; scratch.filters = []; delete scratch.preview;
    if (!client || state.attached?.mode !== 'resource') throw new Error('Attach a permitted teaching resource and choose its Lulia class first.');
    await site.allow(state.attached,scratch,'read');
    const result = await inject(state.attached, searchResourcePage, [state.attached.origin, query, filters]);
    scratch.matches = result.matches;
    scratch.searchDocument = result.documentId;
    scratch.filters = result.filters || [];
    scratch.query = query;
    scratch.info = result.matches.length ? 'Choose a result to open in the attached tab.' : 'No matching resource was visible. Open the resource yourself or try another topic.';
    if (result.unique) {
      const match = result.matches[0];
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
    if (new URL(match.url).origin !== state.attached.origin) throw new Error('Reattach the teaching tab.');
    await site.allow(state.attached,scratch,'read');
    await inject(state.attached, (origin) => ({error:location.origin === origin ? '' : 'Reattach the teaching tab.'}), [state.attached.origin], scratch.searchDocument);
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
    if (request.to !== client.key || !receivers.has(client.key)) return;
    await api.storage.session.remove(key);
    const attachment = request.attached;
    const tab = await api.tabs.get(attachment.tabId);
    if (attachmentFor(tab.url, dev())?.mode !== 'fixture') return;
    const [out] = await api.scripting.executeScript({target:{tabId:tab.id,documentIds:[request.documentId]}, func:readReportPage});
    if (!out?.result?.table || out.documentId !== request.documentId) return;
    post(receivers.get(client.key), {type:'reading', raw:{...out.result, kind:READING_KIND, version:READING_VERSION,
      provider:attachment.provider, host:attachment.host, readAt:Date.now()}});
  }
  async function fromPanel(msg) {
    const windowId = msg.windowId;
    if (!Number.isInteger(windowId)) throw new Error('The browser window is unavailable.');
    const state = await view(windowId);
    const client = dashboards.get(state.pair);
    const scratch = local(windowId);
    if (msg.type === 'state') return panelState(windowId);
    if (msg.type === 'pair') {
      if (!connected(windowId).some(c => c.key === msg.key)) throw new Error('That Lulia class is no longer open.');
      if (state.pair !== msg.key) resetWindow(windowId);
      await put(windowKey(windowId), {...state,pair:msg.key});
    } else if (msg.type === 'open') {
      if (client) await api.tabs.update(client.tabId, {active:true});
      else {
        const {luliaOrigin:remembered} = await api.storage.local.get('luliaOrigin');
        const origin = luliaOrigin(remembered, dev()) ? remembered : LULIA_ORIGIN;
        await api.tabs.create({windowId, url:origin + '/dashboard?browser=1'});
      }
    } else {
      validateSelection(state, client, msg);
      if (msg.type === 'command') {
        const command = text(msg.text, 800);
        let attachedProvider = null;
        if (['ixl','quill'].includes(state.attached?.provider)) {
          const tab = await api.tabs.get(state.attached.tabId).catch(() => null);
          const live = attachmentFor(tab?.url,dev());
          if (live?.origin === state.attached.origin && live.provider === state.attached.provider) attachedProvider = live.provider;
        }
        const ordinary=state.attached?.mode==='resource';
        if (!command || !post(client.port, {type:'command', text:command,attachedProvider,
          ...(ordinary ? {hasSiteAttachment:true,siteArmed:!!scratch.siteArmed} : {})})) throw new Error('Reconnect Lulia to send this command.');
      } else if (['workTab','siteStop','siteChoose','siteConfirm'].includes(msg.type)) {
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
          const result = await inject(state.attached,practicePage,[state.attached.origin,'review',indices],step.documentId);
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
          await put(step.guard,{host:step.host,receiptId:step.receiptId});
          step.stage = 'sent'; step.sentAt = Date.now();
          try {
            const result = await inject(state.attached,practicePage,[state.attached.origin,'submit',step.indices],step.documentId);
            step.selection.baseline = result.baseline === true;
            step.selection.referrer = result.referrer;
            scratch.info = 'Checking the teaching site for the assignment…';
          } catch {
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
        await inject(state.attached, (origin) => ({error:location.origin === origin ? '' : 'Reattach the teaching tab.'}), [state.attached.origin], scratch.preview.documentId);
        scratch.evidence={doc:scratch.preview.documentId,text:resource.excerpt.slice(0,800)};
        if (scratch.site?.stage==='planning') await site.observe(state,client,scratch);
        else if (!post(client.port, {type:'resource',resource})) throw new Error('Reconnect Lulia to share this resource.');
        delete scratch.preview;
        scratch.info = 'Resource shared with your Lulia conversation.';
      } else if (msg.type === 'import' && state.attached?.mode === 'export') {
        post(client.port, {type:'openImport',provider:state.attached.provider});
        await api.tabs.update(client.tabId, {active:true});
      } else if (msg.type === 'report' && state.attached?.mode === 'fixture') {
        const source = await api.tabs.get(state.attached.tabId);
        if (attachmentFor(source.url, dev())?.mode !== 'fixture') throw new Error('Reattach the fictional fixture tab.');
        const [sourceDoc] = await api.scripting.executeScript({target:{tabId:source.id},func:() => location.href});
        if (sourceDoc?.result !== source.url || !sourceDoc.documentId) throw new Error('Reattach the fictional fixture tab.');
        await put(reportKey(client.tabId), {to:client.key, at:Date.now(), attached:state.attached, documentId:sourceDoc.documentId});
        if (receivers.has(client.key)) await receiveFixture(client);
        else post(client.port, {type:'openReport'});
        await api.tabs.update(client.tabId, {active:true});
      } else throw new Error('This action is unavailable for the attached tab.');
    }
    return panelState(windowId);
  }

  api.action.onClicked.addListener(tab => {
    if (!Number.isInteger(tab.id) || !Number.isInteger(tab.windowId)) return;
    // sidePanel.open requires the toolbar user gesture; invoke before any await.
    api.sidePanel.open({windowId:tab.windowId}).catch(() => {});
    void run(async () => {
      const state = await view(tab.windowId);
      const context = attachmentFor(tab.url, dev());
      const isDashboard = connected(tab.windowId).some(c => c.tabId === tab.id);
      if (isDashboard) {
        const selected = connected(tab.windowId).find(c => c.tabId === tab.id);
        if (state.pair !== selected.key) resetWindow(tab.windowId);
        await put(windowKey(tab.windowId), {...state,pair:selected.key});
      } else {
        resetWindow(tab.windowId);
        const attached = context ? {...context, tabId:tab.id, id:crypto.randomUUID()} : null;
        await put(windowKey(tab.windowId), {...state,attached});
      }
    }).catch(() => {});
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
      void run(async () => {
        if (closed) return;
        if (!client) {
          if (msg.type !== 'register' || !text(msg.teacherId, 100) || !text(msg.classId, 100)) return port.disconnect();
          const key = destinationKey({origin,tabId,teacherId:msg.teacherId,classId:msg.classId});
          client = {key,port,tabId,windowId,origin,name:text(msg.className,100) || 'Selected class', snapshot:EMPTY};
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
            dashboards.set(key, client);
            await api.storage.local.set({luliaOrigin:origin});
            const state = await view(windowId);
            if (state.pair && state.pair !== key && JSON.parse(state.pair)[1] === tabId) {
              await api.storage.session.remove(reportKey(tabId));
              await put(windowKey(windowId), {...state,pair:null});
              resetWindow(windowId);
            }
          }
          post(port, {type:'ready'}); return;
        }
        if (report || dashboards.get(client.key) !== client) return;
        if (msg.type === 'snapshot') {
          const next = snapshotForPanel(msg.snapshot);
          if (next.taskId !== client.snapshot.taskId && (await view(windowId)).pair === client.key) {
            const armed=local(windowId).siteArmed && !local(windowId).site;
            resetWindow(windowId);
            if (armed) local(windowId).siteArmed=true;
          }
          client.snapshot = next;
        } else if (['beginSiteWork','siteAction','stopSiteWork'].includes(msg.type)) {
          const state=await view(windowId), scratch=local(windowId);
          const current=state.pair===client.key && msg.taskId===client.snapshot.taskId;
          let ok=false;
          if (current) {
            if (msg.type==='beginSiteWork') ok=await site.begin(state,client,scratch);
            else if (msg.type==='siteAction') ok=await site.action(state,client,scratch,msg);
            else if (!msg.sessionId || msg.sessionId===scratch.site?.id) {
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
          catch (e) { local(windowId).info = e.message; post(port,{type:'searched',id:msg.id,ok:false}); }
        }
      }).catch(() => { try { port.disconnect(); } catch {} });
    });
    port.onDisconnect.addListener(() => {
      closed = true;
      void run(async () => {
        if (!client) return;
        if (report && receivers.get(client.key) === port) receivers.delete(client.key);
        if (dashboards.get(client.key) === client) {
          dashboards.delete(client.key);
          if ((await view(windowId)).pair === client.key) resetWindow(windowId);
        }
      }).catch(() => {});
    });
  });
  api.runtime.onMessage.addListener((msg, sender, reply) => {
    if (['sitePageStop','siteIndicatorActive'].includes(msg.type) && sender.id===api.runtime.id && sender.frameId===0 && sender.tab) {
      run(async()=>{
        const state=await view(sender.tab.windowId), scratch=local(sender.tab.windowId), client=dashboards.get(state.pair);
        if (!site.valid(state,client,scratch.site) || scratch.site.id!==msg.sessionId || state.attached?.tabId!==sender.tab.id ||
            sender.origin!==state.attached.origin) return false;
        if (msg.type==='sitePageStop') await site.panel(state,client,scratch,{type:'siteStop'});
        return true;
      }).then(reply,()=>reply(false)); return true;
    }
    if (sender.id !== api.runtime.id || sender.url !== api.runtime.getURL('sidepanel.html')) return false;
    run(() => fromPanel(msg)).then(reply, e => reply({ok:false, error:e.message || 'Open Lulia and try again.'}));
    return true;
  });
  api.tabs.onRemoved.addListener((tabId, {windowId}) => {
    void run(async () => {
      await api.storage.session.remove(reportKey(tabId));
      const state = await view(windowId);
      if (state.attached?.tabId === tabId || (state.pair && JSON.parse(state.pair)[1] === tabId)) {
        if (state.attached?.tabId === tabId) delete state.attached;
        if (state.pair && JSON.parse(state.pair)[1] === tabId) delete state.pair;
        resetWindow(windowId);
        await put(windowKey(windowId),state);
      }
    }).catch(() => {});
  });
  api.tabs.onUpdated.addListener((tabId, change, tab) => {
    if (!change.status && !change.url) return;
    void run(async () => {
      const scratch = transient.get(tab.windowId);
      const step = scratch?.nextPage;
      if (!step && !scratch?.providerSteps && !scratch?.practice && !scratch?.site) return;
      const state = await view(tab.windowId);
      if (state.attached?.tabId !== tabId) return;
      const context = attachmentFor(change.url || tab.url,dev());
      if (scratch.site) {
        const work=scratch.site, client=dashboards.get(state.pair);
        if (!site.valid(state,client,work) || context?.origin!==work.origin || context?.mode!=='resource') {
          site.end(scratch,client,work.stage==='sent' ? 'uncertain' : 'stopped','The tab left the attached teaching site.');
        } else if (change.status==='complete' && ['navigating','paginating'].includes(work.stage)) {
          try { await site.observe(state,client,scratch); }
          catch { site.end(scratch,client,'blocked','The destination could not be inspected. Reattach the teaching tab.'); }
        } else if (change.status==='complete' && work.stage==='sent') {
          await site.readback(state,client,scratch);
        } else if (change.url && change.url===work.turnURL) {
          delete work.turnURL;
        } else if ((change.status==='loading' || change.url) && !['navigating','paginating','sent'].includes(work.stage)) {
          site.end(scratch,client,'stopped','The page changed outside this task. Start again on the current page.');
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
    void run(() => api.storage.session.remove(windowKey(id))).catch(() => {});
  });
}
