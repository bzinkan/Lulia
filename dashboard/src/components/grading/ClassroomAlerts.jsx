'use client';

import Link from 'next/link';
import { useState } from 'react';
import { ArrowRight, Loader2, X } from 'lucide-react';
import GoogleIcon from '@/components/GoogleIcon';
import { useLulia } from '@/components/lulia/LuliaContext';
import { googleJson } from '@/lib/googleIntegrations';
import {
  classroomAlertHref, classroomAlertLine, classroomDismissal, classroomHeading, classroomWaiting, dismissalNotice,
} from '@/lib/classroomAlerts.mjs';

function AssignmentLinks({ alerts, busy, onDismiss }) {
  return (
    <ul className="divide-y divide-[var(--border)]">
      {alerts.map(alert => {
        const href = classroomAlertHref(alert);
        const title = alert.title || (alert.source === 'forms' ? 'Google Forms quiz' : 'Classroom assignment');
        return (
          <li key={`${alert.course_id}.${alert.coursework_id}`} className="flex items-center gap-1 sm:gap-2">
            <Link href={href} prefetch={false}
              className="group flex min-h-11 min-w-0 flex-1 items-center gap-2 py-2 text-sm text-[var(--text-dark)]">
              <span className="min-w-0 flex-1 flex flex-col sm:flex-row sm:items-baseline sm:gap-4">
                <strong className="[overflow-wrap:anywhere]">{title}</strong>
                <span className={alert.needs_access || alert.consent_required
                  ? 'text-[13px] font-semibold text-[var(--warm-brown)]' : 'text-[13px] text-[var(--text-mid)]'}>{classroomAlertLine(alert)}</span>
              </span>
              <span className="flex items-center gap-1 font-bold group-hover:underline">
                Review <ArrowRight size={16} aria-hidden />
              </span>
            </Link>
            {alert.version && (
              <button type="button" aria-label={`Dismiss alert for ${title}`} title="Dismiss alert without changing grades"
                disabled={!!busy} onClick={() => onDismiss(alert)}
                className="grid h-11 w-11 shrink-0 place-items-center rounded-xl text-[var(--text-mid)] hover:bg-[var(--warm-bg)] hover:text-[var(--text-dark)] disabled:opacity-50">
                {busy === alert.version ? <Loader2 size={17} className="animate-spin" aria-hidden /> : <X size={17} aria-hidden />}
              </button>
            )}
          </li>
        );
      })}
    </ul>
  );
}

/** Work that has arrived since grading, separate from drafts awaiting approval. */
export default function ClassroomAlerts({ classId }) {
  const lulia = useLulia();
  const alerts = lulia?.today?.classroom_alerts;
  const [busy, setBusy] = useState(null);
  const [feedback, setFeedback] = useState(null);
  // A later refresh can replace this whole list, even when the class hasn't changed.
  const message = feedback && feedback.alerts === alerts && (
    <p role={feedback.error ? 'alert' : 'status'}
      className={feedback.error ? 'py-2 text-sm font-semibold text-[var(--coral-dark)]' : 'py-2 text-sm text-[var(--text-mid)]'}>
      {feedback.text}
    </p>
  );
  const total = classroomWaiting(alerts);
  if (!classId || !total) return message || null;
  const multiple = alerts.length > 1;
  const heading = classroomHeading(alerts);

  async function dismiss(alert) {
    const request = classroomDismissal(classId, alert ? [alert] : alerts);
    if (busy || !request) return;
    setBusy(alert?.version || 'all');
    setFeedback(null);
    try {
      const result = await googleJson('/classroom/work/dismiss', 'PUT', request);
      // Another submission may arrive mid-request. Only the refreshed list can
      // tell us which alerts, access notices and menu marks should remain.
      const today = await lulia.refresh();
      if (!today) {
        setFeedback({ alerts, error: true, text: 'Lulia couldn’t refresh the alerts. Reload this page to see the latest list.' });
      } else if (result.changed) {
        setFeedback({ alerts: today.classroom_alerts, text: dismissalNotice(result.changed) });
      }
    } catch {
      setFeedback({ alerts, error: true, text: 'Lulia couldn’t dismiss the selected alerts. Please try again.' });
    } finally {
      setBusy(null);
    }
  }

  return (
    <section aria-labelledby="new-classroom-work"
      className="rounded-card border border-[var(--border)] bg-[var(--warm-card)] px-4 pt-3 pb-1 mb-4">
      <div className="flex flex-wrap items-center justify-between gap-x-3">
        <h2 id="new-classroom-work" aria-live="polite"
          className="flex min-w-0 flex-1 items-center gap-2 font-serif text-[20px] text-[var(--text-dark)]">
          <GoogleIcon product={alerts.every(a => a.source === 'forms') ? 'forms' : 'classroom'} size={22} />
          {multiple ? 'Classroom alerts' : heading}
        </h2>
        {multiple && alerts.every(a => a.version) && (
          <button type="button" disabled={!!busy} onClick={() => dismiss()}
            title="Dismiss all alerts for this class without changing grades"
            className="inline-flex min-h-11 items-center gap-1 rounded-xl px-2 text-[13px] font-bold text-[var(--text-mid)] hover:bg-[var(--warm-bg)] disabled:opacity-50">
            {busy === 'all' && <Loader2 size={15} className="animate-spin" aria-hidden />}
            Dismiss all
          </button>
        )}
      </div>
      {multiple && <p aria-live="polite" className="pb-2 text-[13px] text-[var(--text-mid)]">{heading}</p>}
      {message}
      <AssignmentLinks alerts={alerts.slice(0, 3)} busy={busy} onDismiss={dismiss} />
      {alerts.length > 3 && (
        <details>
          <summary className="cursor-pointer py-2 text-sm font-bold">
            {alerts.length - 3} more {alerts.length === 4 ? 'assignment' : 'assignments'}
          </summary>
          <AssignmentLinks alerts={alerts.slice(3)} busy={busy} onDismiss={dismiss} />
        </details>
      )}
    </section>
  );
}
