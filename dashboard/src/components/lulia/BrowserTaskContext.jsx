'use client';

import { createContext, Suspense, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { usePathname, useRouter, useSearchParams } from 'next/navigation';
import { apiFetch } from '@/lib/api';
import { connectBrowserBridge } from '@/lib/browserBridge.mjs';
import { createBrowserTask } from '@/lib/browserTask.mjs';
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

async function post(path, body) {
  try { return await apiFetch(path,{method:'POST',body:JSON.stringify(body)}); }
  catch (error) { throw new Error(problemText(error)); }
}

export function BrowserTaskProvider({children}) {
  const router = useRouter();
  const {teacherId, activeClassId, activeClass, classes, setActiveClassId} = useClassContext();
  const config = useReportShareConfig();
  const classGrowthEnabled = config.approvedProviders.includes('ixl') && config.approvedReportModes.ixl?.includes('growth');
  const shareClassGrowth = Boolean(classGrowthEnabled && config.approvedReportModes.ixl?.includes('lessons'));
  const {refresh} = useLulia();
  const enabled = config.browserAssistantEnabled && !!teacherId && !!activeClass;
  const scope = JSON.stringify([teacherId, activeClassId]);
  const ids = config.extensionIds.join(',');
  const [active,setActive] = useState(null);
  const [state,setState] = useState(null);
  const [openRequest,setOpenRequest] = useState(0);
  const [importProvider,setImportProvider] = useState(null);
  const [ready,setReady] = useState(false);
  const [linkError,setLinkError] = useState('');
  const [practice,setPractice] = useState(null);
  const currentScope = useRef(null);
  currentScope.current = enabled ? scope : null;
  const practiceRequest = useRef(0);
  const memory = useRef(null);
  const bridge = useRef(null);
  const [query,setQuery] = useState('');
  const className = activeClass?.name || '';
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
    let restore;
    try { restore = JSON.parse(sessionStorage.getItem(key)); } catch {}
    const task = createBrowserTask({
      classId:activeClassId, api:post, restore, onOpen:open, onSave:refresh, shareClassGrowth,
      siteBridge:() => bridge.current,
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
        if (classGrowthEnabled) router.push('/dashboard/growth-reports?task=' + encodeURIComponent(taskId));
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
        bridge.current?.publish({taskId:next.taskId,messages:next.messages,status:next.status});
        try {
          if (next.material) sessionStorage.setItem(key, JSON.stringify({
            material:{thread_id:next.material.thread_id,assignment_id:next.material.assignment_id},
            dueDate:next.dueDate, dueTime:next.dueTime, classroom:next.phase === 'prepare_classroom',
            requireCourseChoice:next.requireCourseChoice,
          }));
          else sessionStorage.removeItem(key);
        } catch {}
      },
    });
    setState(task.state()); setActive({scope,task}); setReady(false); setLinkError('');
    setImportProvider(null);
    if (restore?.classroom && restore.material?.thread_id) open();
    const connection = connectBrowserBridge({
      extensionIds:ids.split(','), teacherId,classId:activeClassId,className,
      onCommand:task.command,onResource:task.resource,onStop:task.stop,onReady:setReady,onSitePractice:task.siteResult,
      onSiteObservation:task.siteObservation,onSiteOutcome:task.siteOutcome,onSiteDisconnect:task.siteDisconnect,
      onImport:provider => {
        if (provider === 'ixl' && classGrowthEnabled && task.state().phase === 'review_class_growth') {
          router.push('/dashboard/growth-reports?task=' + encodeURIComponent(task.state().taskId));
          return;
        }
        if (provider === 'ixl' || provider === 'quill') { setImportProvider(provider); open(); }
      },
    });
    bridge.current = connection;
    connection.publish({taskId:task.state().taskId,messages:[],status:task.state().status});
    void task.restoreSiteResult();
    return () => { task.dispose(); connection.close(); bridge.current=null; };
  },[enabled,scope,ids,teacherId,activeClassId,className,refresh,refreshPractice,classGrowthEnabled,shareClassGrowth,router]);

  useEffect(() => {
    const q = new URLSearchParams(query);
    if (!enabled || active?.scope !== scope || q.get('browser') !== '1') return;
    const target = q.get('class'), item = q.get('coaching');
    if (target && target !== activeClassId && classes.some(c => c.class_id === target)) {
      setActiveClassId(target); return;
    }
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
    task:active.task,state,ready,open,openRequest,linkError,className,importProvider,closeImport:() => setImportProvider(null),
    providers:config.approvedProviders.filter(id => config.approvedReportModes[id]?.includes('lessons')),
    growthProviders:config.approvedProviders.filter(id => ['ixl','quill'].includes(id) && config.approvedReportModes[id]?.includes('growth')),
    showProviderSteps:plan => bridge.current?.showProviderSteps({provider:plan.provider,practiceRef:plan.practice_ref,evidenceKind:plan.evidence_kind}),
    clearProviderSteps,scope,classId:activeClassId, practiceData:practice?.scope === scope ? practice.data : null,
    practiceError:practice?.scope === scope ? practice.error : null, refreshPractice,
  } : null;
  return <TaskContext.Provider value={value}><Suspense fallback={null}><BrowserLink onQuery={setQuery} /></Suspense>{children}</TaskContext.Provider>;
}
