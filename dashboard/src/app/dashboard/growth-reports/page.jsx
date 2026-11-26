'use client';

import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { Suspense, useEffect, useRef } from 'react';
import { useClassContext } from '@/components/ClassContext';
import { useBrowserTask } from '@/components/lulia/BrowserTaskContext';
import ClassGrowthReview from '@/components/report-share/ClassGrowthReview';
import { useReportShareConfig } from '@/lib/useReportShareConfig';
import { growthReportHref } from '@/lib/growthReportLinks.mjs';

function GrowthReportsWorkspace() {
  const searchParams = useSearchParams();
  const router = useRouter();
  const taskId = searchParams.get('task');
  const reportId = searchParams.get('report');
  const importId = searchParams.get('import');
  const target = searchParams.get('class');
  const {teacherId,activeClassId,activeClass,classes,loading,setActiveClassId} = useClassContext();
  const owned = classes.filter(c => !c.teacher_id || c.teacher_id === teacherId);
  const targetExists = owned.some(c => c.class_id === target);
  const followed = useRef(null);
  useEffect(() => {
    if (loading || !targetExists) { followed.current=null; return; }
    if (target === activeClassId) { followed.current=target; return; }
    if (followed.current === target && activeClassId) router.replace(growthReportHref(activeClassId));
    else setActiveClassId(target);
  },[target,targetExists,activeClassId,loading,router,setActiveClassId]);
  const config = useReportShareConfig();
  const browser = useBrowserTask();
  const enabled = config.browserAssistantEnabled && config.approvedProviders.includes('ixl')
    && config.approvedReportModes.ixl?.includes('growth');
  return <section aria-labelledby="growth-reports-title" className="mx-auto max-w-5xl space-y-5">
    <header className="space-y-2">
      <Link className="text-sm font-semibold underline" href="/dashboard">Back to dashboard</Link>
      <h1 id="growth-reports-title" className="font-serif text-3xl text-[var(--text-dark)]">IXL class growth reports</h1>
      {enabled && activeClass && (!target || target === activeClassId) && <>
        <Link className="block text-sm underline" href={'/classes/' + encodeURIComponent(activeClassId) + '?tab=reports'}>
          Classes → {activeClass.name} → Reports → IXL
        </Link>
        {owned.length > 1 && <label className="block text-sm">Change class
          <select value={activeClassId} className="ml-2 rounded border p-2" onChange={e => router.push(growthReportHref(e.target.value))}>
            {owned.map(c => <option key={c.class_id} value={c.class_id}>{c.name}</option>)}
          </select></label>}
      </>}
    </header>
    {config.loading || loading ? <p role="status">Loading class reports…</p> :
      target && !targetExists ? <p role="alert">This class is unavailable. <Link className="underline" href="/classes">Choose a class</Link></p> :
      target && target !== activeClassId ? <p role="status">Opening the selected class…</p> :
      enabled && activeClass ? <ClassGrowthReview key={[teacherId,activeClassId,taskId || importId || '',reportId || ''].join(':')} classId={activeClassId}
        className={activeClass.name} defaultGrade={activeClass.grade_level} defaultSubject={activeClass.subject}
        initialReportId={reportId || undefined}
        onSaved={report => browser?.reportSaved(report.id,taskId)}
        onMakeMaterial={browser && config.approvedReportModes.ixl.includes('lessons') && (report => browser.task.command('Make a follow-up worksheet using this saved IXL class growth report.',
          {growthReportId:report.id}))} /> :
        <p>IXL class growth reports are unavailable in this class.</p>}
  </section>;
}

export default function GrowthReportsPage() {
  return <Suspense fallback={<p role="status">Loading class reports…</p>}><GrowthReportsWorkspace/></Suspense>;
}
