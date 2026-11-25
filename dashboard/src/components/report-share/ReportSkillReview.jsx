'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import { apiFetch } from '@/lib/api';
import { US_STATES } from '@/lib/usStates';
import { activities, confirmSkill, matchingPath, rankSkills, reportSkillHeadings, reviewedStandardsResult, skillOptions } from './reportSkillMapping.mjs';

const FIELD = 'mt-1 w-full rounded-xl border border-[var(--border)] bg-white px-3 py-2 text-sm text-[var(--text-dark)]';
const BUTTON = 'rounded-xl border border-[var(--border)] px-3 py-2 text-sm font-semibold hover:bg-[var(--warm-bg)] disabled:opacity-50';

function SkillChoice({ heading, focus, classCatalog, mapping, save }) {
  const [filter, setFilter] = useState('');
  const [selection, setSelection] = useState('');
  const [activity, setActivity] = useState('');
  const [lookup, setLookup] = useState({ matches: [], note: '' });
  const [selectedMatch, setSelectedMatch] = useState(null);
  const [feedback, setFeedback] = useState('');
  const [searching, setSearching] = useState(false);
  const request = useRef(null);
  useEffect(() => () => request.current?.abort(), []);
  const options = useMemo(() => skillOptions(focus, classCatalog,
    selectedMatch ? [selectedMatch, ...lookup.matches] : lookup.matches
  ), [focus, classCatalog, lookup, selectedMatch]);
  const ranked = useMemo(() => rankSkills(heading, options), [heading, options]);
  const search = filter.trim().toLowerCase();
  const visible = ranked.filter(option => option.id === selection ||
    (option.label + ' ' + option.description + ' ' + option.unitName).toLowerCase().includes(search));
  const chosen = options.find(option => option.id === selection);
  const path = matchingPath(selection, options, classCatalog);

  function select(id) {
    request.current?.abort();
    setSearching(false);
    setFeedback('');
    const result = lookup.matches.find(match => 'standard:' + match.code === id);
    if (!result) setLookup({ matches: [], note: '' });
    setSelectedMatch(result ?? (selectedMatch && 'standard:' + selectedMatch.code === id ? selectedMatch : null));
    setSelection(id);
  }

  async function findStandards() {
    if (!path) return;
    const controller = new AbortController();
    request.current?.abort();
    request.current = controller;
    setSearching(true);
    setFeedback('');
    setLookup({ matches: [], note: '' });
    try {
      const result = await apiFetch(path, { signal: controller.signal });
      if (controller.signal.aborted) return;
      const reviewed = reviewedStandardsResult(result);
      setLookup(reviewed);
      if (reviewed.matches.length) {
        setFilter('');
        setFeedback(reviewed.note ? '' : 'Related standards are available below. Choose the one you teach.');
      } else {
        setFeedback(reviewed.note ? '' : 'No related published standards found for this skill.');
      }
    } catch {
      if (!controller.signal.aborted) setFeedback('Standards search is unavailable. You can still confirm a skill from the list.');
    } finally {
      if (!controller.signal.aborted) setSearching(false);
    }
  }

  if (mapping) {
    const chosenActivity = activities.find(item => item.id === mapping.activityId);
    return <div className="space-y-2">
      <p className="text-sm"><strong>{mapping.label}</strong> · {chosenActivity?.label}</p>
      {mapping.matchContext && <p className="text-sm text-[var(--text-mid)]">{mapping.matchContext}</p>}
      <button type="button" className={BUTTON} onClick={() => save(null)}>Change match</button>
    </div>;
  }

  return <div className="space-y-3">
    <label className="block text-sm">Filter skills and standards on this device
      <input className={FIELD} value={filter} onChange={event => setFilter(event.target.value)} placeholder="Skill, unit or standard code" />
    </label>
    <label className="block text-sm">Instructional skill or standard
      <select className={FIELD} value={selection} onChange={event => select(event.target.value)}>
        <option value="">Choose a match</option>
        {visible.map(option => <option key={option.id} value={option.id}>
          {option.group} · {option.label}{option.description && ' — ' + option.description}
        </option>)}
      </select>
    </label>
    {chosen?.unitName && <p className="text-sm text-[var(--text-mid)]">{chosen.group} · {chosen.unitName}</p>}
    {chosen?.description && <p className="text-sm">{chosen.description}</p>}
    {chosen?.matchContext && <p className="text-sm font-semibold">{chosen.matchContext}</p>}
    {path && <div>
      <button className={BUTTON} type="button" disabled={searching} onClick={findStandards}>
        {searching ? 'Finding standards…' : 'Find related standards'}
      </button>
      <p className="mt-1 text-xs text-[var(--text-mid)]">Search uses “{chosen.label}” and the class grade, subject and state.</p>
    </div>}
    {feedback && <p className="text-sm" role="status">{feedback}</p>}
    {lookup.note && <p className="text-sm" role="status">{lookup.note}</p>}
    {lookup.matches.length > 0 && <div className="flex flex-wrap gap-2">
      {lookup.matches.map(match =>
        <button type="button" key={match.standard_id || match.code} className={BUTTON}
          onClick={() => select('standard:' + match.code)}>{match.code}</button>
      )}
    </div>}
    <label className="block text-sm">Instructional activity
      <select className={FIELD} value={activity} onChange={event => setActivity(event.target.value)}>
        <option value="">Choose an activity</option>
        {activities.map(item => <option key={item.id} value={item.id}>{item.label}</option>)}
      </select>
    </label>
    <button type="button" className={BUTTON} disabled={!chosen || !activity}
      onClick={() => save(confirmSkill(selection, activity, options))}>Confirm skill and activity</button>
  </div>;
}

