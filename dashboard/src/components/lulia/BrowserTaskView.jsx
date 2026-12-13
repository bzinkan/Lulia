'use client';

import { useEffect, useState } from 'react';
import GoogleIcon from '@/components/GoogleIcon';
import Link from 'next/link';
import { apiFetch } from '@/lib/api';
import { allowedGoogleUrl } from '@/lib/integrationHandoff.mjs';
import { awaitingWorksheet, factSummary, panelSnapshot } from '@/lib/browserTask.mjs';
import ClassroomDraftButton, { useClassroomDraftAvailability } from '@/components/integrations/ClassroomDraftButton';
import ReportFileReview from '@/components/report-share/ReportFileReview';
import { Primary, Quiet } from './ItemCard';
import { useBrowserTask } from './BrowserTaskContext';
import PracticeReviewStep from './PracticeReviewStep';
import PracticeHistory from './PracticeHistory';
import SiteWorkHistory from './SiteWorkHistory';
import VideoWorksheetSource from '@/components/create/VideoWorksheetSource';
import { useClassContext } from '@/components/ClassContext';
import { gradeLabel } from '@/lib/worksheetLibrary';
import {growthReportHref} from '@/lib/growthReportLinks.mjs';

const help = {
  ixl:{label:'How to suggest an IXL skill to a class',href:'https://www.ixl.com/help-center/article/2946680/is_there_a_way_to_suggest_skills_to_students'},
  quill:{label:'How to use Quill’s diagnostic practice recommendations',href:'https://support.quill.org/en/articles/5698147-how-do-i-read-the-practice-recommendations-report'},
};

function ClassroomStep({material, dueDate, dueTime, requestedCourse, requireCourseChoice, onPublished}) {
  const classroom = useClassroomDraftAvailability();
  const [assignment,setAssignment] = useState(null);
  const [error,setError] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    let timer;
    const poll = async () => {
      try {
        const item = await apiFetch('/api/v1/assignments/' + material.assignment_id,{signal:controller.signal});
        if (controller.signal.aborted) return;
        setAssignment(item); setError(false);
        if (!['complete','completed','ready','failed'].includes(item.status)) timer=setTimeout(poll,2500);
      } catch { if (!controller.signal.aborted) { setError(true); timer=setTimeout(poll,5000); } }
    };
    poll();
    return () => { controller.abort(); clearTimeout(timer); };
  },[material.assignment_id]);
  if (error) return <p role="status">Checking the material again…</p>;
  if (assignment?.status === 'failed') return <p role="alert">The material could not be made. Open Create to review it.</p>;
  if (!['complete','completed','ready'].includes(assignment?.status)) return <p role="status">Waiting for the student material in Create…</p>;
  if (!classroom) return <p>Checking your Classroom connection…</p>;
  if (!classroom.enabled) return <p>Your material is in Create. Classroom is unavailable on this account.</p>;
  return <ClassroomDraftButton assignmentId={material.assignment_id} title={assignment.title} classroom={classroom}
    publication={{dueDate,dueTime,requestedCourse,requireCourseChoice,onPublished}} />;
}

