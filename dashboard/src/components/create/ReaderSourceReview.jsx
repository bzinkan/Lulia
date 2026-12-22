'use client';

import { useEffect, useRef, useState } from 'react';
import { apiFetch, apiUpload } from '@/lib/api';
import { gradeLabel } from '@/lib/worksheetLibrary';
import { plainError } from '@/lib/plainError.mjs';
import { readerActions } from '@/lib/readerActions.mjs';
import { readerTurn, matchingLesson, readerPlan, sourceSummary } from '@/lib/readerReview.mjs';
import { iso, planningDay } from '@/lib/schoolWeek.mjs';

const field = 'mt-1 block w-full rounded-xl border border-[var(--control-border)] bg-[var(--warm-card)] px-3 py-2 text-sm font-normal';
const levels = { all: 'All three versions', easier: 'Easier', on_grade: 'On grade', challenge: 'Challenge' };
const messages = {
  waiting: 'Getting your selection from Lulia Reader…',
  expired: 'This selection expired. Open the source and click Lulia Reader again.',
  off: 'Creating from Reader is unavailable right now. You can still create from a topic.',
  unavailable: 'Lulia couldn’t check access. Open Reader on your source to try again.',
};

export function ReaderResult({ message, onShowArtifact, busy }) {
  const draft = message.reader_draft;
  if (draft) return <div className="my-3 grid gap-3 text-sm">
    <details open><summary className="font-bold">Original passage</summary>
      <p className="mt-1 whitespace-pre-wrap break-words">{draft.original}</p></details>
    <label className="font-bold">Your editable draft
      <textarea defaultValue={draft.text} rows={8} className={field} />
    </label>
    <p>Copy your edited text before leaving. This thread keeps the original draft.</p>
  </div>;
  if (!message.reader_versions?.length) return null;
  return <div className="my-3 flex flex-wrap gap-2" aria-label="Review each version">
    {message.reader_versions.map(({ artifact_id, level }) =>
      <button type="button" key={artifact_id} disabled={!!busy} className="cw-button"
        onClick={() => onShowArtifact(artifact_id)}>{levels[level] || 'Review version'}</button>)}
  </div>;
}

function PdfInput({ classId, onChange, busy }) {
  const [file, setFile] = useState(null);
  const [pages, setPages] = useState('');
  const [total, setTotal] = useState(null);
  const [loading, setLoading] = useState(false);
  const [problem, setProblem] = useState('');
  const revision = useRef(0);
  // Switching to a pasted excerpt discards this upload, even if the teacher
  // opens the file picker again before the old response arrives.
  useEffect(() => () => { revision.current++; }, []);
  function reset() {
    revision.current++;
    setProblem(''); setTotal(null); onChange([]);
  }
  async function preview() {
    if (!file || busy || loading || !classId) return;
    reset();
    if (file.size > 20 * 1024 * 1024) return setProblem('Choose a PDF no larger than 20 MiB.');
    const current = revision.current;
    setLoading(true);
    try {
      const form = new FormData();
      form.append('file', file); form.append('pages', pages); form.append('class_id', classId);
      const data = await apiUpload('/api/v1/create/reader/pdf', form);
      if (current !== revision.current) return;
      setTotal(data.page_count);
      onChange(data.blocks.map(block => ({ ...block, skip: !!(block.unreadable || block.truncated) })));
    } catch (e) {
      if (current !== revision.current) return;
      setProblem(plainError(e, 'Lulia couldn’t read this file. Choose a different PDF or paste a permitted excerpt.'));
    } finally { if (current === revision.current) setLoading(false); }
  }
  return <fieldset disabled={loading || busy} className="grid min-w-0 gap-3">
    <label className="font-bold">PDF file · up to 20 MiB
      <input type="file" className={field} accept=".pdf,application/pdf" onChange={e => {
        reset(); setFile(e.target.files[0] || null);
      }} />
    </label>
    <label className="font-bold">Pages to preview
      <input type="text" className={field} placeholder="2, 5–7" maxLength={160} value={pages}
        onChange={e => { reset(); setPages(e.target.value.replace(/[–—]/g, '-')); }} />
    </label>
    <p>Choose up to 10 pages. Leave blank to preview the first 10. Upload only material you can share, without student information.</p>
    <div><button type="button" className="cw-button" disabled={!file || !classId} onClick={preview}>
      {loading ? 'Reading pages…' : 'Upload and preview'}</button></div>
    {total != null && <p role="status">This PDF has {total} pages. Only checked pages below will be used.</p>}
    {problem && <p role="alert">{problem}</p>}
  </fieldset>;
}

