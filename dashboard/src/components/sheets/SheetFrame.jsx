'use client';

import { useEffect, useRef } from 'react';

// The stored sheet is a fixed-width print document. Fit its printed pages only
// in this screen preview, keeping the document used for printing and scans intact.
export default function SheetFrame({ title, html, focusNumber, actualSize = false }) {
  const ref = useRef(null);
  useEffect(() => {
    const frame = ref.current;
    function fit() {
      const doc = frame.contentDocument;
      const available = doc?.documentElement?.clientWidth;
      if (!available) return;
      const pages = Array.from(doc.querySelectorAll('.page'));
      const paper = Math.max(0, ...pages.map(page => page.offsetWidth));
      if (!paper) return;
      if (!doc.querySelector('style[data-lulia-preview]')) {
        const style = doc.createElement('style');
        style.dataset.luliaPreview = '';
        style.textContent = '@media screen {body {zoom: var(--lulia-preview-scale, 1)}}';
        doc.head.appendChild(style);
      }
      doc.documentElement.style.setProperty('--lulia-preview-scale', actualSize ? '1' : String(Math.min(1, available / paper)));
      if (actualSize) doc.documentElement.style.overflow = 'auto';
    }
    function focusItem() {
      fit();
      if (!focusNumber) return;
      const doc = frame.contentDocument;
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
    const observer = new ResizeObserver(fit);
    observer.observe(frame);
    focusItem();
    return () => {
      observer.disconnect();
      frame.removeEventListener('load', focusItem);
    };
  }, [html, focusNumber, actualSize]);

  return <iframe key={String(focusNumber) + '-' + actualSize} ref={ref} title={title} srcDoc={html} sandbox="allow-same-origin"
    className="cw-print-preview block w-full bg-white border-0" />;
}
