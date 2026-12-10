'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { apiFetch } from '@/lib/api';
import { courseChoices, standardMatches } from '@/lib/courseStandards.mjs';
import { stateName } from '@/lib/usStates';

export default function CourseStandards({ classId, courseName, state, onSaved, label = 'Edit course standards' }) {
  const [open, setOpen] = useState(false);
  const [data, setData] = useState(null);
  const [selected, setSelected] = useState(new Set());
  const [query, setQuery] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const [retry, setRetry] = useState(0);
  const endpoint = `/api/v1/classes/${classId}/course-standards`;
  const params = new URLSearchParams();
  if (state) params.set('state_code', state);
  const savePath = state ? endpoint + '?' + params : endpoint;
  params.set('include_available', 'true');
  const readPath = endpoint + '?' + params;

  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    setData(null);
    setNotice('');
    apiFetch(readPath, { signal: controller.signal }).then(result => {
      if (controller.signal.aborted) return;
      setData(result);
      setSelected(courseChoices(result).checked);
    }).catch(() => {
      if (!controller.signal.aborted) setNotice('Couldn’t load course standards.');
    });
    return () => controller.abort();
  }, [open, readPath, retry]);

  async function save() {
    setBusy(true);
    try {
      const result = await apiFetch(savePath, { method: 'PUT', body: JSON.stringify({
        standard_ids: [...selected], tier: data.available_tier,
      }) });
      setNotice('Saved for every period of ' + courseName + '.');
      setOpen(false);
      onSaved?.(result);
    } catch {
      setNotice('Couldn’t save these standards. Your selections are still here.');
    } finally {
      setBusy(false);
    }
  }

  function toggle(id) {
    setSelected(previous => {
      const next = new Set(previous);
      if (next.has(id)) next.delete(id); else next.add(id);
      return next;
    });
  }

  const matches = data?.available_standards.filter(row => standardMatches(row, query)) || [];
  const { suggested = [], current } = data ? courseChoices(data) : {};
  const national = data?.available_tier === 'national';
  const replacingNational = data?.is_fallback && data.available_tier === 'state';

  return (
    <section className="my-3" aria-label={`Standards setup for ${courseName}`}>
      <button type="button" className="font-bold underline underline-offset-4" aria-expanded={open}
        disabled={busy} onClick={() => { setOpen(!open); setQuery(''); setNotice(''); }}>
        {open ? 'Close course standards' : label} · {courseName}
      </button>
      {open && data && (
        <div className="mt-3 space-y-3">
          {!data.state_code ? <p className="text-sm">Choose your state in <Link href="/settings" className="font-bold underline">Settings</Link> to set up course standards.</p> : <>
            <p className="text-sm">{national
              ? `Lulia has no high school ${data.subject} standards loaded for ${stateName(data.state_code)}. You can select national standards for every period of ${courseName}.`
              : data.available_tier === 'state'
                ? `Choose the ${stateName(data.state_code)} high school standards to use for every period of ${courseName}.`
                : `Lulia has no state or national high school ${data.subject} standards available for this course. You can still use your own units or create work from a topic.`}
              {data.source === 'recommended' && (data.recommendation_source
                ? <> Initial selections follow Ohio’s <a className="underline" href={data.recommendation_source} target="_blank" rel="noreferrer">
                  {data.recommendation_basis === 'grade_band' ? 'grade-band standards' : 'course standards'}</a>.</>
                : ' The initial selections follow the state’s course list.')}
              {data.recommendation_review_status === 'pending_human_review' &&
                <> This pilot preview awaits curriculum review. Check the proposed selections against{' '}
                  <a className="underline" href={data.recommendation_source} target="_blank" rel="noreferrer">Ohio’s standards</a>.
                  Save the selections you want to use for this course.</>}
              {data.source === 'teacher' && ' You saved the selections for this course.'}
            </p>
            {replacingNational && <p className="text-sm">This course currently uses {data.framework_name}. Saving state standards replaces its national selections.</p>}
            {data.available_standards.length > 0 && <>
              {suggested.length > 0 && <button type="button" disabled={busy} className="text-sm font-bold underline"
                onClick={() => setSelected(previous => new Set([...previous, ...suggested]))}>
                Select suggested standards ({suggested.length})
              </button>}
              <label className="block text-sm font-bold">Find a course standard
                <input type="search" className="mt-1 block w-full rounded-lg border bg-white px-3 py-2 font-normal" value={query}
                  onChange={event => setQuery(event.target.value)} placeholder="Code, wording or topic" />
              </label>
              <fieldset className="max-h-72 overflow-y-auto space-y-2" disabled={busy}>
                <legend className="sr-only">Standards for {courseName}</legend>
                {matches.map(row => (
                  <label key={row.standard_id} className="flex items-start gap-2 text-sm">
                    <input type="checkbox" className="mt-1" checked={selected.has(row.standard_id)} onChange={() => toggle(row.standard_id)} />
                    <span><strong>{row.code}</strong> {row.description}<small className="block">{row.framework_name}</small></span>
                  </label>
                ))}
                {!matches.length && <p role="status">No course standards match this search.</p>}
              </fieldset>
              <div className="flex flex-wrap items-center gap-3">
                <button type="button" className="rounded-lg px-4 py-2 font-bold disabled:opacity-50" style={{ background: 'var(--text-dark)', color: 'white' }}
                  disabled={busy || (!selected.size && !current.size)} onClick={save}>{busy ? 'Saving…' : national ? 'Save national standards' : 'Save course standards'}</button>
                <span className="text-sm" aria-live="polite">{selected.size} selected</span>
              </div>
            </>}
          </>}
        </div>
      )}
      {open && !data && !notice && <p role="status" className="mt-2 text-sm">Loading standards…</p>}
      {notice && <p role="status" className="mt-2 text-sm">{notice}
        {open && !data && <button type="button" className="ml-2 underline" onClick={() => setRetry(value => value + 1)}>Try again</button>}
      </p>}
    </section>
  );
}
