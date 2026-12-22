'use client';

import { useEffect, useRef, useState } from 'react';
import { FileDown, X } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { plainError } from '@/lib/plainError.mjs';

export default function CompactHomework({ assignmentId, className, disabled, onSaved }) {
  const dialog = useRef(null);
  const [preview, setPreview] = useState(null);
  const [stage, setStage] = useState('');
  const [error, setError] = useState('');
  const [zoom, setZoom] = useState(false);
  const generation = useRef(0);

  const sheet = useRef(null);
  const [scale, setScale] = useState(1);
  useEffect(() => {
    if (!preview || !sheet.current) return;
    const observer = new ResizeObserver(([entry]) => setScale(Math.min(1, entry.contentRect.width / 816)));
    observer.observe(sheet.current);
    return () => observer.disconnect();
  }, [preview]);

  async function request(review) {
    const turn = ++generation.current;
    setError('');
    setStage(review ? 'saving' : 'checking');
    if (!review) {
      setPreview(null);
      setZoom(false);
      dialog.current.showModal();
    }
    try {
      const result = await apiFetch('/api/v1/assignments/' + assignmentId + '/compact-homework', {
        method: 'POST', body: JSON.stringify(review ? { review } : {}),
      });
      if (turn !== generation.current || !dialog.current?.open) return;
      if (review) {
        dialog.current.close();
        onSaved(result);
      } else setPreview(result);
    } catch (e) {
      if (turn !== generation.current) return;
      setError(plainError(e, 'Could not check this version. Reopen the preview to try again.'));
    } finally {
      if (turn === generation.current) setStage('');
    }
  }

  return <>
    <button type="button" disabled={disabled || !!stage} className={className} onClick={() => request()}>
      <FileDown className="w-4 h-4" aria-hidden="true" /> Try one page
    </button>
    <dialog aria-labelledby="compact-title" ref={dialog}
      onCancel={e => { if (stage === 'saving') e.preventDefault(); }}
      onClose={() => { generation.current++; setStage(''); setPreview(null); }}
      className="m-auto w-[min(96vw,880px)] max-h-[94dvh] rounded-2xl p-0 bg-white text-[#173e35] shadow-xl backdrop:bg-black/55">
      <div className="flex flex-col max-h-[93dvh]">
        <header className="flex gap-3 items-start justify-between px-5 py-4">
          <div>
            <h2 id="compact-title" className="font-bold text-lg">One-page homework</h2>
            <p className="text-sm">Check the writing space. Saving creates a separate copy with the same questions and key.</p>
          </div>
          <button type="button" className="p-2 rounded-lg hover:bg-stone-100" disabled={stage === 'saving'}
            aria-label="Close preview" onClick={() => dialog.current.close()}><X size={19} /></button>
        </header>
        {stage === 'checking' && <p className="px-5 py-8 bg-[#faf7ec]" role="status">Checking the student page and answer key for print…</p>}
        {error && <p role="alert" className="px-5 py-3 bg-orange-50 text-orange-950">{error}</p>}
        {preview && <div className="overflow-auto min-h-0 bg-[#eeeee6] p-2 sm:p-4" tabIndex={0}
          style={{ containerType: 'inline-size' }} aria-label="Scrollable student page" role="region">
          <div ref={sheet} className="mx-auto bg-white shadow-sm overflow-hidden" style={{
            width: zoom ? 816 : 'min(100%,816px)', aspectRatio: '8.5/11',
          }}>
            <iframe title="One-page student preview" sandbox="" srcDoc={preview.student_html}
              className="origin-top-left pointer-events-none border-0" tabIndex={-1}
              style={{width: 816, maxWidth: 'none', height: 1056,
                transform: zoom ? undefined : 'scale(' + scale + ')'}} />
          </div>
        </div>}
        <footer className="flex flex-wrap gap-3 items-center justify-end px-5 py-4 text-sm font-semibold">
          {preview && <button type="button" className="underline mr-auto" onClick={() => setZoom(!zoom)}>
            {zoom ? 'Fit to width' : 'Full size'}
          </button>}
          <button type="button" disabled={stage === 'saving'} onClick={() => dialog.current.close()}>Keep original</button>
          {preview && !error && <button type="button" disabled={!!stage} onClick={() => request(preview.review)}
            className="px-4 py-3 bg-[#174b3c] hover:bg-[#10372c] rounded-lg text-white disabled:opacity-50">
            {stage === 'saving' ? 'Saving…' : 'Save a copy'}
          </button>}
        </footer>
      </div>
    </dialog>
  </>;
}
