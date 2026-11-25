import { attachmentFor, destinationKey, PORT_NAME, safeResource, snapshotForPanel, teacherPage } from './bridge.mjs';
import { LULIA_ORIGIN, READING_KIND, READING_VERSION, luliaOrigin, fixtureExpired } from './handoff.mjs';
import { searchResourcePage, reviewResourcePage } from './resources.mjs';
import { readReportPage } from './reportPage.mjs';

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
  async function panelState(windowId) {
    const state = await view(windowId);
    const client = dashboards.get(state.pair);
    const choices = connected(windowId).map(c => ({key:c.key, name:c.name, tabId:c.tabId}));
    const attached = state.attached;
    const scratch = local(windowId);
    return {ok:true, choices, pair:client?.key || '', snapshot:client?.snapshot || EMPTY,
      attachment: attached ? {id:attached.id, mode:attached.mode, host:attached.host, provider:attached.provider} : null,
      matches:client ? scratch.matches.map(({title}) => title) : [], filters:client ? scratch.filters || [] : [],
      query:client ? scratch.query || '' : '', info:scratch.info,
      preview:client ? scratch.preview || null : null};
  }
  async function search(windowId, state, client, query, followedSearch = false, filters = {}) {
    const scratch = local(windowId);
    scratch.matches = []; scratch.filters = []; delete scratch.preview;
    if (!client || state.attached?.mode !== 'resource') throw new Error('Attach a permitted teaching resource and choose its Lulia class first.');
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
      if (state.pair !== msg.key) transient.delete(windowId);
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
        if (!command || !post(client.port, {type:'command', text:command})) throw new Error('Reconnect Lulia to send this command.');
      } else if (msg.type === 'stop') {
        transient.delete(windowId);
        post(client.port, {type:'stop'});
      } else if (msg.type === 'search') {
        await search(windowId, state, client, msg.query, false, msg.filters || {});
      } else if (msg.type === 'choose') {
        const candidate = scratch.matches[msg.index];
        if (!candidate || candidate.title !== msg.title || new URL(candidate.url).origin !== state.attached?.origin) throw new Error('Find the resource again before opening it.');
        await navigate(windowId, state, client, candidate, scratch.query);
      } else if (msg.type === 'preview' && state.attached?.mode === 'resource') {
        const result = await inject(state.attached, reviewResourcePage, [state.attached.origin]);
        scratch.preview = {...result, nonce:crypto.randomUUID()};
        scratch.info = 'Review or edit this instructional text. Remove student names and private details before sharing.';
      } else if (msg.type === 'share' && scratch.preview && msg.nonce === scratch.preview.nonce && state.attached?.mode === 'resource') {
        const resource = safeResource({...msg.resource, host:state.attached.host}, state.attached.origin);
        if (!resource) throw new Error('Enter a resource title and instructional passage. Remove student names, email addresses and IDs.');
        await inject(state.attached, (origin) => ({error:location.origin === origin ? '' : 'Reattach the teaching tab.'}), [state.attached.origin], scratch.preview.documentId);
        if (!post(client.port, {type:'resource',resource})) throw new Error('Reconnect Lulia to share this resource.');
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
        if (state.pair !== selected.key) transient.delete(tab.windowId);
        await put(windowKey(tab.windowId), {...state,pair:selected.key});
      } else {
        transient.delete(tab.windowId);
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
              transient.delete(windowId);
            }
          }
          post(port, {type:'ready'}); return;
        }
        if (report || dashboards.get(client.key) !== client) return;
        if (msg.type === 'snapshot') {
          const next = snapshotForPanel(msg.snapshot);
          if (next.taskId !== client.snapshot.taskId && (await view(windowId)).pair === client.key) transient.delete(windowId);
          client.snapshot = next;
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
          if ((await view(windowId)).pair === client.key) transient.delete(windowId);
        }
      }).catch(() => {});
    });
  });
  api.runtime.onMessage.addListener((msg, sender, reply) => {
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
        transient.delete(windowId);
        await put(windowKey(windowId),state);
      }
    }).catch(() => {});
  });
  api.tabs.onUpdated.addListener((tabId, change, tab) => {
    if (change.status !== 'complete') return;
    void run(async () => {
      const scratch = transient.get(tab.windowId);
      const step = scratch?.nextPage;
      if (!step) return;
      const state = await view(tab.windowId);
      if (state.attached?.tabId !== tabId) return;
      delete scratch.nextPage;
      const client = dashboards.get(state.pair);
      if (step.url !== tab.url || state.attached.id !== step.attachmentId || client?.key !== step.pair ||
          client.snapshot.taskId !== step.taskId || Date.now() - step.at > 60000) return;
      if (step.search) await search(tab.windowId, state, client, step.query, true);
      else {
        const result = await inject(state.attached, reviewResourcePage, [state.attached.origin]);
        scratch.preview = {...result,nonce:crypto.randomUUID()};
        scratch.info = 'Review the passage and remove any student details before using it in Lulia.';
      }
    }).catch(() => { local(tab.windowId).info = 'The resource changed or could not be read. Attach it again to continue.'; });
  });
  api.windows.onRemoved.addListener(id => {
    transient.delete(id);
    void run(() => api.storage.session.remove(windowKey(id))).catch(() => {});
  });
}
