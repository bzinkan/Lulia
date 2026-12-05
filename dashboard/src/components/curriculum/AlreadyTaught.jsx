'use client';

// Already taught (Phase 166; Brian, 2026-12-05: "I already taught Rocks and Soil this year. probably went too fast on
// it"). A unit still to come that the class was taught before the year was planned: the server marks its standards
// taught and takes it out of the units still to come, and a review of it may wait later in the year. Used on The year
// and on Lessons and units, so both say the same thing.

import { useState } from 'react';
import { Loader2 } from 'lucide-react';
import { daysText, reviewPlaces, taughtText } from '@/lib/yearPlan.mjs';

const REVIEW_DAYS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10];

export default function AlreadyTaught({ unit, units, hasTest = true, busy = false, onConfirm, onCancel }) {
  const places = reviewPlaces(units, unit.key, hasTest);
  const [review, setReview] = useState(false);
  const [days, setDays] = useState(3);
  const [place, setPlace] = useState(places.initial);
  const field = 'rounded-lg border bg-white px-2 py-1 text-[13px]';
  const fieldStyle = { borderColor: 'var(--border)', color: 'var(--text-dark)' };
  return (
    <div role="group" aria-label={`Mark ${unit.name} as taught`} className="rounded-xl px-4 py-3 my-1.5 text-[13px]"
      style={{ background: '#F1F7F3', border: '1px solid #BFDCCD' }}>
      <p className="font-extrabold" style={{ color: 'var(--text-dark)' }}>Already taught {unit.name}?</p>
      <p className="mt-0.5" style={{ color: 'var(--text-mid)' }}>{taughtText(unit)}</p>
      <label className="mt-2 inline-flex items-center gap-2 font-semibold" style={{ color: 'var(--text-dark)' }}>
        <input type="checkbox" checked={review} disabled={busy} onChange={event => setReview(event.target.checked)} />
        Review it later in the year
      </label>
      {review && (
        <div className="mt-1.5 ml-6 flex flex-wrap items-center gap-2" style={{ color: 'var(--text-dark)' }}>
          <select aria-label="Days for the review" className={field} style={fieldStyle} disabled={busy} value={days}
            onChange={event => setDays(Number(event.target.value))}>
            {REVIEW_DAYS.map(n => <option key={n} value={n}>{daysText(n)}</option>)}
          </select>
          <select aria-label="Where the review goes" className={field} style={fieldStyle} disabled={busy} value={place}
            onChange={event => setPlace(event.target.value)}>
            {places.options.map(option => <option key={option.id} value={option.id}>{option.label}</option>)}
          </select>
          <span className="w-full text-[12px]" style={{ color: 'var(--text-mid)' }}>
            Lulia writes the review&apos;s lessons when its turn comes. You can move it like any unit.
          </span>
        </div>
      )}
      <div className="mt-3 flex flex-wrap gap-2">
        <button type="button" disabled={busy}
          onClick={() => onConfirm({ review_days: review ? days : 0, review_place: review ? place : null })}
          className="action-primary inline-flex items-center gap-1.5 rounded-xl px-4 py-1.5 text-[13px] font-bold disabled:opacity-50">
          {busy && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
          Mark it taught
        </button>
        <button type="button" disabled={busy} onClick={onCancel}
          className="rounded-xl border bg-white px-3 py-1.5 text-[13px] font-semibold disabled:opacity-50"
          style={{ borderColor: 'var(--border)', color: 'var(--text-dark)' }}>
          Cancel
        </button>
      </div>
    </div>
  );
}
