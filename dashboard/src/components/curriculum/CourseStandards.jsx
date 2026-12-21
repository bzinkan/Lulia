'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { apiFetch } from '@/lib/api';
import { courseChoices, courseCode, chooseVersion, visibleCourseChoices } from '@/lib/courseStandards.mjs';
import { stateName } from '@/lib/usStates';

export default function CourseStandards({ classId, courseName, state, onSaved, label = 'Edit course standards' }) {
  const [open, setOpen] = useState(false);
  const [data, setData] = useState(null);
  const [selected, setSelected] = useState(new Set());
  const [query, setQuery] = useState('');
  const [courseOnly, setCourseOnly] = useState(false);
  const [matchesOnly, setMatchesOnly] = useState(false);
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
    setMatchesOnly(false);
    setCourseOnly(false);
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

  const evidence = data?.course_evidence;
  const idaho = evidence?.state === 'ID';
  const agency = idaho ? 'Idaho' : 'Indiana';
  const { rows: matches, suggested } = data ? visibleCourseChoices(data, query, matchesOnly, courseOnly) : { rows: [], suggested: [] };
  const { current } = data ? courseChoices(data) : {};
  const reviewCount = Object.keys(evidence?.updates || {}).length;
  const matchCount = Object.keys(evidence?.pages || {}).length + reviewCount;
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
              {evidence && (
                <section aria-label={agency + ' course publication'} className="rounded-xl border border-green-900/20 bg-[#EEF4EA] p-4 text-[#193E34]">
                  <h3 className="font-bold">{evidence.course} · {agency} {evidence.edition}</h3>
                  <p className="mt-1 text-sm">
                    {matchCount} of {evidence.publication_count} published standards match the code and wording here.
                    {evidence.implementation && <> These are review suggestions for {evidence.implementation}.</>}
                    {evidence.course_codes && <> A code alone may have different wording or apply to several courses.</>}
                    {' '}Only your saved choices apply to the course.
                  </p>
                  <div className="mt-3 flex flex-wrap gap-x-4 gap-y-2 text-sm font-bold underline underline-offset-4">
                    <a href={evidence.url} target="_blank" rel="noopener noreferrer">Course PDF</a>
                    {evidence.course_codes && evidence.info_url && <a href={evidence.info_url} target="_blank" rel="noopener noreferrer">
                      {idaho ? 'Idaho content standards' : 'Indiana science standards'}
                    </a>}
                    {evidence.guide_url && <a href={evidence.guide_url} target="_blank" rel="noopener noreferrer">Compare 2023 and 2026</a>}
                    {evidence.adoption_url && <a href={evidence.adoption_url} target="_blank" rel="noopener noreferrer">Adoption notice</a>}
                    {evidence.schedule_url && <a href={evidence.schedule_url} target="_blank" rel="noopener noreferrer">Implementation dates</a>}
                  </div>
                  {idaho && <details className="mt-2 text-sm">
                    <summary className="cursor-pointer py-2 font-bold">See all printed codes · Grades {evidence.grade_band.replace('-', '–')}</summary>
                    <p>Open a page to compare wording. A code missing from your class list needs manual review.</p>
                    <ul className="mt-2 max-h-52 overflow-y-auto divide-y divide-green-900/15" tabIndex={0}>
                      {Object.entries(evidence.course_codes).map(([code, location]) => (
                        <li key={code} className="flex flex-wrap items-center justify-between gap-x-2 py-1">
                          <strong>{code}</strong>
                          <a href={evidence.url + '#page=' + location.page} target="_blank" rel="noopener noreferrer"
                            aria-label={code + ', PDF page ' + location.page} className="inline-flex min-h-10 items-center font-bold underline">
                            {location.through ? 'Pages ' + location.page + '–' + location.through : 'Page ' + location.page}
                          </a>
                        </li>
                      ))}
                    </ul>
                  </details>}
                  {evidence.held_count > 0 && <p className="mt-2 text-sm">
                    {evidence.held_count === 1 ? 'One entry needs' : evidence.held_count + ' entries need'} review because the course PDF and comparison guide differ.
                    {' '}Check the code and wording before selecting these entries manually.
                  </p>}
                  {reviewCount > 0 && <p className="mt-2 text-sm font-semibold">
                    Compare saved wording for {reviewCount} {reviewCount === 1 ? 'standard' : 'standards'} below.
                    {' '}Only an individual choice can replace a saved version.
                  </p>}
                  {evidence.course_codes && <label className="mt-3 flex min-h-10 cursor-pointer items-center gap-2 text-sm font-bold">
                    <input type="checkbox" checked={courseOnly} onChange={e => setCourseOnly(e.target.checked)} />
                    Show only codes in this course PDF
                  </label>}
                  {matchCount > 0 && <label className="mt-3 flex min-h-10 cursor-pointer items-center gap-2 text-sm font-bold">
                    <input type="checkbox" checked={matchesOnly} onChange={e => setMatchesOnly(e.target.checked)} />
                    Show only publication matches
                  </label>}
                </section>
              )}
              {suggested.length > 0 && <button type="button" disabled={busy} className="text-sm font-bold underline"
                onClick={() => setSelected(previous => new Set([...previous, ...suggested]))}>
                {evidence ? 'Select publication matches' : 'Select suggested standards'} ({suggested.length})
              </button>}
              <label className="block text-sm font-bold">Find a course standard
                <input type="search" className="mt-1 block w-full rounded-lg border bg-white px-3 py-2 font-normal" value={query}
                  onChange={event => setQuery(event.target.value)} placeholder="Code, wording or topic" />
              </label>
              <fieldset className="max-h-72 overflow-y-auto space-y-2" disabled={busy}>
                <legend className="sr-only">Standards for {courseName}</legend>
                {matches.map(row => {
                  const id = row.standard_id;
                  const printed = courseCode(evidence, row);
                  const update = evidence?.updates?.[id];
                  if (update) {
                    const published = update.standard_id;
                    const choice = selected.has(id) ? id : selected.has(published) ? published : null;
                    return (
                      <fieldset key={id} className="min-w-0 space-y-1 rounded-lg border border-[#ADC4B6] p-3 text-sm">
                        <legend className="px-1 font-bold">{row.code} · Compare wording{printed?.essential && ' · Essential in ' + evidence.course}</legend>
                        {[[id, 'Saved version', row.description],
                          [published, evidence.edition + ' course PDF · page ' + update.page, update.description],
                          [null, 'Leave this standard out', '']].map(([value, label, text]) => (
                          <label key={value ?? 'omit'} className="flex min-h-10 cursor-pointer items-start gap-2 rounded px-1 py-2 has-[:checked]:bg-[#EEF4EA]">
                            <input type="radio" name={'version-' + classId + '-' + id} checked={choice === value}
                              className="mt-1" onChange={() => setSelected(previous => chooseVersion(previous, id, published, value))} />
                            <span className="min-w-0 break-words"><strong className="block">{label}</strong>{text}</span>
                          </label>
                        ))}
                      </fieldset>
                    );
                  }
                  return (
                    <label key={row.standard_id} className="flex items-start gap-2 text-sm">
                      <input type="checkbox" className="mt-1" checked={selected.has(row.standard_id)} onChange={() => toggle(row.standard_id)} />
                      <span className="min-w-0 break-words"><strong>{row.code}</strong> {row.description}
                        <small className="block">{row.framework_name}</small>
                        {printed?.essential && <small className="block font-bold text-[#21553F]">Essential in {evidence.course}</small>}
                        {printed && !evidence.pages?.[id] && <small className="block font-bold text-[#79431F]">
                          {printed.shared ? (idaho ? 'Wording appears under more than one code.' : 'Several courses use this code.') : 'Code found.'} Check wording on page {printed.page}.
                        </small>}
                        {evidence?.pages?.[row.standard_id] && <small className="block font-bold text-[#21553F]">
                          Matches the course PDF · page {evidence.pages[row.standard_id]}
                        </small>}
                        {evidence?.check_codes?.includes(row.code) && <small className="block font-bold text-[#79431F]">
                          Compare both state documents before using this code.
                        </small>}
                        {evidence?.shared_codes?.includes(row.code) && <small className="block font-bold text-[#79431F]">
                          Several courses use this code. Check the wording in your course PDF.
                        </small>}
                      </span>
                    </label>
                  );
                })}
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
