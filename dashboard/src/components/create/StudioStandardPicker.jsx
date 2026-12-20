'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { apiFetch } from '@/lib/api';
import { standardMatches } from '@/lib/courseStandards.mjs';
import StandardsCoverage, { StandardCheck } from '@/components/StandardsCoverage';
import CourseStandards from '@/components/curriculum/CourseStandards';

const GRADES = ['K', '1', '2', '3', '4', '5', '6', '7', '8'];
const PAGE = 8;

export default function StudioStandardPicker({ section, stateCode, selected, onSelect }) {
  const [mode, setMode] = useState('course');
  const [expanded, setExpanded] = useState(false);
  const [grade, setGrade] = useState('8');
  const [query, setQuery] = useState('');
  const [offset, setOffset] = useState(0);
  const [result, setResult] = useState(null);
  const course = mode === 'course';
  const subject = section.course_subject || section.subject;
  const params = new URLSearchParams({ grade, subject, state_code: stateCode || '',
    tier: 'state', curriculum_view: 'true', search: query.trim(), limit: String(PAGE), offset: String(offset) });
  const path = course
    ? `/api/v1/classes/${section.class_id}/course-standards`
    : `/api/v1/standards?${params}`;
  const available = expanded && (course || !!stateCode);

  useEffect(() => {
    if (!available) return;
    const controller = new AbortController();
    const timer = setTimeout(() => {
      apiFetch(path, { signal: controller.signal })
        .then(data => { if (!controller.signal.aborted) setResult({ path, data }); })
        .catch(() => { if (!controller.signal.aborted) setResult({ path, error: true }); });
    }, 150);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [available, path]);

  function showMode(next) {
    setMode(next);
    setExpanded(true);
    setOffset(0);
    setQuery('');
  }

  const response = result?.path === path ? result : null;
  const rows = response?.data?.standards || [];
  const courseEmpty = course && response?.data && !rows.length;
  const filtered = course ? rows.filter(row => standardMatches(row, query)) : rows;
  const visible = course ? filtered.slice(offset, offset + PAGE) : rows;
  const total = course ? filtered.length : response?.data?.total || 0;

  return <section className="cw-catalog" aria-label="Assignment standard">
    <div className="cw-catalog-top">
      <div><h2>Assignment standard</h2><p>{section.course_name} · {subject} · {stateCode || 'State not set'}</p></div>
      <div role="group" aria-label="Standards catalog">
        <button type="button" className="cw-button" aria-pressed={course} onClick={() => showMode('course')}>Course standards</button>
        <button type="button" className="cw-button" aria-pressed={!course} onClick={() => showMode('all')}>Browse all grades</button>
      </div>
    </div>
    {selected && <div className="cw-catalog-picked"><div>
      <strong>{selected.row.code}</strong> · Grade {selected.row.grade_level} · {selected.row.framework_name}
      <p>{selected.row.description}</p></div>
      <button type="button" className="cw-button" onClick={() => onSelect(null)}>Remove standard</button>
    </div>}
    {expanded && <>
      <div className="cw-catalog-filters">
        {!course && <label>Grade<select aria-label="Grade" value={grade} onChange={e => { setGrade(e.target.value); setOffset(0); }}>
          {GRADES.map(value => <option key={value} value={value}>{value === 'K' ? 'Kindergarten' : `Grade ${value}`}</option>)}
        </select></label>}
        {!courseEmpty && <label>Find a standard<input type="search" value={query} maxLength={160} placeholder="Code or wording"
          onChange={e => { setQuery(e.target.value); setOffset(0); }} /></label>}
        <button type="button" className="cw-button" onClick={() => setExpanded(false)}>Close list</button>
      </div>
      {!course && <StandardsCoverage review={response?.data?.coverage} />}
      {course && response?.data?.is_fallback && <p>{response.data.note}</p>}
      {!available ? <p role="status">Choose a state in <Link href="/settings" className="underline">Settings</Link> to browse K–8 state standards.</p>
        : !response ? <p role="status">Loading standards…</p>
        : response.error ? <p role="alert">Couldn’t load standards. <button type="button" className="cw-button"
            onClick={() => { setResult(null); setExpanded(false); }}>Close and try again</button></p>
        : courseEmpty ? <>
          <p role="status">{response.data.note || 'This course has no selected standards yet.'}</p>
          {!stateCode && <Link href="/settings" className="cw-button">Choose a state in Settings</Link>}
          {response.data.available_tier && stateCode && <CourseStandards classId={section.class_id} courseName={section.course_name} state={stateCode}
            label="Choose course standards" onSaved={data => {
              setQuery(''); setOffset(0); setResult({ path, data });
              if (selected && !selected.grade && !data.standards.some(row => row.standard_id === selected.row.standard_id)) onSelect(null);
            }} />}
        </>
        : !visible.length ? <p role="status">{query.trim() ? 'No standards match this search.' : `No grade ${grade} state standards are loaded for ${subject}.`}</p>
        : <><ul className="cw-catalog-list">{visible.map(row => <li key={row.standard_id}>
          <button type="button" onClick={() => { onSelect({ row, grade: course ? null : grade }); setExpanded(false); }}>
            <strong>{row.code}</strong> · Grade {row.grade_level} · {row.framework_name}<span>{row.description}</span>
            {!course && <StandardCheck review={response.data.coverage} code={row.code} />}
          </button>
        </li>)}</ul>
        {total > PAGE && <div className="cw-catalog-pages">
          <button type="button" className="cw-button" disabled={offset === 0} onClick={() => setOffset(offset - PAGE)}>Previous</button>
          <span>{offset + 1}–{Math.min(total, offset + PAGE)} of {total}</span>
          <button type="button" className="cw-button" disabled={offset + PAGE >= total} onClick={() => setOffset(offset + PAGE)}>Next</button>
        </div>}</>}
    </>}
  </section>;
}
