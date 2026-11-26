// One teacher command owns one extension session. Retrying a lost save never replays a page action.
export function createSiteWork({base,api,bridge,update,finished,pending}) {
  let active = null;
  function clear(notifyExtension = true) {
    if (notifyExtension && active && !active.receipt) bridge()?.stopSiteWork(active.taskId,active.sessionId);
    active = null;
  }
  function live(packet) {
    return active && active.taskId === packet?.taskId && packet.sessionId &&
      (!active.sessionId || active.sessionId === packet.sessionId);
  }
  function pause(run, message) {
    if (active !== run || run.receipt) return;
    run.paused = true;
    bridge()?.stopSiteWork(run.taskId,run.sessionId);
    update({phase:'site_paused',status:message});
  }
  async function begin(taskId,message) {
    clear();
    const run = {taskId,message,sessionId:null,host:'',seen:new Set(),history:[],paused:false,last:null,receipt:null};
    active = run;
    update({phase:'work_on_site',status:'Waiting for the teaching tab in Chrome.'});
    const ok = await bridge()?.beginSiteWork(taskId);
    if (active === run && !run.sessionId && !ok) {
      update({phase:'site_attach',status:'Click Lulia on the teaching tab, choose this class, then continue here.'});
    }
  }
  async function observe(packet) {
    if (!live(packet) || active.paused || active.receipt) return;
    const run = active;
    const o = packet.observation;
    if (!o || !o.host || o.revision == null || !Array.isArray(o.controls)) return;
    if (run.host && o.host !== run.host) return pause(run,'The tab moved to another site. Start a new task there.');
    if (run.seen.has(o.revision)) return;
    if (run.seen.size >= 24) return pause(run,'Lulia reached 24 steps on this task. Review the tab before continuing.');
    run.seen.add(o.revision);
    run.latest = o.revision;
    run.host = o.host;
    run.sessionId = packet.sessionId;
    if (run.last && run.last.kind !== 'finish') {
      run.history.push({kind:run.last.kind,label:run.last.label,outcome:'observed'});
      run.history = run.history.slice(-12);
      run.last = null;
    }
    update({phase:'work_on_site',status:'Working on ' + o.host + ' · step ' + run.seen.size});
    const current = () => active === run && !run.paused && !run.receipt && run.latest === o.revision;
    try {
      // Copy the transport fields explicitly. Local element bindings and private selections stay in Chrome.
      const observation = {host:o.host,revision:o.revision,controls:o.controls.map(c => ({
        ref:c.ref,kind:c.kind,label:c.label,...(c.options && {options:c.options.map(v => ({ref:v.ref,label:v.label}))}),
      })),...(o.evidence && {evidence:o.evidence}),...(o.capabilities && {capabilities:o.capabilities})};
      const decision = await api(base + '/site-work/step',{message:run.message,observation,history:run.history},run.taskId);
      if (!current()) return;
      const {action} = decision;
      if (!action || !['open','click','fill','select','finish'].includes(action.kind)) throw new Error('The next site action is unavailable.');
      if (action.kind !== 'finish' && !observation.controls.some(c => c.ref === action.ref)) throw new Error('The page control changed.');
      run.last = {kind:action.kind,label:observation.controls.find(c => c.ref === action.ref)?.label,
        summary:decision.summary,recommendation:decision.recommendation,token:decision.summary_token};
      const sent = await bridge()?.siteAction({taskId:run.taskId,sessionId:run.sessionId,revision:o.revision,action});
      if (current() && !sent) pause(run,'Chrome could not confirm the next step. Check the teaching tab before starting again.');
    } catch (err) {
      if (current()) pause(run,err.message || 'The site task paused. Check the teaching tab.');
    }
  }
  async function save(run) {
    if (!run.receipt || run.saving || active !== run) return;
    run.saving = true;
    update({phase:'site_saving',status:'Saving the site result in Lulia…'});
    try {
      const saved = await api(base + '/site-work/results',run.receipt,run.taskId);
      if (pending?.read()?.run_id === run.receipt.run_id) pending.write(null);
      if (active !== run) return;
      active = null;
      await finished(saved);
    } catch (err) {
      if (active === run) update({phase:'site_save_error',status:'Couldn’t save the site result. Retry the save in Lulia.'});
    } finally {run.saving = false;}
  }
  async function outcome(packet) {
    if (!live(packet) || active.receipt || !['complete','verified','blocked','uncertain','stopped'].includes(packet.status)) return;
    const run = active;
    if (!packet.host || (run.host && packet.host !== run.host)) return;
    const {host,status} = packet;
    run.sessionId = packet.sessionId;
    const detail = String(packet.detail || '').slice(0,350);
    const finalRead = status === 'complete' && run.last?.kind === 'finish';
    run.receipt = {run_id:run.sessionId,host,status,summary:finalRead && run.last.summary || detail,
      recommendation:finalRead && run.last.recommendation || null,receipt:{host,status,detail},
      ...(finalRead && run.last.token && {summary_token:run.last.token})};
    pending?.write({...run.receipt,taskId:run.taskId});
    await save(run);
  }
  return {begin,observe,outcome,clear,
    restore() {
      const receipt = pending?.read();
      if (active || !receipt?.run_id || !receipt.receipt) return;
      const {taskId,...savedReceipt} = receipt;
      active = {sessionId:receipt.run_id,taskId,receipt:savedReceipt};
      return save(active);
    },
    stop() {
      if (!active || active.receipt) return false;
      active.paused = true;
      bridge()?.stopSiteWork(active.taskId,active.sessionId);
      update({phase:'site_paused',status:'Stopped planning. Check the teaching tab for the last action.'});
      return true;
    },
    disconnected() { if (active) pause(active,'The tab disconnected. Check the site before starting another task.'); },
    retrySave() { if (active) return save(active); },
  };
}
