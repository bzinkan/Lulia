'use client';

import { useEffect, useRef, useState } from 'react';
import { Image as ImageIcon, X } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { plainError } from '@/lib/plainError.mjs';
import { visualChange } from '@/lib/worksheetVisuals.mjs';
import SheetFrame from './SheetFrame';
import styles from '../create/WorksheetLayout.module.css';

export default function VisualEditor({ assignment, threadId, disabled, onSave, className }) {
  const [open, setOpen] = useState(false);
  if (!assignment?.editor?.visual_items?.length) return null;
  return <>
    <button type="button" aria-haspopup="dialog" className={className || styles.trigger}
      disabled={disabled} onClick={() => setOpen(true)}>
      <ImageIcon size={className ? 16 : 13} aria-hidden="true" /> Edit visuals
    </button>
    {open && <VisualReview assignment={assignment} threadId={threadId} onSave={onSave} onClose={() => setOpen(false)} />}
  </>;
}

function VisualReview({ assignment, threadId, onSave, onClose }) {
  const dialog = useRef(null);
  const items = assignment.editor.visual_items;
  const pack = !!assignment.plan_id && assignment.editor.visual_scope === 'pack';
  const [index, setIndex] = useState(0);
  const [actionId, setActionId] = useState('');
  const [preview, setPreview] = useState(null);
  const [pending, setPending] = useState('');
  const [problem, setProblem] = useState('');
  const [original, setOriginal] = useState(false);
  const [actualSize, setActualSize] = useState(false);
  const item = items[index];
  const action = item?.actions.find(x => x.id === actionId) || item?.actions[0];
  const showing = !!preview && !original;
  const saving = pending === 'save';
  const endpoint = '/api/v1/assignments/' + assignment.assignment_id + '/visuals';

  useEffect(() => {
    const node = dialog.current;
    node.showModal();
    return () => { if (node.open) node.close(); };
  }, []);

  function choose(questionIndex, id) {
    setIndex(questionIndex);
    setActionId(id);
    setPreview(null);
    setOriginal(false);
    setProblem('');
  }

  async function review(save) {
    const body = visualChange(assignment, threadId, item?.number, action?.id, save ? preview?.review : null);
    if (!body || pending || (save && (!showing || !body.review))) return;
    setPending(save ? 'save' : 'preview');
    setProblem('');
    try {
      if (save) {
        await onSave(endpoint, body);
        onClose();
      } else {
        const proposed = await apiFetch(endpoint, { method: 'POST', body: JSON.stringify(body) });
        if (!proposed?.student_html || !proposed?.review) throw new Error('No preview was available.');
        setPreview(proposed);
        setOriginal(false);
      }
    } catch (error) {
      setPreview(null);
      setProblem(plainError(error, 'Couldn’t change this visual. Reopen the worksheet and try again.'));
    } finally { setPending(''); }
  }

  return (
    <dialog ref={dialog} className={styles.dialog} aria-labelledby="visual-review-title"
      onCancel={event => { event.preventDefault(); if (!saving) onClose(); }}>
      <div className={styles.header}>
        <h2 id="visual-review-title">Edit a worksheet visual</h2>
        <button type="button" disabled={saving} aria-label="Close visual editor" onClick={onClose}><X size={18} /></button>
      </div>
      <div className={styles.workspace}>
        <section className={styles.tools}>
          <fieldset disabled={!!pending}>
            <label>Question
              <select value={index} onChange={e => choose(Number(e.target.value), '')}>
                {items.map((q, i) => <option key={q.number} value={i}>Question {q.number}</option>)}
              </select>
            </label>
            <fieldset className={styles.options}>
              <legend>Change</legend>
              {item?.actions.map(a => <label key={a.id} className={styles.option}>
                <input type="radio" name="visual-action" checked={a.id === action?.id}
                  value={a.id} onChange={() => choose(index, a.id)} />
                {a.title}
              </label>)}
            </fieldset>
            {action?.uses_ai && <span role="note">{action.id === 'photo'
              ? 'AI checks the library photo against the original image request. A mismatch leaves your copy unchanged.'
              : 'Preview uses your image allowance to draw and check the original scene. Saving reuses this illustration.'}</span>}
            <div className={styles.buttons}>
              {preview ? <button type="button" onClick={() => setOriginal(was => !was)}>
                {original ? 'Show preview' : 'Compare original'}
              </button> : <button type="button" disabled={!action} onClick={() => review(false)}>
                {action?.uses_ai ? 'Create preview with AI' : 'Preview change'}
              </button>}
            </div>
          </fieldset>
          {pack ? <>
            <p>Saving updates this worksheet in the pack and its next download. Other materials, the key and previous versions stay the same.</p>
            <p>Check the student copy first. You can undo this change in Week Plan.</p>
          </> : <>
            <p>Only questions with supported changes appear. Switching questions clears this preview.</p>
            <p>Check that the visual fits the question. The wording, key and earlier copies stay the same.</p>
          </>}
          {problem && <p role="alert">{problem}</p>}
        </section>
        <section className={styles.paper}>
          <div className={styles.previewBar}>
            <p role="status">{pending === 'preview' ? (action?.uses_ai ? 'Checking the image…' : 'Preparing preview…')
              : showing ? 'Student preview · Unsaved' : 'Student copy · Original'}</p>
            <button type="button" aria-pressed={actualSize} onClick={() => setActualSize(!actualSize)}>
              {actualSize ? 'Fit page' : 'Actual size'}
            </button>
          </div>
          <SheetFrame title={showing ? 'Proposed worksheet visual' : 'Original worksheet visual'}
            html={showing ? preview.student_html : assignment.student_html} focusNumber={item?.number} actualSize={actualSize} />
        </section>
      </div>
      <div className={styles.footer}>
        <button type="button" onClick={onClose} disabled={saving}>Cancel</button>
        <button type="button" className="action-primary" disabled={!!pending || !showing} onClick={() => review(true)}>
          {saving ? 'Saving…' : pack ? 'Save to pack' : 'Save new version'}
        </button>
      </div>
    </dialog>
  );
}
