'use client';

import GoogleIcon from '@/components/GoogleIcon';
import { useState } from 'react';
import Link from 'next/link';
import { googleRequest } from '@/lib/googleIntegrations';
import { integrationError } from '@/lib/integrationHandoff.mjs';

function dayLabel(iso) {
  return new Date(`${iso}T12:00:00`).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' });
}

/**
 * Next Week's offer to plan from the class's linked Drive pacing sheet (Phase 74).
 * Using it makes the sheet the class's pacing map; Next Week then fills each day
 * from the sheet (its dates first, when it has them). A dated sheet shows the
 * lessons it recommends for the chosen week before the teacher taps (Phase 81).
 */
export default function DrivePacingOffer({ offer, disabled = false, onUsed }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  if (!offer || offer.status === 'in_use') return null;

  async function use() {
    setBusy(true);
    setError('');
    try {
      await googleRequest('/sources/' + encodeURIComponent(offer.source_id) + '/pacing/use', { method: 'POST' });
      onUsed?.();
    } catch (cause) {
      setError(integrationError(cause).message);
    }
    setBusy(false);
  }

  const what = `${offer.lessons} ${offer.lessons === 1 ? 'lesson' : 'lessons'}${offer.dated ? ', with dates' : ''}`;
  const week = offer.week?.days?.length ? offer.week : null;
  const weekUnits = week ? [...new Set(week.days.map(day => day.unit).filter(Boolean))].join(', then ') : '';
  return (
    <div className="rounded-xl px-4 py-3 mt-3 text-[13px]" style={{ background: 'var(--cream, #FFF7ED)', border: '1px solid var(--border)', color: 'var(--text-dark)' }}>
      {offer.status === 'map_exists' ? (
        <p>
          This class already has a pacing map. To plan from your Drive sheet “{offer.name}” instead, review it on{' '}
          <Link href="/curriculum" className="font-bold underline">Curriculum</Link>.
        </p>
      ) : (
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0 flex-1">
            {week && (
              <>
                <p className="font-bold">
                  {week.when === 'this_week' ? 'Lulia recommends from your calendar' : 'Your calendar has nothing this week. Next in it'}
                  {weekUnits ? `: ${weekUnits}` : ''}
                </p>
                <ul className="mt-1 mb-2 space-y-0.5" aria-label="Recommended lessons">
                  {week.days.map(day => (
                    <li key={day.date}>
                      <span className="font-semibold">{dayLabel(day.date)}</span>
                      {' · '}{day.title}{day.kind === 'assessment' ? ' (assessment)' : ''}
                    </li>
                  ))}
                </ul>
              </>
            )}
            <p style={week ? { color: 'var(--text-mid)' } : undefined}>
              {offer.status === 'changed'
                ? (offer.why === 'details'
                  ? <>Lulia has clearer unit and lesson names for “{offer.name}” ({what}). Your lesson choices stay as they are until you update.</>
                  : <>Your pacing guide “{offer.name}” changed in Drive ({what}).</>)
                : <>Plan from your pacing guide “{offer.name}” ({what}). {offer.dated ? 'Each week opens on the lessons it dates for that week, and you can change any day.' : 'Each week opens on the next lessons you have not taught.'}{offer.replaces === 'hmh' && ' It takes the place of the HMH lessons in My Plan.'}</>}
            </p>
          </div>
          <button type="button" className="action-primary inline-flex items-center gap-2 rounded-xl px-3 py-2 font-bold disabled:opacity-50" disabled={busy || disabled} onClick={use}>
            <GoogleIcon product="drive" size={18} onColor />
            {busy ? 'Saving…' : offer.status === 'changed' ? 'Update from Drive' : week ? 'Use these lessons' : 'Use my pacing guide'}
          </button>
        </div>
      )}
      {error && <p role="alert" className="mt-2" style={{ color: 'var(--red, #B91C1C)' }}>{error}</p>}
    </div>
  );
}
