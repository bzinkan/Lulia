'use client';

import { useEffect, useRef, useState } from 'react';
import { SlidersHorizontal, X } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { plainError } from '@/lib/plainError.mjs';
import { layoutPatch } from '@/lib/worksheetLayout.mjs';
import styles from './WorksheetLayout.module.css';

const names = { normal: 'Standard', large: 'Large', full: 'Largest' };

export default function WorksheetLayout({ endpoint, assignment, disabled, onSave, Frame }) {
  const [open, setOpen] = useState(false);
  return <>
    <button type="button" aria-haspopup="dialog" className={styles.trigger}
      disabled={disabled} onClick={() => setOpen(true)}>
      <SlidersHorizontal size={13} aria-hidden="true" /> Adjust layout
    </button>
    {open && <LayoutReview endpoint={endpoint} assignment={assignment} onClose={() => setOpen(false)}
      onSave={onSave} Frame={Frame} />}
  </>;
}

function LayoutReview({ endpoint, assignment, onClose, onSave, Frame }) {
  const dialog = useRef(null);
  const [items, setItems] = useState([]);
  const [index, setIndex] = useState(0);
  const [values, setValues] = useState({});
  const [preview, setPreview] = useState(null);
  const [pending, setPending] = useState('loading');
  const [problem, setProblem] = useState('');
  const [original, setOriginal] = useState(false);
  const item = items[index];
  const changes = layoutPatch(item, values);
  const changed = Object.keys(changes).length > 0;
  const saving = pending === 'save';
  const showing = preview && !original;

  useEffect(() => {
    const node = dialog.current;
    node.showModal();
    let live = true;
    apiFetch(endpoint).then(result => {
      if (!live) return;
      setItems(result.items);
      setValues(result.items[0].settings);
    }).catch(error => {
      if (live) setProblem(plainError(error, 'Couldn’t open this layout.'));
    }).finally(() => { if (live) setPending(''); });
    return () => { live = false; if (node.open) node.close(); };
  }, [endpoint]);

  function update(next) {
    setValues(next);
    setOriginal(false);
    setPreview(null);
    setProblem('');
  }

  async function review(save) {
    if (pending || !changed || (save && !showing)) return;
    setPending(save ? 'save' : 'preview');
    setProblem('');
    try {
      const body = { class_id: assignment.class_id || null, number: item.number, settings: changes };
      if (save) {
        await onSave(endpoint, { ...body, review: preview.review });
        onClose();
      } else {
        const response = await apiFetch(endpoint, { method: 'POST', body: JSON.stringify(body) });
        setPreview(response);
        setOriginal(false);
      }
    } catch (error) {
      setPreview(null);
      setProblem(plainError(error, 'Couldn’t apply that layout. Reopen the worksheet and try again.'));
    } finally { setPending(''); }
  }

  return (
    <dialog ref={dialog} className={styles.dialog} aria-labelledby="worksheet-layout-heading"
      onCancel={event => { event.preventDefault(); if (!saving) onClose(); }}>
      <div className={styles.header}>
        <h2 id="worksheet-layout-heading">Adjust worksheet layout</h2>
        <button type="button" disabled={saving} aria-label="Close layout editor" onClick={onClose}><X size={18} /></button>
      </div>
      <div className={styles.workspace}>
        <section className={styles.tools}>
          {!!item && <fieldset disabled={!!pending}>
            <label>Question
              <select value={index} onChange={event => {
                const i = Number(event.target.value);
                setIndex(i);
                update(items[i].settings);
              }}>
                {items.map((option, i) => <option key={option.number} value={i}>
                  Question {option.number}{option.sizes.length || option.labels_available ? ' · drawing' : option.art_available ? ' · illustration' : ''}
                </option>)}
              </select>
            </label>
            {!!item.sizes.length && <label>Drawing size
              <select value={values.size} onChange={e => update({ ...values, size: e.target.value })}>
                {item.sizes.map(size => <option value={size} key={size}>{names[size]}</option>)}
              </select>
            </label>}
            {item.labels_available && <label className={styles.check}>
              <input type="checkbox" checked={values.labels} onChange={e => update({ ...values, labels: e.target.checked })} />
              Bold visible labels
            </label>}
            {item.art_available && <label>Illustration size
              <select value={values.art} onChange={e => update({ ...values, art: e.target.value })}>
                <option value="compact">Compact</option><option value="normal">Standard</option>
                <option value="larger">Larger</option>
              </select>
            </label>}
            <label>Extra answer space
              <select value={values.space} onChange={e => update({ ...values, space: e.target.value })}>
                <option value="normal">None</option><option value="lines">Three lines</option>
                <option value="box">Blank work box</option>
              </select>
            </label>
            {['lines', 'box'].includes(changes.space) && <p role="status">
              Extra space can add pages. Check the preview, especially for short worksheets or larger type.
            </p>}
            <div className={styles.buttons}>
              <button type="button" onClick={() => update(item.settings)} disabled={!changed}>Reset</button>
              {preview ? <button type="button" onClick={() => setOriginal(was => !was)}>
                {original ? 'Show preview' : 'Compare original'}
              </button> : <button type="button" disabled={!changed} onClick={() => review(false)}>Preview change</button>}
            </div>
          </fieldset>}
          <p>Adjust one question at a time. Switching questions clears unsaved changes.</p>
          <p>For the printed worksheet and PDF. Editable exports and slides use their own layout. Earlier copies stay unchanged.</p>
          {problem && <p role="alert">{problem}</p>}
        </section>
        <section className={styles.paper}>
          <p role="status">{pending === 'loading' ? 'Opening layout…' : pending === 'preview' ? 'Preparing preview…'
            : showing ? 'Student preview · Unsaved' : 'Student copy · Original'}</p>
          <Frame title={showing ? 'Proposed worksheet layout' : 'Current worksheet layout'}
            html={showing ? preview.student_html : assignment.student_html} focusNumber={item?.number} />
        </section>
      </div>
      <div className={styles.footer}>
        <button type="button" onClick={onClose} disabled={saving}>Cancel</button>
        <button type="button" className="action-primary" disabled={!!pending || !showing} onClick={() => review(true)}>
          {saving ? 'Saving…' : 'Save new version'}
        </button>
      </div>
    </dialog>
  );
}
