'use client';
import { useEffect, useRef, useState } from 'react';
import { BookOpen, PencilLine, X } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { plainError } from '@/lib/plainError.mjs';
import LessonEvidence from './LessonEvidence';
import { extras, outlineFor, outlinePayload, previewFormats, coreFor, lessonCore, supportProfiles, versionPayload } from '@/lib/lessonCollection.mjs';

const labels = { terms: 'Key terms, separated by commas', example: 'Example to model', fact: 'Key idea or fact',
  source: 'Source title or page', visual: 'What should the visual show?', evidence: 'What earns full credit?' };
const control = 'block mt-1 w-full rounded-lg border border-[var(--control-border)] p-2 text-sm font-normal bg-white text-stone-900';

export function CollectionChoices({ selected, change, disabled, day }) {
  const existing = new Set(day ? previewFormats(day, []) : []);
  return (
    <fieldset disabled={disabled} className="mt-4 min-w-0">
      <legend className="text-sm font-bold">Optional materials</legend>
      {!day && <p className="mt-1 text-xs leading-relaxed">Add to each new lesson. Homework covers the first new lesson only.
        Adjust individual days in the preview. These choices apply to this pack.</p>}
      {!day && <button type="button" className="mt-2 text-xs font-bold underline"
        onClick={() => change(selected.length === extras.length ? [] : extras.map(([id]) => id))}>
        {selected.length === extras.length ? 'Clear optional materials' : 'Select all optional materials'}
      </button>}
      <div className={'mt-2 grid gap-2 sm:grid-cols-2 ' + (day ? '' : 'xl:grid-cols-3')}>
        {extras.map(([id, name, hint]) => {
          const locked = existing.has(id);
          const active = locked || selected.includes(id);
          return (
            <label key={id} className={`flex items-start gap-2 rounded-xl border p-3 text-xs ${active
              ? 'border-emerald-700 bg-emerald-50 text-emerald-950' : 'border-[var(--border)] bg-[var(--cream)]'}`}>
              <input type="checkbox" className="mt-0.5 accent-emerald-900" checked={active} disabled={locked}
                onChange={() => change(active ? selected.filter(k => k !== id) : [...selected, id])} />
              <span><strong>{name}</strong><span className="block mt-1">{locked ? 'Already in this lesson' : hint}</span></span>
            </label>
          );
        })}
      </div>
    </fieldset>
  );
}

export function SharedDetails({ day }) {
  const details = outlineFor(day);
  return <>
    {Object.keys(labels).some(k => details[k]) && (
    <dl className="mt-3 space-y-2 text-sm break-words">
      {Object.entries(labels).map(([key, label]) => details[key] ? (
        <div key={key}><dt className="font-semibold">{label}</dt><dd>{details[key]}</dd></div>
      ) : null)}
    </dl>
    )}
    <LessonEvidence day={day} />
  </>;
}

export function SupportChoices({ targets, choices, change, disabled, names, templateLabel }) {
  const brief = { iep_reading_reduced: 'Reduced reading', '504_extended_time': 'Time support',
    ell_beginner: 'Beginning English', ell_intermediate: 'Intermediate English', gifted_enriched: 'Enrichment' };
  const [profile, setProfile] = useState('iep_reading_reduced');
  const selected = versionPayload(targets, choices);
  const count = selected.reduce((total, item) => total + item.profiles.length, 0);
  if (!targets.length) return null;
  return (
    <details className="mb-4 rounded-xl border border-[var(--border)] bg-[var(--cream)] p-3 text-xs">
      <summary className="cursor-pointer text-sm font-bold">Accommodated versions · {count ? `${count} selected` : 'Optional'}</summary>
      <p className="mt-2 leading-relaxed">Choose a support and check the materials to adapt. Switch supports to add more.
        Each copy uses the same student template. Review each copy and its key before sharing. No student names are needed.</p>
      <fieldset disabled={disabled} className="mt-3 min-w-0">
        <label className="block font-bold">Support for selected copies
          <select className={control + ' max-w-md'} value={profile} onChange={e => setProfile(e.target.value)}>
            {Object.keys(supportProfiles).map(id => <option key={id} value={id}>{brief[id] || supportProfiles[id]}</option>)}
          </select>
        </label>
        <p className="mt-1" aria-live="polite">{supportProfiles[profile]}</p>
        <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
          {Object.entries(names).map(([day, name]) => {
            const rows = targets.filter(item => item.day === day);
            return !rows.length ? null : (
              <fieldset key={day} className="rounded-xl border border-[var(--border)] px-3 pb-2 pt-1">
                <legend className="px-1 font-bold">{name}</legend>
                {rows.map(({ id, template }) => {
                  const values = choices[id] || [];
                  const checked = values.includes(profile);
                  return (
                    <label key={id} className="flex cursor-pointer items-center gap-2 py-2">
                      <input type="checkbox" className="accent-emerald-900" checked={checked}
                        onChange={() => change({ ...choices, [id]: checked ? values.filter(v => v !== profile) : [...values, profile] })} />
                      {templateLabel(template)}
                    </label>
                  );
                })}
              </fieldset>
            );
          })}
        </div>
        {count > 0 && <div className="mt-3 space-y-1 border-t border-[var(--border)] pt-2">
          <p className="font-bold">{count} additional {count === 1 ? 'copy' : 'copies'} to generate</p>
          {selected.map(({ day, template, profiles }) => (
            <p key={day + template}>{names[day]} · {templateLabel(template)} · {profiles.map(p => supportProfiles[p]).join(' / ')}</p>
          ))}
          <button type="button" className="py-2 font-bold underline" onClick={() => change({})}>Clear all supports</button>
        </div>}
      </fieldset>
    </details>
  );
}

