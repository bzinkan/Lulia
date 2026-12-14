'use client';
import { useEffect, useState } from 'react';
import { API_BASE } from '@/lib/api';
import { standardsNote, stateLoaded } from '@/lib/stateStandards.mjs';
import { stateName } from '@/lib/usStates';

// The states Lulia has standards for, asked once a page load. The route needs no sign-in, so it works on
// the sign-up form. A failed request is forgotten, so the next state picked asks again.
let asked = null;
function loadedStates() {
  if (!asked) {
    asked = fetch(`${API_BASE}/api/v1/standards/states`)
      .then((res) => (res.ok ? res.json() : Promise.reject(new Error(`standards/states ${res.status}`))))
      .then((body) => (Array.isArray(body?.states) ? body.states : Promise.reject(new Error('no list'))))
      .catch((error) => { asked = null; throw error; });
  }
  return asked;
}

/**
 * The message shown the moment a teacher picks their state, at sign-up and again in onboarding. It says whether
 * Lulia has that state's standards. It used to promise them to every state, and Lulia holds only some: a teacher
 * elsewhere is now told so, and what Lulia uses meanwhile. Until Lulia knows either way it promises neither.
 *
 * Renders a short prompt until a state is chosen.
 */
export default function StateStandardsNote({ stateCode }) {
  const [states, setStates] = useState(null);

  useEffect(() => {
    if (!stateCode || states) return undefined;
    let live = true;
    loadedStates().then((list) => { if (live) setStates(list); }).catch(() => {});
    return () => { live = false; };
  }, [stateCode, states]);

  if (!stateCode) {
    return (
      <span className="text-[11px] mt-1 block" style={{ color: 'var(--text-light, #A8A29E)' }}>
        Pick the state you teach in.
      </span>
    );
  }
  const note = standardsNote(stateName(stateCode), stateLoaded(states, stateCode));
  return (
    <span className="text-[12px] mt-1.5 block leading-snug" aria-live="polite"
      style={{ color: 'var(--text-mid, #78716C)' }}>
      {note.before}
      <strong style={{ color: 'var(--text-dark, #1C1917)' }}>{note.strong}</strong>
      {note.after}
    </span>
  );
}
