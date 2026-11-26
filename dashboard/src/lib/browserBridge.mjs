// A first-party dashboard tab is the authority for a Chrome side panel. Each port is scoped
// to the current authenticated teacher/class and reconnects after the extension worker sleeps.
export function connectBrowserBridge({extensionIds, teacherId, classId, className, onCommand, onResource, onStop,
  onReady, onImport, onReport, onReading, onSitePractice}, runtime = globalThis.chrome?.runtime) {
  const ports = new Map();
  const ready = new Set();
  const retries = new Map();
  const retired = new Set();
  const searches = new Map();
  let closed = false;
  let snapshot = {messages:[],status:''};
  let sequence = 0;
  const send = (p, event) => { try { p.postMessage(event); return true; } catch { return false; } };
  function settle(key, ok) {
    const pending = searches.get(key);
    if (!pending) return;
    clearTimeout(pending.timer);
    searches.delete(key);
    pending.resolve(ok);
  }
  function connect(id) {
    if (closed) return;
    let port;
    try { port = runtime.connect(id, {name:'lulia.browser.v1'}); } catch { return; }
    ports.set(id, port);
    port.onMessage.addListener(msg => {
      if (closed || ports.get(id) !== port) return;
      if (msg.type === 'scopeEnded') {
        retired.add(id);
        ready.delete(id);
        onReady?.(ready.size > 0);
        port.disconnect();
      } else if (msg.type === 'ready') {
        ready.add(id); onReady?.(true);
        if (!onReading) send(port, {type:'snapshot',snapshot});
      } else if (msg.type === 'reading' && onReading) onReading(msg.raw);
      else if (msg.type === 'command' && !onReading && typeof msg.text === 'string') {
        onCommand?.(msg.text,{provider:['ixl','quill'].includes(msg.attachedProvider) ? msg.attachedProvider : null});
      } else if (msg.type === 'sitePractice' && !onReading) {
        const result = msg.result;
        if (result?.taskId === snapshot.taskId && ['verified','uncertain'].includes(result.status) &&
            typeof result.host === 'string' && typeof result.practice === 'string' && typeof result.receiptId === 'string') {
          const {status,host,practice,receiptId,taskId} = result;
          onSitePractice?.({status,host,practice,receiptId,taskId});
        }
      }
      else if (msg.type === 'resource' && !onReading) onResource?.(msg.resource);
      else if (msg.type === 'stop' && !onReading) onStop?.();
      else if (msg.type === 'openImport' && !onReading && onImport) onImport(msg.provider);
      else if ((msg.type === 'openReport' || msg.type === 'openImport') && !onReading) {
        if (onReport) onReport();
        else globalThis.location.assign('/dashboard?report=extension');
      } else if (['searched','practicePrepared','providerStepsShown'].includes(msg.type)) settle(id + ':' + msg.id, msg.ok === true);
    });
    port.onDisconnect.addListener(() => {
      void runtime.lastError;
      if (closed || ports.get(id) !== port) return;
      ports.delete(id);
      if (ready.delete(id)) onReady?.(ready.size > 0);
      for (const key of searches.keys()) if (key.startsWith(id + ':')) settle(key,false);
      if (retired.has(id)) return;
      retries.set(id, setTimeout(() => { retries.delete(id); connect(id); }, 5000));
    });
    send(port, {type:'register', teacherId:String(teacherId), classId:String(classId), className, report:!!onReading});
  }
  if (teacherId && classId && runtime?.connect) {
    for (const id of new Set(extensionIds || [])) if (/^[a-p]{32}$/.test(id)) connect(id);
  }
  async function requestAction(type, fields) {
    for (const id of ready) {
      const request = String(++sequence);
      const key = id + ':' + request;
      const ok = await new Promise(resolve => {
        searches.set(key, {resolve,timer:setTimeout(() => settle(key,false), 4000)});
        if (!send(ports.get(id), {type,id:request,...fields})) settle(key,false);
      });
      if (ok) return true;
    }
    return false;
  }
  return {
    publish(value) {
      snapshot = value;
      for (const id of ready) send(ports.get(id), {type:'snapshot',snapshot});
    },
    search(query) { return requestAction('search',{query}); },
    preparePractice() { return requestAction('preparePractice',{taskId:snapshot.taskId}); },
    showProviderSteps({provider,practiceRef,evidenceKind}) {
      return requestAction('showProviderSteps',{provider,practiceRef,evidenceKind});
    },
    clearProviderSteps() {
      for (const id of ready) send(ports.get(id), {type:'clearProviderSteps'});
    },
    close() {
      closed = true;
      for (const timer of retries.values()) clearTimeout(timer);
      for (const key of searches.keys()) settle(key,false);
      for (const port of ports.values()) { try { port.disconnect(); } catch {} }
      ports.clear(); ready.clear();
    },
  };
}