function Editor({ day, plan, name, templateLabel, saved, close }) {
  const ref = useRef(null);
  const [draft, setDraft] = useState(() => ({ ...outlineFor(day), core: coreFor(day) }));
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const payload = outlinePayload(draft, plan.revision);
  const formats = previewFormats(day, draft.additions, draft.core);
  const change = patch => setDraft(prev => ({ ...prev, ...patch }));
  useEffect(() => {
    const dialog = ref.current;
    dialog.showModal();
    return () => dialog.close();
  }, []);

  async function submit(event) {
    event.preventDefault();
    if (saving) return;
    if (payload.terms.length > 6) return setError('Choose up to six key terms.');
    if (!payload.objectives.length || !payload.evidence.trim()) return setError('Include an objective and a scoring criterion.');
    setSaving(true);
    setError('');
    try {
      const dayId = day.day.toLowerCase().slice(0, 3);
      const result = await apiFetch(`/api/v1/next-week/${plan.plan_id}/days/${dayId}/outline`, {
        method: 'PUT', body: JSON.stringify(payload),
      });
      if (ref.current?.open) { saved(result); close(); }
    } catch (err) {
      setError(plainError(err));
      setSaving(false);
    }
  }

  return (
    <dialog ref={ref} aria-labelledby="outline-heading" onCancel={event => { event.preventDefault(); if (!saving) close(); }}
      className="m-auto w-[min(96vw,940px)] max-h-[92dvh] rounded-2xl border border-[var(--border)] bg-[var(--cream)] p-0 text-[var(--text-dark)] shadow-xl backdrop:bg-black/40">
      <form onSubmit={submit}>
        <div className="flex items-start justify-between gap-3 p-5 pb-0">
          <div>
            <h2 id="outline-heading" className="text-xl font-bold">{name} lesson outline</h2>
            <p className="mt-1 text-xs">Save to the preview, then approve the whole pack. Leave student details and links out.</p>
          </div>
          <button type="button" aria-label="Close outline" className="p-2" disabled={saving} onClick={close}><X size={18} /></button>
        </div>
        <div className="grid gap-5 p-5 md:grid-cols-[1.1fr_1fr]">
          <fieldset disabled={saving} className="min-w-0 space-y-3 text-xs font-semibold">
            {[0, 1].map(i => (!i || !day.pacing_lesson?.i_can || draft.objectives[i]) && (
              <label className="block" key={i}>{i ? 'Second objective (optional)' : 'Learning objective'}
                <textarea rows={2} className={control} placeholder="I can…" required={!i} maxLength={180} value={draft.objectives[i] || ''}
                  readOnly={Boolean(day.pacing_lesson?.i_can)} onChange={e => {
                    const objectives = [...draft.objectives];
                    objectives[i] = e.target.value;
                    change({ objectives });
                  }} />
              </label>
            ))}
            {day.pacing_lesson?.i_can && <p className="font-normal">Objectives follow this textbook lesson.</p>}
            <LessonEvidence day={day} />
            {Object.entries(labels).map(([key, label]) => (
              <label className="block" key={key}>{label} {key !== 'evidence' && <span className="font-normal">(optional)</span>}
                <textarea className={control} rows={key === 'source' ? 1 : 2} required={key === 'evidence'}
                  maxLength={key === 'terms' ? 500 : 180} value={draft[key]} onChange={e => change({ [key]: e.target.value })} />
              </label>
            ))}
          </fieldset>
          <div className="min-w-0">
            <div className="rounded-xl border border-stone-200 bg-white p-5 text-sm leading-relaxed text-stone-900 shadow-sm [overflow-wrap:anywhere]">
              <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-emerald-900"><BookOpen size={16} /> Lesson preview</div>
              <h3 className="my-2 text-lg font-bold">{day.title || day.topic}</h3>
              {payload.objectives.map((goal, i) => <p key={i}>{goal}</p>)}
              <div className="my-3 flex flex-wrap gap-1">{payload.terms.map((term, i) => (
                <span key={i} className="rounded-full bg-emerald-50 px-2 py-1 text-xs font-semibold text-emerald-950">{term}</span>
              ))}</div>
              {draft.fact && <p className="font-semibold">{draft.fact}</p>}
              {draft.example && <p className="mt-2 border-l-2 border-amber-500 pl-3">{draft.example}</p>}
              {draft.visual && <p className="mt-3 rounded-lg border border-dashed border-stone-400 bg-stone-50 p-3"><strong>Visual plan</strong><br />{draft.visual}</p>}
              {draft.source && <p className="mt-2 text-xs italic">{draft.source}</p>}
              {draft.evidence && <p className="mt-3 border-t border-stone-200 pt-3"><strong>Look for</strong><br />{draft.evidence}</p>}
            </div>
            <p className="mt-2 text-xs leading-relaxed">This shows shared content. Final pages and artwork come after approval. Warm-ups review earlier learning.</p>
            <fieldset disabled={saving} className="mt-4 min-w-0">
              <legend className="text-sm font-bold">Materials for {name}</legend>
              <div className="mt-1 grid grid-cols-2 gap-x-2 text-xs">
                {lessonCore.map(id => {
                  const active = draft.core.includes(id);
                  const fixed = (id === 'quiz_test' && plan.day_shape?.assessment_plan && active && coreFor(day).includes(id))
                    || (id === 'worksheet' && day.work_orders?.some(o => !o.config?.collection_item
                      && ['morning_work', 'homework_packet'].includes(o.output_template_id)));
                  return (
                    <label key={id} className="flex items-center gap-2 py-2">
                      <input type="checkbox" className="accent-emerald-900" checked={active} disabled={Boolean(fixed)}
                        onChange={() => change({ core: active ? draft.core.filter(k => k !== id) : [...draft.core, id] })} />
                      {id === 'quiz_test' ? 'Quiz or test' : templateLabel(id)}
                    </label>
                  );
                })}
              </div>
              {plan.day_shape?.assessment_plan && <p className="text-xs">The assessment follows Pack setup.</p>}
            </fieldset>
            <CollectionChoices day={day} disabled={saving} selected={draft.additions} change={additions => change({ additions })} />
            <p className="mt-3 text-xs leading-relaxed"><strong>In this lesson</strong><br />{formats.map(templateLabel).join(' · ') || 'Plan only'}</p>
          </div>
        </div>
        <div className="sticky bottom-0 flex flex-wrap items-center justify-end gap-3 border-t border-[var(--border)] bg-[var(--cream)] px-5 py-3">
          {error && <p role="alert" className="mr-auto text-sm text-red-800">{error}</p>}
          <button type="button" className="px-3 py-2 text-sm font-bold" disabled={saving} onClick={close}>Cancel</button>
          <button type="submit" className="action-primary rounded-xl px-4 py-2 text-sm font-bold" disabled={saving}>{saving ? 'Saving…' : 'Save outline'}</button>
        </div>
      </form>
    </dialog>
  );
}

export function LessonOutline({ days, plan, names, templateLabel, disabled, saved }) {
  const [editing, setEditing] = useState(null);
  const available = days.filter(d => !plan.humanities_days?.[d.day]);
  if (!available.length || plan.reader_lesson_date) return null;
  return (
    <section className="mb-4 rounded-xl border border-[var(--border)] bg-[var(--cream)] p-3">
      <h3 className="text-sm font-bold">Preview and edit a lesson</h3>
      <p className="mt-1 text-xs">Review shared terms, examples and scoring. Choose materials for each day, including separate quizzes and exit tickets.</p>
      <div className="mt-2 flex flex-wrap gap-2">
        {available.map(day => <button type="button" key={day.day} disabled={disabled} onClick={() => setEditing(day)}
          className="inline-flex items-center gap-2 rounded-lg border border-emerald-800 bg-white px-3 py-2 text-xs font-bold text-emerald-900 disabled:opacity-50">
          <PencilLine size={14} /> {names[day.day] || day.day}
        </button>)}
      </div>
      {editing && <Editor day={editing} name={names[editing.day] || editing.day} plan={plan} templateLabel={templateLabel}
        saved={saved} close={() => setEditing(null)} />}
    </section>
  );
}
