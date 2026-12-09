'use client';
// One HMH lesson, opened the way a standard is (Phase 132): the state's standards it teaches, the teacher's marks, what is
// made for it, and Make. The standards are HMH's own, Lulia's match, or the teacher's pick, and the panel says which.
import { useEffect, useRef, useState } from 'react';
import { Check, ExternalLink, Loader2, Search } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { changedFrom } from '@/lib/closeGuard.mjs';
import { gradeName, lessonNote, standardsSaid } from '@/lib/hmhShelf.mjs';
import { stateName } from '@/lib/usStates';
import MakeChoices from './MakeChoices';
import PanelShell, { MadeSheets } from './PanelShell';

const COULD_NOT = 'Lulia couldn’t load this lesson. Try again.';

function plain(error, fallback) {
  const text = String(error?.message || '').replace(/^API \d+: /, '');
  try { return JSON.parse(text).error || fallback; } catch { return fallback; }
}

/** The state's standards to choose from, the class's own grade first. */
function Picker({ classId, lesson, onSaved, onCancel, onUnsaved }) {
  const [listed, setListed] = useState(null);
  const [picked, setPicked] = useState(() => lesson.standards.map((s) => s.code));
  const unsaved = changedFrom([...lesson.standards.map((s) => s.code)].sort(), [...picked].sort());
  useEffect(() => { onUnsaved(unsaved); }, [unsaved]); // eslint-disable-line react-hooks/exhaustive-deps
  const [query, setQuery] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  useEffect(() => {
    let live = true;
    apiFetch(`/api/v1/textbook/classes/${classId}/standards/options`)
      .then((r) => { if (live) setListed(r.standards || []); })
      .catch(() => { if (live) { setListed([]); setError('Lulia couldn’t load the standards. Close this and try again.'); } });
    return () => { live = false; };
  }, [classId]);

  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const shown = (listed || []).filter((s) => words.every((w) => `${s.code} ${s.description} ${s.domain}`.toLowerCase().includes(w)));
  async function save(codes) {
    setBusy(true); setError('');
    try {
      onSaved(await apiFetch(`/api/v1/textbook/classes/${classId}/lesson/standards`, { method: 'PUT', body: JSON.stringify({ key: lesson.key, codes }) }));
    } catch (e) { setError(plain(e, 'Lulia couldn’t save that. Try again.')); setBusy(false); }
  }
  return (
    <div className="rounded-xl p-3 mb-5" style={{ background: 'white', border: '1px solid var(--border)' }}>
      <label className="flex items-center gap-2 rounded-lg px-2.5 py-1.5 mb-2" style={{ border: '1px solid var(--border)' }}>
        <Search className="w-4 h-4 shrink-0" aria-hidden="true" style={{ color: 'var(--text-mid)' }} />
        <span className="sr-only">Find a standard</span>
        <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Find a standard" className="w-full bg-transparent text-[13.5px] outline-none" style={{ color: 'var(--text-dark)' }} />
      </label>
      {listed === null ? <p role="status" className="text-[13px] flex items-center gap-2"><Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" /> Loading…</p> : (
        <ul className="max-h-56 overflow-y-auto pr-1">
          {shown.map((s) => (
            <li key={s.code}>
              <label className="flex items-start gap-2 py-1 text-[13px]" style={{ color: 'var(--text-dark)' }}>
                <input type="checkbox" checked={picked.includes(s.code)} disabled={busy} className="mt-1" style={{ accentColor: 'var(--coral)' }}
                  onChange={() => setPicked((now) => (now.includes(s.code) ? now.filter((c) => c !== s.code) : [...now, s.code]))} />
                <span><b>{s.code}</b>{!s.own && <span className="ml-1 text-[11px] font-bold" style={{ color: 'var(--text-mid)' }}>{gradeName(s.grade)}</span>} {s.description}</span>
              </label>
            </li>
          ))}
          {!shown.length && <li className="text-[13px] py-1" style={{ color: 'var(--text-mid)' }}>No standard has those words.</li>}
        </ul>
      )}
      {error && <p role="alert" className="text-[12.5px] mt-2" style={{ color: 'var(--red, #B91C1C)' }}>{error}</p>}
      <div className="flex flex-wrap items-center gap-2 mt-2">
        <button type="button" disabled={busy || !picked.length} onClick={() => save(picked)} className="action-primary px-3 py-1.5 rounded-xl text-[12.5px] font-bold disabled:opacity-60">Use {picked.length || ''} {picked.length === 1 ? 'standard' : 'standards'}</button>
        <button type="button" disabled={busy} onClick={() => save([])} className="action-secondary px-3 py-1.5 rounded-xl text-[12.5px] font-bold disabled:opacity-60">None of these</button>
        {lesson.standards_from === 'teacher' && <button type="button" disabled={busy} onClick={() => save(null)} className="text-[12.5px] font-bold underline" style={{ color: 'var(--text-mid)' }}>Undo my choice</button>}
        <button type="button" disabled={busy} onClick={onCancel} className="text-[12.5px] font-bold underline ml-auto" style={{ color: 'var(--text-mid)' }}>Cancel</button>
      </div>
    </div>
  );
}

