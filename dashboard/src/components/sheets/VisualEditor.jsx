'use client';

import { useEffect, useId, useRef, useState } from 'react';
import {
  Apple, AlignLeft, ArrowLeft, Check, CheckCircle2, ChevronLeft, ChevronRight, Circle, Clock3, Contrast, Grid, Hash, Image as ImageIcon,
  Layers, Loader2, LocateFixed, Minus, Pencil, Shapes, Square, Star, Type, Undo2, X, ZoomIn, ZoomOut,
} from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { plainError } from '@/lib/plainError.mjs';
import { editorLabel, reviewedChange, visualChange, visualPreview, visualQuestionKey } from '@/lib/worksheetVisuals.mjs';
import { focusPreviewQuestion } from '@/lib/sheetPreview.mjs';
import SheetFrame from './SheetFrame';
import styles from './VisualEditor.module.css';

function actionIcon(id) {
  if (id === 'space_box') return Square;
  if (id === 'space_lines') return AlignLeft;
  if (id === 'space_normal') return Minus;
  if (id === 'photo') return ImageIcon;
  if (id === 'illustration') return Pencil;
  if (id === 'count_apple') return Apple;
  if (id === 'count_circle') return Circle;
  if (id === 'count_star') return Star;
  if (id.endsWith('minute_labels')) return Clock3;
  if (id.endsWith('axis_labels')) return Grid;
  if (id.endsWith('ticks')) return Hash;
  if (id.endsWith('diagram')) return Shapes;
  return Type;
}

export default function VisualEditor({ assignment, threadId, disabled, onSave, className }) {
  const [open, setOpen] = useState(false);
  if (!assignment?.editor?.visual_items?.length) return null;
  const supports = assignment.editor.visual_support_count || 0;
  const label = editorLabel(assignment.editor.visual_items);
  const Icon = label === 'Edit answer space' ? AlignLeft : ImageIcon;
  return <>
    <button type="button" aria-haspopup="dialog" className={className || styles.trigger}
      disabled={disabled} onClick={() => setOpen(true)}>
      <Icon size={16} aria-hidden="true" /> {label}
      {supports > 0 && <span className={styles.badge}>+{supports} linked</span>}
    </button>
    {open && <VisualReview label={label} assignment={assignment} threadId={threadId} onSave={onSave}
      disabled={disabled} onClose={() => setOpen(false)} />}
  </>;
}

function ChangeOptions({ items, item, action, choose, pending }) {
  const menu = useId();
  const index = items.indexOf(item);
  const multiple = items.length > 1;
  function navigate(event) {
    const number = visualQuestionKey(items, index, event);
    if (!number) return;
    event.preventDefault();
    choose(number, '');
  }

  return <fieldset className={styles.choices} disabled={pending}>
    <div className={styles.questionHeading}>
      <label htmlFor={menu}>Question to edit</label>
      {multiple && <span role="status" aria-atomic="true">
        <span className="sr-only">Question {item.number}, </span>{index + 1} of {items.length}
      </span>}
    </div>
    <div className={styles.navigator}>
      {multiple && <button type="button" aria-label="Previous editable question" title="Previous editable question (←)"
        aria-disabled={index === 0} onKeyDown={navigate} onClick={() => index > 0 && choose(items[index - 1].number, '')}>
        <ChevronLeft size={19} aria-hidden />
      </button>}
      <select id={menu} value={item.number} onChange={e => choose(Number(e.target.value), '')}>
        {items.map(q => <option key={q.number} value={q.number}>Question {q.number}</option>)}
      </select>
      {multiple && <button type="button" aria-label="Next editable question" title="Next editable question (→)"
        aria-disabled={index === items.length - 1} onKeyDown={navigate}
        onClick={() => index < items.length - 1 && choose(items[index + 1].number, '')}>
        <ChevronRight size={19} aria-hidden />
      </button>}
    </div>
    <fieldset>
      <legend>Choose a change ({item.actions.length})</legend>
      {item.actions.map(a => {
        const Icon = actionIcon(a.id);
        return <label key={a.id} className={styles.option}>
          <input type="radio" name="visual-action" checked={a.id === action.id}
            value={a.id} onChange={() => choose(item.number, a.id)} />
          <Icon size={18} aria-hidden="true" />
          <span>{a.title}{a.uses_ai && <small>Uses AI</small>}</span>
        </label>;
      })}
    </fieldset>
    {action.uses_ai && <p className={styles.notice}>
      {action.id === 'photo'
        ? 'AI checks the library photo against the original image request. A mismatch leaves your copy unchanged.'
        : 'Creating a preview uses your image allowance. Saving reuses the checked illustration.'}
    </p>}
  </fieldset>;
}

