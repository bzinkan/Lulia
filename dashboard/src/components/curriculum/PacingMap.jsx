'use client';

import GoogleIcon from '@/components/GoogleIcon';
import { useEffect, useRef, useState } from 'react';
import { ArrowDown, ArrowUp, BookOpen, Check, Loader2, Plus } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { localToday, namesText, spanText, daysText, teachLabel } from '@/lib/yearPlan.mjs';
import { comingNote } from '@/lib/unitLessons.mjs';
import AlreadyTaught from './AlreadyTaught';
import TeachNow from './TeachNow';
import PacingLessonReference from '@/components/PacingLessonReference';
import { createPacingDraft, moveEntry, pacingSaveBody } from './pacingDraft.mjs';
import { reviewGooglePacing } from './googlePacingDraft.mjs';
import { googleRequest } from '@/lib/googleIntegrations';
import { integrationError } from '@/lib/integrationHandoff.mjs';

const secondaryButton = 'rounded-xl border px-3 py-1.5 text-[13px] font-semibold disabled:opacity-50';
const secondaryStyle = { borderColor: 'var(--border)', background: 'white', color: 'var(--text-dark)' };
const primaryButton = 'action-primary rounded-xl px-4 py-2 text-[13px] font-bold';
const panelStyle = { background: 'var(--warm-card)', border: '1px solid var(--border)' };
const labelClass = 'block text-[12px] font-semibold';
const inputClass = 'mt-1 w-full rounded-lg border bg-white px-3 py-2 text-[14px] font-normal';
const inputStyle = { borderColor: 'var(--border)', color: 'var(--text-dark)' };
const labelStyle = { color: 'var(--text-mid)' };
const csvHeader = 'unit,title,objective,periods,target_standards,review_standards,hmh_url,kind';

function errorText(error) {
  const match = String(error?.message || '').match(/^API (\d+): ([\s\S]*)$/);
  if (match?.[1] === '409') return 'This pacing map changed in another tab. Reload the saved map and try again.';
  if (match) {
    try {
      const { detail, error: message } = JSON.parse(match[2]);
      if (typeof detail === 'string') return detail;
      if (typeof message === 'string') return message;
      if (Array.isArray(detail)) return detail.map(item => item.msg).join(' ');
    } catch {
      // The connection can return a plain-text error page.
    }
  }
  return 'Lulia could not load or save pacing. Check your connection and try again.';
}

function Input({ label, value, onChange, ...props }) {
  return (
    <label className={labelClass} style={labelStyle}>
      {label}
      <input {...props} value={value ?? ''} onChange={event => onChange(event.target.value)}
        className={inputClass} style={inputStyle} />
    </label>
  );
}

function Reorder({ label, index, length, onMove }) {
  return (
    <div className="flex gap-1 shrink-0">
      <button type="button" className={secondaryButton} style={secondaryStyle}
        aria-label={`Move ${label} earlier`} disabled={index === 0} onClick={() => onMove(-1)}>
        <ArrowUp className="w-4 h-4" aria-hidden="true" />
      </button>
      <button type="button" className={secondaryButton} style={secondaryStyle}
        aria-label={`Move ${label} later`} disabled={index === length - 1} onClick={() => onMove(1)}>
        <ArrowDown className="w-4 h-4" aria-hidden="true" />
      </button>
    </div>
  );
}