export default function BrowserTaskView() {
  const {task,state,open,ready,className,classId,providers,growthProviders,linkError,extensionUpdateRequired,importProvider,closeImport,
    practiceData,practiceError,refreshPractice,showProviderSteps,clearProviderSteps,requestedSiteResult} = useBrowserTask();
  const {classes,enterClass} = useClassContext();
  const [message,setMessage] = useState('');
  const [importing,setImporting] = useState(false);
  const [practicePanel,setPracticePanel] = useState('');
  const busy = ['planning','making','work_on_site','site_held','site_waiting','site_saving','site_save_error'].includes(state.phase);
  const showImport = state.phase === 'review_export' || importing || !!importProvider;
  const requestedProvider = (state.phase === 'review_export' && state.proposal?.requested_provider) || importProvider;
  const availableProviders = requestedProvider ? providers.filter(id => id === requestedProvider) : providers;
  const sourceHelp = help[state.fact?.source];
  const showMaterial = state.material && state.phase !== 'worksheet_unavailable' && (state.materialTaskId === state.taskId || state.phase === 'prepare_classroom');
  const videoResult = panelSnapshot(state);
  const foundVideo = state.foundVideo?.taskId === state.taskId ? state.foundVideo.video : null;
  const reviewUrl = allowedGoogleUrl(state.publishedUrl);
  const comparePlan = practiceData?.plans?.find(plan => practicePanel === 'compare:' + plan.id);
  const reviewingStudent = !!comparePlan || state.phase === 'review_student_practice' || practicePanel === 'student';
  const showingHistory = !comparePlan && (state.phase === 'practice_history' || practicePanel === 'history');
  return <section className="space-y-3 text-sm" aria-label="Browser task">
    <label className="block font-semibold" htmlFor="browser-task-class">Class for this task</label>
    <select id="browser-task-class" className="w-full rounded-lg border border-[var(--border)] p-2"
      disabled={busy} value={classId} onChange={event => enterClass(event.target.value)}>
      {classes.map(c => <option key={c.class_id} value={c.class_id}>{[c.name,gradeLabel(c.grade_level)].filter(Boolean).join(' · ')}</option>)}
    </select>
    {state.messages.length === 0 && <p>Ask Lulia to find a teaching resource, use class results, or prepare an assignment.</p>}
    <div aria-live="polite" className="space-y-2 max-h-72 overflow-auto">
      {state.messages.map((m,i) => <p key={i} className="rounded-lg bg-[var(--warm-card)] p-2"><strong>{m.role === 'user' ? 'You' : 'Lulia'}</strong> · {m.text}</p>)}
    </div>
    <form onSubmit={e => { e.preventDefault(); if (message.trim() && !busy) { setPracticePanel(''); task.command(message); setMessage(''); } }} className="space-y-2">
      <label htmlFor="browser-command" className="font-semibold">What would you like Lulia to do?</label>
      <textarea id="browser-command" rows={2} maxLength={800} value={message} onChange={e => setMessage(e.target.value)}
        placeholder="Make a Friday practice sheet from my IXL results" className="w-full rounded-lg border border-[var(--border)] p-2" />
      <div className="flex gap-2 flex-wrap"><Primary type="submit" disabled={busy || !message.trim()}>Ask Lulia</Primary>
        {!showImport && providers.length > 0 && <Quiet type="button" disabled={busy} onClick={() => setImporting(true)}>Use class results</Quiet>}
        {!reviewingStudent && growthProviders.length > 0 && <Quiet type="button" disabled={busy} onClick={() => setPracticePanel('student')}>Review student practice</Quiet>}
        {!showingHistory && <Quiet type="button" disabled={busy} onClick={() => setPracticePanel('history')}>Practice history</Quiet>}
        {!['idle','done','stopped','site_saving','site_save_error','site_paused','worksheet_pending','worksheet_delayed','worksheet_failed','worksheet_unavailable'].includes(state.phase) && <Quiet type="button" onClick={() => {setPracticePanel(''); task.stop();}}>Stop task</Quiet>}
      </div>
    </form>
    {(state.status || linkError) && <p role="status">{linkError || state.status}</p>}
    <Link href="/billing#browser-tasks" className="inline-block font-semibold underline">My browser task costs and credits</Link>
    {state.phase === 'review_video' && state.videoReview && <section aria-label="Review video"
      className="space-y-2 rounded-xl border border-[var(--border)] bg-[var(--warm-card)] p-3">
      <h3 className="font-bold">Review this video for {className} · {gradeLabel(state.videoReview.grade_level)}</h3>
      <a className="underline" href={state.videoReview.url} target="_blank" rel="noopener noreferrer">{state.videoReview.title}</a>
      <p>{state.videoReview.reason}</p>
      <div className="flex flex-wrap gap-2">
        <Primary type="button" onClick={() => task.decideVideo(state.videoReview.id,true)}>
          Use this video for {className} · {gradeLabel(state.videoReview.grade_level)}</Primary>
        <Quiet type="button" onClick={() => task.decideVideo(state.videoReview.id,false)}>Skip this video</Quiet>
      </div>
    </section>}
    {state.phase === 'video_skipped' && <Primary type="button" onClick={() => task.findAnotherVideo()}>
      Find another video for {className}
    </Primary>}
    {state.phase === 'site_attach' && <Quiet onClick={task.attachSite}>Continue on the attached tab</Quiet>}
    {state.phase === 'site_save_error' && <Quiet onClick={task.retrySiteSave}>Retry saving the result</Quiet>}
    {(showingHistory || state.phase === 'review_class_growth' || state.growthReportId || importProvider === 'ixl') &&
      (growthProviders.includes('ixl') ? <Link className="block font-bold underline" href={growthReportHref(classId,
        state.phase === 'review_class_growth' ? {taskId:state.taskId} : {reportId:state.growthReportId})}>
        {state.growthReportId && state.phase !== 'review_class_growth' ? 'Open saved class growth report' : 'IXL class growth reports'}
      </Link> : state.phase === 'review_class_growth' && <p>IXL class growth reports are unavailable for this class.</p>)}
    {reviewingStudent && <PracticeReviewStep key={classId + state.taskId + (comparePlan?.id || '')} classId={classId} providers={growthProviders}
      requested={comparePlan?.provider || (state.phase === 'review_student_practice' ? state.proposal?.requested_provider || state.attachedProvider : null)}
      task={task} plans={practiceData?.plans} initialPlan={comparePlan}
      onSaved={async show => {setPracticePanel(show || comparePlan ? 'history' : ''); await refreshPractice();}} />}
    {showingHistory && (practiceData
      ? <PracticeHistory key={'practice-' + classId} classId={classId} enabledProviders={growthProviders} insightProviders={[...growthProviders,...providers]} data={practiceData}
          showProviderSteps={showProviderSteps} clearProviderSteps={clearProviderSteps}
          refresh={refreshPractice} onCompare={plan => setPracticePanel('compare:' + plan.id)}
          onUse={plan => { setPracticePanel(''); return task.usePlan(plan); }} />
      : <p role="status">{practiceError || 'Loading practice history…'} {practiceError && <Quiet onClick={refreshPractice}>Retry history</Quiet>}</p>)}
    {(showingHistory || requestedSiteResult) && <SiteWorkHistory key={'sites-' + classId} classId={classId} resultId={requestedSiteResult} latestId={state.siteResult?.run_id}
      onUse={siteResult => task.command('Make a follow-up worksheet using this saved teaching-site result.',{siteResult})}/>}
    {practicePanel && !['review_student_practice','practice_history'].includes(state.phase) &&
      <Quiet onClick={() => setPracticePanel('')}>{practicePanel === 'history' ? 'Close practice history' : 'Close student review'}</Quiet>}
    {state.practice?.status === 'verified' && <Quiet disabled={busy} onClick={() => task.command('Make a follow-up activity for the practice assignment you just verified.')}>Make follow-up practice in Create</Quiet>}
    {extensionUpdateRequired ? <p role="status">Update the Lulia browser extension and reload this dashboard to use a teaching tab.</p>
      : state.phase === 'find_resource' && !ready && <p>The browser extension must be installed and connected to this class.</p>}
    {showImport && (availableProviders.length ? <ReportFileReview key={state.taskId} classId={classId} className={className} allowedProviders={availableProviders}
      onUseBrowserEvidence={async fact => {
        const accepted = await task.evidence(fact);
        if (accepted !== false) { setImporting(false); closeImport(); }
        return accepted;
      }} />
      : <p>{requestedProvider ? (requestedProvider === 'ixl' ? 'IXL' : 'Quill') + ' report sharing is unavailable for this class.' : 'Report sharing is unavailable for this class.'}</p>)}
    {showImport && state.phase !== 'review_export' && <Quiet onClick={() => {setImporting(false); closeImport();}}>Close report review</Quiet>}
    {state.fact && !state.dismissed && <div className="space-y-2 rounded-xl border border-[var(--border)] p-3">
      <h3 className="font-bold">A next step for this class</h3>
      <p>{factSummary(state.fact)}</p>
      <p>{state.fact.numerator > 0 ? 'A short warm-up can check whether the class still needs practice.' : 'Try an extension problem to see whether the class can transfer the skill.'}</p>
      {sourceHelp && <a className="underline" href={sourceHelp.href} target="_blank" rel="noreferrer">{sourceHelp.label}</a>}
      <div className="flex flex-wrap gap-2"><Quiet disabled={busy} onClick={() => task.command(state.fact.numerator
        ? 'Make a short warm-up using these reviewed class results.' : 'Make an extension problem using these reviewed class results.')}>
        {state.fact.numerator ? 'Make a warm-up' : 'Make an extension problem'}</Quiet>
        <Quiet disabled={busy} onClick={() => task.command('Add this recommendation to Week Plan for this class.')}>Add to Week Plan</Quiet>
        <Quiet disabled={state.saved} onClick={task.save}>{state.saved ? 'Saved in Today' : 'Save for later in Today'}</Quiet>
        <Quiet onClick={task.dismiss}>Dismiss suggestion</Quiet></div>
    </div>}
    {foundVideo && !showMaterial && <p className="space-y-1">
      <strong className="block">{foundVideo.title}</strong>
      <a className="block break-all underline" href={foundVideo.url} target="_blank" rel="noopener noreferrer">{foundVideo.url}</a>
    </p>}
    {videoResult.videoChoicePending && foundVideo && <div className="flex flex-wrap gap-2" role="group" aria-label="Choose what to do with this video">
      <Quiet type="button" onClick={() => task.chooseVideo('another',state.taskId,foundVideo.url)}>Find another</Quiet>
      <Quiet type="button" onClick={() => task.chooseVideo('worksheet',state.taskId,foundVideo.url)}>Make a worksheet</Quiet>
      <Quiet type="button" onClick={() => task.chooseVideo('slides',state.taskId,foundVideo.url)}>Make slides with questions</Quiet>
    </div>}
    {showMaterial && <Link className="block font-bold underline" href={'/create?thread=' + encodeURIComponent(state.material.thread_id)}>
      {awaitingWorksheet(state.worksheetState) ? 'Check worksheet progress in Create' :
        state.worksheetState === 'failed' ? 'View this attempt in Create' : state.material.video ? 'Open worksheet in Create' : 'Open material in Create'}</Link>}
    {showMaterial && state.material?.video && <VideoWorksheetSource video={state.material.video} printable={state.worksheetState === 'ready'} />}
    {videoResult.worksheetAssignmentId && <Link className="block font-bold underline"
      href={'/assignments/' + videoResult.worksheetAssignmentId + '?export=student-slides'}>Student slides for Chromebooks</Link>}
    {!videoResult.videoChoicePending && videoResult.canCreateVideoSlides && <Quiet type="button" onClick={task.createVideoSlides}>Create teaching slides with questions</Quiet>}
    {videoResult.videoSlidesId && <Link className="block font-bold underline" href={'/assignments/' + videoResult.videoSlidesId}>Open teaching slides in Lulia</Link>}
    {state.phase === 'worksheet_failed' && <Primary type="button" onClick={task.retryWorksheet}>Retry worksheet with this video</Primary>}
    {state.staged && <Link className="block font-bold underline" href="/next-week">Review in Week Plan</Link>}
    {state.phase === 'prepare_classroom' && !awaitingWorksheet(state.worksheetState) && state.material?.assignment_id && <ClassroomStep key={state.material.assignment_id} material={state.material}
      dueDate={state.dueDate} dueTime={state.dueTime} requestedCourse={state.requestedCourse}
      requireCourseChoice={state.requireCourseChoice} onPublished={task.published} />}
    {reviewUrl && <a className="flex items-center gap-1.5 font-bold underline" href={reviewUrl} target="_blank" rel="noreferrer">
      <GoogleIcon product="classroom" size={18} /> Open published assignment
    </a>}
    {state.phase === 'error' && <Quiet onClick={task.retry}>Retry</Quiet>}
    {state.messages.length > 0 && <button type="button" disabled={busy} className="underline" onClick={() => { task.reset(); setPracticePanel(''); setImporting(false); setMessage(''); open(); }}>Start a new task</button>}
  </section>;
}
