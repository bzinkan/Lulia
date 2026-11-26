// A first-party dashboard tab is the authority for a Chrome side panel. Each port is scoped
// to the current authenticated teacher/class and reconnects after the extension worker sleeps.
export function connectBrowserBridge({extensionIds, teacherId, classId, className, gradeLevel, onCommand, onResource, onStop,
  onReady, onImport, onGrowthReport, onQuillReport, onReport, onReading, onSitePractice, onSiteObservation, onSiteOutcome, onSiteDisconnect, onTeacherSiteRequest,
  onOpenTaskResult,onOpenVideoReview,onRetryWorksheet,onCreateVideoSlides,onChooseVideo,onRetryVideoMaterial,onSourceSafetyStop,onExtensionUpdateRequired,
  onSiteProgress,onSiteReviewedPassage,onOpenSiteResult,onOpenTeachingResults}, runtime = globalThis.chrome?.runtime) {
  const ports = new Map();
  const ready = new Set();
  const retries = new Map();
  const retired = new Set();
  const searches = new Map();
  let closed = false;
  let snapshot = {messages:[],status:''};
  let classChoices = [];
  let sequence = 0;
  let receivingCommand = null;
  let taskOwner = null;
  let siteOwner = null;
  const send = (p, event) => { try { p.postMessage(event); return true; } catch { return false; } };
  function sendSnapshot(port) {
    const requestId = taskOwner?.port === port && taskOwner.videoRequestId;
    send(port,{type:'snapshot',snapshot,...(requestId && {videoRequestId:requestId})});
  }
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
      if (closed || ports.get(id) !== port || retired.has(id)) return;
      // The separate report port can deliver its already-requested fixture during registration.
      if (!ready.has(id) && !['scopeEnded','ready'].includes(msg.type) && !(onReading && msg.type === 'reading')) return;
      if (taskOwner && taskOwner.port !== port && ['resource','sitePractice','sourceSafetyStop'].includes(msg.type)) return;
      if (msg.type === 'scopeEnded') {
        retired.add(id);
        ready.delete(id);
        onReady?.(ready.size > 0);
        port.disconnect();
      } else if (msg.type === 'ready') {
        if (!onReading && msg.schoolSafety !== 1) {
          retired.add(id);
          if (!ready.size) onExtensionUpdateRequired?.();
          port.disconnect();
          return;
        }
        ready.add(id); onReady?.(true);
        if (!onReading) {
          sendSnapshot(port);
          if (classChoices.length) send(port,{type:'classChoices',classes:classChoices});
        }
      } else if (msg.type === 'teacherSiteRequest' && !onReading && onTeacherSiteRequest) {
        const answer = result => {
          if (!closed && ports.get(id) === port && ready.has(id))
            send(port,{type:'teacherSiteReply',id:msg.id,...result});
        };
        Promise.resolve().then(()=>onTeacherSiteRequest(msg)).then(data=>answer({data}),
          err=>answer({error:err.message || 'Lulia could not finish the classroom request.'}));
      } else if (msg.type === 'reading' && onReading) onReading(msg.raw);
      else if (!onReading && ((msg.type === 'command' && typeof msg.text === 'string') ||
        (msg.taskId === snapshot.taskId && (!taskOwner || taskOwner.port === port) &&
          ((msg.type === 'retryVideoMaterial' && snapshot.retryVideoMaterial === true) ||
           (msg.type === 'retryWorksheet' && snapshot.worksheetState === 'failed') ||
           (msg.type === 'chooseVideo' && snapshot.videoChoicePending === true &&
             msg.videoUrl === snapshot.worksheetVideo?.url && ['another','worksheet','slides'].includes(msg.choice)) ||
           (msg.type === 'createVideoSlides' && !snapshot.videoChoicePending && snapshot.canCreateVideoSlides === true))))) {
        // An accepted command publishes its new task ID before awaiting the planner.
        // A second command rejected while busy must leave the original task's port in place.
        const requestsVideo = (msg.type === 'command' && msg.attachedProvider === 'youtube') ||
          (msg.type === 'chooseVideo' && msg.choice === 'another');
        const videoRequestId = requestsVideo &&
          typeof msg.videoRequestId === 'string' && /^[a-f0-9-]{36}$/i.test(msg.videoRequestId) ? msg.videoRequestId : null;
        receivingCommand = {id,port,videoRequestId};
        try {
          if (msg.type === 'retryVideoMaterial') onRetryVideoMaterial?.();
          else if (msg.type === 'retryWorksheet') onRetryWorksheet?.();
          else if (msg.type === 'createVideoSlides') onCreateVideoSlides?.();
          else if (msg.type === 'chooseVideo') onChooseVideo?.(msg.choice,msg.taskId,msg.videoUrl);
          else onCommand?.(msg.text,{provider:['ixl','quill','youtube'].includes(msg.attachedProvider) ? msg.attachedProvider : null,
            ...(msg.attachedProvider === 'youtube' && typeof msg.attachedVideoId === 'string' &&
              /^[\w-]{11}$/.test(msg.attachedVideoId) && {attachedVideoId:msg.attachedVideoId}),
            hasSiteAttachment:msg.hasSiteAttachment === true || msg.siteArmed === true,
            ...(msg.siteArmed === true && !msg.attachedProvider && {siteArmed:true})});
        } finally { receivingCommand = null; }
      } else if (['siteObservation','siteResult','siteReviewedPassage','sitePaused','siteResumed','siteWaiting','siteContinued'].includes(msg.type) && !onReading) {
        if (siteOwner?.port !== port || msg.taskId !== siteOwner.taskId || msg.taskId !== snapshot.taskId || !msg.sessionId) return;
        if (siteOwner.sessionId && siteOwner.sessionId !== msg.sessionId) return;
        siteOwner.sessionId = msg.sessionId;
        if (msg.type === 'siteObservation') onSiteObservation?.(msg);
        else if (msg.type === 'siteResult') onSiteOutcome?.(msg);
        else if (msg.type === 'siteReviewedPassage') onSiteReviewedPassage?.(msg);
        else onSiteProgress?.(msg);
      } else if (msg.type === 'openSiteResult' && !onReading && msg.taskId===snapshot.taskId &&
                 msg.siteResultId && msg.siteResultId===snapshot.siteResultId) {
        onOpenSiteResult?.(msg.siteResultId);
      } else if (msg.type === 'openTeachingResults' && !onReading && ['optionc','classdojo'].includes(msg.provider)
                 && /^[a-f\d]{8}(?:-[a-f\d]{4}){3}-[a-f\d]{12}$/i.test(msg.operationId)) {
        onOpenTeachingResults?.(msg.operationId);
      } else if (msg.type === 'sourceSafetyStop' && !onReading && msg.taskId === snapshot.taskId &&
                 (!siteOwner || siteOwner.port === port)) {
        siteOwner = null;
        onSourceSafetyStop?.({taskId:msg.taskId,uncertain:msg.uncertain === true});
      } else if (msg.type === 'openTaskResult' && !onReading && msg.taskId === snapshot.taskId && snapshot.worksheetVideo) {
        onOpenTaskResult?.();
      } else if (msg.type === 'openVideoReview' && !onReading && snapshot.videoReviewPending && msg.taskId === snapshot.taskId) {
        onOpenVideoReview?.();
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
      else if (msg.type === 'openGrowthReport' && !onReading && msg.reportId && msg.reportId === snapshot.growthReportId)
        onGrowthReport?.(msg.reportId);
      else if (msg.type==='openQuillReport' && !onReading && msg.reportId && msg.reportId===snapshot.quillReportId)
        onQuillReport?.(msg.reportId);
      else if ((msg.type === 'openReport' || msg.type === 'openImport') && !onReading) {
        if (onReport) onReport();
        else globalThis.location.assign('/dashboard?report=extension');
      } else if (['searched','practicePrepared','providerStepsShown','siteWorkStarted','siteActionAccepted'].includes(msg.type)) settle(id + ':' + msg.id, msg.ok === true);
    });
    port.onDisconnect.addListener(() => {
      void runtime.lastError;
      if (closed || ports.get(id) !== port) return;
      ports.delete(id);
      if (siteOwner?.port === port) { siteOwner = null; onSiteDisconnect?.(); }
      if (ready.delete(id)) onReady?.(ready.size > 0);
      for (const key of searches.keys()) if (key.startsWith(id + ':')) settle(key,false);
      if (retired.has(id)) return;
      retries.set(id, setTimeout(() => { retries.delete(id); connect(id); }, 5000));
    });
    send(port, {type:'register', teacherId:String(teacherId), classId:String(classId), className,
      ...(gradeLevel != null && {gradeLevel:String(gradeLevel)}), ...(!onReading && {schoolSafety:1}), report:!!onReading});
  }
  if (teacherId && classId && runtime?.connect) {
    for (const id of new Set(extensionIds || [])) if (/^[a-p]{32}$/.test(id)) connect(id);
  }
  function targetIds(owner) {
    if (!owner) return ready;
    return ready.has(owner.id) && ports.get(owner.id) === owner.port ? [owner.id] : [];
  }
  async function requestAction(type, fields, taskId) {
    for (const id of targetIds(taskId && taskOwner)) {
      if (taskId && snapshot.taskId !== taskId) return false;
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
  function sendToSite(type, fields) {
    const owner = siteOwner;
    if (!owner || owner.taskId !== fields.taskId) return Promise.resolve(false);
    const request = String(++sequence);
    const key = owner.id + ':' + request;
    return new Promise(resolve => {
      searches.set(key,{resolve,timer:setTimeout(() => settle(key,false),12000)});
      if (!send(owner.port,{type,id:request,...fields})) settle(key,false);
    });
  }
  return {
    publish(value) {
      if (value.taskId !== snapshot.taskId || (receivingCommand && snapshot.videoChoicePending && !value.videoChoicePending))
        taskOwner = receivingCommand;
      if (siteOwner && value.taskId !== siteOwner.taskId) {
        send(siteOwner.port,{type:'stopSiteWork',taskId:siteOwner.taskId,sessionId:siteOwner.sessionId});
        siteOwner = null;
      }
      snapshot = value;
      for (const id of ready) sendSnapshot(ports.get(id));
    },
    setClasses(classes) {
      classChoices = classes;
      for (const id of ready) send(ports.get(id),{type:'classChoices',classes});
    },
    search(query) { return requestAction('search',{query},snapshot.taskId); },
    preparePractice() { return requestAction('preparePractice',{taskId:snapshot.taskId},snapshot.taskId); },
    beginSiteWork(taskId) {
      const [id] = targetIds(taskOwner);
      if (!id || taskId !== snapshot.taskId) return Promise.resolve(false);
      siteOwner = {id,port:ports.get(id),taskId,sessionId:null};
      return sendToSite('beginSiteWork',{taskId});
    },
    siteAction(packet) {
      if (siteOwner?.sessionId !== packet.sessionId) return Promise.resolve(false);
      return sendToSite('siteAction',packet);
    },
    holdSite(type,packet) {
      return ['pauseSiteWork','resumeSiteWork','observeSiteAgain'].includes(type) && siteOwner?.sessionId===packet.sessionId &&
        siteOwner?.taskId===packet.taskId && send(siteOwner.port,{type,...packet});
    },
    async recoverSiteWork(taskId,sessionId) {
      for (const id of ready) {
        if (taskId!==snapshot.taskId) return false;
        siteOwner={id,port:ports.get(id),taskId,sessionId};
        if (await sendToSite('beginSiteWork',{taskId,resumeSessionId:sessionId})) return true;
      }
      if (siteOwner?.taskId===taskId && siteOwner.sessionId===sessionId) siteOwner=null;
      return false;
    },
    stopSiteWork(taskId,sessionId) {
      return siteOwner?.taskId === taskId && send(siteOwner.port,{type:'stopSiteWork',taskId,sessionId});
    },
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