function EditLesson({ lesson, index, length, onChange, onMove, onRemove }) {
  return (
    <fieldset className="min-w-0 space-y-3 rounded-xl border p-3" style={inputStyle}>
      <legend className="px-1 text-[12px] font-semibold" style={labelStyle}>
        Lesson {index + 1}{lesson.archived ? ' · Archived' : ''}
      </legend>
      <div className="flex flex-wrap items-start gap-2">
        <div className="min-w-40 flex-1">
          <Input label="Lesson title" required value={lesson.title} onChange={title => onChange({ title })} maxLength={160} />
        </div>
        <Reorder label={lesson.title || `lesson ${index + 1}`} index={index} length={length} onMove={onMove} />
        <button type="button" className={secondaryButton} style={secondaryStyle}
          onClick={lesson.id ? () => onChange({ archived: !lesson.archived }) : onRemove}>
          {lesson.id ? (lesson.archived ? 'Restore lesson' : 'Archive lesson') : 'Remove lesson'}
        </button>
      </div>
      <label className={labelClass} style={labelStyle}>
        Your lesson objective
        <textarea className={inputClass} style={inputStyle} required maxLength={600} rows={2}
          value={lesson.objective} onChange={event => onChange({ objective: event.target.value })} />
      </label>
      <div className="grid gap-3 sm:grid-cols-2">
        <Input label="Estimated periods" type="number" min="1" max="30" step="1" required value={lesson.periods}
          onChange={periods => onChange({ periods })} />
        <label className={labelClass} style={labelStyle}>
          Lesson type
          <select className={inputClass} style={inputStyle} value={lesson.kind}
            onChange={event => onChange({ kind: event.target.value })}>
            <option value="lesson">Instruction or investigation</option>
            <option value="assessment">Assessment</option>
          </select>
        </label>
        <Input label="Target standards" value={lesson.target_standards} placeholder="6.NS.1"
          onChange={target_standards => onChange({ target_standards })} />
        <Input label="Review standards (optional)" value={lesson.review_standards} placeholder="5.NF.4a, 5.NBT.7"
          onChange={review_standards => onChange({ review_standards })} />
      </div>
      <Input label="HMH lesson link (optional)" type="url" maxLength={250} value={lesson.hmh_url}
        onChange={hmh_url => onChange({ hmh_url })} />
    </fieldset>
  );
}

function StarterCsv({ busy, onPreview }) {
  const lastRead = useRef(0);
  const [csvText, setCsvText] = useState('');
  const [fileError, setFileError] = useState('');

  async function readFile(file) {
    const readId = ++lastRead.current;
    if (!file) return;
    setFileError('');
    try {
      if (file.size > 1000000) {
        setFileError('Choose a CSV file under 1 MB.');
        return;
      }
      const contents = await file.text();
      if (readId !== lastRead.current) return;
      if (contents.length > 250000) {
        setFileError('This CSV has more than 250,000 characters. Split the guide into a smaller starter file.');
        return;
      }
      setCsvText(contents);
    } catch {
      if (readId === lastRead.current) setFileError('Lulia could not read this CSV. Try choosing it again or paste its text.');
    }
  }

  return (
    <details className="rounded-xl border p-3" style={secondaryStyle}>
      <summary className="cursor-pointer text-[14px] font-bold">Start from a CSV</summary>
      <div className="mt-3 space-y-3">
        <p className="text-[12px]" style={labelStyle}>
          Use one row per lesson. Start with unit, title, objective, and periods. Optional columns are target_standards,
          review_standards, hmh_url, and kind (lesson or assessment). Quote a list of standards if it includes commas.
        </p>
        <a href={`data:text/csv;charset=utf-8,${encodeURIComponent(csvHeader + '\n')}`} download="lulia-pacing-template.csv"
          className="inline-block text-[13px] font-semibold underline underline-offset-2" style={{ color: 'var(--text-dark)' }}>
          Download starter CSV
        </a>
        <input type="file" accept=".csv,text/csv" aria-label="Choose a CSV file" className="block max-w-full text-[13px]"
          disabled={busy} onChange={event => readFile(event.target.files?.[0])} />
        {fileError && <p role="alert" className="text-[13px] text-red-800">{fileError}</p>}
        <label className={labelClass} style={labelStyle}>
          CSV contents
          <textarea className={inputClass + ' font-mono'} style={inputStyle} rows={3} maxLength={250000} value={csvText}
            onChange={event => {
              lastRead.current += 1;
              setCsvText(event.target.value);
              setFileError('');
            }} />
        </label>
        <button type="button" className={secondaryButton} style={secondaryStyle} disabled={busy || !csvText.trim() || csvText.length > 250000}
          onClick={() => onPreview(csvText)}>Review CSV</button>
      </div>
    </details>
  );
}

