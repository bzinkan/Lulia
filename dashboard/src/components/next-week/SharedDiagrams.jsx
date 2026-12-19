'use client';

import { useEffect, useState } from 'react';
import { ChevronDown, Images, Plus, Trash2 } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { diagramDay, selectDiagram } from '@/lib/weekDiagrams.mjs';

const action = "rounded-lg border border-[var(--border)] bg-white px-3 py-2 text-xs font-bold hover:bg-[var(--cream)] disabled:opacity-50";

export default function SharedDiagrams({ plan, classId, draft, scope, problem, change, names, disabled }) {
  const [open, setOpen] = useState(Boolean(draft));
  const [options, setOptions] = useState(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const stale = draft && draft.scope !== scope;
  const items = stale ? [] : draft?.items || [];
  const status = stale ? 'Review changes' : !draft ? 'Automatic' : !items.length ? 'Off' :
    items.length === 1 ? 'One diagram' : 'Two diagrams';
  const revision = plan.revision ?? 0;
  useEffect(() => {
    if (!open || options) return;
    const request = new AbortController();
    setFailed(false);
    const params = new URLSearchParams({ class_id: classId, revision });
    apiFetch(`/api/v1/next-week/${plan.plan_id}/shared-diagrams?${params}`, { signal: request.signal })
      .then(data => { if (!request.signal.aborted) setOptions(data); })
      .catch(() => { if (!request.signal.aborted) setFailed(true); });
    return () => request.abort();
  }, [open, classId, plan.plan_id, revision, attempt, options]);

  function update(next) { change({ scope, items: next }); }
  function edit(index, replacement) { update(items.map((entry, i) => i === index ? replacement : entry)); }
  const nextArt = options?.choices.find(art => !items.some(entry => entry.diagram === art.diagram));
  return (
    <section className="mb-4 rounded-xl border border-[var(--border)] bg-white text-sm">
      <button className="flex w-full items-center gap-2 px-4 py-3 text-left" type="button"
        aria-expanded={open} onClick={() => setOpen(value => !value)}>
        <Images size={18} aria-hidden="true" />
        <span className="grow font-bold">Shared science diagrams</span>
        <span className="text-xs">{status}</span>
        <ChevronDown className={open ? 'rotate-180' : ''} size={16} aria-hidden="true" />
      </button>
      {problem && <p role="alert" className="px-4 pb-3 text-xs font-bold text-red-900">{problem}</p>}
      {open && <fieldset className="min-w-0 px-4 pb-4" disabled={disabled}>
        <legend className="sr-only">Choose diagrams for this preview</legend>
        <p className="text-xs leading-relaxed">Automatic lets Lulia choose shared figures after approval. Picking a diagram replaces that choice for the whole preview. Only the lessons you select will use it. Changes stay on this page until you approve.</p>
        <div className="mt-3 flex flex-wrap gap-2">
          <button type="button" className={action} aria-pressed={!draft} onClick={() => change(null)}>Use automatic</button>
          <button type="button" className={action} disabled={!options} aria-pressed={Boolean(draft && !stale && !items.length)}
            onClick={() => update([])}>No shared figures</button>
        </div>
        {!options && !failed && <p role="status" className="mt-3 text-xs">Loading diagrams…</p>}
        {failed && <p role="alert" className="mt-3 text-xs">Could not open diagrams for this preview.{' '}
          <button type="button" className="underline" onClick={() => setAttempt(i => i + 1)}>Try again</button></p>}
        {options && items.map((item, index) => {
          const art = options.choices.find(choice => choice.diagram === item.diagram);
          const letter = 'AB'[index];
          return (
            <fieldset key={letter} className="mt-4 min-w-0 border-t border-[var(--border)] pt-2">
              <legend className="pr-2 font-bold">Figure {letter}</legend>
              <div className="grid min-w-0 gap-4 md:grid-cols-2">
                <div className="min-w-0">
                  <label className="block text-xs font-bold">Drawing
                    <select className="mt-1 block w-full rounded-lg border border-[var(--border)] bg-white px-2 py-2 text-sm"
                      value={item.diagram} onChange={event => edit(index, selectDiagram(item,
                        options.choices.find(option => option.diagram === event.target.value)))}>
                      {options.choices.filter(o => !items.some((it, i) => i !== index && it.diagram === o.diagram))
                        .map(option => <option key={option.diagram} value={option.diagram}>{option.title}</option>)}
                    </select>
                  </label>
                  <img src={art[item.display]} alt={`Figure ${letter}, ${art.title} without labels`}
                    className="my-3 h-44 w-full object-contain" />
                  {art.colour && <label className="flex items-center gap-2 text-xs">
                    <input type="checkbox" checked={item.display === 'ink'} onChange={e =>
                      edit(index, { ...item, display: e.target.checked ? 'ink' : 'colour' })} />
                    Use line art on screens and in color copies too
                  </label>}
                </div>
                <div className="min-w-0">
                  <p className="mb-1 text-xs font-bold">Use on these lessons</p>
                  {options.days.map(day => (
                    <label key={day.day} className="flex cursor-pointer items-start gap-2 py-2">
                      <input type="checkbox" className="mt-1" checked={item.days.includes(day.day)}
                        onChange={() => edit(index, diagramDay(item, day.day))} />
                      <span className="min-w-0 text-xs leading-relaxed [overflow-wrap:anywhere]">
                        <b>{names[day.day] || day.day}</b> {day.topic}
                        <span className="block text-[var(--text-muted)]">{day.materials.join(', ')}</span>
                      </span>
                    </label>
                  ))}
                  <button type="button" className="mt-3 inline-flex items-center gap-1 text-xs font-bold text-red-900"
                    onClick={() => update(items.filter((_, i) => i !== index))}>
                    <Trash2 size={14} aria-hidden="true" />Remove Figure {letter}
                  </button>
                </div>
              </div>
            </fieldset>
          );
        })}
        {items.length < 2 && nextArt && <button type="button" className={action + ' mt-4 inline-flex items-center gap-1'}
          onClick={() => update([...items, selectDiagram(null, nextArt)])}>
          <Plus size={15} aria-hidden="true" /> {items.length ? 'Add a second diagram' : 'Choose a diagram'}
        </button>}
        {options && <p className="mt-3 text-xs leading-relaxed">Each drawing keeps its letter across linked materials and support copies. Standard printouts use line art. Separate worksheet illustrations, teaching decks and cards have their own visuals.</p>}
      </fieldset>}
    </section>
  );
}
