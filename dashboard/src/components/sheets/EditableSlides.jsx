'use client';

import { useEffect, useRef } from 'react';
import { partAt } from '@/lib/sheetEdit.mjs';
import { changedWords, wordsOf } from '@/lib/slideEdit.mjs';

// Only on screen: the slides file, its PDF and the HTML download never carry these (Phase 186).
const HINTS = `
  [data-lulia-edit] { cursor: text; border-radius: 3px; }
  [data-lulia-edit]:hover { outline: 2px dashed rgba(216,108,82,0.75); outline-offset: 2px; }
  [data-lulia-edit].lulia-typing { outline: 2px solid #D86C52; outline-offset: 2px; background: rgba(218,176,78,0.18); }
  [data-lulia-edit].lulia-changed:not(.lulia-typing) { background: rgba(218,176,78,0.28); box-shadow: inset 0 -2px 0 #DAB04E; }
  .ss-box:has(.lulia-typing) { overflow: visible; z-index: 5; }
  [data-lulia-part] .ss-pic, [data-lulia-part] .ss-answer { cursor: pointer; }
`;

/** The student slides as students will see them, where the teacher clicks any word that is theirs and types over
 *  it. Words that are typed stay on the page and in ``edits`` until the page saves them as a new version. A click on
 *  a slide's drawing or answer box opens the edit panel at that question, while nothing typed is waiting. The frame
 *  runs no scripts of its own: everything is done from this page. */
export default function EditableSlides({ html, title, texts, edits, onType, onPick }) {
  const frame = useRef(null);
  const latest = useRef({});
  latest.current = { texts, edits, onType, onPick };
  const before = useRef(new Map());          // the words a place had when typing began, for Escape

  const typedHere = () => Object.keys(changedWords(latest.current.texts, latest.current.edits)).length > 0;
  const words = (key) => wordsOf(latest.current.texts, latest.current.edits, key);
  const plain = (el) => el.innerText.replace(/\u00a0/g, ' ').replace(/\n+$/, '');

  function shown(el) {
    const key = el.getAttribute('data-lulia-edit');
    const changed = key in changedWords(latest.current.texts, latest.current.edits);
    el.classList.toggle('lulia-changed', changed);
  }

  function start(el) {
    if (el.isContentEditable) return;
    const key = el.getAttribute('data-lulia-edit');
    const now = words(key);
    before.current.set(el, now);
    // The page shows typeset math and the sheet's own spelling; typing is over the stored words themselves.
    if (el.textContent !== now) el.textContent = now;
    try { el.contentEditable = 'plaintext-only'; } catch { el.contentEditable = 'true'; }
    if (el.contentEditable !== 'plaintext-only') el.contentEditable = 'true';
    el.spellcheck = true;
    el.classList.add('lulia-typing');
  }

  function finish(el) {
    if (!el.isContentEditable) return;
    el.contentEditable = 'false';
    el.classList.remove('lulia-typing');
    latest.current.onType(el.getAttribute('data-lulia-edit'), plain(el));
    before.current.delete(el);
  }

  function ready() {
    const doc = frame.current?.contentDocument;
    if (!doc?.body || doc.body.dataset.luliaReady) return;
    doc.body.dataset.luliaReady = '1';
    const style = doc.createElement('style');
    style.textContent = HINTS;
    doc.head.appendChild(style);
    // Words typed before the frame was drawn again (another tab, new artwork) are put back.
    doc.querySelectorAll('[data-lulia-edit]').forEach((el) => {
      const key = el.getAttribute('data-lulia-edit');
      if (key in (latest.current.edits || {})) el.textContent = words(key);
      shown(el);
    });
    doc.addEventListener('mousedown', (event) => {
      const el = event.target.closest?.('[data-lulia-edit]');
      if (el) start(el);              // before the click lands, so the cursor goes where the teacher clicked
    });
    doc.addEventListener('click', (event) => {
      if (event.target.closest?.('[data-lulia-edit]')) return;
      const part = partAt(event.target);
      if (part !== null && !typedHere() && latest.current.onPick) latest.current.onPick(part);
    });
    doc.addEventListener('input', (event) => {
      const el = event.target.closest?.('[data-lulia-edit]');
      if (el) latest.current.onType(el.getAttribute('data-lulia-edit'), plain(el));
    });
    doc.addEventListener('focusout', (event) => {
      const el = event.target.closest?.('[data-lulia-edit]');
      if (el) { finish(el); shown(el); }
    });
    doc.addEventListener('keydown', (event) => {
      const el = event.target.closest?.('[data-lulia-edit]');
      if (!el) return;
      if (event.key === 'Enter') {          // the slides keep words on one line each, as the sheet stores them
        event.preventDefault();
        el.blur();
      } else if (event.key === 'Escape') {
        event.preventDefault();
        el.textContent = before.current.get(el) ?? words(el.getAttribute('data-lulia-edit'));
        el.blur();
      }
    });
    doc.addEventListener('paste', (event) => {
      const el = event.target.closest?.('[data-lulia-edit]');
      if (!el) return;
      event.preventDefault();               // plain words only, never markup from another page
      const text = (event.clipboardData?.getData('text/plain') || '').replace(/\s+/g, ' ');
      doc.execCommand('insertText', false, text);
    });
  }

  // A save, Undo or a new version leaves the frame with words that are no longer waiting: show it as stored.
  useEffect(() => {
    const doc = frame.current?.contentDocument;
    if (!doc?.body?.dataset.luliaReady) return;
    doc.querySelectorAll('[data-lulia-edit]').forEach((el) => {
      if (!el.isContentEditable) shown(el);
    });
  }, [edits, texts]);

  return (
    <iframe ref={frame} title={title} srcDoc={html} sandbox="allow-same-origin" onLoad={ready}
      className="w-full bg-white" style={{ height: '85vh', border: 0 }} />
  );
}