function PacingEditor({ draft, setDraft, busy, issues, notice, onSave, onCancel, onPreview, nextDraftKey }) {
  function updateUnit(unitIndex, update) {
    setDraft(current => ({
      ...current,
      units: current.units.map((unit, index) => index === unitIndex ? update(unit) : unit),
    }));
  }

  function addLesson(unitIndex) {
    const lesson = {
      draftKey: nextDraftKey(), title: '', objective: '', periods: 1, kind: 'lesson',
      target_standards: '', review_standards: '', hmh_url: '', archived: false,
    };
    updateUnit(unitIndex, unit => ({ ...unit, lessons: [...unit.lessons, lesson] }));
  }

  return (
    <form onSubmit={onSave}>
      <fieldset disabled={busy} className="min-w-0 space-y-4">
        <div className="grid gap-3 sm:grid-cols-2">
          <Input label="Program" placeholder="Into Math Grade 6" required maxLength={160} value={draft.program}
            onChange={program => setDraft(current => ({ ...current, program }))} />
          <Input label="Edition or school guide" placeholder="Enter the edition your class uses" required maxLength={120} value={draft.edition}
            onChange={edition => setDraft(current => ({ ...current, edition }))} />
        </div>
        {draft.revision === 0 && !draft.units.length && <StarterCsv busy={busy} onPreview={onPreview} />}
        {!draft.units.length && issues.length > 0 && (
          <ul className="list-disc space-y-1 rounded-xl bg-red-50 px-7 py-3 text-[13px] text-red-800" role="alert">
            {issues.map(({ row, message }, index) => (
              <li key={index}>{row > 0 ? `Row ${row}. ` : ''}{message}</li>
            ))}
          </ul>
        )}
        {notice && <p className="text-[13px]" role="status" style={labelStyle}>{notice}</p>}
        {draft.units.map((unit, unitIndex) => (
          <section key={unit.draftKey} aria-label={unit.name || `Unit ${unitIndex + 1}`}
            className="space-y-3 rounded-xl border px-4 py-3" style={secondaryStyle}>
            <div className="flex flex-wrap items-end gap-2">
              <div className="min-w-40 flex-1">
                <Input label="Unit name" value={unit.name} required maxLength={160}
                  onChange={name => updateUnit(unitIndex, oldUnit => ({ ...oldUnit, name }))} />
              </div>
              <Reorder label={unit.name || `unit ${unitIndex + 1}`} index={unitIndex} length={draft.units.length}
                onMove={delta => setDraft(current => ({ ...current, units: moveEntry(current.units, unitIndex, delta) }))} />
              {!unit.id && !unit.lessons.some(lesson => lesson.id) && (
                <button type="button" className={secondaryButton} style={secondaryStyle}
                  onClick={() => setDraft(current => ({
                    ...current, units: current.units.filter(item => item.draftKey !== unit.draftKey),
                  }))}>
                  Remove unit
                </button>
              )}
            </div>
            {unit.lessons.map((lesson, lessonIndex) => (
              <EditLesson key={lesson.draftKey} lesson={lesson} index={lessonIndex} length={unit.lessons.length}
                onMove={delta => updateUnit(unitIndex, current => ({ ...current, lessons: moveEntry(current.lessons, lessonIndex, delta) }))}
                onChange={fields => updateUnit(unitIndex, current => ({
                  ...current,
                  lessons: current.lessons.map(item => item.draftKey === lesson.draftKey ? { ...item, ...fields } : item),
                }))}
                onRemove={() => updateUnit(unitIndex, current => ({
                  ...current, lessons: current.lessons.filter(item => item.draftKey !== lesson.draftKey),
                }))} />
            ))}
            <button type="button" className={secondaryButton} style={secondaryStyle} onClick={() => addLesson(unitIndex)}>
              Add lesson
            </button>
          </section>
        ))}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <button type="button" className={`${secondaryButton} inline-flex items-center gap-1`} style={secondaryStyle}
            onClick={() => {
              const unit = { draftKey: nextDraftKey(), name: '', lessons: [] };
              setDraft(current => ({ ...current, units: [...current.units, unit] }));
            }}>
            <Plus className="w-4 h-4" aria-hidden="true" /> Add unit
          </button>
          <div className="flex gap-2">
            <button type="button" className={secondaryButton} style={secondaryStyle} onClick={onCancel}>Cancel</button>
            <button type="submit" className={primaryButton}
              disabled={!draft.units.length || draft.units.some(unit => !unit.lessons.length)}>Save pacing map</button>
          </div>
        </div>
      </fieldset>
    </form>
  );
}

