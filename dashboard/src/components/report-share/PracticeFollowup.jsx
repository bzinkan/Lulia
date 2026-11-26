'use client';

import {useRef, useState} from 'react';
import {compareGoal, laterWindow, periodLabel} from './growthFollowup.mjs';

export function ScoredGoal({plan, observation}) {
  const start = plan.baseline;
  const unit = plan.provider === 'quill' ? '% correct' : ' SmartScore';
  return <div className="space-y-1">
    <p className="font-semibold">{start.item}</p>
    <p>{periodLabel(start)} · {start.score}{unit} · Target {start.target}{unit}</p>
    {observation && <>
      <p>{periodLabel(observation)} · {observation.score}{unit}</p>
      <p>{compareGoal(start.score,observation.score,start.target,plan.provider)}</p>
    </>}
  </div>;
}

export default function PracticeFollowup({plans, items, dates, onCheck, initialId}) {
  const [selection,setSelection] = useState(initialId || '');
  const [busy,setBusy] = useState(false);
  const [error,setError] = useState('');
  const flight = useRef(false);
  const plan = plans.find(p => p.id === selection) || plans.find(p => p.baseline) || plans[0];
  if (!plan) return null;
  const baseline = plan.baseline;
  const match = items.find(row => row.item === baseline?.item);
  const period = match?.date ? {date_from:match.date,date_to:match.date} : dates;
  const observation = match && laterWindow(baseline,period) ? {item:baseline.item,score:match.score,...period} : null;
  const existing = observation && plan.checks?.find(row => row.date_to === observation.date_to);
  const same = existing && existing.date_from === observation.date_from && existing.score === observation.score;
  async function save() {
    if (flight.current || !observation || existing) return;
    flight.current = true;
    setBusy(true); setError('');
    try { await onCheck(plan,observation); }
    catch { setError('Couldn’t confirm the save. Reopen the plan history or retry this result.'); }
    finally { flight.current = false; setBusy(false); }
  }
  return <fieldset disabled={busy} aria-label="Compare saved practice" className="space-y-2 rounded-lg border border-[var(--border)] p-3">
    <legend className="font-semibold">Compare a saved goal</legend>
    {plans.length > 1 && <label className="block">Saved plan
      <select className="ml-2 rounded border p-1" value={plan.id} onChange={e => {setSelection(e.target.value);setError('');}}>
        {plans.map(p => <option key={p.id} value={p.id}>
          {p.skill} · {p.baseline ? periodLabel(p.baseline) : 'No starting score'} · {p.practice_ref}
        </option>)}
      </select></label>}
    <p>{plan.skill} · {plan.practice_ref}</p>
    {baseline ? <>
      <ScoredGoal plan={plan} observation={observation}/>
      {!match && <p>No usable score for this exact item in the matched learner’s export. {compareGoal(baseline.score,null,baseline.target,plan.provider)}</p>}
      {match && !observation && <p>Use a later scored date or report period for this item. Cumulative exports must start on the same date.</p>}
      {existing && <p role="status">{same ? 'This result is already saved.' : 'Another result is already saved for this period end. Review the dates.'}</p>}
      {observation && !existing && <p>Check that the learner, subject and skill grade match the earlier export.</p>}
      {observation && !existing && <button type="button" onClick={save} className="rounded border px-3 py-2 font-semibold">
        {busy ? 'Saving follow-up…' : 'Confirm learner match and save follow-up'}
      </button>}
    </> : <p>This plan has no dated starting score. Review a scored item below to start tracking a goal.</p>}
    {error && <p role="alert">{error}</p>}
  </fieldset>;
}
