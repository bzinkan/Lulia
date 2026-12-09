'use client';
// Choose the HMH lessons a class plans from when it has no lesson calendar (Phase 124). They become My Plan, in the book's
// order; Next Week offers the next ones not taught.
import { useEffect, useRef, useState } from 'react';
import { useCloseGuard } from '@/components/CloseGuard';
import { changedFrom } from '@/lib/closeGuard.mjs';
import { Loader2 } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { byProgram, gradeName, sharedLabels, unitHeading, unitsIn, unmatched } from '@/lib/hmhShelf.mjs';

function plain(error) {
  const text = String(error?.message || '').replace(/^API \d+: /, '');
  try { const body = JSON.parse(text); return body.error || 'Lulia couldn’t save that. Try again.'; } catch { return 'Lulia couldn’t save that. Try again.'; }
}

function UnitChoice({ unit, heading, chosen, onChange, disabled }) {
  const keys = unit.lessons.map((l) => l.key);
  const on = keys.filter((k) => chosen.has(k)).length;
  const box = useRef(null);
  useEffect(() => { if (box.current) box.current.indeterminate = on > 0 && on < keys.length; }, [on, keys.length]);
  return (
    <li className="py-2" style={{ borderTop: '1px solid var(--border)' }}>
      <label className="flex items-start gap-2 text-[14px]">
        <input ref={box} type="checkbox" checked={on === keys.length} disabled={disabled} onChange={() => onChange(keys, on < keys.length)} className="mt-1" style={{ accentColor: 'var(--coral)' }} />
        <span className="flex-1"><b style={{ color: 'var(--text-dark)' }}>{heading.title}</b>{' '}
          <span className="text-[12.5px]" style={{ color: 'var(--text-mid)' }}>{on ? `${on} of ${keys.length}` : keys.length} {keys.length === 1 ? 'lesson' : 'lessons'}</span></span>
      </label>
      <details className="ml-6 mt-1" open={on > 0 && on < keys.length}>
        <summary className="cursor-pointer text-[12.5px] font-bold" style={{ color: 'var(--text-mid)' }}>Choose its lessons</summary>
        <ul className="mt-1 space-y-1">
          {unit.lessons.map((l) => (
            <li key={l.key}>
              <label className="flex items-start gap-2 text-[13px]" style={{ color: 'var(--text-dark)' }}>
                <input type="checkbox" checked={chosen.has(l.key)} disabled={disabled} onChange={() => onChange([l.key], !chosen.has(l.key))} className="mt-0.5" style={{ accentColor: 'var(--coral)' }} />
                <span>{[l.label, l.title].filter(Boolean).join(': ')}
                  {l.place === 'other' && <span className="ml-2 rounded-full px-2 py-0.5 text-[11px] font-bold" style={{ background: 'var(--amber-bg, #FEF3C7)' }}>{l.grades.map(gradeName).filter(Boolean).join(' and ') || 'another grade'}</span>}
                </span>
              </label>
            </li>
          ))}
        </ul>
      </details>
    </li>
  );
}