export default function LessonPanel({ classId, lessonKey, version, marking, error: markError, onMark, onChanged, onClose }) {
  const [lesson, setLesson] = useState(null);
  const [error, setError] = useState('');
  const [choosing, setChoosing] = useState(false);
  const [pickedUnsaved, setPickedUnsaved] = useState(false);
  const asked = useRef(0);

  async function load() {
    const mine = ++asked.current;
    setError('');
    try {
      const got = await apiFetch(`/api/v1/textbook/classes/${classId}/lesson?key=${encodeURIComponent(lessonKey)}`);
      if (mine === asked.current) setLesson(got);
    } catch (e) { if (mine === asked.current) setError(plain(e, COULD_NOT)); }
  }
  useEffect(() => { load(); }, [classId, lessonKey, version]); // eslint-disable-line react-hooks/exhaustive-deps

  const state = lesson?.state_code ? stateName(lesson.state_code) : 'your state';
  return (
    <PanelShell titleId="hmh-lesson-title" onClose={onClose} unsaved={choosing && pickedUnsaved} what="your choice of standards">
      <p className="text-[12px] mb-1 pr-8 truncate" style={{ color: 'var(--text-light)' }}>{lesson ? ['HMH', lesson.unit, lesson.label].filter(Boolean).join(' · ') : 'HMH'}</p>
      <h3 id="hmh-lesson-title" className="font-serif text-[20px] leading-snug" style={{ color: 'var(--text-dark)' }}>{lesson?.title || (error ? 'HMH lesson' : 'Loading…')}</h3>
      {!lesson && error && (
        <div role="alert" className="mt-3 text-[13px]" style={{ color: 'var(--red, #B91C1C)' }}>{error}{' '}
          <button type="button" onClick={load} className="font-bold underline">Try again</button></div>
      )}
      {lesson && (
        <>
          {lesson.i_can && <p className="text-[13.5px] mt-1" style={{ color: 'var(--text-mid)' }}>{lesson.i_can}</p>}
          <p className="text-[12.5px] mt-1 mb-4 flex flex-wrap gap-x-3" style={{ color: 'var(--text-mid)' }}>
            {lesson.book_pages && <span>Student book pp. {lesson.book_pages}</span>}
            {lesson.hmh_url && (
              <a href={lesson.hmh_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-bold underline underline-offset-2" style={{ color: 'var(--coral)' }}>
                Open in HMH <ExternalLink className="w-3 h-3" aria-hidden="true" />
              </a>
            )}
          </p>

          <div className="flex items-baseline justify-between gap-3 mb-1">
            <h4 className="text-[12px] font-semibold" style={{ color: 'var(--text-mid)' }}>{standardsSaid(lesson, state)}</h4>
            {!choosing && <button type="button" onClick={() => setChoosing(true)} className="text-[12.5px] font-bold underline shrink-0" style={{ color: 'var(--text-mid)' }}>Change</button>}
          </div>
          {choosing ? (
            <Picker classId={classId} lesson={lesson} onCancel={() => setChoosing(false)} onUnsaved={setPickedUnsaved}
              onSaved={(next) => { setLesson(next); setChoosing(false); onChanged(); }} />
          ) : (
            <ul className="mb-5">
              {lesson.standards.map((s) => (
                <li key={s.code} className="py-2 flex items-start gap-3" style={{ borderTop: '1px solid var(--border)' }}>
                  <p className="flex-1 min-w-0 text-[13.5px]" style={{ color: 'var(--text-dark)' }}>
                    <span className="inline-block rounded-md px-1.5 py-0.5 text-[12px] font-bold mr-2" style={{ background: s.taught ? '#CFE5DA' : '#E6F0EC' }}>{s.code}</span>
                    {!s.own && s.grade && <span className="inline-block rounded-full px-2 py-0.5 text-[11px] font-bold mr-2" style={{ background: 'var(--amber-bg, #FEF3C7)' }}>{gradeName(s.grade)}</span>}
                    {s.description}
                  </p>
                  <button type="button" aria-pressed={s.taught} disabled={Boolean(marking)} onClick={() => onMark(s.code, !s.taught)}
                    aria-label={s.taught ? `${s.code} is taught. Take the mark back` : `Mark ${s.code} as taught`}
                    className="shrink-0 inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-[12.5px] font-bold disabled:opacity-60"
                    style={s.taught ? { background: 'var(--sage)', color: 'white', border: '1px solid var(--sage)' } : { background: 'white', color: 'var(--text-mid)', border: '1px solid var(--border)' }}>
                    {marking === s.code ? <Loader2 className="w-3.5 h-3.5 animate-spin" aria-hidden="true" /> : <Check className="w-3.5 h-3.5" aria-hidden="true" />}
                    {s.taught ? 'Taught' : 'Mark taught'}
                  </button>
                </li>
              ))}
              {!lesson.standards.length && <li className="text-[13px] py-1" style={{ color: 'var(--text-light)' }}>None yet. Press Change to choose one.</li>}
            </ul>
          )}
          {markError && <p role="alert" className="text-[13px] mb-4" style={{ color: 'var(--red, #B91C1C)' }}>{markError}</p>}
          <MadeSheets sheets={lesson.sheet_list} count={lesson.sheets} label="Made for this lesson" />
          <MakeChoices classId={classId} target={{ lesson: lesson.key }} note={lessonNote(lesson, state)} />
        </>
      )}
    </PanelShell>
  );
}