function SavedLesson({ program, edition, unitName, lesson, busy, onProgress }) {
  const count = lesson.periods_taught ?? 0;
  const pending = lesson.status === 'pending';
  const taught = lesson.status === 'completed';
  const progressLabel = taught ? 'Taught'
    : lesson.status === 'skipped' ? 'Skipped'
    : `${count} of ${lesson.periods} estimated periods taught`;

  return (
    <li className="space-y-2 border-t py-3" style={{ borderColor: 'var(--border)' }}>
      <div className="flex flex-wrap items-center justify-between gap-1">
        <span className="flex items-center gap-2 min-w-0">
          {/* The taught tick (Phase 165): a lesson ticked is done, and the plan's later lessons move up. */}
          <button type="button" role="checkbox" aria-checked={taught} disabled={busy || lesson.status === 'skipped'}
            aria-label={taught ? `Mark ${lesson.title} as not taught` : `Mark ${lesson.title} as taught`}
            title={taught ? 'Taught. Click to undo.' : 'Mark as taught'}
            onClick={() => onProgress(count, taught ? 'pending' : 'completed')}
            className="w-6 h-6 rounded-full flex items-center justify-center flex-shrink-0 disabled:opacity-50"
            style={{ background: taught ? 'var(--green-bg, #DCFCE7)' : 'white', border: taught ? 'none' : '1.5px solid #C5B29D' }}>
            {taught && <Check className="w-3.5 h-3.5" style={{ color: 'var(--green-text, #16A34A)' }} />}
          </button>
          <h4 className="text-[14px] font-bold" style={{ color: taught ? 'var(--text-mid)' : 'var(--text-dark)' }}>{lesson.title}</h4>
        </span>
        <span className="text-[12px] font-semibold" style={{ color: taught ? 'var(--green-text, #16A34A)' : 'var(--text-mid)' }}>{progressLabel}</span>
      </div>
      {lesson.objective && lesson.objective !== lesson.title && (
        <p className="text-[13px] break-words" style={labelStyle}>{lesson.objective}</p>
      )}
      <PacingLessonReference lesson={{ ...lesson, program, edition, unit_name: unitName }} />
      {lesson.target_standards?.length > 0 && (
        <p className="text-[12px]" style={labelStyle}>Targets {lesson.target_standards.join(', ')}</p>
      )}
      {lesson.review_standards?.length > 0 && (
        <p className="text-[12px]" style={labelStyle}>Reviews {lesson.review_standards.join(', ')}</p>
      )}
      <div className="flex flex-wrap gap-2">
        {pending ? (
          <>
            <button type="button" className={secondaryButton} style={secondaryStyle} disabled={busy || count >= 365}
              aria-label={`Record a period for ${lesson.title}`} onClick={() => onProgress(count + 1, 'pending')}>Record period</button>
            {count > 0 && (
              <button type="button" className={secondaryButton} style={secondaryStyle} disabled={busy}
                aria-label={`Undo a period for ${lesson.title}`} onClick={() => onProgress(count - 1, 'pending')}>Undo period</button>
            )}
            <button type="button" className={secondaryButton} style={secondaryStyle} disabled={busy}
              aria-label={`Skip ${lesson.title}`} onClick={() => onProgress(count, 'skipped')}>Skip lesson</button>
          </>
        ) : lesson.status === 'skipped' ? (
          <button type="button" className={secondaryButton} style={secondaryStyle} disabled={busy}
            aria-label={`Resume ${lesson.title}`} onClick={() => onProgress(count, 'pending')}>Resume lesson</button>
        ) : null}
      </div>
    </li>
  );
}

