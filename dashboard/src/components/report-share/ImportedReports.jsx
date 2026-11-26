'use client';

import Link from 'next/link';
import {useEffect, useState} from 'react';
import {apiFetch} from '@/lib/api';
import {growthReportHref, growthReportName} from '@/lib/growthReportLinks.mjs';
import QuillReports from './QuillReports';

export default function ImportedReports({classId, className, folders, provider, reportId}) {
  return <div className="space-y-4">
    {folders.includes('ixl') && provider !== 'quill' && <IXLReports classId={classId}/>}
    {folders.includes('quill') && <QuillReports classId={classId} className={className} open={provider === 'quill'} reportId={reportId}/>}
    {provider === 'quill' && !folders.includes('quill') && <p>Quill reports are unavailable for this class.</p>}
  </div>;
}

function IXLReports({classId}) {
  const [reports,setReports] = useState(null);
  const [error,setError] = useState(false);
  const [attempt,setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    const url = classId ? '/api/v1/lulia/practice/' + encodeURIComponent(classId) + '/growth-reports' : '/api/v1/lulia/imported-reports';
    setReports(null);
    setError(false);
    apiFetch(url,{signal:controller.signal}).then(data => {
      if (!controller.signal.aborted) setReports(data.reports);
    }).catch(() => { if (!controller.signal.aborted) setError(true); });
    return () => controller.abort();
  },[classId,attempt]);
  return <section className="rounded-xl border border-[var(--border)] bg-[var(--warm-card)] p-4 space-y-3" aria-label="IXL reports">
    <h2 className="font-serif text-xl">IXL</h2>
    {error ? <p role="alert">Couldn’t load imported reports. <button className="underline" onClick={() => setAttempt(n => n+1)}>Retry</button></p>
      : !reports ? <p role="status">Loading imported reports…</p>
      : !reports.length ? <p>No imported reports yet.</p>
      : <ul className="divide-y divide-[var(--border)]">{reports.map(r => <li className="py-2" key={r.id}>
        <Link className="font-semibold underline" href={growthReportHref(classId || r.class_id,{reportId:r.id})}>{growthReportName(r)}</Link>
        <p className="text-sm text-[var(--text-mid)]">{!classId && r.class_name + ' · '}Grade {r.grade} · {r.reviewed_count} of {r.student_count} learners with scores</p>
      </li>)}</ul>}
    {classId && <Link className="inline-block font-semibold underline" href={growthReportHref(classId)}>Import IXL Score Grid</Link>}
  </section>;
}
