'use client';
// A state's own standards for the class (Phase 124): the teacher's state, or any other state Lulia has.
import { useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { apiFetch } from '@/lib/api';
import { latestFor } from '@/lib/latestFor.mjs';
import { coverageLine } from '@/lib/stateStandards.mjs';
import { totalsLine } from '@/lib/standardsShelf.mjs';
import { stateName } from '@/lib/usStates';
import StandardsList, { LoadState } from './StandardsList';

/** `state` is the one to show; `onState` picks another, `version` changes after a taught mark anywhere. */
export default function StateStandards({ classId, className, courseName, state, onState, version, onOpen, onMark, marking }) {
  const [kept, setKept] = useState({ state: undefined, data: null, error: false });
  const latest = useRef(null);
  if (!latest.current) latest.current = latestFor();
  latest.current.open(state || 'home');

  async function load({ quiet = false } = {}) {
    const mine = latest.current.start(state || 'home');
    if (!mine()) return;
    if (!quiet) setKept({ state, data: null, error: false });
    try {
      const data = await apiFetch(`/api/v1/classes/${classId}/intelligence/curriculum/state-standards${state ? `?state_code=${state}` : ''}`);
      if (mine()) setKept({ state, data, error: false });
    } catch {
      if (mine()) setKept((now) => ({ ...now, state, error: true }));
    }
  }
  useEffect(() => { load(); }, [classId, state]); // eslint-disable-line react-hooks/exhaustive-deps
  const seen = useRef(version);
  useEffect(() => { if (seen.current !== version) { seen.current = version; load({ quiet: true }); } }, [version]); // eslint-disable-line react-hooks/exhaustive-deps

  const data = kept.state === state ? kept.data : null;
  if (!data) return <LoadState error={kept.state === state && kept.error} onRetry={() => load()} what={`${state ? stateName(state) : 'your state'}’s standards`} />;

  const states = [...new Set([...data.states, data.home_state, data.state_code].filter(Boolean))].sort();
  return (
    <div className="space-y-4">
      <div className="rounded-card p-5 flex flex-wrap items-start justify-between gap-4" style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
        <div className="min-w-0 flex-1">
          <p className="text-[15px] font-bold" style={{ color: 'var(--text-dark)' }}>{totalsLine(data.totals) || `No standards for ${courseName || className || 'this class'}`}</p>
          <p className="text-[13px] mt-0.5" style={{ color: 'var(--text-mid)' }}>
            {[data.framework_name, data.subject && `${data.subject} ${data.class_grade}`].filter(Boolean).join(' · ')}
          </p>
          {coverageLine(data.coverage) && (
            <p className="text-[13px] mt-1" style={{ color: 'var(--text-mid)' }}>
              {coverageLine(data.coverage)}
              {data.coverage.status === 'verified' && data.coverage.source_url && (
                <> · <a className="font-bold underline underline-offset-2" href={data.coverage.source_url}
                  target="_blank" rel="noreferrer">View source</a></>
              )}
            </p>
          )}
          {data.note && <p className="text-[13px] mt-2 rounded-lg px-3 py-2" style={{ background: 'var(--amber-bg, #FEF3C7)', color: 'var(--text-dark)' }}>{data.note}</p>}
          {data.home_state && data.state_code !== data.home_state && (
            <p className="text-[13px] mt-2" style={{ color: 'var(--text-mid)' }}>
              Looking at {stateName(data.state_code)}. Planning and sheets still follow {stateName(data.home_state)}.{' '}
              <button type="button" onClick={() => onState(null)} className="font-bold underline underline-offset-2">Back to {stateName(data.home_state)}</button>
            </p>
          )}
        </div>
        {states.length > 1 && (
          <label className="text-[12px] font-bold" style={{ color: 'var(--text-mid)' }}>
            State
            <select value={data.state_code || ''} onChange={(e) => onState(e.target.value === data.home_state ? null : e.target.value)}
              className="block mt-1 rounded-xl px-3 py-2 text-[14px] font-normal" style={{ border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' }}>
              {!data.state_code && <option value="">Choose a state…</option>}
              {states.map((code) => <option key={code} value={code}>{stateName(code)}</option>)}
            </select>
          </label>
        )}
      </div>
      {data.units.length > 0
        ? <StandardsList key={data.state_code} units={data.units} onOpen={onOpen} onMark={onMark} marking={marking} />
        : (!courseName || !data.state_code || data.available_tier) && !(data.note && data.state_code && !courseName) && (
          <p className="text-[14px]" style={{ color: 'var(--text-mid)' }}>
            {!data.state_code ? <>Add your state in <Link href="/settings" className="font-bold underline underline-offset-2">Settings</Link> to see its standards here.</>
              : courseName ? `Choose course standards above to see coverage for ${courseName}.` : `Lulia has no ${stateName(data.state_code)} standards for ${data.subject || 'this subject'}${data.class_grade ? `, grade ${data.class_grade}` : ''}. They are listed by the class’s subject and grade.`}
          </p>
        )}
    </div>
  );
}
