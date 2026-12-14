'use client';

import { useEffect, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';
import { apiFetch, apiRequest } from '@/lib/api';
import { classesFor, matchStudents } from '@/lib/ixlGrid.mjs';
import { ixlReading, preparePractice, readerPreview, reviewScores } from '@/lib/scoreSupport.mjs';

const field = 'block mt-1 w-full rounded-xl border border-[var(--border)] bg-white px-3 py-2 font-normal';
const action = 'action-primary rounded-xl px-4 py-2 text-sm font-bold disabled:opacity-60';

function ScoreSupportReview({ reading, classroom, intent }) {
  const smart = reading.columns[0].kind === 'smartscore';
  const [cutoff, setCutoff] = useState(smart ? '' : '70');
  const [skill, setSkill] = useState('');
  const [making, setMaking] = useState(false);
  const [error, setError] = useState('');
  const [showPractice, setShowPractice] = useState(intent === 'reteach');
  const router = useRouter();
  const active = useRef(null);
  useEffect(() => () => active.current?.abort(), []);
  const result = reviewScores(reading, cutoff);
  const { grade_level: grade, class_id: classId } = classroom;

  async function makePractice(event) {
    event.preventDefault();
    if (making) return;
    const { body, error: problem } = preparePractice(classId, skill, reading);
    if (problem) { setError(problem); return; }
    const request = new AbortController();
    active.current = request;
    setMaking(true);
    setError('');
    try {
      const config = await apiFetch('/api/v1/config', { signal: request.signal });
      if (!config.reader_grade_support) throw new Error();
      const turn = await apiFetch('/api/v1/create/turns', { method: 'POST', body: JSON.stringify(body), signal: request.signal });
      if (request.signal.aborted) return;
      if (!turn.thread_id) throw new Error();
      const params = new URLSearchParams({ thread: turn.thread_id });
      if (turn.message?.artifact_id) params.set('artifact', turn.message.artifact_id);
      router.push('/create?' + params.toString());
    } catch {
      setError('Lulia could not open this practice. Check your class and try again.');
      setMaking(false);
    }
  }

  return (
    <section className="space-y-4 text-sm">
      <p><strong>{classroom.name}</strong>{grade && <> · Grade {grade}</>} · {reading.columns[0].title}</p>
      <p>No grades will change. This review is private to you.</p>
      <label className="block font-bold">
        {smart ? 'SmartScore below' : 'Score below (%)'}
        <input className={field + ' max-w-28'} value={cutoff} onChange={e => setCutoff(e.target.value)}
          type="number" min="0.01" max="100" step="any" placeholder={smart ? '1–100' : ''} />
      </label>
      {result.error ? <p role="status">{result.error}</p> : (
        <>
          <h2 className="font-serif text-xl" aria-live="polite">{result.below.length} of {result.valid} matched scores below {cutoff}{smart ? '' : '%'}</h2>
          <ul className="divide-y divide-[var(--border)]">
            {result.below.map((row, i) => <li key={i} className="flex justify-between gap-4 py-1">
              <span>{row.name}</span><b>{row.evidence}</b></li>)}
          </ul>
          {result.exceptions.length > 0 && <details>
            <summary className="cursor-pointer font-bold">Left out of this count ({result.exceptions.length})</summary>
            <ul>{result.exceptions.map((row, i) => <li key={i} className="flex justify-between gap-4 py-1">
              <span>{row.name}</span><span>{row.reason}</span></li>)}</ul>
          </details>}
        </>
      )}
      {showPractice ? (
        <form className="space-y-3 border-t border-[var(--border)] pt-4" onSubmit={makePractice}>
          <h2 className="font-serif text-xl">Make reteaching practice</h2>
          <p>A score alone can’t tell us what went wrong. Choose one skill for an explanation, a worked example, practice and an answer key.</p>
          <label className="block font-bold">Skill to reteach
            <input className={field} required maxLength={160} autoComplete="off" value={skill} disabled={making}
              onChange={e => { setSkill(e.target.value); setError(''); }} placeholder="For example, comparing equivalent fractions" />
          </label>
          <p>Only your skill and class context go to Create. Leave student names and scores out.</p>
          {error && <p role="alert">{error}</p>}
          <button disabled={making || !skill.trim()} className={action} type="submit">{making ? 'Opening Create…' : 'Make practice in Create'}</button>
        </form>
      ) : <button className={action} onClick={() => setShowPractice(true)}>Reteach a skill</button>}
    </section>
  );
}

// Separate from ScoreFileImport. This path has no grade mutation or preselected import.
export default function SupportFromReport({ intent, classroom, file, title, grid, onImport }) {
  const [status, setStatus] = useState('loading');
  const [data, setData] = useState(null);
  const [skillId, setSkillId] = useState('');
  const classId = classroom.class_id;
  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    async function load() {
      const config = await apiFetch('/api/v1/config', { signal });
      if (signal.aborted) return;
      if (config.reader_grade_support !== true) { setStatus('paused'); return; }
      const next = grid ? await apiFetch('/api/v1/classes/' + encodeURIComponent(classId) + '/students', { signal })
        : await readerPreview(apiRequest, classId, file, title, signal);
      if (signal.aborted) return;
      if (!grid && next.class?.class_id !== classId) throw new Error();
      setData(next);
      setStatus('ready');
    }
    load().catch(() => { if (!signal.aborted) setStatus('error'); });
    return () => controller.abort();
  }, [classId, file, grid, title]);

  const skill = grid?.skills.find(k => k.skill === skillId);
  const roster = (data?.students || []).filter(s => s.class_number >= 0);
  let matches;
  if (grid && skill && data) {
    let saved = {};
    try { saved = JSON.parse(window.localStorage.getItem('lulia.ixl.match.' + classId) || '{}') || {}; } catch { /* private mode */ }
    matches = matchStudents(grid.students, roster, saved).matches;
  }
  const reading = !grid ? data : matches && ixlReading(grid, skill, matches, roster);
  const eligible = !grid || classesFor(grid, [classroom]).length > 0;
  return (
    <div className="space-y-4 rounded-card border border-[var(--border)] bg-[var(--warm-card)] p-4">
      {status === 'loading' && <p role="status">Checking your class…</p>}
      {status === 'paused' && <p role="status">Score support is paused. You can still review an import.</p>}
      {status === 'error' && <p role="alert">Lulia could not match this report. Check the class, names and scores, then reopen Reader.</p>}
      {status === 'ready' && !eligible && <p role="status">Choose a class with the same grade and subject as this Score Grid.</p>}
      {status === 'ready' && eligible && grid && <label className="block text-sm font-bold">
        IXL skill for {classroom.name}
        <select className={field} value={skillId} onChange={e => setSkillId(e.target.value)}>
          <option value="">Choose one skill</option>
          {grid.skills.map(k => <option key={k.skill} value={k.skill}>{k.code} {k.name}</option>)}
        </select>
      </label>}
      {status === 'ready' && eligible && reading && <ScoreSupportReview key={skillId} reading={reading} classroom={classroom} intent={intent} />}
      <button type="button" className="text-sm font-bold underline" onClick={onImport}>Switch to import review</button>
    </div>
  );
}
