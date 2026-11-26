'use client';

import { useEffect, useState } from 'react';
import { apiFetch } from '@/lib/api';
import styles from './AccountPages.module.css';
import { formatGenerationTime } from '@/lib/browserPilotReport.mjs';

const usd = new Intl.NumberFormat('en-US', {style:'currency', currency:'USD', minimumFractionDigits:2, maximumFractionDigits:10});
const labels = {
  make_video_slides:'Video presentation', find_video:'Find a video',
  answer:'Answer a question', clarification:'Clarify a request', planning:'Plan a task',
  make_video_worksheet:'Video worksheet', prepare_classroom:'Prepare Classroom work', make_material:'Create material',
  review_class_growth:'Class growth report', review_student_practice:'Student practice review',
  assign_site_practice:'Assign practice', work_on_site:'Work on a site', review_export:'Review an export',
  find_resource:'Find a resource', practice_history:'Practice history', stage_next_week:'Plan next week',
};

export default function BrowserTaskUsage() {
  const [month, setMonth] = useState(() => new Date().toISOString().slice(0,7));
  const [refresh, setRefresh] = useState(0);
  const [report, setReport] = useState(null);
  const [error, setError] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setReport(null);
    setError(false);
    if (month) apiFetch('/api/v1/billing/browser-tasks?month=' + encodeURIComponent(month), {signal:controller.signal})
      .then(data => { if (!controller.signal.aborted) setReport(data); })
      .catch(() => { if (!controller.signal.aborted) setError(true); });
    return () => controller.abort();
  }, [month,refresh]);

  const tasks = report?.tasks ?? [];
  const used = tasks.reduce((total, row) => total + Number(row.credits_used), 0);
  const projected = tasks.reduce((total, row) => total + Number(row.projected_credits), 0);
  const activeDays = new Set(tasks.map(row => new Date(row.started_at).toISOString().slice(0,10))).size;
  return <section className={styles.section + ' mb-6'} aria-labelledby="browser-usage-title">
    <div className={styles.sectionHeading}><h2 id="browser-usage-title">Browser task costs and credits</h2></div>
    <div className={styles.actions}>
      <label>Task start month (UTC) <input className="rounded-lg border px-2 py-1" type="month" value={month}
        onChange={event => setMonth(event.target.value)} /></label>
      <button type="button" className={styles.rowButton} onClick={() => setRefresh(n => n + 1)}>Refresh task costs</button>
    </div>
    {error && <p className={styles.error} role="alert">Task costs could not load. Refresh to try again.</p>}
    {!report && !error && month && <p role="status">Loading task costs…</p>}
    {report && (tasks.length ? <>
      <p className="my-2"><strong>{used} credits used</strong> after refunds. Completed materials would use {projected} credits
        at current rates, averaging {Number((projected / activeDays).toFixed(1))} per active testing day.</p>
      {!report.credits_enforced && <p className={styles.hint}>Automatic credit deductions for assignment generation are currently off.</p>}
      <p className={styles.hint}>Metered cost uses reported provider usage. Billed cost appears when all recorded charges for a task have been matched.</p>
      <div className="mt-3 overflow-x-auto rounded-2xl border border-[var(--border)] bg-[var(--warm-card)]">
        <table className="w-full text-left text-sm" aria-label="Your browser tasks">
          <thead><tr>{['Started','Task','Outcome','Active time','Waiting for teacher','Site steps','Model calls','Video choice to ready','Metered cost','Billed cost','Credits used','Credits at current rates'].map(
            title => <th key={title} scope="col" className="p-2">{title}</th>)}</tr></thead>
          <tbody>{tasks.map(row => <tr key={row.task_id} className="border-t">
            <td className="p-2"><time dateTime={row.started_at}>{new Date(row.started_at).toLocaleString()}</time></td>
            <td className="p-2">{labels[row.kind] ?? row.kind.replaceAll('_',' ')}</td>
            <td className="p-2 capitalize">{row.outcome.replaceAll('_',' ')}</td>
            <td className="p-2">{formatGenerationTime(row.active_seconds)}</td><td className="p-2">{formatGenerationTime(row.waiting_seconds)}</td>
            <td className="p-2">{row.site_steps ?? '—'}</td><td className="p-2">{row.calls ?? '—'}</td>
            <td className="p-2">{formatGenerationTime(row.generation_seconds)}</td>
            <td className="p-2">{row.metered_usd == null ? 'Unavailable' : usd.format(row.metered_usd)}</td>
            <td className="p-2">{row.actual_usd == null ? 'Unmatched' : usd.format(row.actual_usd)}</td>
            <td className="p-2">{row.credits_used}</td><td className="p-2">{row.projected_credits}</td>
          </tr>)}</tbody>
        </table>
      </div>
    </> : <p className={styles.empty}>You have no recorded browser tasks for this month.</p>)}
  </section>;
}
