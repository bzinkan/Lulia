'use client';

// Teach it now (Phase 168; Brian, 2026-12-05: "im currently teaching cellular to multi cellular, on the last lesson and
// need to finsh. Then I will go to Matter and Motion"). A unit still to come goes into the class's plan ahead of the
// written units nobody has started, which keep their lessons and follow it. Its own lessons come with a tick for the
// ones already taught; with none, Lulia writes lessons for its standards not marked taught, on the days the teacher
// gives. Used on The year and on Lessons and units, so both say the same thing.

import { useState } from 'react';
import { Loader2 } from 'lucide-react';
import { daysText, teachLabel, teachLeftText, teachText } from '@/lib/yearPlan.mjs';

export default function TeachNow({ unit, busy = false, onConfirm, onCancel }) {
  const teach = unit.teach || {};
  const lessons = unit.lessons || [];
  const [ticked, setTicked] = useState([]);
  const [days, setDays] = useState(teach.days || 1);
  const most = Math.max(1, teach.max_days || teach.days || 1);
  const choices = Array.from({ length: most }, (_, i) => i + 1);
  const label = teachLabel(unit);
  return (
    <div role="group" aria-label={`${label}: ${unit.name}`} className="rounded-xl px-4 py-3 my-1.5 text-[13px]"
      style={{ background: '#FBF3E8', border: '1px solid #E5CDB0' }}>
      <p className="font-extrabold" style={{ color: 'var(--text-dark)' }}>{label}: {unit.name}?</p>
      <p className="mt-0.5" style={{ color: 'var(--text-mid)' }}>{teachText(unit)}</p>
      {lessons.length > 0 ? (
        <div className="mt-2">
          <p className="font-semibold" style={{ color: 'var(--text-dark)' }}>Tick the lessons the class has had already.</p>
          <ul className="mt-1 space-y-0.5">
            {lessons.map((lesson, index) => (
              <li key={index}>
                <label className="inline-flex items-center gap-2" style={{ color: 'var(--text-dark)' }}>
                  <input type="checkbox" disabled={busy} checked={ticked.includes(index)}
                    onChange={event => setTicked(prev => (event.target.checked ? [...prev, index] : prev.filter(i => i !== index)))} />
                  {index + 1}. {lesson.title}
                </label>
              </li>
            ))}
          </ul>
          <p className="mt-1 text-[12px]" style={{ color: 'var(--text-mid)' }}>Next Week starts at the first lesson not ticked.</p>
        </div>
      ) : (
        <div className="mt-2">
          <p style={{ color: 'var(--text-dark)' }}>{teachLeftText(unit)}</p>
          <label className="mt-1.5 inline-flex flex-wrap items-center gap-2 font-semibold" style={{ color: 'var(--text-dark)' }}>
            School days left for it
            <select aria-label="School days left for it" className="rounded-lg border bg-white px-2 py-1 text-[13px]"
              style={{ borderColor: 'var(--border)', color: 'var(--text-dark)' }} disabled={busy} value={days}
              onChange={event => setDays(Number(event.target.value))}>
              {choices.map(n => <option key={n} value={n}>{daysText(n)}</option>)}
            </select>
          </label>
        </div>
      )}
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <button type="button" disabled={busy}
          onClick={() => onConfirm(lessons.length ? { ticked } : { days })}
          className="action-primary inline-flex items-center gap-1.5 rounded-xl px-4 py-1.5 text-[13px] font-bold disabled:opacity-50">
          {busy && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
          {busy ? (lessons.length ? 'Moving it...' : 'Writing its lessons...') : label}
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
