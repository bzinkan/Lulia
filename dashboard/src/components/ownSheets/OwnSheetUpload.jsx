'use client';
// Bring your own worksheet (Phase 103): upload a blank copy and its key if there is one, check what
// Lulia read, then print it for the class with codes, like any Lulia sheet.
import { useState } from 'react';
import { createPortal } from 'react-dom';
import Link from 'next/link';
import { Loader2, Printer, Upload, X } from 'lucide-react';
import { apiUpload } from '@/lib/api';
import { problem } from '@/lib/ownSheets.mjs';
import PrintDialog from '@/components/PrintDialog';
import OwnSheetEditor from './OwnSheetEditor';

const ACCEPT = '.pdf,image/jpeg,image/png,image/webp';

export default function OwnSheetUpload({ classId, onClose, onDone }) {
  const [files, setFiles] = useState([]);
  const [keyFiles, setKeyFiles] = useState([]);
  const [title, setTitle] = useState('');
  const [reading, setReading] = useState(false);
  const [error, setError] = useState(null);
  const [sheet, setSheet] = useState(null);
  const [printing, setPrinting] = useState(false);

  async function read() {
    if (!files.length) { setError('Choose the worksheet: a PDF, or a photo of each page.'); return; }
    setReading(true); setError(null);
    const fd = new FormData();
    files.forEach((f) => fd.append('files', f));
    keyFiles.forEach((f) => fd.append('key_files', f));
    if (classId) fd.append('class_id', classId);
    if (title.trim()) fd.append('title', title.trim());
    try {
      setSheet(await apiUpload('/api/v1/own-sheets', fd));
      onDone?.();
    } catch (e) { setError(problem(e, 'Lulia could not read this worksheet. Try again, or try a clearer copy.')); }
    setReading(false);
  }

  const close = () => { if (!reading) onClose(); };
  if (typeof document === 'undefined') return null;
  // Drawn on the page itself: inside a class page a fixed box is held to the middle column and slides under Lulia's sidebar.
  return createPortal(
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-[70]" onClick={close}>
      <div className="rounded-card w-full max-w-5xl mx-4 max-h-[92vh] overflow-y-auto p-5"
        style={{ background: 'var(--warm-card)', boxShadow: '0 8px 32px rgba(60,40,20,0.2)' }}
        onClick={(e) => e.stopPropagation()} role="dialog" aria-modal="true" aria-label="Bring your own worksheet">
        <div className="flex items-start justify-between gap-3 mb-3">
          <div>
            <h3 className="font-serif text-[21px] leading-tight" style={{ color: 'var(--text-dark)' }}>
              {sheet ? 'Check the key and the name box' : 'Bring your own worksheet'}
            </h3>
            <p className="text-[12.5px] mt-0.5" style={{ color: 'var(--text-mid)' }}>
              {sheet ? 'Then print it for the class. It keeps its own look, with Lulia’s code added so a scanned stack grades itself.'
                : 'A worksheet Lulia did not make: upload a blank copy, and Lulia reads the questions and writes the key.'}
            </p>
          </div>
          <button type="button" onClick={close} aria-label="Close" style={{ color: 'var(--text-light)' }}><X className="w-5 h-5" /></button>
        </div>

        {!sheet ? (
          <div className="grid gap-3 max-w-xl">
            <label className="block text-[13px] font-bold" style={{ color: 'var(--text-dark)' }}>
              The worksheet, blank
              <span className="block text-[11.5px] font-normal" style={{ color: 'var(--text-light)' }}>A PDF, or a photo of each page in order. Not a student&rsquo;s copy. Up to 10 pages.</span>
              <input type="file" accept={ACCEPT} multiple onChange={(e) => setFiles([...e.target.files])} className="mt-1 text-[12.5px]" aria-label="Worksheet pages" />
            </label>
            <label className="block text-[13px] font-bold" style={{ color: 'var(--text-dark)' }}>
              Its answer key <span className="font-normal" style={{ color: 'var(--text-light)' }}>(optional)</span>
              <span className="block text-[11.5px] font-normal" style={{ color: 'var(--text-light)' }}>Without one, Lulia works out the answers and you check them.</span>
              <input type="file" accept={ACCEPT} multiple onChange={(e) => setKeyFiles([...e.target.files])} className="mt-1 text-[12.5px]" aria-label="Answer key pages" />
            </label>
            <label className="block text-[13px] font-bold" style={{ color: 'var(--text-dark)' }}>
              Title <span className="font-normal" style={{ color: 'var(--text-light)' }}>(optional)</span>
              <input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} placeholder="Lulia reads it from the sheet"
                className="mt-1 w-full px-3 py-2 rounded-xl text-[13px] outline-none" style={{ border: '1px solid var(--border)', background: 'white' }} />
            </label>
            {error && <p className="text-[12.5px]" style={{ color: 'var(--red)' }}>{error}</p>}
            <div className="flex items-center gap-3">
              <button type="button" disabled={reading} onClick={read} className="action-primary px-4 py-2 rounded-xl text-[13px] font-extrabold inline-flex items-center gap-1.5">
                {reading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Upload className="w-4 h-4" />}
                {reading ? 'Reading the sheet…' : 'Read the sheet'}
              </button>
              {reading && <span className="text-[12px]" style={{ color: 'var(--text-mid)' }}>Lulia is reading it and writing the key. Usually under a minute.</span>}
            </div>
            <p className="text-[11.5px] rounded-[10px] px-3 py-2" style={{ background: 'var(--cream)', color: 'var(--text-mid)' }}>
              Your worksheet stays private to you. It is never shared with other teachers.
            </p>
          </div>
        ) : (
          <>
            <OwnSheetEditor sheet={sheet} onSaved={setSheet} />
            <div className="flex flex-wrap items-center gap-2 mt-4 pt-4" style={{ borderTop: '1px solid var(--border)' }}>
              <button type="button" disabled={!sheet.ready} onClick={() => setPrinting(true)}
                className="action-primary px-4 py-2 rounded-xl text-[13px] font-extrabold inline-flex items-center gap-1.5">
                <Printer className="w-4 h-4" /> Print for a class
              </button>
              {!sheet.ready && <span className="text-[12px]" style={{ color: '#B7791F' }}>{sheet.reason}</span>}
              <Link href={`/assignments/${sheet.assignment_id}`} className="ml-auto text-[13px] font-bold" style={{ color: 'var(--coral)' }}>Open the sheet &rsaquo;</Link>
            </div>
          </>
        )}
        {printing && sheet && (
          <PrintDialog assignmentId={sheet.assignment_id} title={sheet.title} defaultClassId={classId}
            onClose={() => setPrinting(false)} onPrinted={() => onDone?.()} />
        )}
      </div>
    </div>,
    document.body,
  );
}
