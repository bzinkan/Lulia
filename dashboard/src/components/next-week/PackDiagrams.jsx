'use client';

import { useEffect, useId, useRef, useState } from 'react';
import { ChevronDown, Images, Loader2, ZoomIn, ZoomOut } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { plainError } from '@/lib/plainError.mjs';
import { hasSharedDiagrams, packDiagramChange, packDiagramChoices } from '@/lib/weekDiagrams.mjs';

const labels = { ink: 'Line art', colour: 'Color' };
const button = 'inline-flex min-h-11 items-center justify-center gap-2 rounded-xl border border-[var(--border)] bg-white px-3 py-2 text-sm font-bold hover:bg-[var(--cream)] disabled:opacity-50';
const refresh = 'Reopen Week Plan to check the latest materials before editing this diagram.';

function Comparison({ choice, names, classId, disabled, saving, save, fail }) {
  const [loaded, setLoaded] = useState({});
  const [confirmed, setConfirmed] = useState(false);
  const [large, setLarge] = useState(false);
  const Zoom = large ? ZoomOut : ZoomIn;
  const body = packDiagramChange(classId, choice, loaded, confirmed);
  const count = choice.count === 1 ? '1 material' : choice.count + ' materials';
  return <>
    <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
      <h4 className="text-base font-bold">Figure {choice.letter} · {choice.title}</h4>
      <button type="button" className={button} disabled={disabled} onClick={() => setLarge(value => !value)}>
        <Zoom size={16} aria-hidden />{large ? 'Fit both' : 'Enlarge drawings'}
      </button>
    </div>
    <div className={'grid gap-3 ' + (large ? '' : 'sm:grid-cols-2')}>
      {['before', 'after'].map(side => {
        const next = side === 'after';
        const label = labels[next ? choice.next : choice.display];
        return <figure key={side} className={'min-w-0 rounded-xl border bg-white p-3 ' +
          (next ? 'border-emerald-800 ring-1 ring-emerald-800' : 'border-[var(--border)]')}>
          <figcaption className={'text-sm font-bold ' + (next ? 'text-emerald-900' : 'text-[var(--text-mid)]')}>
            {next ? 'After' : 'Before'} · {label}
          </figcaption>
          <img src={choice[side]} alt={choice.title + ' · ' + label}
            className={'mx-auto mt-2 w-full object-contain ' + (large ? 'max-w-[560px]' : 'h-40 sm:h-52')}
            onLoad={() => setLoaded(current => ({ ...current, [side]: true }))}
            onError={() => fail('A drawing could not be displayed. Reload the diagrams to check both versions.')} />
        </figure>;
      })}
    </div>
    <p className="mt-3 text-sm leading-5">This changes screens and color copies. Standard printouts use line art.
      The figure letter, questions and answers stay the same.</p>
    <h5 className="mt-4 text-sm font-bold">Where this changes · {count}</h5>
    <ul className="mt-1 divide-y divide-[var(--border)] text-sm">
      {choice.days.map(({ day, materials }) => (
        <li key={day} className="grid gap-1 py-2 sm:grid-cols-[7rem_1fr]">
          <strong>{names[day]}</strong>
          <span className="min-w-0 leading-5 [overflow-wrap:anywhere]">{materials.join(', ')}</span>
        </li>
      ))}
    </ul>
    <div className="mt-2 flex flex-wrap items-center justify-between gap-3">
      <label className="flex min-h-11 cursor-pointer items-center gap-2 text-sm font-semibold">
        <input type="checkbox" checked={confirmed} disabled={disabled || !loaded.before || !loaded.after}
          className="h-5 w-5 shrink-0 accent-emerald-900" onChange={event => setConfirmed(event.target.checked)} />
        I reviewed both drawings and the affected materials.
      </label>
      <button type="button" className="action-primary inline-flex min-h-11 items-center gap-2 rounded-xl px-4 py-2 font-bold"
        disabled={disabled || !body} onClick={() => save(body)}>
        {saving && <Loader2 size={16} className="animate-spin" aria-hidden />}
        {saving ? 'Updating materials…' : 'Apply ' + labels[choice.next].toLowerCase() + ' to ' + count}
      </button>
    </div>
  </>;
}

