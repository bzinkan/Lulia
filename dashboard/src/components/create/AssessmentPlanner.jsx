'use client';

import { useEffect, useState } from 'react';
import { ChevronDown, Plus, X } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { LEVELS } from '@/lib/makeChoices.mjs';
import { FORMATS, PURPOSES, lessonSkills, taughtSkills, toggleFormat } from '@/lib/assessmentPlan.mjs';
import styles from './AssessmentPlanner.module.css';

function TaughtStandards({ classId, skills, add }) {
  const [state, setState] = useState(null);
  const [lessons, setLessons] = useState([]);
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setState(null);
    setLessons([]);
    apiFetch(`/api/v1/create/assessment-skills?class_id=${encodeURIComponent(classId)}`, { signal: controller.signal })
      .then(data => { if (!controller.signal.aborted) setLessons(lessonSkills(data)); })
      .catch(() => { /* Optional suggestions. The teacher can still add a skill manually. */ });
    apiFetch(`/api/v1/classes/${encodeURIComponent(classId)}/intelligence/curriculum/standards`,
      { signal: controller.signal }).then(data => {
      if (!controller.signal.aborted) setState(taughtSkills(data));
    }).catch(() => { if (!controller.signal.aborted) setState(false); });
    return () => controller.abort();
  }, [classId, retry]);
  const full = skills.length >= 50;
  return <>
    {lessons.length > 0 && <label>From recent completed lessons
      <select disabled={full} value="" onChange={e => {
        const found = lessons.find(s => s.name === e.target.value);
        if (found) add({ name: found.name });
      }}>
        <option value="">Add a skill from a lesson…</option>
        {lessons.map(s => <option key={s.name} value={s.name}
          disabled={skills.some(row => row.name.trim().toLowerCase() === s.name.toLowerCase())}>
          {s.lesson && s.lesson !== s.name ? `${s.lesson} · ${s.name}` : s.name}
        </option>)}
      </select>
    </label>}
    {state === false ? <p role="alert">Couldn’t load taught standards.{' '}
      <button type="button" className="underline" onClick={() => setRetry(n => n + 1)}>Try again</button></p>
      : !state ? <p role="status">Loading taught standards…</p>
      : !state.length ? <p>No standards marked taught in this class’s curriculum. You can add a skill below.</p>
      : <label>From this class’s curriculum
        <select disabled={full} value="" onChange={e => {
          const found = state.find(s => s.code === e.target.value);
          if (found) add({ code: found.code, name: found.name });
        }}>
          <option value="">Add a standard you marked taught…</option>
          {state.map(s => <option key={s.code} value={s.code} disabled={skills.some(row => row.code === s.code)}>
            {s.code} · {s.name}
          </option>)}
        </select>
      </label>}
  </>;
}

function NumberField({ label, value, suggested, max, change }) {
  return <label>{label}
    <input type="number" min="1" max={max} step="1" inputMode="numeric" value={value ?? ''}
      placeholder={suggested != null ? String(suggested) : 'Auto'} onChange={e => change(e.target.value)} />
  </label>;
}

