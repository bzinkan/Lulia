'use client';

import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { Suspense } from 'react';
import { useClassContext } from '@/components/ClassContext';
import { useBrowserTask } from '@/components/lulia/BrowserTaskContext';
import ClassGrowthReview from '@/components/report-share/ClassGrowthReview';
import { useReportShareConfig } from '@/lib/useReportShareConfig';

function GrowthReportsWorkspace() {
  const searchParams = useSearchParams();
  const taskId = searchParams.get('task');
  const reportId = searchParams.get('report');
  const {teacherId,activeClassId,activeClass} = useClassContext();
  const config = useReportShareConfig();
  const browser = useBrowserTask();
  const enabled = config.browserAssistantEnabled && config.approvedProviders.includes('ixl')
    && config.approvedReportModes.ixl?.includes('growth');
  return <section aria-labelledby="growth-reports-title" className="mx-auto max-w-5xl space-y-5">
    <header className="space-y-2">
      <Link className="text-sm font-semibold underline" href="/dashboard">Back to dashboard</Link>
      <h1 id="growth-reports-title" className="font-serif text-3xl text-[var(--text-dark)]">IXL class growth reports</h1>
      {activeClass && <p className="text-sm text-[var(--text-mid)]">{activeClass.name}</p>}
    </header>
    {config.loading ? <p role="status">Loading class reports…</p> :
      enabled && activeClass ? <ClassGrowthReview key={[teacherId,activeClassId,taskId || ''].join(':')} classId={activeClassId}
        className={activeClass.name} defaultGrade={activeClass.grade_level} defaultSubject={activeClass.subject}
        initialReportId={reportId || undefined}
        onSaved={report => browser?.task.classGrowthSaved(report.id,taskId)}
        onMakeMaterial={browser && config.approvedReportModes.ixl.includes('lessons') && (report => browser.task.command('Make a follow-up worksheet using this saved IXL class growth report.',
          {growthReportId:report.id}))} /> :
        <p>IXL class growth reports are unavailable in this class.</p>}
  </section>;
}

export default function GrowthReportsPage() {
  return <Suspense fallback={<p role="status">Loading class reports…</p>}><GrowthReportsWorkspace/></Suspense>;
}
