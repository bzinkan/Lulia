'use client';

import { useEffect, useRef, useState } from 'react';
import { Loader2, RefreshCw } from 'lucide-react';
import { dayNames, firstDay, replacedText, replacing, weekDates, weekdaysBefore } from '@/lib/startOver.mjs';

function todayIso() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}
function dayLabel(date) {
  return new Date(`${date}T12:00:00`).toLocaleDateString(undefined, { weekday: 'long', month: 'short', day: 'numeric' });
}

/** The sheets that stay because the teacher used them, with how. */
function Kept({ keep }) {
  if (!keep.length) return null;
  return (
    <div className="mt-2">
      <p className="text-[13px]" style={{ color: 'var(--text-mid)' }}>
        {keep.length === 1 ? 'This sheet stays, because you used it:' : `These ${keep.length} sheets stay, because you used them:`}
      </p>
      <ul className="mt-1 max-h-28 overflow-y-auto list-disc pl-5 text-[12.5px]" style={{ color: 'var(--text-mid)' }}>
        {keep.map(sheet => <li key={sheet.assignment_id}>{sheet.title} ({sheet.why})</li>)}
      </ul>
    </div>
  );
}

/** Asks first, says what will go and what stays, and lets the teacher leave the days already taught alone. It offers
 * the later of today and the page's first day (`start`, Phase 138). */
export function StartOverDialog({ built, weekDate, start = null, onClose, onStart }) {
  const [from, setFrom] = useState(() => [firstDay(weekDate, todayIso()), start].filter(Boolean).sort().at(-1));
  const panel = useRef(null);

  useEffect(() => {
    const before = document.activeElement;
    panel.current?.focus();
    const onKey = event => { if (event.key === 'Escape') onClose(); };
    window.addEventListener('keydown', onKey);
    return () => { window.removeEventListener('keydown', onKey); before?.focus?.(); };
  }, []);

  const left = weekdaysBefore(weekDate, from);
  const gone = replacing(built, from);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4" style={{ background: 'rgba(43,27,23,0.45)' }} onClick={onClose}>
      <div ref={panel} tabIndex={-1} role="dialog" aria-modal="true" aria-labelledby="start-over-title" onClick={e => e.stopPropagation()}
        className="w-full max-w-[520px] max-h-[88vh] overflow-y-auto rounded-2xl p-6 outline-none" style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
        <h2 id="start-over-title" className="font-serif text-[22px]" style={{ color: 'var(--text-dark)' }}>Start this week over?</h2>
        <p className="mt-1 text-[13px]" style={{ color: 'var(--text-mid)' }}>
          Lulia builds a new preview from what is on this page now: your lessons, note, pack setup and practice.
        </p>

        <label htmlFor="start-over-from" className="mt-4 block text-[12px] font-bold" style={{ color: 'var(--text-mid)' }}>First day to replace</label>
        <select id="start-over-from" value={from} onChange={e => setFrom(e.target.value)}
          className="mt-1 w-full rounded-xl px-3 py-2 text-[14px]" style={{ border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' }}>
          {weekDates(weekDate).map(date => <option key={date} value={date}>{dayLabel(date)}</option>)}
        </select>
        {left.length > 0 && (
          <p className="mt-1 text-[12.5px]" style={{ color: 'var(--text-mid)' }}>{dayNames(left)} {left.length === 1 ? 'stays' : 'stay'} as {left.length === 1 ? 'it is' : 'they are'}.</p>
        )}

        <div className="mt-4 rounded-xl px-4 py-3" style={{ background: 'var(--cream)', border: '1px solid var(--border)' }}>
          {!built ? (
            <p className="flex items-center gap-2 text-[13px]" style={{ color: 'var(--text-mid)' }}><Loader2 className="w-4 h-4 animate-spin" /> Checking what you built...</p>
          ) : gone ? (
            <>
              <p className="text-[13.5px] font-semibold" style={{ color: 'var(--text-dark)' }}>
                When you approve the new week, it replaces {replacedText(gone)}.
              </p>
              <Kept keep={gone.keep} />
            </>
          ) : (
            <p className="text-[13.5px]" style={{ color: 'var(--text-dark)' }}>Nothing is built from that day on, so nothing is replaced.</p>
          )}
          <p className="mt-2 text-[13px]" style={{ color: 'var(--text-mid)' }}>
            Until then, the week you built stays on your Calendar. Your students, scans, grades, and anything in Google Drive or Classroom are never touched.
          </p>
        </div>
        {built?.busy && (
          <p role="status" className="mt-3 text-[13px]" style={{ color: 'var(--amber)' }}>
            Lulia is still making sheets for this week. You can look at a new preview now, and approve it when they are done.
          </p>
        )}

        <div className="mt-5 flex flex-wrap justify-end gap-2">
          <button type="button" onClick={onClose} className="action-secondary rounded-xl px-4 py-2.5 text-sm font-bold">Cancel</button>
          <button type="button" onClick={() => onStart(from)} disabled={!built}
            className="action-primary inline-flex items-center gap-2 rounded-xl px-4 py-2.5 text-sm font-bold disabled:opacity-50">
            <RefreshCw className="w-4 h-4" /> Build a new preview
          </button>
        </div>
      </div>
    </div>
  );
}

/** Over a preview of a week that is already built, or over the page when its pack is not showing. */
export function BuiltWeekBanner({ built, preview, disabled, onKeep }) {
  const gone = preview ? replacing(built, preview) : null;
  if (preview && !gone) return null;
  return (
    <section className="rounded-card p-4 flex flex-wrap items-center justify-between gap-3" aria-label="The week you already built"
      style={{ background: 'var(--amber-bg, #FEF3C7)', border: '1px solid var(--border)' }}>
      <div className="text-[13px]" style={{ color: 'var(--text-dark)' }}>
        {gone ? (
          <p>
            <strong>This is a new preview.</strong> Approving it replaces {replacedText(gone)} from {dayNames([preview])} on
            {gone.keep.length > 0 && `; ${gone.keep.length === 1 ? 'the sheet you used stays' : `the ${gone.keep.length} sheets you used stay`}`}.
            {' '}The week you built stays on your Calendar until then.
          </p>
        ) : (
          <p><strong>You already built this week.</strong> It is still on your Calendar.</p>
        )}
      </div>
      <button type="button" onClick={onKeep} disabled={disabled} className="rounded-xl px-3 py-2 text-[13px] font-bold disabled:opacity-50"
        style={{ background: 'white', color: 'var(--text-dark)', border: '1px solid var(--border)' }}>
        {gone ? 'Keep the week I built' : 'Show the week I built'}
      </button>
    </section>
  );
}
