'use client';
// A state's own standards for the class (Phase 124): the teacher's state, or any other state Lulia has.
import { useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { apiFetch } from '@/lib/api';
import { latestFor } from '@/lib/latestFor.mjs';
import StandardsCoverage from '@/components/StandardsCoverage';
import { localListReason, totalsLine } from '@/lib/standardsShelf.mjs';
import { stateName } from '@/lib/usStates';
import StandardsList, { LoadState } from './StandardsList';

/** `state` is the one to show; `onState` picks another, `version` changes after a taught mark anywhere. */
export default function StateStandards({ classId, className, courseName, state, onState, onOwn, version, onOpen, onMark, marking }) {
  const key = `${classId}:${state || 'home'}`;
  const [kept, setKept] = useState({ key: undefined, data: null, error: false });
  const latest = useRef(null);
  if (!latest.current) latest.current = latestFor();
  latest.current.open(key);

  async function load({ quiet = false } = {}) {
    const mine = latest.current.start(key);
    if (!mine()) return;
    if (!quiet) setKept({ key, data: null, error: false });
    try {
      const data = await apiFetch(`/api/v1/classes/${classId}/intelligence/curriculum/state-standards${state ? `?state_code=${state}` : ''}`);
      if (mine()) setKept({ key, data, error: false });
    } catch {
      if (mine()) setKept((now) => ({ key, data: now.key === key ? now.data : null, error: true }));
    }
  }
  useEffect(() => { load(); }, [classId, state]); // eslint-disable-line react-hooks/exhaustive-deps
  const seen = useRef(version);
  useEffect(() => { if (seen.current !== version) { seen.current = version; load({ quiet: true }); } }, [version]); // eslint-disable-line react-hooks/exhaustive-deps

  const data = kept.key === key ? kept.data : null;
  if (!data) return <LoadState error={kept.key === key && kept.error} onRetry={() => load()} what={`${state ? stateName(state) : 'your state'}’s standards`} />;

  const reason = onOwn && !courseName && !kept.error ? localListReason(data) : '';
  const states = [...new Set([...data.states, data.home_state, data.state_code].filter(Boolean))].sort();
  return (
    <div className="space-y-4">
      <div className="rounded-card p-5 flex flex-wrap items-start justify-between gap-4" style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
        <div className="min-w-0 flex-[1_1_18rem]">
          <p className="text-[15px] font-bold" style={{ color: 'var(--text-dark)' }}>{totalsLine(data.totals) || (reason === 'empty'
            ? `No selectable state standards for ${className || 'this class'}`
            : `No standards for ${courseName || className || 'this class'}`)}</p>
          <p className="text-[13px] mt-0.5" style={{ color: 'var(--text-mid)' }}>
            {[data.framework_name, data.subject && `${data.subject} ${data.class_grade}`].filter(Boolean).join(' · ')}
          </p>
          <StandardsCoverage review={data.coverage} inCurriculum />
          {data.note && <p className="text-[13px] mt-2 rounded-lg px-3 py-2" style={{ background: 'var(--amber-bg, #FEF3C7)', color: 'var(--text-dark)' }}>{data.note}</p>}
          {reason && (
            <div className="mt-3 flex flex-wrap items-center gap-3 rounded-xl border border-emerald-950/15 bg-[#edf2ec] p-3 text-[13px] leading-relaxed text-emerald-950">
              <div className="min-w-0 flex-[1_1_16rem] break-words">
                <strong>{reason === 'conflicts' ? 'All codes are on hold for automatic planning' : 'Have a list from your school?'}</strong>
                <p>{reason === 'conflicts' && 'Compare the conflicting entries below. '}
                  Check your uploads for {className || 'this class'} or add your school’s standards. Opening My Standards leaves your plan and taught marks unchanged.</p>
              </div>
              <button type="button" onClick={onOwn} aria-controls="curriculum-panel-own"
                className="min-h-11 rounded-lg bg-emerald-900 px-3 py-2 font-bold text-white hover:bg-emerald-950 focus-visible:outline-offset-2">
                Open My Standards
              </button>
            </div>
          )}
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
        ? <StandardsList key={key} comparison={{ classId, stateCode: data.state_code }} units={data.units} review={data.coverage} onOpen={onOpen} onMark={onMark} marking={marking} />
        : (!courseName || !data.state_code || data.available_tier) && !(data.note && data.state_code && !courseName) && (
          <p className="text-[14px]" style={{ color: 'var(--text-mid)' }}>
            {!data.state_code ? <>Add your state in <Link href="/settings" className="font-bold underline underline-offset-2">Settings</Link> to see its standards here.</>
              : courseName ? `Choose course standards above to see coverage for ${courseName}.` : `Lulia has no ${stateName(data.state_code)} standards for ${data.subject || 'this subject'}${data.class_grade ? `, grade ${data.class_grade}` : ''}. They are listed by the class’s subject and grade.`}
          </p>
        )}
    </div>
  );
}