function ClassSkillReview({ classId, evidence, mappings, onChange }) {
  const [context, setContext] = useState(null);
  const [refresh, setRefresh] = useState(0);
  const [reviewState, setReviewState] = useState('');
  const [selectedHeading, setSelectedHeading] = useState('');
  const headings = reportSkillHeadings(evidence);
  const heading = headings.includes(selectedHeading) ? selectedHeading : headings[0];
  const hasHeadings = Boolean(heading);
  useEffect(() => {
    if (!classId || !hasHeadings) return;
    const controller = new AbortController();
    const options = { signal: controller.signal };
    const id = encodeURIComponent(classId);
    const query = reviewState ? '?state_if_missing=' + encodeURIComponent(reviewState) : '';
    Promise.allSettled([
      apiFetch('/api/v1/next-week/focus?class_id=' + id, options),
      apiFetch('/api/v1/classes/' + id + '/intelligence/curriculum/catalog' + query, options),
    ]).then(([focus, catalog]) => {
      if (!controller.signal.aborted) setContext({
        focus: focus.value, catalog: catalog.value,
        incomplete: focus.status === 'rejected' || catalog.status === 'rejected',
      });
    });
    return () => controller.abort();
  }, [classId, hasHeadings, refresh, reviewState]);

  function save(mapping) {
    onChange(previous => {
      const next = { ...previous, [heading]: mapping };
      if (!mapping) delete next[heading];
      return next;
    });
  }

  if (!heading) return null;
  return <section className="space-y-3 rounded-2xl border border-[var(--border)] p-4" aria-label="Match report skills">
    <h3 className="font-semibold">Match report skills</h3>
    <p className="text-sm text-[var(--text-mid)]">Choose what each heading means for this class before using it for lessons or growth plans.</p>
    <label className="block text-sm">Report heading on this device
      <select className={FIELD} value={heading} onChange={event => setSelectedHeading(event.target.value)}>
        {headings.map(source => <option key={source} value={source}>
          {source}{Object.hasOwn(mappings, source) ? ' · Confirmed' : ''}
        </option>)}
      </select>
    </label>
    {classId && !context && <p role="status" className="text-xs">Loading class standards…</p>}
    {(reviewState || (context?.catalog && !context.catalog.state_code)) && <label className="block text-sm">
      State for standards in this review
      <select className={FIELD} value={reviewState} onChange={event => {
        setContext(null);
        setReviewState(event.target.value);
      }}>
        <option value="">Use available unit standards and instructional skills</option>
        {US_STATES.map(([code, name]) => <option key={code} value={code}>{name}</option>)}
      </select>
    </label>}
    {context?.incomplete && <div className="flex flex-wrap items-center gap-2 text-xs">
      Some class standards could not be loaded.
      <button className={BUTTON} type="button" onClick={() => { setContext(null); setRefresh(value => value + 1); }}>Retry</button>
    </div>}
    <SkillChoice key={JSON.stringify([heading, reviewState])} heading={heading} focus={context?.focus} classCatalog={context?.catalog}
      mapping={Object.hasOwn(mappings, heading) ? mappings[heading] : null} save={save} />
  </section>;
}

export function ReportSkillReview(props) {
  return <ClassSkillReview key={JSON.stringify([props.classId, props.evidence?.context?.key])} {...props} />;
}

export default ReportSkillReview;
