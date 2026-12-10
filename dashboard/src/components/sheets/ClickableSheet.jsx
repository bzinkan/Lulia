'use client';

import { useEffect, useRef } from 'react';
import { partAt } from '@/lib/sheetEdit.mjs';

// Only on screen: the stored copy, its PDF and its HTML download never carry these.
const HINTS = `
  .question, .card.task-card, .instructions, h1, [data-lulia-part] { cursor: pointer; }
  .question:hover, .card.task-card:hover, .instructions:hover, [data-lulia-part]:hover { outline: 2px solid #D86C52; outline-offset: 4px; border-radius: 6px; }
  .lulia-editing { outline: 2px solid #D86C52; outline-offset: 4px; border-radius: 6px; background: rgba(216,108,82,0.08); }
`;

/** A stored sheet that opens for editing when it is clicked. The frame runs no scripts of its own; the
 *  click is read from this page, so nothing is added to the sheet itself. */
export default function ClickableSheet({ html, title, part = null, onPick = null }) {
  const frame = useRef(null);
  const pick = useRef(onPick);
  pick.current = onPick;

  function ready() {
    const doc = frame.current?.contentDocument;
    if (!doc?.body || doc.body.dataset.luliaReady) return;
    doc.body.dataset.luliaReady = '1';
    if (pick.current) {
      const style = doc.createElement('style');
      style.textContent = HINTS;
      doc.head.appendChild(style);
    }
    doc.addEventListener('click', (event) => {
      if (!pick.current) return;
      event.preventDefault();
      pick.current(partAt(event.target));
    });
    mark();
    fit();
  }

  // A sheet is as wide as its paper: beside the editor, or on a phone, it is drawn smaller to fit.
  function fit() {
    const root = frame.current?.contentDocument?.documentElement;
    if (!root) return;
    root.style.zoom = 1;
    const room = root.clientWidth;
    const wide = root.scrollWidth;
    if (room && wide > room) root.style.zoom = room / wide;
  }
  useEffect(() => {
    if (typeof ResizeObserver === 'undefined' || !frame.current) return undefined;
    const watch = new ResizeObserver(fit);
    watch.observe(frame.current);
    return () => watch.disconnect();
  }, []);

  // The question open in the editor is outlined on the sheet.
  function mark() {
    const doc = frame.current?.contentDocument;
    if (!doc?.body) return;
    doc.querySelectorAll('.lulia-editing').forEach((el) => el.classList.remove('lulia-editing'));
    if (typeof part !== 'number') return;
    const block = [...doc.querySelectorAll('.question, .card.task-card')]
      .find((el) => parseInt(el.querySelector('.qnum, .question-number')?.textContent, 10) === part);
    block?.classList.add('lulia-editing');
    // On student slides, the question's slide (and its worked example) (Phase 186).
    doc.querySelectorAll(`[data-lulia-part="${part}"]`).forEach((el) => el.classList.add('lulia-editing'));
  }
  useEffect(() => { mark(); }, [part, html]);

  return (
    <iframe ref={frame} title={title} srcDoc={html} sandbox="allow-same-origin" onLoad={ready}
      className="w-full bg-white" style={{ height: '85vh', border: 0 }} />
  );
}
