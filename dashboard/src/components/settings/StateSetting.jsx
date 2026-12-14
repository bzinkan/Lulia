'use client';

import { useState } from 'react';
import { apiFetch } from '@/lib/api';
import { plainError } from '@/lib/plainError.mjs';
import { savedWithoutStandards } from '@/lib/stateStandards.mjs';
import { US_STATES, stateName } from '@/lib/usStates';
import { useAuth } from '@/components/AuthContext';

const select = 'rounded-xl border border-gray-200 bg-white px-3 py-2 text-sm text-gray-800 focus:border-orange-400 focus:outline-none';
const primary = 'rounded-xl bg-orange-600 px-4 py-2 text-sm font-medium text-white hover:bg-orange-700 disabled:opacity-50';
const quiet = 'text-sm font-medium text-gray-500 underline hover:text-gray-700 disabled:opacity-50';

/**
 * Settings > Account > State (Phase 141). The state was asked once, at sign-up, and nothing let a teacher change it,
 * though two pages said "in Settings". It names the standards Lulia reaches for first from now on; what was already
 * made keeps its standards, and the page says so. When Lulia does not have that state's list it says that too.
 */
export default function StateSetting() {
  const { teacher, refresh } = useAuth();
  const saved = String(teacher?.state_code || '').toUpperCase();
  const [editing, setEditing] = useState(false);
  const [choice, setChoice] = useState(saved);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState(null);
  const [error, setError] = useState(null);

  function open() {
    setChoice(saved); setNotice(null); setError(null); setEditing(true);
  }

  async function save(event) {
    event.preventDefault();
    if (!choice || choice === saved) { setEditing(false); return; }
    setBusy(true); setError(null);
    try {
      const result = await apiFetch('/api/v1/auth/me/state', { method: 'PUT', body: JSON.stringify({ state_code: choice }) });
      await refresh();
      setEditing(false);
      setNotice(result?.standards_loaded
        ? `Saved. Lulia reaches for ${stateName(choice)} standards first from now on. What you already made keeps the standards it was made with.`
        : savedWithoutStandards(stateName(choice)));
    } catch (e) {
      setError(plainError(e, "Lulia couldn't save your state. It is as it was."));
    } finally {
      setBusy(false);
    }
  }

  if (!editing) {
    return (
      <div>
        <span>{saved ? stateName(saved) : 'Not chosen yet'}</span>{' '}
        <button type="button" className={quiet} onClick={open}>{saved ? 'Change' : 'Choose your state'}</button>
        {notice && <p role="status" className="mt-1 text-sm text-green-700">{notice}</p>}
      </div>
    );
  }

  return (
    <form onSubmit={save} className="grid max-w-sm gap-2">
      <label className="grid gap-1 text-sm text-gray-700">
        <span className="sr-only">Your state</span>
        <select className={select} value={choice} onChange={(e) => setChoice(e.target.value)} disabled={busy} autoFocus>
          {!saved && <option value="">Choose your state</option>}
          {US_STATES.map(([code, name]) => <option key={code} value={code}>{name}</option>)}
        </select>
      </label>
      <p className="text-xs text-gray-500">
        Lulia reaches for your state&apos;s standards first. Changing it does not change units, taught marks or sheets you already have.
      </p>
      {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
      <div className="flex flex-wrap items-center gap-3">
        <button type="submit" className={primary} disabled={busy || !choice}>{busy ? 'Saving…' : 'Save'}</button>
        <button type="button" className={quiet} disabled={busy} onClick={() => setEditing(false)}>Cancel</button>
      </div>
    </form>
  );
}
