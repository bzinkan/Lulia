'use client';
// Edit a sheet by hand (Phase 112): its words, answers and choices, and how many questions it has.
// Saving stores a new version; the sheet the teacher had is kept.
import { useEffect, useRef, useState } from 'react';
import { AlertTriangle, ChevronDown, ChevronUp, Loader2, Minus, Pencil, Plus, Sparkles, Trash2, Undo2, X } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import EvidenceReferences from './EvidenceReferences';
import { apiError } from '@/components/calendar/calendarShared';
import { useLeaveGuard } from '@/components/ClassContext';
import {
  addRow, bringBack, caution, countOf, dirty, moveRow, numbersOf, oneFewer, payload, problem, quizFormat, removeRow, reviewCriteria, startRows, writeItMyself,
} from '@/lib/sheetEdit.mjs';

const field = { border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' };
const label = 'block text-[12px] font-bold mb-1';
const small = 'inline-flex items-center justify-center w-8 h-8 rounded-lg disabled:opacity-30';
const quiet = { background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--text-dark)' };

/** Brings a field into view by scrolling the editor's own list. `scrollIntoView` would also move the
 *  window around it. */
function bring(el) {
  const list = el.closest('[data-sheet-list]');
  el.focus({ preventScroll: true });
  if (!list) return;
  const top = el.getBoundingClientRect().top - list.getBoundingClientRect().top + list.scrollTop;
  list.scrollTo({ top: Math.max(0, top - list.clientHeight / 2 + el.offsetHeight / 2), behavior: 'smooth' });
}

function Words({ id, text, value, onChange, rows = 2, disabled }) {
  return (
    <div className="mt-2">
      <label htmlFor={id} className={label} style={{ color: 'var(--text-mid)' }}>{text}</label>
      <textarea id={id} value={value} rows={rows} disabled={disabled} onChange={(e) => onChange(e.target.value)}
        className="w-full rounded-lg px-2.5 py-2 text-[14px] leading-snug" style={field} />
    </div>
  );
}

function ScoringCriteria({ row, number, disabled, update }) {
  const { criteria, points } = row;
  const total = criteria.reduce((sum, part) => sum + Number(part.points), 0);
  const review = reviewCriteria(row);
  const revise = (index, patch) => update({
    criteria: criteria.map((part, i) => i === index ? { ...part, ...patch } : part),
  });
  return (
    <fieldset className="mt-2 rounded-xl px-3 py-2 text-[12px]" style={quiet} disabled={disabled}>
      <legend className="font-bold px-1">Scoring criteria · {total}{points ? ` of ${points}` : ''} points</legend>
      <p>Describe the evidence that earns each part of the score. Only teachers see this.</p>
      {criteria.map((part, i) => (
        <div className="mt-2 flex flex-wrap items-end gap-2" key={i}>
          <label className="grow basis-36">Criterion {i + 1}
            <textarea value={part.criterion} maxLength={1000} rows={2} className="block w-full rounded-lg px-2 py-1 text-sm" style={field}
              onChange={e => revise(i, { criterion: e.target.value })} />
          </label>
          <label>Points
            <input type="number" min={1} max={points ?? 500} step={1} value={part.points} className="block w-16 rounded-lg px-2 py-1 text-sm" style={field}
              onChange={e => revise(i, { points: e.target.value === '' ? '' : Number(e.target.value) })} />
          </label>
          <button type="button" aria-label={`Remove criterion ${i + 1} from question ${number}`} className={small}
            onClick={() => update({ criteria: criteria.filter((_, j) => i !== j) })}><Trash2 className="w-4 h-4" /></button>
        </div>
      ))}
      {criteria.length < (points ?? 500) && <button type="button" className="mt-2 font-bold" style={{ color: 'var(--coral)' }}
        onClick={() => update({ criteria: [...criteria, { criterion: '', points: 1 }] })}>Add criterion</button>}
      {review && <label className="mt-2 flex items-start gap-2">
        <input type="checkbox" checked={row.confirmed === review} onChange={e => update({ confirmed: e.target.checked ? review : null })} />
        These criteria still fit my revised question and answer.
      </label>}
    </fieldset>
  );
}

export default function SheetEditor({ assignmentId, editor, focus, onClose, onSaved }) {
  const [start] = useState(() => startRows(editor.questions));
  const [startWords] = useState(() => ({ title: editor.title, instructions: editor.instructions }));
  const [rows, setRows] = useState(start);
  const [words, setWords] = useState(startWords);
  const [criteria, setCriteria] = useState(editor.analytic_rubric?.criteria || null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const panel = useRef(null);

  const count = countOf(rows);
  const numbers = numbersOf(rows);
  const byLulia = rows.filter((row) => row.kind === 'lulia').length;
  const rubricChanged = JSON.stringify(criteria) !== JSON.stringify(editor.analytic_rubric?.criteria || null);
  const isDirty = dirty(rows, start, words, startWords) || rubricChanged;
  const stopped = rows.some(problem) || !words.title.trim();
  const full = count >= editor.max_questions;

  // Clicking a part of the sheet brings its fields into view, ready to type in.
  useEffect(() => {
    const id = typeof focus?.part === 'number' ? `sheet-q${focus.part}-text` : focus?.part ? `sheet-${focus.part}` : null;
    const el = id && document.getElementById(id);
    panel.current?.scrollIntoView({ block: 'nearest' });
    if (el) bring(el);
    else panel.current?.focus({ preventScroll: true });
  }, [focus?.part, focus?.at]);

  useEffect(() => {
    if (!isDirty) return undefined;
    const warn = (event) => { event.preventDefault(); event.returnValue = ''; };
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [isDirty]);

  useLeaveGuard(isDirty, () => window.confirm('Leave this sheet without saving your changes?'));

  const set = (key, patch) => { setError(null); setRows((all) => all.map((row) => (row.key === key ? { ...row, ...patch } : row))); };
  const add = (kind) => {
    setError(null);
    setRows((all) => {
      const next = addRow(all, kind, editor.quiz);
      const { key } = next[next.length - 1];
      window.setTimeout(() => {
        const el = document.getElementById(`sheet-${key}-text`) || document.getElementById(`sheet-${key}`);
        if (el) bring(el);
      }, 0);
      return next;
    });
  };
  const close = () => {
    if (saving) return;
    if (isDirty && !window.confirm('Leave without saving your changes?')) return;
    onClose();
  };

  async function save() {
    if (saving || !isDirty || stopped) return;
    setSaving(true); setError(null);
    try {
      const r = await apiFetch(`/api/v1/assignments/${assignmentId}/edit`, { method: 'POST', body: JSON.stringify({ ...payload(rows, words), ...(rubricChanged ? { rubric_criteria: criteria } : {}) }) });
      if (r?.applied && r.assignment_id) { onSaved(r); return; }
      setError(r?.note || 'That could not be saved. Nothing has changed.');
    } catch (e) {
      setError(apiError(e));
    }
    setSaving(false);
  }

  return (
    <section ref={panel} tabIndex={-1} aria-label="Edit this sheet" className="rounded-xl flex flex-col max-h-[78vh] outline-none"
      style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
      <header className="flex items-center justify-between gap-2 px-4 py-3" style={{ borderBottom: '1px solid var(--border)' }}>
        <h2 className="font-serif text-[18px]" style={{ color: 'var(--text-dark)' }}>Edit this sheet</h2>
        <button type="button" onClick={close} disabled={saving} aria-label="Close the editor" className={small} style={quiet}><X className="w-4 h-4" /></button>
      </header>
      <details className="px-4 py-2 text-[13px]" style={quiet}>
        <summary className="cursor-pointer">How to type an equation</summary>
        <p className="mt-1">For a stacked fraction, type <code>{String.raw`\(\frac{x+1}{2}\)`}</code>. Use <code>{String.raw`\(\sqrt{x+1}\)`}</code> for a square root or <code>{String.raw`\(\ce{SO4^2-}\)`}</code> for a chemical formula.</p>
      </details>

      <div className="flex items-center justify-between gap-3 px-4 py-3" style={{ borderBottom: '1px solid var(--border)', background: 'var(--cream)' }}>
        <span className="text-[13px] font-bold" style={{ color: 'var(--text-dark)' }}>Number of questions</span>
        <div className="flex items-center gap-2" role="group" aria-label="Number of questions">
          <button type="button" aria-label="One fewer question" disabled={saving || count <= 1} onClick={() => setRows(oneFewer)}
            className={small} style={{ ...quiet, background: 'white' }}><Minus className="w-4 h-4" /></button>
          <span aria-live="polite" className="min-w-[2ch] text-center text-[18px] font-extrabold" style={{ color: 'var(--text-dark)' }}>{count}</span>
          <button type="button" aria-label="One more question, written by Lulia" disabled={saving || full || byLulia >= editor.max_lulia_adds}
            onClick={() => add('lulia')} className={small} style={{ ...quiet, background: 'white' }}><Plus className="w-4 h-4" /></button>
        </div>
      </div>

      <div data-sheet-list className="flex-1 overflow-y-auto px-4 pb-4">
        <Words id="sheet-title" text="Title" rows={1} value={words.title} disabled={saving} onChange={(title) => setWords((w) => ({ ...w, title }))} />
        <Words id="sheet-instructions" text="Directions" value={words.instructions} disabled={saving}
          onChange={(instructions) => setWords((w) => ({ ...w, instructions }))} />

        {criteria && <details className="mt-4">
          <summary className="cursor-pointer font-bold">Edit writing rubric</summary>
          {criteria.map((criterion, i) => <fieldset key={criterion.id} className="mt-3">
            <legend className="text-sm font-semibold">{criterion.label}</legend>
            <Words id={`criterion-${i}`} text="Criterion name" rows={1} value={criterion.label} disabled={saving}
              onChange={(label) => setCriteria((all) => all.map((row, j) => i === j ? { ...row, label } : row))} />
            {criterion.levels.map((value, score) => <Words key={score} id={`criterion-${i}-score-${score}`}
              text={`${score} ${score === 1 ? 'point' : 'points'}`} rows={2} value={value} disabled={saving}
              onChange={(text) => setCriteria((all) => all.map((row, j) => i === j
                ? { ...row, levels: row.levels.map((old, n) => n === score ? text : old) } : row))} />)}
          </fieldset>)}
        </details>}
        <ul className="mt-4 space-y-3">
          {rows.map((row) => {
            const n = numbers[row.key];
            if (row.removed) {
              return (
                <li key={row.key} className="flex items-center justify-between gap-2 rounded-xl px-3 py-2 text-[13px]" style={{ ...quiet, color: 'var(--text-mid)' }}>
                  <span>Question {row.from} will be removed.</span>
                  <button type="button" disabled={saving} onClick={() => setRows((all) => bringBack(all, row.key))}
                    className="inline-flex items-center gap-1 font-bold" style={{ color: 'var(--coral)' }}><Undo2 className="w-3.5 h-3.5" /> Undo</button>
                </li>
              );
            }
            const wrong = problem(row);
            const look = caution(row);
            const base = row.kind === 'sheet' ? `sheet-q${row.from}` : `sheet-${row.key}`;
            return (
              <li key={row.key} id={row.kind === 'lulia' ? base : undefined} tabIndex={row.kind === 'lulia' ? -1 : undefined}
                className="rounded-xl p-3" style={{ background: 'white', border: '1px solid var(--border)' }}>
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[13px] font-extrabold" style={{ color: 'var(--coral)' }}>Question {n}</span>
                  <div className="flex items-center gap-1">
                    <button type="button" aria-label={`Move question ${n} up`} disabled={saving || n === 1} onClick={() => setRows((all) => moveRow(all, row.key, -1))} className={small}><ChevronUp className="w-4 h-4" /></button>
                    <button type="button" aria-label={`Move question ${n} down`} disabled={saving || n === count} onClick={() => setRows((all) => moveRow(all, row.key, 1))} className={small}><ChevronDown className="w-4 h-4" /></button>
                    <button type="button" disabled={saving || count <= 1} title={count <= 1 ? 'A sheet keeps at least one question' : undefined}
                      aria-label={`Remove question ${n}`} onClick={() => setRows((all) => removeRow(all, row.key))}
                      className="inline-flex items-center gap-1 rounded-lg px-2 h-8 text-[12px] font-bold disabled:opacity-30" style={{ color: 'var(--red, #B91C1C)' }}>
                      <Trash2 className="w-3.5 h-3.5" /> Remove
                    </button>
                  </div>
                </div>
                {row.kind === 'lulia' ? (
                  <div className="mt-1 flex flex-wrap items-center justify-between gap-2">
                    <p className="flex items-center gap-1.5 text-[13px]" style={{ color: 'var(--text-mid)' }}>
                      <Sparkles className="w-3.5 h-3.5" aria-hidden /> Lulia writes this one when you save.
                    </p>
                    <button type="button" disabled={saving} onClick={() => setRows((all) => writeItMyself(all, row.key))}
                      className="inline-flex items-center gap-1 text-[12px] font-bold" style={{ color: 'var(--coral)' }}><Pencil className="w-3.5 h-3.5" /> Write it myself</button>
                  </div>
                ) : (
                  <>
                    {row.type && <div className="mt-2 flex flex-wrap gap-2">
                      <label className="grow basis-36 text-xs font-bold">Skill
                        <select className="mt-1 block w-full rounded-lg px-2 py-2 text-sm" style={field}
                          value={row.skill} disabled={saving} onChange={e => set(row.key, { skill: e.target.value })}>
                          <option value="" disabled>Choose a skill</option>
                          {editor.quiz.skills.map(skill => <option key={skill} value={skill}>{skill}</option>)}
                        </select>
                      </label>
                      <label className="grow basis-36 text-xs font-bold">Response format
                        <select className="mt-1 block w-full rounded-lg px-2 py-2 text-sm capitalize" style={field}
                          value={row.type} disabled={saving} onChange={e => set(row.key, quizFormat(e.target.value, row))}>
                          {editor.quiz.formats.map(type => <option key={type} value={type}>{type.replaceAll('_', ' ')}</option>)}
                        </select>
                      </label>
                    </div>}
                    <Words id={`${base}-text`} text="Question" value={row.text} rows={3} disabled={saving} onChange={(text) => set(row.key, { text })} />
                    {row.choices !== null && (
                      <Words id={`${base}-choices`} text="Choices, one on each line" value={row.choices} rows={3} disabled={saving} onChange={(choices) => set(row.key, { choices })} />
                    )}
                    <Words id={`${base}-answer`} text="Answer (on the key only)" value={row.answer} rows={1} disabled={saving} onChange={(answer) => set(row.key, { answer })} />
                    {row.type === 'multi_select' && <p className="text-xs">Separate correct answers with a semicolon.</p>}
                    {row.criteria && <ScoringCriteria row={row} number={n} disabled={saving} update={patch => set(row.key, patch)} />}
                    {!!editor.sources?.length && <EvidenceReferences sources={editor.sources} refs={row.evidence || []}
                      question={n} disabled={saving} onChange={(evidence) => set(row.key, { evidence })} />}
                    <div className="mt-1 flex flex-wrap gap-3 text-[12px] font-bold" style={{ color: 'var(--coral)' }}>
                      {!row.type && row.choices === null && !row.drawing && (
                        <button type="button" disabled={saving} onClick={() => set(row.key, { choices: '' })}>Add choices to pick from</button>
                      )}
                      {row.choices === null && row.drawing && (
                        <button type="button" disabled={saving} onClick={() => set(row.key, { dropDrawing: !row.dropDrawing })}>
                          {row.dropDrawing ? 'Keep its drawing' : 'Remove its drawing'}
                        </button>
                      )}
                    </div>
                    {(wrong || look) && (
                      <p className="mt-1 flex items-start gap-1.5 text-[12px]" style={{ color: wrong ? 'var(--red, #B91C1C)' : 'var(--amber)' }}>
                        <AlertTriangle className="w-3.5 h-3.5 mt-0.5 flex-shrink-0" aria-hidden /> {wrong || look}
                      </p>
                    )}
                  </>
                )}
              </li>
            );
          })}
        </ul>

        <div className="mt-3 flex flex-wrap gap-2">
          <button type="button" disabled={saving || full || byLulia >= editor.max_lulia_adds} onClick={() => add('lulia')}
            className="inline-flex items-center gap-1.5 rounded-xl px-3 py-2 text-[13px] font-bold disabled:opacity-40" style={quiet}>
            <Sparkles className="w-4 h-4" /> Add one by Lulia
          </button>
          <button type="button" disabled={saving || full} onClick={() => add('mine')}
            className="inline-flex items-center gap-1.5 rounded-xl px-3 py-2 text-[13px] font-bold disabled:opacity-40" style={quiet}>
            <Plus className="w-4 h-4" /> Write my own
          </button>
        </div>
      </div>

      <footer className="px-4 py-3" style={{ borderTop: '1px solid var(--border)' }}>
        {error && <p role="alert" className="mb-2 text-[13px]" style={{ color: 'var(--red, #B91C1C)' }}>{error}</p>}
        <p className="mb-2 text-[12px]" style={{ color: 'var(--text-mid)' }}>
          {saving && byLulia > 0 ? `Lulia is writing ${byLulia} question${byLulia === 1 ? '' : 's'} and checking the answers. Usually under a minute.`
            : 'Saving makes a new version. The sheet you have now is kept.'}
        </p>
        {/* On the left: Lulia's floating button sits over the bottom right corner of the window. */}
        <div className="flex gap-2">
          <button type="button" onClick={save} disabled={saving || !isDirty || stopped}
            className="action-primary inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-bold disabled:opacity-50">
            {saving && <Loader2 className="w-4 h-4 animate-spin" />} {saving ? 'Saving…' : 'Save changes'}
          </button>
          <button type="button" onClick={close} disabled={saving} className="action-secondary rounded-xl px-4 py-2 text-sm font-bold">Cancel</button>
        </div>
      </footer>
    </section>
  );
}