export default function ReaderSourceReview({ status, source, onDismiss, ...props }) {
  return <section className="cw-panel cw-chat text-sm" aria-label="Lulia Reader">
    {status === 'ready' && source ? <SourceForm {...props} source={source} onDismiss={onDismiss} /> : <>
      <h1>Lulia Reader</h1><p role="status" className="my-4">{messages[status]}</p>
      <button type="button" className="cw-button" onClick={onDismiss}>Back to Create</button>
    </>}
  </section>;
}

function SourceForm({ source, activeClass, busy, error, Cost, onCreate, onDismiss }) {
  const { kind, action } = source;
  const [, label, , icon] = readerActions[kind].find(([id]) => id === action);
  const classId = activeClass?.class_id;
  const [rows, setRows] = useState(source.blocks);
  const [title, setTitle] = useState(source.blocks.length || source.ref ? source.title : '');
  const [focus, setFocus] = useState('');
  const [count, setCount] = useState('');
  const [level, setLevel] = useState('all');
  const [manual, setManual] = useState(false);
  const [excerpt, setExcerpt] = useState('');
  const [pageNumber, setPageNumber] = useState('');
  const [day, setDay] = useState(() => iso(planningDay(new Date())));
  const [minutes, setMinutes] = useState(activeClass?.period_length_minutes || 45);
  const [shelf, setShelf] = useState();
  const [lookupFailed, setLookupFailed] = useState(false);
  const [planBusy, setPlanBusy] = useState(false);
  const [problem, setProblem] = useState('');
  const [showText, setShowText] = useState(false);
  const controller = useRef(null);
  const isPlan = action === 'lesson_plan';
  const isLesson = kind === 'lesson';
  const isPdf = kind === 'pdf';
  const isDraft = action === 'explain' || action === 'simplify';
  // The teacher has just checked this text in Reader's panel.
  const checked = !isPdf && rows.length > 0;
  const locked = busy || planBusy;
  const lesson = !manual && matchingLesson(shelf, source.ref);
  const waiting = source.ref && classId && !manual && shelf === undefined;
  const optionalExcerpt = isLesson && !isPlan && !lesson && !waiting && (!source.ref || manual);
  const needsText = optionalExcerpt || (isPdf && manual) || (!isPdf && !isLesson && !source.blocks.length);
  const selected = needsText ? (excerpt.trim() ? [{ id: isPdf ? Number(pageNumber) : 1, text: excerpt.trim() }] : []) : rows;
  const size = selected.reduce((n,row) => n + (row.skip ? 0 : row.text.length),0);
  const chosenTitle = lesson?.title || title;
  const objective = focus.trim() || lesson?.i_can || '';
  const turn = readerTurn({ ...source, blocks: selected, title: chosenTitle,
    attribution: isPdf && manual ? 'Teacher-provided PDF excerpt' : manual ? '' : source.attribution }, classId, { focus, level, count, lesson });
  const template = ['comprehension','questions','differentiate'].includes(action) ? 'worksheet' : action;
  const canSubmit = classId && activeClass.grade_level && !locked && !waiting && !lookupFailed
    && !(source.ref && !lesson && !manual) && (isPlan ? !!(chosenTitle.trim() && objective.trim() && day) : !!turn);
  useEffect(() => {
    let live = true;
    if (source.ref && classId && !manual) {
      apiFetch('/api/v1/textbook/classes/' + encodeURIComponent(classId) + '/shelf')
        .then(data => { if (live) setShelf(data); })
        .catch(() => { if (live) { setLookupFailed(true); setShelf(null); } });
    }
    return () => { live = false; controller.current?.abort(); };
  }, [source.ref, classId, manual]);

  async function submit(event) {
    event.preventDefault();
    if (!canSubmit) return;
    if (!isPlan) return onCreate(turn);
    if (controller.current) return;
    setProblem(''); setPlanBusy(true);
    const current = new AbortController();
    controller.current = current;
    try {
      const result = await apiFetch('/api/v1/next-week/reader/preview', {
        method: 'POST', signal: current.signal,
        body: JSON.stringify(readerPlan(classId, chosenTitle, objective, day, minutes)),
      });
      if (current.signal.aborted) return;
      if (!result.plan_id) throw new Error('No lesson preview was returned. Check your teaching day and try again.');
      window.location.assign('/next-week?plan=' + encodeURIComponent(result.plan_id));
    } catch (e) {
      if (!current.signal.aborted) setProblem(plainError(e, 'Lulia couldn’t prepare the lesson preview.'));
    } finally { controller.current = null; setPlanBusy(false); }
  }
  return <form onSubmit={submit} className="space-y-4">
    <h1><img src={'/icons/' + icon} alt="" width="32" height="32" />{label}</h1>
    <p>{classId ? activeClass.name + ' · ' + gradeLabel(activeClass.grade_level) : 'Select a class above to continue.'}
      {source.attribution && !manual && !checked && <> · {source.attribution}</>}</p>
    {classId && !activeClass.grade_level && <p role="alert">Add a grade to your class first.</p>}
    <fieldset className="grid min-w-0 gap-4" disabled={locked}>
      {waiting && <p role="status">Checking your class textbook…</p>}
      {source.ref && !waiting && !manual && !lesson && <div>
        <p>{lookupFailed ? 'Lulia couldn’t check the class textbook.' : 'No saved lesson matches this page in the selected class.'}</p>
        <button type="button" className="cw-link" onClick={() => { setManual(true); setLookupFailed(false); setTitle(''); }}>Enter lesson details instead</button>
      </div>}
      {lesson ? <div className="space-y-1 rounded-xl bg-[var(--cream)] p-4">
        <strong>{lesson.program} · {lesson.unit} · {lesson.label}</strong>
        <p>{lesson.title}{lesson.book_pages ? ' · ' + lesson.book_pages : ''}</p>
        {lesson.i_can && <p>{lesson.i_can}</p>}
        {lesson.standards?.length > 0 && <p>{lesson.standards.map(s => s.code).join(' · ')}</p>}
      </div> : <label className="font-bold">{isLesson ? 'Lesson title' : 'Activity title'}
        <input className={field} value={title} onChange={e => setTitle(e.target.value)} required maxLength={180}
          placeholder={isLesson ? 'Equivalent fractions' : 'Name the topic'} /></label>}
      {isLesson && <p>{optionalExcerpt && excerpt.trim() ? 'Uses your excerpt and lesson details.' : 'Uses lesson details only. Lulia hasn’t read the textbook pages.'}</p>}
      {isPdf && !manual && <PdfInput onChange={setRows} classId={classId} busy={locked} />}
      {isPdf && <button type="button" className="cw-link justify-self-start" onClick={() => {
        setManual(!manual); setRows([]); setExcerpt('');
      }}>{manual ? 'Choose a PDF instead' : 'Paste a permitted excerpt instead'}</button>}
      {isPdf && manual && <label>Original page number
        <input type="number" required min="1" max="10000" className={field} value={pageNumber}
          onChange={e => setPageNumber(e.target.value)} /></label>}
      {needsText && <label className="font-bold">{optionalExcerpt ? 'Permitted excerpt (optional)' : 'Text to use'} · omit student details
        <textarea required={!optionalExcerpt} className={field} value={excerpt} rows={6} onChange={e => setExcerpt(e.target.value)} /></label>}
      {checked && <div className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-xl bg-[var(--cream)] px-4 py-3">
        <p role="status"><strong>{sourceSummary(rows, kind, source.attribution)}</strong></p>
        <button type="button" className="cw-link" aria-expanded={showText} onClick={() => setShowText(!showText)}>
          {showText ? 'Hide' : 'Show'}</button>
      </div>}
      {rows.length > 0 && (isPdf || showText) && <div className="max-h-72 overflow-y-auto space-y-3 rounded-xl border p-3">
        {rows.map((row,i) => {
          const update = patch => setRows(old => old.map((item,j) => i === j ? { ...item, ...patch } : item));
          return <div key={row.id}>
            <label className="flex items-center gap-2 font-bold">
              <input type="checkbox" checked={!row.skip} disabled={row.unreadable || row.truncated}
                onChange={e => update({ skip: !e.target.checked })} />
              {isPdf ? 'Page' : kind === 'selection' ? 'Passage' : 'Paragraph'} {row.id}
            </label>
            {row.unreadable || row.truncated ? <p>Excluded · {row.unreadable ? 'No readable text.' : 'Too much text for one pass.'} Paste an excerpt instead.</p>
              : isPdf ? <textarea aria-label={'Text on page ' + row.id} rows={4} className={field} value={row.text}
                onChange={e => update({ text: e.target.value })} /> : <p className="whitespace-pre-wrap break-words">{row.text}</p>}
          </div>;
        })}
      </div>}
      {(!isLesson || optionalExcerpt) && !checked && <p role="status">{size.toLocaleString()} of 20,000 characters selected.
        {size > 20000 ? ' Choose a shorter excerpt or uncheck some pages.' : ''}</p>}
      {(!lesson || isPlan) && <label className="font-bold">{isPlan ? 'Learning objective' : 'Focus or instructions (optional)'}
        <textarea rows={2} maxLength={400} className={field} value={focus}
          placeholder={isPlan ? lesson?.i_can || 'What should students be able to do?' : 'What would you like to emphasize?'}
          onChange={e => setFocus(e.target.value)} /></label>}
      {isPlan && <div className="flex flex-wrap gap-4">
        <label>Teaching day<input type="date" className={field} value={day} required onChange={e => setDay(e.target.value)} /></label>
        <label>Minutes<input type="number" className={field} min="10" max="180" required value={minutes}
          onChange={e => setMinutes(e.target.value)} /></label>
      </div>}
      {action === 'differentiate' && <label>Versions
        <select value={level} className={field} onChange={e => setLevel(e.target.value)}>
          {Object.entries(levels).map(([v,text]) => <option key={v} value={v}>{text}</option>)}
        </select>
      </label>}
      {!isPlan && !isDraft && !lesson && <label className="font-bold">{action === 'key_terms' ? 'Number of terms' : 'Number of questions'}
        <input className={field} type="number" min="1" max={action === 'slide_deck' ? 10 : 12}
          value={count} onChange={e => setCount(e.target.value)} placeholder="Let Lulia choose" /></label>}
    </fieldset>
    {isPlan ? <p>Review one lesson in Week Plan. You’ll decide whether to approve it.</p>
      : !isDraft && <Cost template={template} label={action === 'differentiate' && level === 'all' ? 'Per version · three versions requested' : label} />}
    {(error || problem) && <p role="alert">{error || problem}</p>}
    <div className="flex flex-wrap gap-3">
      <button className="action-primary inline-flex items-center rounded-xl px-4 py-2 font-bold disabled:opacity-60" type="submit" disabled={!canSubmit}>
        {locked ? 'Preparing…' : isPlan ? 'Preview lesson plan' : isDraft ? 'Prepare draft' : 'Create material'}</button>
      <button className="cw-button" type="button" disabled={locked} onClick={onDismiss}>Cancel</button>
    </div>
  </form>;
}
