'use client';

import { useEffect, useState } from 'react';
import { apiFetch } from '@/lib/api';

export default function CourseStandards({ classId, courseName, state, onSaved }) {
  const [open, setOpen] = useState(false);
  const [data, setData] = useState(null);
  const [selected, setSelected] = useState(new Set());
  const [query, setQuery] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const [retry, setRetry] = useState(0);
  const endpoint = `/api/v1/classes/${classId}/course-standards?state_code=${encodeURIComponent(state)}`;

  useEffect(() => {
    if (!open) return;
    let current = true;
    setData(null);
    setNotice('');
    apiFetch(endpoint + '&include_available=true').then(result => {
      if (!current) return;
      setData(result);
      setSelected(new Set(result.recommendation_candidates ?? result.standards.map(row => row.standard_id)));
    }).catch(() => {
      if (current) setNotice('Couldn’t load course standards.');
    });
    return () => { current = false; };
  }, [open, endpoint, retry]);

  async function save() {
    setBusy(true);
    try {
      await apiFetch(endpoint, { method: 'PUT', body: JSON.stringify({ standard_ids: [...selected] }) });
      setNotice('Saved for every period of ' + courseName + '.');
      setOpen(false);
      onSaved();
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

  const search = query.trim().toLowerCase();
  const matches = data?.available_standards.filter(row =>
    (row.code + ' ' + row.description).toLowerCase().includes(search)) || [];

  return (
    <section className="mb-4 rounded-card border p-4" style={{ background: 'var(--warm-card)', borderColor: 'var(--border)' }}>
      <button type="button" className="font-bold underline underline-offset-4" aria-expanded={open}
        disabled={busy} onClick={() => { setOpen(!open); setQuery(''); setNotice(''); }}>
        {open ? 'Close course standards' : 'Edit course standards'} · {courseName}
      </button>
      {open && data && (
        <div className="mt-3 space-y-3">
          <p className="text-sm">These {state} standards guide new work for every period of {courseName}.
            {data.source === 'recommended' && (data.recommendation_source
              ? <> Initial selections follow Ohio’s <a className="underline" href={data.recommendation_source} target="_blank" rel="noreferrer">
                {data.recommendation_basis === 'grade_band' ? 'grade-band standards' : 'course standards'}</a>.</>
              : ' The initial selections follow the state’s course list.')}
            {data.recommendation_review_status === 'pending_human_review' &&
              <> This pilot preview awaits curriculum review. Check the proposed selections against{' '}
                <a className="underline" href={data.recommendation_source} target="_blank" rel="noreferrer">Ohio’s standards</a>.
                Save the selections you want to use for this course.</>}
            {data.source === 'teacher' && ' You saved the selections for this course.'}</p>
          <label className="block text-sm font-bold">Find a standard
            <input className="mt-1 block w-full rounded-lg border bg-white px-3 py-2 font-normal" value={query}
              onChange={event => setQuery(event.target.value)} placeholder="Search code or wording" />
          </label>
          <fieldset className="max-h-72 overflow-y-auto space-y-2" disabled={busy}>
            <legend className="sr-only">Standards for {courseName}</legend>
            {matches.map(row => (
              <label key={row.standard_id} className="flex items-start gap-2 text-sm">
                <input type="checkbox" className="mt-1" checked={selected.has(row.standard_id)} onChange={() => toggle(row.standard_id)} />
                <span><strong>{row.code}</strong> {row.description}</span>
              </label>
            ))}
            {!matches.length && <p>{data.available_standards.length ? 'No standards match this search.' : 'No state standards are loaded for this subject.'}</p>}
          </fieldset>
          <div className="flex items-center gap-3">
            <button type="button" className="rounded-lg px-4 py-2 font-bold" style={{ background: 'var(--text-dark)', color: 'white' }}
              disabled={busy || !data.available_standards.length} onClick={save}>{busy ? 'Saving…' : 'Save course standards'}</button>
            <span className="text-sm">{selected.size} selected</span>
          </div>
        </div>
      )}
      {open && !data && !notice && <p role="status" className="mt-2 text-sm">Loading standards…</p>}
      {notice && <p role="status" className="mt-2 text-sm">{notice}
        {open && !data && <button className="ml-2 underline" onClick={() => setRetry(value => value + 1)}>Try again</button>}
      </p>}
    </section>
  );
}
