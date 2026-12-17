import { Bell, Loader2 } from 'lucide-react';
import { driveAccessLine } from '@/lib/classroomAlerts.mjs';
import { watchSummary } from '@/lib/classroomGrading.mjs';

const small = 'action-secondary rounded-xl px-3 py-2 text-[13px] font-bold disabled:opacity-50';
const muted = { color: 'var(--text-mid)' };

/** Agreement covers all linked classes. Choosing a file in Drive is a separate step. */
export function SlidesChecks({ data, disabled, onAccept }) {
  if (!data.slides_watch_enabled) return null;
  const consent = data.slides_consent_required;
  return (
    <section className="rounded-[14px] p-4 mb-4" aria-labelledby="slides-checks-heading"
      style={{ background: consent ? 'var(--amber-bg)' : 'rgba(78,140,150,0.10)', border: '1px solid var(--border)' }}>
      <h2 id="slides-checks-heading" className="font-bold text-[14px]" style={{ color: 'var(--text-dark)' }}>
        <Bell className="inline w-4 h-4 mr-1.5" aria-hidden />
        {consent ? 'Review automatic Slides checks' : 'Automatic Slides checks'}
      </h2>
      <p className="mt-1 text-[13px]" style={muted}>
        {consent ? 'With your agreement, Lulia will check' : 'Lulia checks'} graded Slides assignments hourly across all linked classes.
        This includes older assignments. Lulia checks for turn-ins and resubmissions and reads answer boxes in copies you choose in Google Drive.
        You get alerts for new answers once every question is filled in, even without a turn-in.
        Checks use no AI and never grade work.
      </p>
      {consent && <>
        <p className="mt-2 text-[13px]" style={muted}>
          These checks stay on while connected. Any existing Classroom turn-in alerts continue while you decide.
          By agreeing, you accept the updated{' '}
          <a href="/privacy" target="_blank" rel="noreferrer" className="font-bold underline">privacy policy</a>
          {' '}and allow these hourly checks.
        </p>
        <button type="button" className="action-primary rounded-xl px-3 py-2 mt-3 text-[13px] font-bold disabled:opacity-50"
          disabled={disabled} onClick={onAccept}>Agree and continue</button>
      </>}
    </section>
  );
}

/** Quiz alerts remain optional per class. Only quizzes can be stopped or extended. */
export function QuizWatch({ data, saving, disabled, onChange }) {
  if (typeof data.watch_enabled !== 'boolean') return null;
  const on = data.watch_enabled;
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-[14px] p-4 mb-4"
      style={{ background: on ? 'rgba(78,140,150,0.10)' : 'var(--warm-card)', border: '1px solid var(--border)' }}>
      <div className="flex-1 min-w-[min(100%,250px)]">
        <h2 className="font-bold text-[14px]" style={{ color: 'var(--text-dark)' }}>
          <Bell className="inline w-4 h-4 mr-1.5" aria-hidden />
          Quiz alerts for {data.class_name} {on && <span className="ml-1 text-[12px]" style={{ color: 'var(--teal)' }}>On</span>}
        </h2>
        <p className="mt-1 text-[13px]" style={muted}>
          Check for new and resubmitted Google Forms quizzes hourly for 30 days after grading.
          {!on && ' This includes quizzes graded in the past 30 days.'}
          {' '}By default, students must turn in their quiz in Classroom to trigger an alert.
        </p>
      </div>
      <button type="button" className={small} disabled={disabled} onClick={() => onChange(!on)}>
        {saving && <Loader2 className="inline w-4 h-4 mr-1 animate-spin" aria-hidden />}
        {on ? 'Turn off quiz alerts' : 'Turn on quiz alerts'}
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
  if (watch?.direct) return `${count} ${count === 1 ? 'copy' : 'copies'} with new work`;
  const word = watch?.source === 'forms' ? 'response' : 'submission';
  return `${count} new ${word}${count === 1 ? '' : 's'}`;
}

/** A short status for the list, and controls for just this assignment on its own page. */
export function WatchStatus({ watch, disabled, onChange, quiz, consentRequired }) {
  const { active, status, checked } = watchSummary(
    watch?.automatic && consentRequired ? { ...watch, consent_required: true } : watch,
  );
  const failed = active && watch?.failed;
  const direct = watch?.source === 'forms';
  const slidesFailure = watch?.automatic && 'Lulia couldn’t check some copies and will try again automatically.';
  if (!onChange) {
    if (!watch) return null;
    return (
      <span className="block text-[12.5px] mt-1" style={muted}>
        {watch.pending > 0 && <b className="mr-2" style={{ color: 'var(--coral-dark)' }}>{submissionCount(watch.pending, watch)}</b>}
        {failed ? slidesFailure || (direct ? 'Open quiz to check Drive access' : 'Classroom check failed') : status}
        {direct && watch.shared && ' · Shared across classes'}
        {watch.needs_access > 0 && <b className="block" style={{ color: 'var(--warm-brown)' }}>{driveAccessLine(watch.needs_access)}</b>}
      </span>
    );
  }
  return (
    <div className="flex flex-wrap items-center gap-2 mt-3 text-[13px]" style={muted}>
      <p className="flex-1 min-w-[min(100%,200px)]" role="status">
        {status || 'No checks scheduled'}{checked && ` · ${checked}`}
        {watch?.needs_access > 0 && <b className="block" style={{ color: 'var(--warm-brown)' }}>
          {driveAccessLine(watch.needs_access)}
        </b>}
        {failed && <span className="block font-semibold" style={{ color: 'var(--warm-brown)' }}>
          {slidesFailure || (direct ? 'Lulia couldn’t check Google Forms. Reopen this quiz and confirm access in Google Drive.'
            : 'Lulia couldn’t check Classroom this time.')}
        </span>}
      </p>
      {quiz && !watch?.automatic && <>
        {active && <button type="button" className={small} disabled={disabled} onClick={() => onChange('stop')}>Stop checking</button>}
        <button type="button" className={small} disabled={disabled} onClick={() => onChange(active ? 'extend' : 'start')}>
          {active ? 'Extend 30 days' : 'Check for 30 days'}
        </button>
      </>}
    </div>
  );
}
