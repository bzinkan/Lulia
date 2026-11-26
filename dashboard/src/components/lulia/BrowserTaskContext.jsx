'use client';

import { createContext, Suspense, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { usePathname, useRouter, useSearchParams } from 'next/navigation';
import { apiFetch } from '@/lib/api';
import { connectBrowserBridge } from '@/lib/browserBridge.mjs';
import { teacherSiteRequest } from '@/lib/teacherSiteRequests.mjs';
import { awaitingWorksheet, createBrowserTask, panelSnapshot } from '@/lib/browserTask.mjs';
import { pilotOutcomes } from '@/lib/browserPilot.mjs';
import { gradeLabel } from '@/lib/worksheetLibrary';
import { growthReportHref,quillReportHref } from '@/lib/growthReportLinks.mjs';
import { queuePlanningNote } from '@/lib/integrationHandoff.mjs';
import { useReportShareConfig } from '@/lib/useReportShareConfig';
import { useClassContext } from '@/components/ClassContext';
import { problemText, useLulia } from './LuliaContext';

const TaskContext = createContext(null);
export const useBrowserTask = () => useContext(TaskContext);

function BrowserLink({onQuery}) {
  const params = useSearchParams();
  const path = usePathname();
  const query = path === '/dashboard' ? params.toString() : '';
  useEffect(() => { onQuery(query); },[onQuery,query]);
  return null;
}

async function post(path, body, taskId) {
  try { return await apiFetch(path,{method:'POST',body:JSON.stringify(body),
    ...(taskId && {headers:{'X-Lulia-Browser-Task':taskId}})}); }
  catch (error) { throw new Error(problemText(error)); }
}

export function BrowserTaskProvider({children}) {
  const router = useRouter();
  const {teacherId, activeClassId, activeClass, classes, setActiveClassId} = useClassContext();
  const config = useReportShareConfig();
  const classGrowthEnabled = config.approvedProviders.includes('ixl') && config.approvedReportModes.ixl?.includes('growth');
  const shareClassGrowth = Boolean(classGrowthEnabled && config.approvedReportModes.ixl?.includes('lessons'));
  const {refresh} = useLulia();
  const enabled = config.browserAssistantEnabled && !!teacherId && !!activeClass &&
    (!activeClass.teacher_id || activeClass.teacher_id === teacherId);
  const scope = JSON.stringify([teacherId, activeClassId]);
  const ids = config.extensionIds.join(',');
  const [active,setActive] = useState(null);
  const [state,setState] = useState(null);
  const [openRequest,setOpenRequest] = useState(0);
  const [importProvider,setImportProvider] = useState(null);
  const [ready,setReady] = useState(false);
  const [extensionUpdateRequired,setExtensionUpdateRequired] = useState(false);
  const [linkError,setLinkError] = useState('');
  const [practice,setPractice] = useState(null);
  const currentScope = useRef(null);
  currentScope.current = enabled ? scope : null;
  const practiceRequest = useRef(0);
  const memory = useRef(null);
  const bridge = useRef(null);
  const reportReceipt = useRef(null);
  const quillReceipt = useRef(null);
  const [query,setQuery] = useState('');
  const openedLink = useRef(null);
  const className = activeClass?.name || '';
  const gradeLevel = activeClass?.grade_level;
  const clearProviderSteps = useCallback(() => bridge.current?.clearProviderSteps(),[]);
  function open() { setOpenRequest(n => n + 1); }
  const refreshPractice = useCallback(async () => {
    if (!enabled || currentScope.current !== scope) return;
    const request = ++practiceRequest.current;
    try {
      const data = await apiFetch('/api/v1/lulia/practice/' + encodeURIComponent(activeClassId));
      if (request !== practiceRequest.current || currentScope.current !== scope) return;
      memory.current = {scope,remember:data.remember};
      setPractice({scope,data});
    } catch {
      if (request === practiceRequest.current && currentScope.current === scope) setPractice({scope,error:'Lulia could not load practice history.'});
    }
  },[enabled,activeClassId,scope]);

  useEffect(() => {
    memory.current = null;
    setPractice(null);
    void refreshPractice();
    return () => { practiceRequest.current++; memory.current = null; };
  },[refreshPractice]);

  useEffect(() => {
    if (!enabled) { setActive(null); setReady(false); return; }
    const key = 'lulia.browser.material.' + scope;
    const resultKey = 'lulia.browser.pending-site-result.' + scope;
    const liveKey = 'lulia.browser.live-site.' + scope;
    const receiptKey = 'lulia.browser.last-ixl-report.' + scope;
    const quillKey='lulia.browser.last-quill-report.'+scope;
    reportReceipt.current = null;
    quillReceipt.current=null;
    try { reportReceipt.current = sessionStorage.getItem(receiptKey); } catch {}
    try { quillReceipt.current=sessionStorage.getItem(quillKey); } catch {}
    const withReceipt = next => ({...panelSnapshot(next),classGrowthAvailable:classGrowthEnabled,
      ...(quillReceipt.current && {quillReportId:quillReceipt.current}),
      ...(classGrowthEnabled && reportReceipt.current && {growthReportId:reportReceipt.current})});
    function openIxlImport(request) {
      reportReceipt.current = null;
      try { sessionStorage.removeItem(receiptKey); } catch {}
      bridge.current?.publish(withReceipt(task.state()));
      router.push(growthReportHref(activeClassId,request));
    }
    let restore;
    try { restore = JSON.parse(sessionStorage.getItem(key)); } catch {}
    const outcomes = pilotOutcomes(sessionStorage,'lulia.browser.outcomes.' + scope,(id,outcome) =>
      post('/api/v1/lulia/browser-tasks/' + encodeURIComponent(activeClassId) + '/outcome',{outcome},id));
    void outcomes.flush();
    window.addEventListener('online',outcomes.flush);
    const task = createBrowserTask({
      classId:activeClassId, api:post, restore, onOpen:open, onSave:refresh, shareClassGrowth, onOutcome:outcomes.add,
      onTiming:(id,event)=>{void post('/api/v1/lulia/browser-tasks/'+encodeURIComponent(activeClassId)+'/timing',event,id).catch(()=>{});},
      siteBridge:() => bridge.current,
      liveSiteResult:{
        read() {try {return JSON.parse(sessionStorage.getItem(liveKey));} catch {return null;}},
        write(pointer) {try {if(pointer) sessionStorage.setItem(liveKey,JSON.stringify(pointer));else sessionStorage.removeItem(liveKey);} catch {}},
        status:taskId=>apiFetch('/api/v1/lulia/browser-tasks/'+encodeURIComponent(activeClassId)+'/site-work/progress',
          {headers:{'X-Lulia-Browser-Task':taskId}}),
        result:async(taskId,id)=>(await apiFetch('/api/v1/lulia/browser-tasks/'+encodeURIComponent(activeClassId)+'/site-work/results?run_id='+encodeURIComponent(id),
          {headers:{'X-Lulia-Browser-Task':taskId}})).results?.find(item=>item.run_id===id),
      },
      pendingSiteResult:{
        read() { try { return JSON.parse(sessionStorage.getItem(resultKey)); } catch { return null; } },
        write(receipt) {
          try {
            if (receipt) sessionStorage.setItem(resultKey,JSON.stringify(receipt));
            else sessionStorage.removeItem(resultKey);
          } catch { /* An open tab can still retry if browser storage is unavailable. */ }
        },
      },
      search:q => bridge.current?.search(q),
      openClassGrowth:taskId => {
        if (classGrowthEnabled) openIxlImport({taskId});
      },
      preparePractice:() => bridge.current?.preparePractice(),
      async recordUse(provider, kind, event_id, host) {
        if (!event_id || memory.current?.scope !== scope || !memory.current.remember) return;
        try {
          await post('/api/v1/lulia/practice/' + encodeURIComponent(activeClassId) + '/events',
            {provider,kind,event_id,...(host && {host})});
          if (memory.current?.scope === scope) await refreshPractice();
        } catch { /* Optional history should not block the teacher's task. */ }
      },
      stage:note => {
        if (!queuePlanningNote(teacherId,activeClassId,note)) return false;
        window.dispatchEvent(new Event('lulia:planning-note'));
        return true;
      },
      changed(next) {
        setState(next);
        bridge.current?.publish(withReceipt(next));
        try {
          const standalone = next.foundVideo?.taskId === next.taskId && next.materialTaskId !== next.taskId && next.foundVideo.video;
          if (next.material || standalone || next.videoSelection) sessionStorage.setItem(key, JSON.stringify({
            taskId:next.taskId,materialTaskId:next.materialTaskId,videoSelection:next.videoSelection,...(standalone && {standaloneVideo:standalone,videoSlidesId:next.videoSlidesId,pendingVideoMaterial:next.pendingVideoMaterial}),
            ...(next.material && {material:{thread_id:next.material.thread_id,assignment_id:next.material.assignment_id,video:next.material.video}}),
            dueDate:next.dueDate, dueTime:next.dueTime, classroom:next.phase === 'prepare_classroom',
            requireCourseChoice:next.requireCourseChoice,studentSlides:next.studentSlides,
          }));
          else sessionStorage.removeItem(key);
        } catch {}
      },
    });
    setState(task.state()); setActive({scope,task}); setReady(false); setLinkError(''); setExtensionUpdateRequired(false);
    setImportProvider(null);
    if (restore?.classroom && restore.material?.thread_id) open();
    const connection = connectBrowserBridge({
      extensionIds:ids.split(','), teacherId,classId:activeClassId,className,gradeLevel,
      onSourceSafetyStop:task.sourceSafetyStop,onOpenVideoReview:open,onOpenTaskResult:open,
      onExtensionUpdateRequired:() => setExtensionUpdateRequired(true),
      onReady(connected) { setReady(connected); if (connected) {setExtensionUpdateRequired(false);void task.reconnectSite();} },
      onTeacherSiteRequest:msg => teacherSiteRequest(post,activeClassId,msg),
      onCommand:task.command,onChooseVideo:task.chooseVideo,onRetryWorksheet:task.retryWorksheet,onCreateVideoSlides:task.createVideoSlides,onRetryVideoMaterial:task.retry,onResource:task.resource,onStop:task.stop,onSitePractice:task.siteResult,
      onSiteObservation:task.siteObservation,onSiteOutcome:task.siteOutcome,onSiteDisconnect:task.siteDisconnect,
      onSiteProgress:task.siteProgress,onSiteReviewedPassage:task.siteReviewedPassage,
      onOpenSiteResult:id=>{router.push('/dashboard?browser=1&class='+encodeURIComponent(activeClassId)+'&siteResult='+encodeURIComponent(id));open();},
      onOpenTeachingResults:id=>router.push('/classes/'+encodeURIComponent(activeClassId)+'?tab=grades&receipt='+encodeURIComponent(id)),
      onGrowthReport:reportId => { if (classGrowthEnabled) router.push(growthReportHref(activeClassId,{reportId})); },
      onQuillReport:reportId=>router.push(quillReportHref(activeClassId,reportId)),
      onImport:provider => {
        if (provider === 'ixl' && classGrowthEnabled) {
          const next = task.state();
          openIxlImport(next.phase === 'review_class_growth' ? {taskId:next.taskId} : {importId:crypto.randomUUID()});
          return;
        }
        if (provider==='quill') {
          quillReceipt.current=null;
          try {sessionStorage.removeItem(quillKey);} catch {}
          connection.publish(withReceipt(task.state()));
          router.push(quillReportHref(activeClassId));
        } else if (provider==='ixl') {setImportProvider(provider);open();}
      },
    });
    bridge.current = connection;
    connection.publish(withReceipt(task.state()));
    void task.restoreSiteResult();
    return () => { window.removeEventListener('online',outcomes.flush); task.dispose(); connection.close(); bridge.current=null; };
  },[enabled,scope,ids,teacherId,activeClassId,className,gradeLevel,refresh,refreshPractice,classGrowthEnabled,shareClassGrowth,router]);

  const taskId = state?.taskId;
  const generationStart = state?.phase === 'making' ? state.pendingVideoMaterial?.startedAt : null;
  const operationId = state?.pendingVideoMaterial?.operationId;
  useEffect(() => {
    if (!enabled || active?.scope !== scope || !generationStart || !operationId) return;
    const remainingMs = Math.max(0,generationStart + 5 * 60_000 - Date.now());
    const timer = setTimeout(() => active.task.materialDelayed(taskId,operationId),remainingMs);
    return () => clearTimeout(timer);
  },[enabled,active,scope,generationStart,operationId,taskId]);
  const assignmentId = awaitingWorksheet(state?.worksheetState) && state.materialTaskId === taskId
    ? state.material?.assignment_id : null;
  useEffect(() => {
    if (!enabled || active?.scope !== scope || !assignmentId) return;
    const controller = new AbortController();
    let timer;
    const poll = async () => {
      let result;
      try {
        result = await apiFetch('/api/v1/assignments/' + encodeURIComponent(assignmentId) +
          '/generation-status?class_id=' + encodeURIComponent(activeClassId),{signal:controller.signal,cache:'no-store'});
      } catch (error) {
        if (/^API (403|404):/.test(error.message)) result = {status:'unavailable'};
      }
      if (controller.signal.aborted || currentScope.current !== scope) return;
      active.task.worksheetProgress(taskId,assignmentId,result);
      const latest = active.task.state();
      if (latest.taskId === taskId && awaitingWorksheet(latest.worksheetState)) {
        const interval = latest.worksheetState === 'delayed' ? 60000 : document.hidden || !result ? 12000 : 4000;
        timer = setTimeout(poll, interval);
      }
    };
    void poll();
    return () => { controller.abort(); clearTimeout(timer); };
  },[enabled,active,scope,activeClassId,taskId,assignmentId]);

  useEffect(() => {
    if (active?.scope === scope) bridge.current?.setClasses(classes.filter(c => !c.teacher_id || c.teacher_id === teacherId).map(c => ({
      id:c.class_id,label:[c.name,gradeLabel(c.grade_level)].filter(Boolean).join(' · '),
    })));
  },[active,scope,classes,teacherId]);

  useEffect(() => {
    const q = new URLSearchParams(query);
    if (q.get('browser') !== '1') { openedLink.current=null; return; }
    if (!enabled || active?.scope !== scope) return;
    const target = q.get('class'), item = q.get('coaching');
    if (target && !item && openedLink.current === query) return;
    if (target && target !== activeClassId && classes.some(c => c.class_id === target)) {
      setActiveClassId(target); return;
    }
    if (target && !item && target === activeClassId) openedLink.current=query;
    const controller = new AbortController();
    open();
    if (item && target === activeClassId) {
      apiFetch('/api/v1/lulia/browser-coaching/' + encodeURIComponent(target) + '/' + encodeURIComponent(item),{signal:controller.signal})
        .then(data => { if (!controller.signal.aborted) active.task.evidence(data.fact); })
        .catch(() => { if (!controller.signal.aborted) setLinkError('The saved recommendation is unavailable.'); });
    }
    return () => controller.abort();
  },[active,activeClassId,classes,enabled,query,scope,setActiveClassId]);

  const value = enabled && active?.scope === scope ? {
    task:active.task,state,ready,open,openRequest,linkError,extensionUpdateRequired,className,importProvider,closeImport:() => setImportProvider(null),
    providers:config.approvedProviders.filter(id => config.approvedReportModes[id]?.includes('lessons')),
    growthProviders:config.approvedProviders.filter(id => ['ixl','quill'].includes(id) && config.approvedReportModes[id]?.includes('growth')),
    showProviderSteps:plan => bridge.current?.showProviderSteps({provider:plan.provider,practiceRef:plan.practice_ref,evidenceKind:plan.evidence_kind}),
    async reportSaved(reportId, taskId) {
      if (currentScope.current !== scope) return;
      reportReceipt.current = reportId;
      try { sessionStorage.setItem('lulia.browser.last-ixl-report.' + scope,reportId); } catch {}
      bridge.current?.publish({...panelSnapshot(active.task.state()),classGrowthAvailable:classGrowthEnabled,growthReportId:reportId});
      await active.task.classGrowthSaved(reportId,taskId);
    },
    async quillReportSaved(reportId,fact,sourceClass) {
      if (currentScope.current!==scope || sourceClass!==activeClassId || !reportId || fact?.source!=='quill') return;
      quillReceipt.current=reportId;
      try {sessionStorage.setItem('lulia.browser.last-quill-report.'+scope,reportId);} catch {}
      const next=active.task.state();
      bridge.current?.publish({...panelSnapshot(next),classGrowthAvailable:classGrowthEnabled,
        ...(reportReceipt.current && {growthReportId:reportReceipt.current}),quillReportId:reportId});
      if (next.phase==='review_export' && (!next.proposal?.requested_provider || next.proposal.requested_provider==='quill')) await active.task.evidence(fact);
    },
    clearProviderSteps,scope,classId:activeClassId,
    requestedSiteResult:new URLSearchParams(query).get('class')===activeClassId ? new URLSearchParams(query).get('siteResult') : null,
    practiceData:practice?.scope === scope ? practice.data : null,
    practiceError:practice?.scope === scope ? practice.error : null, refreshPractice,
  } : null;
  return <TaskContext.Provider value={value}><Suspense fallback={null}><BrowserLink onQuery={setQuery} /></Suspense>{children}</TaskContext.Provider>;
}
