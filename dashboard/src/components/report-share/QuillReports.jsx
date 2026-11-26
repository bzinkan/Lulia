'use client';

import Link from 'next/link';
import {useEffect, useState} from 'react';
import {apiFetch} from '@/lib/api';
import {quillReportHref, quillReportName} from '@/lib/growthReportLinks.mjs';
import ReportFileReview from './ReportFileReview';

export default function QuillReports({classId, className, open, reportId}) {
  const [reports, setReports] = useState(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    const query = classId ? '?' + new URLSearchParams({class_id:classId}) : '';
    setReports(null);
    setFailed(false);
    apiFetch('/api/v1/lulia/browser-coaching/quill-reports' + query, {signal:controller.signal})
      .then(result => { if (!controller.signal.aborted) setReports(result.reports); })
      .catch(() => { if (!controller.signal.aborted) setFailed(true); });
    return () => controller.abort();
  }, [classId, attempt]);

  const selected = open && reportId && reports?.find(report => report.id === reportId);
  return <section className="space-y-3 rounded-xl border border-[var(--border)] bg-[var(--warm-card)] p-4" aria-label="Quill reports">
    <h2 className="font-serif text-xl">Quill</h2>
    {selected && <article className="space-y-2 rounded-lg bg-[var(--warm-bg)] p-3">
      <h3 className="font-bold">{quillReportName(selected.fact)}</h3>
      <p>{selected.class_name} · {selected.fact.numerator} of {selected.fact.denominator} learners scored below {selected.fact.target}%.</p>
      <Link className="font-semibold underline" href={'/dashboard?' + new URLSearchParams({browser:'1',class:selected.class_id,coaching:selected.id})}>
        Use these class results with Lulia
      </Link>
    </article>}
    {open && reportId && reports && !selected && <p role="alert">This saved Quill report is unavailable in this class.</p>}
    {classId && (open && !reportId
      ? <ReportFileReview key={classId} classId={classId} className={className} allowedProviders={['quill']}
          onReportSaved={() => setAttempt(n => n + 1)}/>
      : <Link className="inline-block font-semibold underline" href={quillReportHref(classId)}>Import Quill report</Link>)}
    {failed ? <p role="alert">Couldn’t load Quill reports. <button className="underline" onClick={() => setAttempt(n => n + 1)}>Retry</button></p>
      : !reports ? <p role="status">Loading Quill reports…</p>
      : !reports.length ? <p>No saved Quill reports yet.</p>
      : <ul className="divide-y divide-[var(--border)]">{reports.map(report => <li key={report.id} className="py-2">
        <Link href={quillReportHref(report.class_id, report.id)} className="font-semibold underline" aria-current={report.id === selected?.id ? 'page' : undefined}>
          {quillReportName(report.fact)}
        </Link>
        <p className="text-sm text-[var(--text-mid)]">{report.class_name} · {report.fact.numerator} of {report.fact.denominator} below {report.fact.target}%</p>
      </li>)}</ul>}
  </section>;
}