function CopyList({ preview, index, checked, select }) {
  const copies = preview.copies;
  const status = copy => copy.changed ? 'Question ' + copy.number + ' changes' : 'Unchanged';
  return <>
    <p className={styles.summary}>
      {preview.changed} of {copies.length} copies will change. Check every copy before saving.
    </p>
    <div className={styles.list} role="group" aria-label="Review each copy">
      {copies.map((copy, i) => {
        const reviewed = checked.includes(copy.id);
        const Icon = reviewed ? CheckCircle2 : Circle;
        return <button type="button" key={copy.id} aria-pressed={i === index} onClick={() => select(i)}>
          <Icon size={18} aria-hidden="true" />
          <span>{copy.label}<small>{status(copy)}{reviewed && ' · Reviewed'}</small></span>
        </button>;
      })}
    </div>
    <label className={styles.mobileCopies}>Copy to review
      <select value={index} onChange={e => select(Number(e.target.value))}>
        {copies.map((copy, i) => <option key={copy.id} value={i}>
          {i + 1}. {copy.label} · {status(copy)}{checked.includes(copy.id) && ' · Reviewed'}
        </option>)}
      </select>
    </label>
  </>;
}

function StudentPreview({ copy, comparing, view, setView, actualSize, setActualSize, gray, setGray, titleRef, onReady }) {
  const sheets = useRef(null);
  const [missing, setMissing] = useState(false);
  useEffect(() => { setMissing(false); }, [copy.number]);
  function findQuestion() {
    const frames = Array.from(sheets.current.querySelectorAll('iframe'));
    const found = frames.map(frame => focusPreviewQuestion(frame, copy.number, { align: true }));
    setMissing(!found.length || found.includes(false));
    // The copy selector and notices can put the paper below the fold on phones.
    sheets.current.closest('section').scrollIntoView({ block: 'start', inline: 'nearest' });
  }
  const compare = comparing && copy.changed;
  const split = compare && view === 'both';
  const title = copy.label + (copy.number ? ' · Question ' + copy.number : '');
  return <section className={styles.paper} aria-labelledby="visual-copy-heading">
    <div className={styles.previewBar}>
      <h3 ref={titleRef} tabIndex={-1} id="visual-copy-heading">{title}</h3>
      <div className={styles.controls}>
        {compare && <div role="group" aria-label="Compare visual" className={styles.switcher}>
          {['before', 'after', 'both'].map(mode => <button type="button" key={mode}
            aria-pressed={mode === view} onClick={() => setView(mode)}>
            {mode === 'before' ? 'Before' : mode === 'after' ? 'After' : 'Compare'}
          </button>)}
        </div>}
        {copy.number && <button type="button" className={styles.zoom} onClick={findQuestion}
          title="Return to this question in every visible preview">
          <LocateFixed size={16} aria-hidden /> Find question {copy.number}
        </button>}
        <button type="button" className={styles.zoom} aria-pressed={gray}
          title="Check contrast in grayscale for this preview only" onClick={() => setGray(value => !value)}>
          <Contrast size={16} aria-hidden /> Grayscale
        </button>
        <button type="button" className={styles.zoom} aria-pressed={actualSize}
          onClick={() => setActualSize(!actualSize)}>
          {actualSize ? <ZoomOut size={16} aria-hidden /> : <ZoomIn size={16} aria-hidden />}
          {actualSize ? 'Fit page' : 'Actual size'}
        </button>
      </div>
    </div>
    {gray && <p className={styles.proof} role="status">Grayscale preview only. Saved copies keep their original colors.</p>}
    {missing && <p className={styles.notice} role="status">Couldn’t locate this question. Scroll the worksheet to review it.</p>}
    {comparing && !copy.changed && <p className={styles.notice}>{copy.reason}</p>}
    {compare && (copy.beforeDescription || copy.afterDescription) &&
      <details className={styles.descriptions}>
        <summary>Read before and after descriptions</summary>
        <dl>
          <dt>Before</dt>
          <dd>{copy.beforeDescription || 'No text description available.'}</dd>
          <dt>After</dt>
          <dd>{copy.afterDescription || 'No text description available.'}</dd>
        </dl>
      </details>}
    <div className={split ? styles.split : styles.single} ref={sheets} data-grayscale={gray || undefined}>
      {(split || !comparing || (compare && view === 'before')) &&
        <div><p>Before · Current worksheet</p>
          <SheetFrame title={'Before · ' + title} html={copy.before} focusNumber={copy.number} actualSize={actualSize} />
        </div>}
      {comparing && (view !== 'before' || !copy.changed) &&
        <div onLoadCapture={event => {
          // A review click must follow loading the proposed student page for this copy.
          if (event.target.tagName === 'IFRAME' && event.target.contentDocument?.body?.hasChildNodes()) onReady();
        }}>
          <p>{copy.changed ? 'After · Unsaved preview' : 'Unchanged · Student copy'}</p>
          <SheetFrame title={(copy.changed ? 'After · ' : 'Unchanged · ') + title}
            html={copy.after} focusNumber={copy.number} actualSize={actualSize} />
        </div>}
    </div>
  </section>;
}