// The editable draft keeps blank cells blank. The summary and outgoing request
// share the exact same computed values, including each automatic allocation.
export default function AssessmentPlanner({ draft, result, onChange, classId, disabled, files, file, onFile, week = false, sourceNote }) {
  const [expanded, setExpanded] = useState(false);
  const { plan, error, estimated, sessions } = result;
  const rows = draft?.skills || [];
  const update = patch => onChange({ ...draft, ...patch });
  const add = row => update({ skills: [...rows, row] });
  const edit = (index, patch) => update({ skills: rows.map((row, i) => i === index ? { ...row, ...patch } : row) });
  return <fieldset className={styles.planner} disabled={disabled}>
    <legend>{week ? 'Assessment days' : 'Assessment plan'}</legend>
    <div className={styles.controls}>
      {!sourceNote && <label>Purpose
        <select value={draft ? plan.purpose : ''} onChange={e => e.target.value ? update({ purpose: e.target.value }) : onChange(null)}>
          <option value="">{week ? 'From each lesson' : 'From your request'}</option>
          {PURPOSES.map(p => <option key={p.id} value={p.id}>{p.label}</option>)}
        </select>
      </label>}
      {files && <label>Deliver as
        <select value={file} onChange={e => onFile(e.target.value)}>
          {files.map(f => <option key={f.id} value={f.id}>{f.label}</option>)}
        </select>
      </label>}
    </div>
    {week && <p>{draft ? 'Uses scheduled assessment days. Without a pacing calendar or a scheduled assessment, uses the last teaching day.' : 'Each assessment follows its lesson unless you set a plan for this week.'} Other lesson days keep their exit tickets.</p>}
    {sourceNote && <p>{sourceNote}</p>}
    {files && !files.some(f => f.id === file) && <p role="status">Select an available file type to continue.</p>}
    {file === 'form' && <p>{plan.formats.includes('performance')
      ? 'Collect drawings or demonstrations separately and score them yourself.'
      : 'Google Forms can grade many answers. Review written work yourself.'}</p>}
    {!sourceNote && <>
    <button type="button" className={styles.summary} aria-expanded={expanded} onClick={() => setExpanded(open => !open)}>
      <span>{error ? 'Check the plan' : <>{!draft && 'Suggested quiz · '}{plan.question_count} {plan.question_count === 1 ? 'question' : 'questions'} · {plan.total_points} {plan.total_points === 1 ? 'point' : 'points'} · {plan.minutes} min
        {rows.length > 0 && ` · ${rows.length} ${rows.length === 1 ? 'skill' : 'skills'}`}</>}</span>
      <b>{expanded ? 'Hide details' : 'Edit plan'} <ChevronDown size={15} aria-hidden="true" /></b>
    </button>
    {expanded && <div className={styles.details}>
      <div className={styles.numbers}>
        <NumberField label="Questions" max={50} value={draft?.question_count} suggested={plan.question_count}
          change={question_count => update({ question_count })} />
        <NumberField label="Points" max={500} value={draft?.total_points} suggested={plan.total_points}
          change={total_points => update({ total_points })} />
        <NumberField label="Minutes" max={240} value={draft?.minutes} suggested={plan.minutes} change={minutes => update({ minutes })} />
      </div>
      <label>Difficulty for this assessment
        <select value={plan.level} onChange={e => update({ level: e.target.value })}>
          {LEVELS.map(l => <option key={l.id} value={l.id}>{l.label}</option>)}
        </select>
      </label>
      <div><h3>Skills to assess</h3>
        <p>Leave blank to use the topic or lesson. Use skills only, without student names. Clear a number to split the remaining questions or points automatically.</p>
      </div>
      {classId && <TaughtStandards key={classId} classId={classId} skills={rows} add={add} />}
      {rows.map((row, index) => <div className={styles.skill} key={index}>
        <label>Skill {index + 1}{row.code && ` · ${row.code}`}
          <input type="text" maxLength={180} value={row.name} placeholder="What can students do?"
            onChange={e => edit(index, { name: e.target.value })} />
        </label>
        <NumberField label="Questions" max={50} value={row.question_count} suggested={plan.skills[index].question_count}
          change={question_count => edit(index, { question_count })} />
        <NumberField label="Points" max={500} value={row.points} suggested={plan.skills[index].points}
          change={points => edit(index, { points })} />
        <button type="button" aria-label={`Remove skill ${index + 1}`} onClick={() => update({ skills: rows.filter((_, i) => i !== index) })}>
          <X size={16} aria-hidden="true" />
        </button>
      </div>)}
      <button type="button" className={styles.add} disabled={rows.length >= 50} onClick={() => add({ name: '' })}>
        <Plus size={15} aria-hidden="true" /> Add skill
      </button>
      <div><h3>Question formats</h3>
        <p>Let Lulia choose, or select formats and adjust the count for each.</p>
      </div>
      {FORMATS.map(({ id, label }) => <div key={id} className={styles.format}>
        <label><input type="checkbox" checked={plan.formats.includes(id)} onChange={() => onChange(toggleFormat(draft, id))} /> {label}</label>
        {plan.formats.includes(id) && <input aria-label={`Number of ${label.toLowerCase()} questions`} type="number" min="1" max="50" inputMode="numeric"
          value={draft?.format_counts?.[id] ?? ''} placeholder={String(plan.format_counts[id] ?? 'Auto')}
          onChange={e => update({ format_counts: { ...draft?.format_counts, [id]: e.target.value } })} />}
      </div>)}
      {draft && <button type="button" className="justify-self-start underline" onClick={() => onChange(null)}>Use defaults</button>}
    </div>}
    {error ? <p role="alert" className={styles.warning}>{error}</p> : <>
      {estimated > plan.minutes && <p role="status">Allow about {estimated} minutes for this mix, or shorten the assessment.</p>}
      {sessions && <p>Consider splitting this assessment across shorter sessions.</p>}
    </>}
    </>}
  </fieldset>;
}
