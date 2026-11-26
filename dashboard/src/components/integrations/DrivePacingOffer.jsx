'use client';

import { useState } from 'react';
import Link from 'next/link';
import { googleRequest } from '@/lib/googleIntegrations';
import { integrationError } from '@/lib/integrationHandoff.mjs';

/**
 * Next Week's offer to plan from the class's linked Drive pacing sheet (Phase 74).
 * Using it makes the sheet the class's pacing map; Next Week then fills each day
 * from the sheet (its dates first, when it has them).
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
  return (
    <div className="rounded-xl px-4 py-3 mt-3 text-[13px]" style={{ background: 'var(--cream, #FFF7ED)', border: '1px solid var(--border)', color: 'var(--text-dark)' }}>
      {offer.status === 'map_exists' ? (
        <p>
          This class already has a pacing map. To plan from your Drive sheet “{offer.name}” instead, review it on{' '}
          <Link href="/curriculum" className="font-bold underline">Curriculum</Link>.
        </p>
      ) : (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p>
            {offer.status === 'changed'
              ? <>Your pacing guide “{offer.name}” changed in Drive ({what}).</>
              : <>Plan from your pacing guide “{offer.name}” ({what}). {offer.dated ? 'Each week opens on the lessons it dates for that week.' : 'Each week opens on the next lessons you have not taught.'}</>}
          </p>
          <button type="button" className="action-primary rounded-xl px-3 py-2 font-bold disabled:opacity-50" disabled={busy || disabled} onClick={use}>
            {busy ? 'Saving…' : offer.status === 'changed' ? 'Update from Drive' : 'Use my pacing guide'}
          </button>
        </div>
      )}
      {error && <p role="alert" className="mt-2" style={{ color: 'var(--red, #B91C1C)' }}>{error}</p>}
    </div>
  );
}