/** A unit of the year still to come: where it falls, and its lessons when they are the teacher's. */
function ComingUnit({ unit, units, busy, writing, onWrite, taughtOpen, onTaughtOpen, onTaught, nowOpen, onNowOpen, onNow, moving }) {
  const lessons = unit.lessons || [];
  const canMarkTaught = !unit.review_of;
  const canTeachNow = Boolean(unit.teach?.can);
  return (
    <details className="mb-2 rounded-xl px-4 py-2" style={{ border: '1px dashed #C5B29D', background: '#FFFCF7' }}>
      <summary className="cursor-pointer py-2 text-[14px] font-bold flex flex-wrap items-baseline gap-x-3 gap-y-0.5">
        <span style={{ color: 'var(--text-dark)' }}>{unit.name}</span>
        {unit.from_hmh && <span className="inline-flex items-center gap-1 text-[11px] font-bold" style={{ color: '#2F6B4F' }}><BookOpen className="w-3 h-3" aria-hidden="true" />HMH</span>}
        <span className="text-[12px] font-semibold" style={labelStyle}>
          {unit.after_test ? 'After the test · ' : ''}{unit.from ? spanText(unit.from, unit.to) : 'Past the last day'} · {daysText(unit.days)}
        </span>
      </summary>
      <div className="pb-2 text-[13px]" style={labelStyle}>
        {unit.codes?.length > 0 && <p className="text-[12px]">Standards {unit.codes.join(', ')}</p>}
        <p className="mt-1">
          {comingNote(unit)}
          {unit.can_write && (
            <button type="button" disabled={busy} onClick={() => onWrite(unit)}
              className="ml-2 inline-flex items-center gap-1 font-extrabold underline underline-offset-2" style={{ color: 'var(--coral)' }}>
              {writing && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              {writing ? 'Writing its lessons...' : lessons.length ? 'Add its lessons to the plan now' : 'Write its lessons now'}
            </button>
          )}
          {canTeachNow && (
            <button type="button" disabled={busy} aria-expanded={nowOpen}
              onClick={() => { onTaughtOpen(''); onNowOpen(nowOpen ? '' : unit.key); }}
              className="ml-2 font-extrabold underline underline-offset-2" style={{ color: 'var(--coral)' }}>
              {teachLabel(unit)}
            </button>
          )}
          {canMarkTaught && (
            <button type="button" disabled={busy} aria-expanded={taughtOpen}
              onClick={() => { onNowOpen(''); onTaughtOpen(taughtOpen ? '' : unit.key); }}
              className="ml-2 font-extrabold underline underline-offset-2" style={{ color: 'var(--coral)' }}>
              Already taught
            </button>
          )}
        </p>
        {canTeachNow && nowOpen && (
          <TeachNow unit={unit} busy={moving} onConfirm={choice => onNow(unit, choice)} onCancel={() => onNowOpen('')} />
        )}
        {canMarkTaught && taughtOpen && (
          <AlreadyTaught unit={unit} units={units} busy={busy} onConfirm={choice => onTaught(unit, choice)}
            onCancel={() => onTaughtOpen('')} />
        )}
        {lessons.length > 0 && (
          <ol className="mt-1.5">
            {lessons.map((lesson, index) => (
              <li key={index} className="flex flex-wrap justify-between gap-2 border-t py-1.5" style={{ borderColor: 'var(--border)' }}>
                <span style={{ color: 'var(--text-dark)' }}>{index + 1}. {lesson.title}</span>
                <span className="text-[12px]">{lesson.from ? spanText(lesson.from, lesson.to) : ''} · {daysText(lesson.days)}</span>
              </li>
            ))}
          </ol>
        )}
      </div>
    </details>
  );
}

export default function PacingMap({ classId, onAddUnit, shown = 0 }) {
  const path = `/api/v1/classes/${classId}/pacing`;
  const sequence = useRef(0);
  const [map, setMap] = useState(null);
  const [draft, setDraft] = useState(null);
  const [loadingError, setLoadingError] = useState('');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [issues, setIssues] = useState([]);
  const [busy, setBusy] = useState(false);
  const [reload, setReload] = useState(0);
  const [googleSources, setGoogleSources] = useState([]);
  const [googleSource, setGoogleSource] = useState('');
  const [coming, setComing] = useState([]);
  const [comingRead, setComingRead] = useState(0);      // read again after a tick: the units still to come move
  const [comingTaught, setComingTaught] = useState([]);  // the year's units marked Already taught (Phase 166)
  const [taughtOpen, setTaughtOpen] = useState('');
  const [taughtSaid, setTaughtSaid] = useState(null);    // { text, key, restore, now } for Undo
  const [nowOpen, setNowOpen] = useState('');            // the unit whose Teach it now window is open (Phase 168)
  const [marking, setMarking] = useState(false);
  const [writing, setWriting] = useState('');

  // The year's units still to come (Phase 165), so this list and The year name the same units.
  useEffect(() => {
    const controller = new AbortController();
    apiFetch(`/api/v1/year-plan/coming?class_id=${classId}&today=${localToday()}`, { signal: controller.signal })
      .then(data => {
        if (controller.signal.aborted) return;
        setComing(data.units || []);
        setComingTaught(data.taught || []);
      })
      .catch(() => { if (!controller.signal.aborted) { setComing([]); setComingTaught([]); } });
    return () => controller.abort();
  }, [classId, reload, comingRead, shown]);

  async function writeComing(unit) {
    if (busy || writing) return;
    setWriting(unit.key);
    setError('');
    setNotice('');
    try {
      await apiFetch(`/api/v1/year-plan/units/${encodeURIComponent(unit.key)}/lessons`, {
        method: 'POST', body: JSON.stringify({ class_id: classId, today: localToday() }),
      });
      setNotice(`${unit.name}'s lessons are in your plan.`);
      setReload(value => value + 1);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setWriting('');
    }
  }

  /** Teach it now and its Undo (Phase 168): the same route as The year. */
  async function putNow(key, now, choice, said) {
    if (marking || busy || writing) return;
    setMarking(true);
    setError('');
    try {
      await apiFetch(`/api/v1/year-plan/units/${encodeURIComponent(key)}/now`, {
        method: 'PUT', body: JSON.stringify({ class_id: classId, now, ...choice, today: localToday() }),
      });
      setNowOpen('');
      setTaughtSaid(said);
      setReload(value => value + 1);       // its lessons are in the plan now, or out of it
    } catch (err) {
      setError(errorText(err));
    } finally {
      setMarking(false);
    }
  }

  /** Already taught, Put it back and their Undo (Phase 166): the same route as The year. */
  async function putTaught(key, taught, choice, said) {
    if (marking || busy || writing) return;
    setMarking(true);
    setError('');
    try {
      await apiFetch(`/api/v1/year-plan/units/${encodeURIComponent(key)}/taught`, {
        method: 'PUT', body: JSON.stringify({ class_id: classId, taught, ...choice, today: localToday() }),
      });
      setTaughtOpen('');
      setTaughtSaid(said);
      setReload(value => value + 1);       // a unit of the teacher's own lessons may have joined the plan
    } catch (err) {
      setError(errorText(err));
    } finally {
      setMarking(false);
    }
  }

  useEffect(() => {
    const controller = new AbortController();
    googleRequest('/sources', { signal: controller.signal }).then((result) => {
      if (controller.signal.aborted) return;
      setGoogleSources((result.sources || []).filter((source) =>
        source.provider === 'drive' && source.class_id === classId && source.has_pacing
      ));
    }).catch(() => {});
    return () => controller.abort();
  }, [classId]);

  useEffect(() => {
    const controller = new AbortController();
    apiFetch(path, { signal: controller.signal })
      .then(data => {
        if (controller.signal.aborted) return;
        setMap(data);
        setLoadingError('');
      })
      .catch(err => {
        if (!controller.signal.aborted && !/^API 404:/.test(err.message)) setLoadingError(errorText(err));
      });
    return () => controller.abort();
  }, [path, reload, shown]);

  function nextDraftKey() {
    sequence.current += 1;
    return `new-${sequence.current}`;
  }

  function closeDraft() {
    setDraft(null);
    setError('');
    setIssues([]);
    setNotice('');
  }

  async function previewCsv(csvText) {
    if (busy) return;
    setBusy(true);
    setError('');
    setIssues([]);
    setNotice('');
    try {
      const result = await apiFetch(`${path}/import-preview`, {
        method: 'POST', body: JSON.stringify({ csv_text: csvText }),
      });
      if (result.errors.length) {
        setIssues(result.errors);
        return;
      }
      setDraft(createPacingDraft({ ...draft, units: result.units }, nextDraftKey, { imported: true }));
      setNotice('Review the imported lessons and make any changes before saving.');
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  async function previewGooglePacing() {
    if (!googleSource || !map || busy || draft) return;
    setBusy(true);
    setError('');
    setNotice('');
    setIssues([]);
    try {
      const result = await googleRequest('/sources/' + encodeURIComponent(googleSource) + '/pacing');
      if (result.class_id !== classId || !result.preview?.units?.length || result.preview.errors?.length) {
        setError('This Drive file has no compatible pacing preview for this class.');
        return;
      }
      const reviewed = reviewGooglePacing(map, result.preview.units, nextDraftKey);
      const { added, updated, archived } = reviewed.counts;
      setDraft(reviewed.draft);
      setNotice(`Drive preview has ${added} new, ${updated} changed, and ${archived} currently scheduled lessons to archive. Review the map before saving. Week Plan uses the verified standards and your planning note for these lessons.`);
    } catch (cause) {
      setError(integrationError(cause).message);
    } finally {
      setBusy(false);
    }
  }

  async function save(event) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError('');
    try {
      setMap(await apiFetch(path, { method: 'PUT', body: JSON.stringify(pacingSaveBody(draft)) }));
      closeDraft();
      setNotice('Pacing map saved.');
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  async function recordProgress(lesson, periodsTaught, status) {
    if (busy) return;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const updated = await apiFetch(`${path}/progress/${lesson.id}`, {
        method: 'PUT',
        body: JSON.stringify({ revision: map.revision, periods_taught: periodsTaught, status }),
      });
      setMap(updated);
      setComingRead(value => value + 1);
      setNotice(status === 'completed' ? `${lesson.title} is taught.` : 'Lesson progress saved.');
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  if (!map && !loadingError && !coming.length && !comingTaught.length) return null;
  const activeUnits = map?.units.filter(unit => unit.lessons.some(lesson => !lesson.archived)) || [];
  // A class whose lessons Lulia keeps (or that has none yet) takes units added here.
  const takesUnits = Boolean(onAddUnit) && (!map || !map.revision || map.lulia_source);

  return (
    <section className="mb-6 rounded-card p-5 sm:p-6" style={panelStyle} aria-labelledby="pacing-map-title">
      <header className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="pacing-map-title" className="font-serif text-[23px]" style={{ color: 'var(--text-dark)' }}>Pacing map</h2>
          {map && !draft && (
            <p className="text-[13px]" style={labelStyle}>
              {map.revision ? [map.program, map.edition].filter(Boolean).join(' · ')
                : 'Add the lessons your class teaches in order. Week Plan uses them to suggest a plan.'}
            </p>
          )}
          {map?.lulia_source && !draft && (
            <p className="text-[12.5px] mt-0.5" style={labelStyle}>Every unit of your year, in order. Tick a lesson when it&apos;s taught.</p>
          )}
        </div>
        <div className="flex flex-wrap gap-2">
        {takesUnits && !draft && (
          <button type="button" className={secondaryButton} style={{ ...secondaryStyle, color: 'var(--coral)' }} disabled={busy}
            onClick={() => onAddUnit()}>
            <Plus className="inline w-3.5 h-3.5 mr-1 -mt-0.5" aria-hidden="true" />Add a unit
          </button>
        )}
        {map && !draft && map.editable !== false && (
          <button type="button" className={primaryButton} disabled={busy}
            onClick={() => {
              setError('');
              setNotice('');
              setDraft(createPacingDraft(map, nextDraftKey));
            }}>
            {map.revision ? 'Edit pacing map' : 'Add pacing map'}
          </button>
        )}
        </div>
      </header>
      {map && !draft && map.editable === false && (
        <p className="mb-3 text-[13px]" style={labelStyle}>
          These lessons come from your Google Drive file. Change them there, and Week Plan offers the new version.
        </p>
      )}
      {map && !draft && map.editable !== false && googleSources.length > 0 && (
        <div className="mb-4 flex flex-wrap items-end gap-2">
          <label className={labelClass} style={labelStyle}>
            Drive pacing guide
            <select className={inputClass} style={inputStyle} value={googleSource}
              disabled={busy} onChange={(event) => setGoogleSource(event.target.value)}>
              <option value="">Choose a synced file</option>
              {googleSources.map((source) => <option key={source.id} value={source.id}>{source.name}</option>)}
            </select>
          </label>
          <button type="button" className={`${secondaryButton} inline-flex items-center gap-1.5`} style={secondaryStyle} disabled={!googleSource || busy}
            onClick={previewGooglePacing}>
            <GoogleIcon product="drive" /> Review Drive pacing
          </button>
        </div>
      )}
      {(error || loadingError) && (
        <p className="mb-3 text-[13px] text-red-800" role="alert">
          {error || loadingError}{' '}
          {(loadingError || error.startsWith('This pacing map changed')) && (
            <button type="button" className="font-semibold underline" disabled={busy}
              onClick={() => {
                closeDraft();
                setLoadingError('');
                setReload(value => value + 1);
              }}>{draft ? 'Discard draft and reload' : 'Reload pacing map'}</button>
          )}
        </p>
      )}
      {busy && <p className="mb-3 text-[13px]" style={labelStyle} role="status">Working on your pacing map…</p>}
      {draft ? (
        <PacingEditor draft={draft} setDraft={setDraft} busy={busy} issues={issues} notice={notice}
          onSave={save} onCancel={closeDraft} onPreview={previewCsv} nextDraftKey={nextDraftKey} />
      ) : map && (
        <>
          {notice && <p className="mb-3 text-[13px]" style={labelStyle} role="status">{notice}</p>}
          {map.revision > 0 && !activeUnits.length && (
            <p className="text-[13px]" style={labelStyle}>Edit the map to add or restore lessons.</p>
          )}
          {activeUnits.map((unit, index) => {
            const live = unit.lessons.filter(lesson => !lesson.archived);
            const done = live.filter(lesson => lesson.status === 'completed').length;
            return (
              <details key={unit.id} open={index === 0} className="mb-2 rounded-xl border px-4 py-2" style={secondaryStyle}>
                <summary className="cursor-pointer py-2 text-[14px] font-bold">
                  {unit.name}
                  <span className="ml-2 text-[12px] font-semibold" style={{ color: done === live.length ? 'var(--green-text, #16A34A)' : 'var(--text-mid)' }}>
                    {done} of {live.length} taught
                  </span>
                </summary>
                <ul>
                  {live.map(lesson => (
                    <SavedLesson key={lesson.id} program={map.program} edition={map.edition} unitName={unit.name} lesson={lesson} busy={busy}
                      onProgress={(count, status) => recordProgress(lesson, count, status)} />
                  ))}
                </ul>
              </details>
            );
          })}
        </>
      )}
      {!draft && (coming.length > 0 || comingTaught.length > 0 || taughtSaid) && (
        <div className="mt-3">
          <h3 className="text-[12px] font-extrabold uppercase tracking-wide mb-1.5" style={{ color: 'var(--text-light)' }}>Still to come this year</h3>
          {taughtSaid && (
            <p className="mb-2 text-[13px]" style={labelStyle} role="status">
              {taughtSaid.text}{' '}
              {taughtSaid.key && (
                <button type="button" disabled={marking} className="font-extrabold underline" style={{ color: 'var(--coral)' }}
                  onClick={() => (taughtSaid.now ? putNow(taughtSaid.key, false, {}, null) : putTaught(taughtSaid.key, taughtSaid.restore, {}, null))}>Undo</button>
              )}
            </p>
          )}
          {coming.map(unit => (
            <ComingUnit key={unit.key} unit={unit} units={coming} busy={busy || Boolean(writing) || marking} writing={writing === unit.key}
              onWrite={writeComing} taughtOpen={taughtOpen === unit.key} onTaughtOpen={setTaughtOpen}
              onTaught={(target, choice) => putTaught(target.key, true, choice,
                { text: `${target.name} is marked taught.`, key: target.key, restore: false })}
              nowOpen={nowOpen === unit.key} onNowOpen={setNowOpen} moving={marking}
              onNow={(target, choice) => putNow(target.key, true, choice,
                { text: `${target.name} is in your plan now, ahead of ${namesText([...(target.teach?.passes || []), ...(target.teach?.waiting || [])]) || 'the units after it'}.`,
                  key: target.key, now: true })} />
          ))}
          {comingTaught.length > 0 && (
            <p className="mt-1 text-[12.5px]" style={labelStyle}>
              Already taught:{' '}
              {comingTaught.map((item, index) => (
                <span key={item.key}>
                  {index > 0 && ' · '}
                  <span style={{ color: 'var(--text-dark)' }}>{item.name}</span>{' '}
                  <button type="button" disabled={marking || busy} className="font-extrabold underline" style={{ color: 'var(--coral)' }}
                    onClick={() => putTaught(item.key, false, {}, { text: `${item.name} is back in the year.`, key: item.key, restore: true })}>
                    Put it back
                  </button>
                </span>
              ))}
            </p>
          )}
        </div>
      )}
    </section>
  );
}
