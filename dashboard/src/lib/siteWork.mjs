const stableTarget = /^g[0-9a-f]{16}$/;
const actionCaptions={open:'Opened',click:'Clicked',fill:'Filled',select:'Selected',scroll:'Scrolled'};
function observedActivity(history) {
  return history.slice(-12).flatMap(({kind,label,outcome})=>{
    if (!actionCaptions[kind] || !['observed','unchanged'].includes(outcome)) return [];
    const caption=label ? actionCaptions[kind]+' “'+label+'”' : {open:'Opened a link',click:'Clicked a control',fill:'Filled a field',select:'Selected an option',scroll:'Scrolled the page'}[kind];
    return [caption+(outcome==='unchanged'?' · No page change observed':'')];
  });
}
function plannerControl(c) {
  const result={ref:c.ref,kind:c.kind,label:c.label};
  if (c.options) result.options=c.options.map(o=>({ref:o.ref,label:o.label,
    ...(Number.isInteger(o.relevance) && {relevance:o.relevance})}));
  if (!stableTarget.test(c.ref)) return result;
  result.role=c.role;result.enabled=c.enabled;result.relevance=c.relevance;
  if (c.bbox) {const {x,y,w,h}=c.bbox;result.bbox={x,y,w,h};}
  if (c.visual) {const {width,height,mask}=c.visual;result.visual={width,height,mask};}
  return result;
}

// The real page of a public teaching site, as the extension read it. Every field is copied by name and
// cut to the size the planner accepts, so nothing else the extension holds can ride along.
function pageView(open) {
  if (!open?.page || !Array.isArray(open.controls)) return null;
  const text=(value,max)=>typeof value==='string' ? value.slice(0,max) : '';
  return {
    page:{title:text(open.page.title,160),path:text(open.page.path,200) || '/',text:text(open.page.text,6000),
      headings:(Array.isArray(open.page.headings) ? open.page.headings : []).filter(h=>typeof h==='string').slice(0,10).map(h=>h.slice(0,120))},
    controls:open.controls.slice(0,156).map(c=>({ref:c.ref,kind:c.kind,role:c.role,label:text(c.label,120),enabled:c.enabled===true,
      zone:c.zone,onscreen:c.onscreen===true,...(c.state && {state:c.state}),...(c.to && {to:text(c.to,110)}),
      ...(c.value && {value:text(c.value,80)}),
      ...(Array.isArray(c.options) && c.options.length && {options:c.options.slice(0,30).map(o=>({ref:o.ref,label:text(o.label,80)}))})})),
    elsewhere:(Array.isArray(open.elsewhere) ? open.elsewhere : []).slice(0,30).map(l=>({label:text(l.label,100),host:text(l.host,120)})),
  };
}

// One teacher command owns one extension session. Retrying a lost save never replays a page action.
async function requestHash(text) {
  const bytes=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(text));
  return Array.from(new Uint8Array(bytes),byte=>byte.toString(16).padStart(2,'0')).join('');
}