function VisualReview({ label, assignment, threadId, disabled, onSave, onClose }) {
  const dialog = useRef(null);
  const controller = useRef(null);
  const titleRef = useRef(null);
  const { visual_items: items, visual_support_count: supports = 0 } = assignment.editor;
  const pack = !!assignment.plan_id && assignment.editor.visual_scope === 'pack';
  const [number, setNumber] = useState(items[0].number);
  const [actionId, setActionId] = useState('');
  const [preview, setPreview] = useState(null);
  const [pending, setPending] = useState('');
  const [problem, setProblem] = useState('');
  const [view, setView] = useState('after');
  const [actualSize, setActualSize] = useState(false);
  const [gray, setGray] = useState(false);
  const [index, setIndex] = useState(0);
  const [checked, setChecked] = useState([]);
  const [loaded, setLoaded] = useState(false);
  const item = items.find(q => q.number === number) || items[0];
  const action = item.actions.find(x => x.id === actionId) || item.actions[0];
  const saving = pending === 'save';
  const linked = preview?.copies.length > 1;
  const copy = preview?.copies[index] || {
    id: 'source', label: pack ? 'Class worksheet' : 'Student worksheet',
    number: item.number, before: assignment.student_html,
  };
  const showing = !!preview && (!copy.changed || view !== 'before');
  const ready = showing && loaded;
  const saveBody = ready && reviewedChange(assignment, threadId, preview, checked);
  const endpoint = '/api/v1/assignments/' + assignment.assignment_id + '/visuals';

  useEffect(() => {
    const node = dialog.current;
    node.showModal();
    return () => {
      controller.current?.abort();
      if (node.open) node.close();
    };
  }, []);

  useEffect(() => {
    if (preview) titleRef.current?.focus();
  }, [preview, index]);

  function choose(nextNumber, id) {
    setNumber(nextNumber);
    setActionId(id);
    setPreview(null);
    setChecked([]);
    setLoaded(false);
    setIndex(0);
    setView('after');
    setProblem('');
  }

  function select(next) {
    if (next === index) return;
    setLoaded(false);
    setIndex(next);
    if (view === 'before') setView('after');
  }

  function markReviewed(event) {
    if (event.detail > 1 || !ready || pending || checked.includes(copy.id)) return;
    const nextChecked = [...checked, copy.id];
    setChecked(nextChecked);
    const next = preview.copies.findIndex(c => !nextChecked.includes(c.id));
    if (next !== -1) select(next);
  }

  async function review() {
    if (pending || disabled) return;
    const body = preview ? saveBody : visualChange(assignment, threadId, item.number, action.id);
    if (!body) return;
    setPending(preview ? 'save' : 'preview');
    setProblem('');
    try {
      if (preview) {
        await onSave(endpoint, body);
        onClose();
      } else {
        controller.current = new AbortController();
        const data = await apiFetch(endpoint, {
          method: 'POST', body: JSON.stringify(body), signal: controller.current.signal,
        });
        const result = visualPreview(assignment, item.number, action.id, data);
        if (!result) {
          setProblem('Couldn’t verify every student copy. Reload the worksheet and preview again.');
          return;
        }
        setPreview(result);
      }
    } catch (error) {
      choose(item.number, action.id);
      setProblem(plainError(error, 'Couldn’t apply the change. Reopen the worksheet and try again.'));
    } finally { setPending(''); }
  }

  return (
    <dialog ref={dialog} className={styles.dialog} aria-labelledby="visual-review-title"
      onCancel={event => { event.preventDefault(); if (!saving) onClose(); }}>
      <div className={styles.header}>
        <h2 id="visual-review-title">{preview ? 'Review worksheet change' : label}</h2>
        <button type="button" disabled={saving} aria-label="Close visual editor" onClick={onClose}><X size={20} /></button>
      </div>
      <div className={styles.workspace}>
        <section className={styles.tools} aria-label="Visual settings">
          {preview ? <>
            <button type="button" className={styles.back} disabled={saving}
              onClick={() => choose(item.number, action.id)}>
              <ArrowLeft size={16} aria-hidden /> Change selection
            </button>
            <p className={styles.selection}>Question {item.number} · {action.title}</p>
            {linked && <CopyList preview={preview} index={index} checked={checked} select={select} />}
          </> : <>
            <ChangeOptions items={items} item={item} action={action} choose={choose} pending={!!pending} />
            {supports > 0 ? <p className={styles.summary}><Layers size={18} aria-hidden />
              Review the class worksheet and {supports === 1 ? 'one linked copy' : supports + ' linked copies'}.
              The preview shows which copies will change.</p>
              : <p>Only questions with available changes appear. Check that the change still fits the question.</p>}
          </>}
          {['space_box', 'space_lines'].includes(action.id) && <p role="status" className={styles.notice}>
            <strong>Check page breaks.</strong> Extra writing space can add a page
            {supports ? ', even on a shorter worksheet or a copy with larger type' : ''}. Check
            {supports ? ' each PDF' : ' the PDF'} before printing.
          </p>}
          {pack && preview && <p className={styles.undo}><Undo2 size={16} aria-hidden />
            To restore earlier copies, open Week Plan and choose <strong>Undo last change</strong> before printing or sharing.</p>}
          {!pack && preview && <p>Saving creates a new version. Your earlier worksheet stays available.</p>}
        </section>
        <StudentPreview key={copy.id} copy={copy} comparing={!!preview} view={view} setView={setView}
          gray={gray} setGray={setGray} actualSize={actualSize} setActualSize={setActualSize}
          titleRef={titleRef} onReady={() => setLoaded(true)} />
      </div>
      <div className={styles.footer}>
        {problem && <p role="alert">{problem}</p>}
        {linked && <div className={styles.reviewRow}>
          <span role="status">{checked.length} of {preview.copies.length} reviewed</span>
          {checked.includes(copy.id) ? <strong><CheckCircle2 size={16} aria-hidden /> Reviewed</strong>
            : <button type="button" className="action-secondary" disabled={!ready || saving} onClick={markReviewed}>
              <Check size={16} aria-hidden /> Mark reviewed
            </button>}
        </div>}
        {preview && !showing && <p role="status">Select After to continue.</p>}
        {preview && !linked && showing && <p>Check the student copy. The answer key stays the same.</p>}
        <div className={styles.actions}>
          <button type="button" className="action-secondary" onClick={onClose} disabled={saving}>Cancel</button>
          <button type="button" className="action-primary" disabled={!!pending || disabled || (!!preview && !saveBody)}
            onClick={review}>
            {pending && <Loader2 size={17} aria-hidden className="animate-spin" />}
            {saving ? 'Saving…' : pending ? (action.uses_ai ? 'Checking image…' : 'Preparing preview…')
              : preview ? pack ? 'Save to pack' : 'Save new version'
                : action.uses_ai ? 'Create preview with AI' : 'Preview change'}
          </button>
        </div>
      </div>
    </dialog>
  );
}