export default function PackDiagrams({ pack, names, classId, disabled, changePack }) {
  const id = useId();
  const trigger = useRef(null);
  const [open, setOpen] = useState(false);
  const [review, setReview] = useState(null);
  const [letter, setLetter] = useState('');
  const [problem, setProblem] = useState('');
  const [attempt, setAttempt] = useState(0);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(null);
  const choices = review && review.pack === pack ? review.choices : null;
  const choice = choices?.find(entry => entry.letter === letter);
  const available = !!classId && hasSharedDiagrams(pack);

  useEffect(() => {
    if (!available || !open) return;
    const controller = new AbortController();
    const params = new URLSearchParams({ class_id: classId });
    setProblem('');
    apiFetch('/api/v1/next-week/' + pack.plan_id + '/pack/diagrams?' + params,
      { signal: controller.signal, cache: 'no-store' })
      .then(data => {
        if (controller.signal.aborted) return;
        const items = packDiagramChoices(pack, data);
        if (!items) { setProblem(refresh); return; }
        setLetter(items[0]?.letter || '');
        setReview({ pack, choices: items });
      })
      .catch(error => { if (!controller.signal.aborted) setProblem(plainError(error, refresh)); });
    return () => controller.abort();
  }, [available, open, pack, classId, attempt]);

  useEffect(() => {
    if (saved?.pack === pack && !open) trigger.current?.focus();
  }, [saved, open, pack]);

  if (!available) return null;
  function toggle() {
    setSaved(null);
    setProblem('');
    setReview(null);
    setOpen(!open);
  }
  async function save(body) {
    if (!body || saving || disabled) return;
    setSaving(true);
    const updated = await changePack('diagrams', body, setProblem);
    setSaving(false);
    if (!updated) return;
    setOpen(false);
    setReview(null);
    setSaved({ pack: updated, letter: choice.letter, display: choice.next });
  }
  return <section className="mb-4 min-w-0 rounded-2xl border border-[var(--border)] bg-white text-[var(--text-dark)]">
    <button type="button" ref={trigger} aria-expanded={open} aria-controls={id}
      className="flex min-h-12 w-full items-center gap-2 p-4 text-left disabled:opacity-60"
      disabled={disabled || saving} onClick={toggle}>
      <Images size={19} aria-hidden /><span className="grow text-sm font-bold">Edit shared diagrams</span>
      <ChevronDown size={17} aria-hidden className={open ? 'rotate-180' : ''} />
    </button>
    {saved?.pack === pack && <p role="status" className="px-4 pb-4 text-sm leading-5 text-emerald-900">
      Figure {saved.letter} now uses {labels[saved.display].toLowerCase()}. Download fresh files before sharing.
      {pack.can_undo_pack && ' To restore the earlier version, use Undo last change below before printing or sharing.'}
    </p>}
    <div id={id} hidden={!open} className="px-4 pb-4">
      {problem ? <div role="alert" className="flex flex-wrap items-center justify-between gap-2 text-sm text-red-900">
        <p>{problem}</p>
        <button type="button" className={button} disabled={disabled}
          onClick={() => { setReview(null); setAttempt(n => n + 1); }}>Reload diagrams</button>
      </div> : !choices ? <p role="status" className="text-sm">Checking linked materials…</p>
        : !choices.length ? <p role="status" className="text-sm">No shared drawings in this pack can switch between color and line art.</p>
          : <>
            {choices.length > 1 && <div className="mb-3 flex flex-wrap gap-2" role="group" aria-label="Choose a shared diagram">
              {choices.map(entry => <button type="button" key={entry.letter} disabled={disabled}
                className={button + ' aria-pressed:border-emerald-900 aria-pressed:bg-emerald-50'}
                aria-pressed={choice === entry} onClick={() => setLetter(entry.letter)}>
                Figure {entry.letter} · {entry.title}
              </button>)}
            </div>}
            {choice && <Comparison key={choice.letter} choice={choice} classId={classId} names={names}
              disabled={disabled || saving} saving={saving} save={save} fail={setProblem} />}
          </>}
    </div>
  </section>;
}
