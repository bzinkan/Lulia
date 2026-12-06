'use client';

// Days kept for the teacher's own plans (Phase 169; Brian, 2026-12-06: "I want two days out of the week just me
// creating a project for the students ... i dont need Lulias help with creating the project"). Asked first, kept on
// Keep, then the preview is built again from the days left, so its lessons move off the teacher's days.

import { useState } from 'react';
import { Loader2 } from 'lucide-react';
import { keepEffect, keepQuestion, namesText } from '@/lib/ownDays.mjs';

const BOX = { background: 'var(--cream)', borderColor: 'var(--border)', color: 'var(--text-dark)' };

export default function OwnDaysCard({ card, disabled, onKeep, onRebuild, onGiveBack, onCancel }) {
  const [label, setLabel] = useState('');
  const { stage, dates, remaining = [], busy, error } = card;

  if (stage === 'outside' || stage === 'closed') {
    return (
      <div className="mt-3 rounded-xl border px-3 py-2.5 text-[13px]" style={BOX}>
        <p><strong>Nothing kept.</strong>{' '}
          {stage === 'outside'
            ? 'That day isn’t in the week on screen. Open its week, or mark it on the Calendar.'
            : 'That day isn’t a teaching day of this preview.'}
        </p>
        <div className="mt-1 flex flex-wrap gap-x-4">
          <a href="/calendar" className="font-bold underline">Calendar</a>
          <button type="button" onClick={onCancel} className="font-bold underline">Close</button>
        </div>
      </div>
    );
  }

  if (stage === 'kept') {
    const all = remaining.length === 0;
    return (
      <div role="status" className="mt-3 rounded-xl border px-3 py-2.5 text-[13px]" style={BOX}>
        <p className="font-bold">{namesText(dates)} {dates.length === 1 ? 'is' : 'are'} yours now.</p>
        <p className="mt-0.5" style={{ color: 'var(--text-mid)' }}>
          {all
            ? 'That was every teaching day of this preview, so there is nothing here for Lulia to build.'
            : `Build the preview again for ${namesText(remaining)} so Lulia’s lessons move off your days. `
              + 'Until then this preview can’t be approved.'}
        </p>
        {error && <p className="mt-1" style={{ color: 'var(--red, #991b1b)' }}>{error}</p>}
        <div className="mt-2 flex flex-wrap items-center gap-3">
          {!all && (
            <button type="button" onClick={onRebuild} disabled={disabled || busy}
              className="action-primary rounded-xl px-3 py-2 text-[12px] font-bold">
              {disabled ? 'Getting the week ready…' : 'Build the preview again'}
            </button>
          )}
          <button type="button" onClick={onGiveBack} disabled={busy}
            className="px-2 py-2 text-[12px] font-bold underline disabled:opacity-50">
            {busy ? 'Giving them back…' : 'Undo'}
          </button>
        </div>
      </div>
    );
  }

  return (
    <div role="group" aria-label={keepQuestion(dates)} className="mt-3 rounded-xl border px-3 py-2.5 text-[13px]" style={BOX}>
      <p className="font-bold">{keepQuestion(dates)}</p>
      <p className="mt-0.5" style={{ color: 'var(--text-mid)' }}>{keepEffect(dates)}</p>
      {card.rest && (
        <p className="mt-1" style={{ color: 'var(--text-mid)' }}>
          The rest of your message wasn’t sent to Lulia. Send it again after this if it asks for another change.
        </p>
      )}
      <label className="block mt-2 text-[12px] font-semibold" style={{ color: 'var(--text-mid)' }}>
        What is it? (optional, shown on your Calendar)
        <input value={label} onChange={event => setLabel(event.target.value.slice(0, 60))} disabled={busy}
          placeholder="Class project" className="mt-1 w-full rounded-lg border px-2 py-1.5 text-[13px]"
          style={{ borderColor: 'var(--border)', background: 'white', color: 'var(--text-dark)' }} />
      </label>
      {error && <p className="mt-1" style={{ color: 'var(--red, #991b1b)' }}><strong>Nothing kept.</strong> {error}</p>}
      <div className="mt-2 flex flex-wrap items-center gap-3">
        <button type="button" onClick={() => onKeep(dates, label.trim())} disabled={disabled || busy}
          className="action-primary rounded-xl px-3 py-2 text-[12px] font-bold inline-flex items-center gap-1.5">
          {busy && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
          {dates.length === 1 ? 'Keep it as mine' : 'Keep them as mine'}
        </button>
        <button type="button" onClick={onCancel} disabled={busy} className="px-2 py-2 text-[12px] font-bold underline disabled:opacity-50">
          Cancel
        </button>
      </div>
    </div>
  );
}