export function createSiteWork({base,api,bridge,update,finished,pending,livePointer,onRecover}) {
  let active = null;
  function clear(notifyExtension = true,forget = true) {
    if (notifyExtension && active && !active.receipt) bridge()?.stopSiteWork(active.taskId,active.sessionId);
    active = null;
    if (forget) livePointer?.write(null);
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
  function progress(packet) {
    if (!live(packet) || active.receipt) return;
    const run=active;
    const extend=packet.reason==='step_limit' && ['siteResumed','siteContinued'].includes(packet.type);
    const transition=extend ? 'resume' : {sitePaused:'pause',siteResumed:'resume',siteWaiting:'wait',siteContinued:'continue'}[packet.type];
    if (!transition) return;
    run.sessionId=packet.sessionId;
    if (run.recovering && !run.message && typeof packet.teacherRequest==='string' && packet.teacherRequest) {
      void requestHash(packet.teacherRequest).then(hash=>{
        if (active===run && hash===run.requestHash) {
          run.message=packet.teacherRequest;
          onRecover?.(run.message);
          update({phase:'site_held',status:'The original session is paused. Resume on the attached tab when ready.'});
        }
      });
    }
    run.paused=transition==='pause' || transition==='wait';
    // Invalidate any outstanding model decision before sending the transition.
    run.latest=null;
    const waiting=transition==='wait', paused=transition==='pause';
    update({phase:run.recovering && !run.message ? 'site_recover_command':paused?'site_held':waiting?'site_waiting':'work_on_site',
      status:paused?'Paused on the attached tab.':waiting?'Waiting for your choice in the extension.':'Checking the attached tab…'});
    run.progressSave=(run.progressSave || Promise.resolve()).then(async()=>{
      if (active!==run || run.receipt) return;
      const send=()=>api(base+'/site-work/progress',{run_id:run.sessionId,transition,
        ...(extend && {extend_allowance:true}),
        ...(run.serverRevision && {expected_revision:run.serverRevision})},run.taskId);
      let saved;
      try {saved=await send();}
      catch(error) {
        if (!livePointer?.status || !/409|advanced|refresh its status/i.test(error.message)) throw error;
        const observed=await livePointer.status(run.taskId);
        if (active!==run || run.receipt || observed.run_id!==run.sessionId) return;
        run.serverRevision=observed.last_revision;
        saved=await send();
      }
      if (saved?.last_revision) run.serverRevision=saved.last_revision;
    }).catch(err=>{
      if (active===run && !run.receipt) pause(run,err.message || 'Could not confirm this pause. Check the teaching tab.');
    });
    return run.progressSave;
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
    if (!run.message) {
      bridge()?.holdSite('pauseSiteWork',{taskId:run.taskId,sessionId:packet.sessionId,revision:packet.observation?.revision,reason:'checkpoint'});
      update({phase:'site_recover_command',status:'Enter your original instruction to resume this task.'});
      return;
    }
    const o = packet.observation;
    if (!o || !o.host || o.revision == null || !Array.isArray(o.controls)) return;
    if (run.host && o.host !== run.host) return pause(run,'The tab moved to another site. Start a new task there.');
    if (run.seen.has(o.revision)) return;
    run.seen.add(o.revision);
    run.latest = o.revision;
    run.host = o.host;
    run.sessionId = packet.sessionId;
    if (livePointer && !run.requestHash) {
      run.requestHash=await requestHash(run.message);
      if (active!==run || run.receipt) return;
      livePointer.write({taskId:run.taskId,sessionId:run.sessionId,requestHash:run.requestHash});
      if (run.paused || run.latest!==o.revision) return;
    }
    if (run.last && run.last.kind !== 'finish') {
      const outcome=o.unchanged===true?'unchanged':'observed';
      run.history.push({kind:run.last.kind,label:run.last.label,
        ...(stableTarget.test(run.last.ref) && {ref:run.last.ref}),outcome});
      run.history = run.history.slice(-12);
      // Steps on the real page are remembered here, with the page's own names, for the planner's next choice.
      // They stay in this tab: the server keeps only its caption-free activity.
      if (run.last.onPage) {
        const landed=typeof o.open?.page?.title==='string' ? o.open.page.title.slice(0,160) : '';
        run.trail=[...(run.trail || []),{kind:run.last.kind,...(run.last.label && {label:run.last.label.slice(0,120)}),
          ...(run.last.value && {value:run.last.value.slice(0,80)}),outcome,...(landed && {page:landed})}].slice(-24);
      }
      run.last = null;
    }
    update({phase:'work_on_site',status:'Working on ' + o.host + ' · step ' + ((run.priorSteps || 0) + run.seen.size),
      siteActivity:observedActivity(run.history)});
    const current = () => active === run && !run.paused && !run.receipt && run.latest === o.revision;
    try {
      // Copy the transport fields explicitly. Local element bindings and private selections stay in Chrome.
      const page=pageView(o.open);
      const observation = {host:o.host,revision:o.revision,controls:o.controls.map(plannerControl),
        ...(typeof o.topicMatched==='boolean' && {topicMatched:o.topicMatched}),
        ...(o.evidence && {evidence:o.evidence}),...(o.capabilities && {capabilities:o.capabilities}),
        ...(page && {open:page}),...(page && o.unchanged===true && {unchanged:true})};
      const targets=[...observation.controls,...(page?.controls || [])];
      if (run.progressSave) await run.progressSave;
      if (!current()) return;
      const decision = await api(base + '/site-work/step',{run_id:run.sessionId,message:run.message,observation,history:run.history,
        ...(page && run.trail?.length && {trail:run.trail})},run.taskId);
      if (!current()) return;
      if (decision.progress) run.serverRevision=decision.progress.last_revision;
      const {action} = decision;
      if (!action && decision.progress) {
        const {state,reason}=decision.progress;
        const fields={taskId:run.taskId,sessionId:run.sessionId,revision:o.revision};
        if (state==='working' && ['planning','observe_again'].includes(reason)) {
          await bridge()?.holdSite('observeSiteAgain',fields);
        } else {
          run.paused=true;
          update({phase:'site_held',status:reason==='step_limit'?'The site task reached its step limit. Check the last action.':'The site task paused. Check the teaching tab before continuing.'});
          await bridge()?.holdSite('pauseSiteWork',{...fields,reason:reason==='step_limit'?'step_limit':'checkpoint'});
        }
        return;
      }
      if (!action || !['open','click','fill','select','scroll','finish'].includes(action.kind)) throw new Error('The next site action is unavailable.');
      const target=targets.find(c => c.ref === action.ref);
      if (action.kind !== 'finish' && !target) throw new Error('The page control changed.');
      const onPage=!!page && page.controls.includes(target);
      run.last = {kind:action.kind,ref:action.ref,label:target?.label,onPage,
        ...(onPage && {value:action.kind==='select' ? target.options?.find(o=>o.ref===action.option)?.label : action.value}),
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
      livePointer?.write(null);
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
  return {begin,observe,outcome,clear,progress,
    async reconnect(pointer) {
      if (!pointer || active && (!active.recovering || active.attaching || active.connected)) return;
      const run=active || {taskId:pointer.taskId,sessionId:pointer.sessionId,requestHash:pointer.requestHash,
        recovering:true,paused:true,seen:new Set(),history:[],message:'',host:''};
      active=run;run.attaching=true;
      try {
        const result=await livePointer.status(run.taskId);
        if (active!==run) return;
        run.serverRevision=result.last_revision;
        run.priorSteps=Number.isInteger(result.steps)?result.steps:0;
        run.history=Array.isArray(result.activity)?result.activity.slice(-12):[];
        update({siteActivity:observedActivity(run.history)});
        if (result.run_id && result.run_id!==run.sessionId || ['complete','stopped'].includes(result.state)) {
          livePointer.write(null);active=null;
          const saved=await livePointer.result(run.taskId,run.sessionId);
          if (saved) await finished(saved);
          else update({phase:'stopped',status:'This site task has ended. Check the teaching tab for its outcome.'});
          return;
        }
        run.connected=await bridge()?.recoverSiteWork(run.taskId,run.sessionId);
        if (active!==run) return;
        update({phase:run.connected && !run.message?'site_recover_command':'site_held',status:run.connected
          ? run.message?'Resume on the original teaching tab.':'Enter the original instruction to resume this task.'
          :'Return to the original teaching tab and reconnect your class.'});
      } catch (error) { if (active===run) update({phase:'site_held',status:error.message || 'Reconnect the original teaching tab.'}); }
      finally {run.attaching=false;}
    },
    async recoverCommand(message) {
      const run=active;
      if (!run?.recovering || !run.connected) return;
      if (await requestHash(message)!==run.requestHash) {
        if (active===run) update({phase:'site_recover_command',status:'This instruction differs from the interrupted task. Enter the original instruction or stop this task.'});
        return;
      }
      if (active!==run) return;
      run.message=message;onRecover?.(message);
      update({phase:'site_held',status:'Original instruction matched. Resume on the attached tab.'});
      await bridge()?.holdSite('resumeSiteWork',{taskId:run.taskId,sessionId:run.sessionId,command:message});
    },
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
    disconnected() {
      if (!active || active.receipt) return;
      active.paused=true;active.latest=null;active.connected=false;active.recovering=true;
      update({phase:'site_held',status:'The teaching tab disconnected. Reconnect it to check the last action.'});
    },
    retrySave() { if (active) return save(active); },
  };
}
