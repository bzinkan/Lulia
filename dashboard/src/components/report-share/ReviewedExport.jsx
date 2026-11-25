'use client';

import { useState } from 'react';
import { reviewedText } from './reviewDrafts.mjs';

const button = 'rounded-xl border border-[var(--border)] px-3 py-2 text-sm font-semibold disabled:opacity-50';

export default function ReviewedExport({ mode, rows, live }) {
  const [message, setMessage] = useState('');
  const output = reviewedText(mode, rows);

  async function copy() {
    try {
      await navigator.clipboard.writeText(output);
      setMessage('Reviewed drafts copied.');
    } catch {
      setMessage('Clipboard access is unavailable. Select and copy the preview below.');
    }
  }

  function print() {
    const popup = window.open('about:blank', '_blank', 'popup');
    if (!popup) {
      setMessage('Allow the print window to open and try again.');
      return;
    }
    popup.opener = null;
    popup.document.title = mode === 'growth' ? 'Draft growth plans' : 'Draft grades';
    const body = popup.document.createElement('pre');
    body.style.cssText = 'white-space:pre-wrap;overflow-wrap:anywhere;font:12pt/1.45 system-ui;margin:1.5rem;';
    body.textContent = output;
    popup.document.body.append(body);
    popup.addEventListener('afterprint', () => popup.close(), { once: true });
    popup.focus();
    popup.print();
  }

  return (
    <section className="space-y-2 border-t border-[var(--border)] pt-3" aria-label="Reviewed draft export">
      <h4 className="font-semibold">Reviewed drafts</h4>
      <p className="text-xs text-[var(--text-mid)]">Review each entry you want to take with you. Your operating system may sync the clipboard across devices. Printing uses the printer or PDF destination you choose.</p>
      {output && <pre aria-label="Export preview" className="max-h-52 select-text overflow-auto whitespace-pre-wrap rounded-xl bg-[var(--warm-bg)] p-3 font-sans text-sm">{output}</pre>}
      <div className="flex flex-wrap gap-2">
        <button type="button" className={button} disabled={live || !output} onClick={copy}>Copy reviewed</button>
        <button type="button" className={button} disabled={live || !output} onClick={print}>Print reviewed</button>
      </div>
      {message && <p role="status" className="text-xs">{message}</p>}
    </section>
  );
}