export default function HmhPlanDialog({ classId, className, shelf, onClose, onSaved }) {
  const [chosen, setChosen] = useState(() => new Set(shelf.plan.keys));
  const [periods, setPeriods] = useState(1);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const title = useRef(null);
  const had = shelf.plan.keys.length;
  const shared = sharedLabels(shelf.units);
  const ownKeys = unitsIn(shelf.units, 'own').flatMap((u) => u.lessons.map((l) => l.key));
  const unsaved = changedFrom({ keys: [...shelf.plan.keys].sort(), periods: 1 }, { keys: [...chosen].sort(), periods });
  const { requestClose, guard } = useCloseGuard(unsaved, onClose, { what: 'your plan' });
  useEffect(() => { title.current?.focus(); }, []);
  useEffect(() => {
    const key = (e) => { if (e.key === 'Escape' && !busy) requestClose(); };
    window.addEventListener('keydown', key);
    return () => window.removeEventListener('keydown', key);
  }, [busy, requestClose]);

  function change(keys, on) {
    setChosen((now) => { const next = new Set(now); keys.forEach((k) => (on ? next.add(k) : next.delete(k))); return next; });
  }
  async function save() {
    setBusy(true); setError('');
    try {
      onSaved(await apiFetch(`/api/v1/textbook/classes/${classId}/plan`, { method: 'PUT', body: JSON.stringify({ keys: [...chosen], periods }) }));
    } catch (e) { setError(plain(e)); setBusy(false); }
  }

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4" onClick={() => { if (!busy) requestClose(); }}>
      <div role="dialog" aria-modal="true" aria-labelledby="hmh-plan-title" onClick={(e) => e.stopPropagation()}
        className="rounded-card p-6 w-full max-w-xl max-h-[90vh] flex flex-col" style={{ background: 'var(--warm-card)', boxShadow: '0 8px 32px rgba(60,40,20,0.2)' }}>
        <h2 ref={title} tabIndex={-1} id="hmh-plan-title" className="font-serif text-[22px] outline-none" style={{ color: 'var(--text-dark)' }}>Plan from your HMH lessons</h2>
        <p className="text-[13px] mt-1 mb-3" style={{ color: 'var(--text-mid)' }}>
          Choose the lessons {className || 'this class'} will be taught, starting with the next one. They become My Plan in the book’s order, and each
          week Next Week offers the next ones you have not taught, with their pages, I Can and standards.
        </p>
        {!unmatched(shelf.fit) && ownKeys.length > 0 && (
          <button type="button" disabled={busy} onClick={() => setChosen(new Set(ownKeys))} className="action-secondary self-start mb-3 px-3 py-1.5 rounded-xl text-[12.5px] font-bold">
            Choose the {ownKeys.length} {gradeName(shelf.class_grade)} {ownKeys.length === 1 ? 'lesson' : 'lessons'}
          </button>
        )}
        <div className="overflow-y-auto flex-1 pr-1">
          {byProgram(shelf.units).map((program) => program.groups.map((group) => (
            <section key={`${program.name}|${group.name}`} className="mb-3">
              <h3 className="text-[13px] font-extrabold mb-1" style={{ color: 'var(--text-mid)' }}>{[program.name, group.name].filter(Boolean).join(' · ')}</h3>
              <ul>{group.units.map((unit) => <UnitChoice key={unit.key} unit={unit} heading={unitHeading(unit, shared)} chosen={chosen} onChange={change} disabled={busy} />)}</ul>
            </section>
          )))}
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <label className="text-[13px] font-bold" style={{ color: 'var(--text-mid)' }}>
            Days for each {had ? 'new ' : ''}lesson{' '}
            <select value={periods} disabled={busy} onChange={(e) => setPeriods(Number(e.target.value))} className="ml-1 rounded-lg px-2 py-1" style={{ border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' }}>
              {[1, 2, 3].map((n) => <option key={n} value={n}>{n}</option>)}
            </select>
          </label>
          <span className="flex-1" />
          <button type="button" disabled={busy} onClick={requestClose} className="px-4 py-2 rounded-xl text-[13px] font-semibold" style={{ border: '1px solid var(--border)', color: 'var(--text-mid)' }}>Cancel</button>
          <button type="button" disabled={busy || (!chosen.size && !had)} onClick={save} className="action-primary inline-flex items-center gap-2 px-4 py-2 rounded-xl text-[13px] font-bold disabled:opacity-60">
            {busy && <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />}
            {chosen.size ? `Use ${chosen.size} ${chosen.size === 1 ? 'lesson' : 'lessons'}` : had ? 'Take them all out' : 'Use lessons'}
          </button>
        </div>
        {error && <p role="alert" className="mt-3 text-[13px]" style={{ color: 'var(--red, #B91C1C)' }}>{error}</p>}
        {guard}
      </div>
    </div>
  );
}
