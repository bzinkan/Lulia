'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { ChevronDown, ChevronLeft, ChevronRight, Contrast, Maximize2, Minimize2, Minus, Plus } from 'lucide-react';
import {
  changeZoom, fitPercent, maxZoom, previewKey, previewPage, previewPageTop, zoomOptions,
} from '@/lib/sheetPreview.mjs';
import styles from './SheetFrame.module.css';

function pageStarts(doc) {
  const y = doc.defaultView.scrollY;
  return Array.from(doc.querySelectorAll('.page'), node => node.getBoundingClientRect())
    .filter(rect => rect.height && rect.width)
    .map(rect => rect.top + y);
}

// The stored sheet is a fixed-width print document. Fit its printed pages only
// in this screen preview, keeping the document used for printing and scans intact.
export default function SheetFrame({ title, html, focusNumber, actualSize = false, controls = false }) {
  const ref = useRef(null);
  const panel = useRef(null);
  const expandButton = useRef(null);
  const [canExpand, setCanExpand] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const [screenError, setScreenError] = useState('');
  const [fit, setFit] = useState(100);
  const [zoom, setZoom] = useState(null);
  const [gray, setGray] = useState(false);
  const activePage = useRef(0);
  const [page, setPage] = useState({ number: 0, count: 0 });

  // Keep the original sandboxed frame, including the current student or key tab.
  // The browser can exit full screen independently of our toggle.
  useEffect(() => {
    const host = panel.current;
    const supported = Boolean(controls && document.fullscreenEnabled && host?.requestFullscreen);
    setCanExpand(supported);
    if (!supported) return;
    function syncScreen() {
      setExpanded(document.fullscreenElement === host);
      setScreenError('');
      expandButton.current?.focus({ preventScroll: true });
    }
    host.addEventListener('fullscreenchange', syncScreen);
    return () => host.removeEventListener('fullscreenchange', syncScreen);
  }, [controls]);

  const exitScreen = useCallback(async () => {
    if (!panel.current || document.fullscreenElement !== panel.current) return;
    try {
      await document.exitFullscreen();
    } catch {
      setScreenError('Use Esc to leave full screen.');
    }
  }, []);

  async function enterScreen() {
    try {
      await panel.current.requestFullscreen();
    } catch {
      setScreenError('Full screen is unavailable. Try a larger zoom level.');
    }
  }

  const showPage = useCallback(target => {
    const doc = ref.current?.contentDocument;
    if (!doc) return;
    const starts = pageStarts(doc);
    const top = previewPageTop(starts, target);
    if (top === null) return;
    activePage.current = target;
    setPage({ number: target, count: starts.length });
    doc.defaultView.scrollTo(0, top);
  }, []);
  const shown = Math.max(fit, zoom ?? fit);
  const adjust = useCallback(action => setZoom(value => changeZoom(value, fit, action)), [fit]);
  const onKey = useCallback(event => {
    const action = previewKey(event, { expanded, pageCount: page.count });
    if (!action) return;
    event.preventDefault();
    if (action === 'exit') {
      event.stopPropagation();
      exitScreen();
    } else if (action === 'previous') showPage(activePage.current - 1);
    else if (action === 'next') showPage(activePage.current + 1);
    else adjust(action);
  }, [adjust, expanded, exitScreen, page.count, showPage]);

  useEffect(() => {
    const frame = ref.current;
    let activeDoc;
    function trackPage() {
      const doc = frame.contentDocument;
      if (!controls || !doc) return;
      const root = doc.documentElement;
      const starts = pageStarts(doc);
      const top = doc.defaultView.scrollY;
      const limit = root.scrollHeight - root.clientHeight;
      const number = previewPage(starts, top, limit, activePage.current);
      activePage.current = number;
      setPage(previous => {
        return number === previous.number && starts.length === previous.count
          ? previous : { number, count: starts.length };
      });
    }
    function detach() {
      activeDoc?.removeEventListener('keydown', onKey);
      activeDoc?.removeEventListener('scroll', trackPage);
      if (activeDoc?.body) observer.unobserve(activeDoc.body);
    }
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
        // Rejoin Fit if the pane widens past a fixed zoom. A temporary
        // full-screen width should leave the teacher's inline zoom intact.
        if (zoom !== null && zoom <= percent && paper && document.fullscreenElement !== panel.current) {
          setZoom(null);
        }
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
        if (controls && before > 0 && (scrollX || scrollY || activePage.current > 1)) {
          // A short final page can start below the viewport top in Fit.
          // Keep its heading in view when zoom makes the page taller.
          const anchor = activePage.current > 1 ? pageStarts(doc)[activePage.current - 1] : 0;
          frame.contentWindow.scrollTo(scrollX * scale / before, Math.max(anchor ?? 0, scrollY * scale / before));
        }
      }
      if (actualSize) root.style.overflow = 'auto';
      trackPage();
    }
    function focusItem() {
      resize();
      const doc = frame.contentDocument;
      if (controls && doc && doc !== activeDoc) {
        detach();
        activeDoc = doc;
        doc.addEventListener('keydown', onKey);
        doc.addEventListener('scroll', trackPage, { passive: true });
        if (doc.body) observer.observe(doc.body);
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
      detach();
      observer.disconnect();
      frame.removeEventListener('load', focusItem);
    };
  }, [html, focusNumber, actualSize, controls, zoom, onKey]);

  const frame = <iframe key={String(focusNumber) + '-' + actualSize} ref={ref} title={title} srcDoc={html} sandbox="allow-same-origin"
    className="cw-print-preview block w-full bg-white border-0" />;
  if (!controls) return frame;

  return <div ref={panel} className={styles.preview} data-grayscale={gray || undefined}>
    <div role="group" aria-label="Sheet preview controls" className={styles.tools} onKeyDown={onKey}>
      {page.count > 1 ? (
        <div className={styles.pages}>
          <button type="button" aria-label="Previous page" title="Previous page"
            aria-keyshortcuts={expanded ? 'ArrowLeft' : undefined}
            aria-disabled={page.number === 1} onClick={() => showPage(page.number - 1)}><ChevronLeft size={17} aria-hidden /></button>
          <div className={styles.picker}>
            <select aria-label="Go to page" value={page.number} onChange={e => showPage(Number(e.target.value))}>
              {Array.from({ length: page.count }, (_, i) => (
                <option key={i + 1} value={i + 1}>Page {i + 1} of {page.count}</option>
              ))}
            </select>
            <ChevronDown size={14} aria-hidden />
          </div>
          <span className="sr-only" role="status" aria-atomic="true">Page {page.number} of {page.count}</span>
          <button type="button" aria-label="Next page" title="Next page"
            aria-keyshortcuts={expanded ? 'ArrowRight' : undefined}
            aria-disabled={page.number === page.count} onClick={() => showPage(page.number + 1)}><ChevronRight size={17} aria-hidden /></button>
        </div>
      ) : <span className={styles.label}>Preview</span>}
      {canExpand && (
        <button type="button" ref={expandButton} className={styles.expand} onClick={expanded ? exitScreen : enterScreen}
          aria-keyshortcuts={expanded ? 'Escape' : undefined}
          aria-label={expanded ? 'Exit full screen' : 'Full screen'}
          title={expanded ? 'Exit full screen (Esc)' : 'Read this sheet in full screen'}>
          {expanded ? <Minimize2 size={16} aria-hidden /> : <Maximize2 size={16} aria-hidden />}
          <span>{expanded ? 'Exit full screen' : 'Full screen'}</span>
        </button>
      )}
      {expanded && page.count > 1 && <span className={styles.keys}>← → Turn pages</span>}
      <div className={styles.zoom}>
        <button type="button" aria-label="Zoom out" title="Zoom out (−)" aria-keyshortcuts="-"
          aria-disabled={shown <= fit} onClick={() => adjust('out')}><Minus size={16} aria-hidden /></button>
        <div className={styles.picker}>
          <select aria-label="Zoom level" value={shown} onChange={e => adjust(Number(e.target.value))}>
            {zoomOptions(fit).map(size => <option key={size} value={size}>{size}%</option>)}
          </select>
          <ChevronDown size={14} aria-hidden />
        </div>
        <output className="sr-only" aria-label="Preview zoom" aria-live="polite">{shown}%</output>
        <button type="button" aria-label="Zoom in" title="Zoom in (+)" aria-keyshortcuts="Plus"
          aria-disabled={shown >= maxZoom} onClick={() => adjust('in')}><Plus size={16} aria-hidden /></button>
        <button type="button" title="Fit width (0)" aria-keyshortcuts="0"
          aria-pressed={shown === fit} onClick={() => adjust('fit')}>Fit</button>
      </div>
      <button type="button" aria-pressed={gray} title="Check contrast in grayscale for this preview only"
        onClick={() => setGray(value => !value)}><Contrast size={16} aria-hidden /> Grayscale</button>
    </div>
    {screenError && <p role="status" className={styles.note}>{screenError}</p>}
    {gray && <p role="status" className={styles.note}>Preview only. Printing and downloads keep their original colors.</p>}
    {frame}
  </div>;
}
