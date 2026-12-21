'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { Contrast, Minus, Plus } from 'lucide-react';
import { changeZoom, fitPercent, maxZoom, previewKey } from '@/lib/sheetPreview.mjs';
import styles from './SheetFrame.module.css';

// The stored sheet is a fixed-width print document. Fit its printed pages only
// in this screen preview, keeping the document used for printing and scans intact.
export default function SheetFrame({ title, html, focusNumber, actualSize = false, controls = false }) {
  const ref = useRef(null);
  const [fit, setFit] = useState(100);
  const [zoom, setZoom] = useState(null);
  const [gray, setGray] = useState(false);
  const shown = Math.max(fit, zoom ?? fit);
  const adjust = useCallback(action => setZoom(value => changeZoom(value, fit, action)), [fit]);
  const onKey = useCallback(event => {
    const action = previewKey(event);
    if (!action) return;
    event.preventDefault();
    adjust(action);
  }, [adjust]);

  useEffect(() => {
    const frame = ref.current;
    let activeDoc;
    function resize() {
      const doc = frame.contentDocument;
      const root = doc?.documentElement;
      const available = root?.clientWidth;
      if (!available || !doc.head) return;
      const pages = Array.from(doc.querySelectorAll('.page'));
      const paper = Math.max(0, ...pages.map(page => page.offsetWidth));
      if (!paper && !controls) return;
      const percent = fitPercent(available, paper);
      if (controls) {
        setFit(percent);
        // If a wider pane catches up to a fixed zoom, stay in Fit on the next resize.
        if (zoom !== null && zoom <= percent && paper) setZoom(null);
      }
      if (!doc.querySelector('style[data-lulia-preview]')) {
        const style = doc.createElement('style');
        style.dataset.luliaPreview = '';
        style.textContent = '@media screen {body {zoom: var(--lulia-preview-scale, 1)}}';
        doc.head.appendChild(style);
      }
      const scale = controls ? Math.max(percent, zoom ?? percent) / 100
        : actualSize ? 1 : Math.min(1, available / paper);
      const before = Number(root.style.getPropertyValue('--lulia-preview-scale'));
      if (scale !== before) {
        // Keep the same part of the lesson in sight when zooming a scrolled page.
        const { scrollX, scrollY } = frame.contentWindow;
        root.style.setProperty('--lulia-preview-scale', String(scale));
        if (controls && before > 0 && (scrollX || scrollY)) {
          frame.contentWindow.scrollTo(scrollX * scale / before, scrollY * scale / before);
        }
      }
      if (actualSize) root.style.overflow = 'auto';
    }
    function focusItem() {
      resize();
      const doc = frame.contentDocument;
      if (controls && doc && doc !== activeDoc) {
        activeDoc?.removeEventListener('keydown', onKey);
        activeDoc = doc;
        doc.addEventListener('keydown', onKey);
      }
      if (!focusNumber) return;
      const marker = Array.from(doc?.querySelectorAll('.question .qnum') || [])
        .find(el => el.textContent.trim() === String(focusNumber));
      const question = marker?.closest('.question');
      if (question) {
        question.style.outline = '2px solid #24827b';
        question.style.outlineOffset = '3px';
        // Keep the masthead visible when the whole question already fits near the top.
        const bounds = question.getBoundingClientRect();
        const top = bounds.top + frame.contentWindow.scrollY;
        const fits = top + bounds.height + 16 <= frame.clientHeight;
        frame.contentWindow.scrollTo(0, fits ? 0 : top - 24);
      }
    }
    frame.addEventListener('load', focusItem);
    const observer = new ResizeObserver(resize);
    observer.observe(frame);
    focusItem();
    return () => {
      observer.disconnect();
      activeDoc?.removeEventListener('keydown', onKey);
      frame.removeEventListener('load', focusItem);
    };
  }, [html, focusNumber, actualSize, controls, zoom, onKey]);

  const frame = <iframe key={String(focusNumber) + '-' + actualSize} ref={ref} title={title} srcDoc={html} sandbox="allow-same-origin"
    className="cw-print-preview block w-full bg-white border-0" />;
  if (!controls) return frame;

  return <div className={styles.preview} data-grayscale={gray || undefined}>
    <div role="group" aria-label="Sheet preview controls" className={styles.tools} onKeyDown={onKey}>
      <span className={styles.label}>Preview</span>
      <div className={styles.zoom}>
        <button type="button" aria-label="Zoom out" title="Zoom out (−)" aria-keyshortcuts="-"
          aria-disabled={shown <= fit} onClick={() => adjust('out')}><Minus size={16} aria-hidden /></button>
        <output aria-label="Preview zoom" aria-live="polite">{shown}%</output>
        <button type="button" aria-label="Zoom in" title="Zoom in (+)" aria-keyshortcuts="Plus"
          aria-disabled={shown >= maxZoom} onClick={() => adjust('in')}><Plus size={16} aria-hidden /></button>
        <button type="button" title="Fit width (0)" aria-keyshortcuts="0"
          aria-pressed={shown === fit} onClick={() => adjust('fit')}>Fit</button>
      </div>
      <button type="button" aria-pressed={gray} title="Check contrast in grayscale for this preview only"
        onClick={() => setGray(value => !value)}><Contrast size={16} aria-hidden /> Grayscale</button>
    </div>
    {gray && <p role="status" className={styles.note}>Preview only. Printing and downloads keep their original colors.</p>}
    {frame}
  </div>;
}
