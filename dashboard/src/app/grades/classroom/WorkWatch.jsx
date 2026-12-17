import { Bell, Loader2 } from 'lucide-react';
import { watchSummary } from '@/lib/classroomGrading.mjs';

const small = 'action-secondary rounded-xl px-3 py-2 text-[13px] font-bold disabled:opacity-50';
const muted = { color: 'var(--text-mid)' };

/** This choice belongs to the class, including assignments graded together. */
export function ClassWatch({ data, saving, disabled, onChange }) {
  if (typeof data.watch_enabled !== 'boolean') return null;
  const on = data.watch_enabled;
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-[14px] p-4 mb-4"
      style={{ background: on ? 'rgba(78,140,150,0.10)' : 'var(--warm-card)', border: '1px solid var(--border)' }}>
      <div className="flex-1 min-w-[min(100%,250px)]">
        <h2 className="font-bold text-[14px]" style={{ color: 'var(--text-dark)' }}>
          <Bell className="inline w-4 h-4 mr-1.5" aria-hidden />
          Late work alerts for {data.class_name} {on && <span className="ml-1 text-[12px]" style={{ color: 'var(--teal)' }}>On</span>}
        </h2>
        <p className="mt-1 text-[13px]" style={muted}>
          Lulia checks Classroom turn-ins and resubmissions hourly for 30 days after you grade here.
          {!on && ' This includes assignments graded in the past 30 days.'}
          {' '}Checks never open student files or grade work.
        </p>
      </div>
      <button type="button" className={small} disabled={disabled} onClick={() => onChange(!on)}>
        {saving && <Loader2 className="inline w-4 h-4 mr-1 animate-spin" aria-hidden />}
        {on ? 'Turn off for this class' : 'Turn on for this class'}
      </button>
      {on && typeof data.forms_watch_enabled === 'boolean' && (
        <div className="basis-full flex items-start gap-2.5 border-t border-[var(--border)] pt-3">
          <input id="direct-form-alerts" type="checkbox" disabled={disabled} checked={data.forms_watch_enabled}
            aria-describedby="direct-form-help" className="mt-0.5 h-4 w-4 shrink-0 accent-[var(--teal)]"
            onChange={event => onChange(true, event.target.checked)} />
          <div>
            <label htmlFor="direct-form-alerts" className="block cursor-pointer text-[14px] font-bold">
              Check Google Forms directly for this class
            </label>
            <p id="direct-form-help" className="mt-1 text-[13px]" style={muted}>
              Get alerts for new and updated quiz responses even when students skip Mark as done.
              Hourly checks of quizzes graded here read only response IDs and submission times.
              Shared quizzes can include responses from other classes.
            </p>
          </div>
        </div>
      )}
    </div>
  );
}

export function submissionCount(count, watch) {
  const word = watch?.source === 'forms' ? 'response' : 'submission';
  return `${count} new ${word}${count === 1 ? '' : 's'}`;
}

/** A short status for the list, and controls for just this assignment on its own page. */
export function WatchStatus({ watch, disabled, onChange }) {
  const { active, status, checked } = watchSummary(watch);
  const failed = active && watch?.failed;
  const direct = watch?.source === 'forms';
  if (!onChange) {
    if (!watch) return null;
    return (
      <span className="block text-[12.5px] mt-1" style={muted}>
        {watch.pending > 0 && <b className="mr-2" style={{ color: 'var(--coral-dark)' }}>{submissionCount(watch.pending, watch)}</b>}
        {failed ? (direct ? 'Open quiz to check Drive access' : 'Classroom check failed') : status}
        {direct && watch.shared && ' · Shared across classes'}
      </span>
    );
  }
  return (
    <div className="flex flex-wrap items-center gap-2 mt-3 text-[13px]" style={muted}>
      <p className="flex-1 min-w-[min(100%,200px)]" role="status">
        {status || 'No checks scheduled'}{checked && ` · ${checked}`}
        {failed && <span className="block font-semibold" style={{ color: 'var(--warm-brown)' }}>
          {direct ? 'Lulia couldn’t check Google Forms. Reopen this quiz and confirm access in Google Drive.'
            : 'Lulia couldn’t check Classroom this time.'}
        </span>}
      </p>
      {active && <button type="button" className={small} disabled={disabled} onClick={() => onChange('stop')}>Stop checking</button>}
      <button type="button" className={small} disabled={disabled} onClick={() => onChange(active ? 'extend' : 'start')}>
        {active ? 'Extend 30 days' : 'Check for 30 days'}
      </button>
    </div>
  );
}
