'use client';

import Link from 'next/link';
import { ArrowRight } from 'lucide-react';
import GoogleIcon from '@/components/GoogleIcon';
import { classroomAlertHref, classroomAlertLine, classroomHeading, classroomPending } from '@/lib/classroomAlerts.mjs';

function AssignmentLinks({ alerts }) {
  return (
    <ul className="divide-y divide-[var(--border)]">
      {alerts.map(alert => {
        const href = classroomAlertHref(alert);
        return (
          <li key={href}>
            <Link href={href} prefetch={false}
              className="group flex min-h-11 items-center gap-3 py-2 text-sm text-[var(--text-dark)]">
              <span className="min-w-0 flex-1 flex flex-col sm:flex-row sm:items-baseline sm:gap-4">
                <strong className="[overflow-wrap:anywhere]">{alert.title || (alert.source === 'forms' ? 'Google Forms quiz' : 'Classroom assignment')}</strong>
                <span className="text-[13px] text-[var(--text-mid)]">{classroomAlertLine(alert)}</span>
              </span>
              <span className="flex items-center gap-1 font-bold group-hover:underline">
                Review <ArrowRight size={16} aria-hidden />
              </span>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

/** Work that has arrived since grading, separate from drafts awaiting approval. */
export default function ClassroomAlerts({ alerts }) {
  const total = classroomPending(alerts);
  if (!total) return null;
  return (
    <section aria-labelledby="new-classroom-work"
      className="rounded-card border border-[var(--border)] bg-[var(--warm-card)] px-4 pt-3 pb-1 mb-4">
      <h2 id="new-classroom-work" aria-live="polite"
        className="flex items-center gap-2 font-serif text-[20px] text-[var(--text-dark)]">
        <GoogleIcon product={alerts.every(a => a.source === 'forms') ? 'forms' : 'classroom'} size={22} /> {classroomHeading(alerts)}
      </h2>
      <AssignmentLinks alerts={alerts.slice(0, 3)} />
      {alerts.length > 3 && (
        <details>
          <summary className="cursor-pointer py-2 text-sm font-bold">
            {alerts.length - 3} more {alerts.length === 4 ? 'assignment' : 'assignments'}
          </summary>
          <AssignmentLinks alerts={alerts.slice(3)} />
        </details>
      )}
    </section>
  );
}
