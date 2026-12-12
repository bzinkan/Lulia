'use client';
// The window a standard or an HMH lesson opens in.
import { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import Link from 'next/link';
import { ChevronRight, X } from 'lucide-react';
import { useCloseGuard } from '@/components/CloseGuard';

/** `unsaved`: the window holds a choice not saved yet, so closing asks first. */
export default function PanelShell({ titleId, onClose, unsaved = false, what = '', children }) {
  const box = useRef(null);
  const { requestClose, guard } = useCloseGuard(unsaved, onClose, { what });
  const close = useRef(requestClose);
  close.current = requestClose;
  const [ready, setReady] = useState(false);      // drawn on the page itself, over the phone's header and Lulia's button
  useEffect(() => { setReady(true); }, []);
  useEffect(() => {
    if (!ready) return undefined;
    const before = document.activeElement;
    box.current?.focus();
    const key = (e) => { if (e.key === 'Escape') close.current(); };
    window.addEventListener('keydown', key);
    return () => { window.removeEventListener('keydown', key); before?.focus?.(); };
  }, [ready]);
  if (!ready) return null;
  return createPortal(
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-[110] p-4" onClick={requestClose}>
      <div ref={box} role="dialog" aria-modal="true" aria-labelledby={titleId} tabIndex={-1} onClick={(e) => e.stopPropagation()}
        className="fn-curriculum-dialog relative rounded-card p-6 w-full max-w-xl max-h-[92vh] overflow-y-auto outline-none"
        style={{ background: 'var(--warm-card)', boxShadow: '0 8px 32px rgba(60,40,20,0.2)' }}>
        <button type="button" onClick={requestClose} aria-label="Close" className="absolute right-4 top-4 rounded-lg p-1" style={{ color: 'var(--text-mid)' }}>
          <X className="w-5 h-5" aria-hidden="true" />
        </button>
        {children}
        {guard}
      </div>
    </div>,
    document.body,
  );
}

/** The sheets already made, newest first. */
export function MadeSheets({ sheets, count, label }) {
  return (
    <div className="mb-5">
      <div className="text-[12px] font-semibold mb-2" style={{ color: 'var(--text-mid)' }}>{label}</div>
      {sheets.length ? (
        <div className="space-y-2">
          {sheets.map((sheet) => (
            <Link key={sheet.assignment_id} href={`/assignments/${sheet.assignment_id}`} className="flex items-center gap-2 rounded-xl px-3 py-2"
              style={{ background: 'white', border: '1px solid var(--border)' }}>
              <span className="flex-1 min-w-0">
                <span className="block text-[13px] font-bold truncate" style={{ color: 'var(--text-dark)' }}>{sheet.title}</span>
                <span className="block text-[11px]" style={{ color: 'var(--text-light)' }}>{[sheet.template_label, shortDate(sheet.created_at)].filter(Boolean).join(' · ')}</span>
              </span>
              <ChevronRight className="w-4 h-4 flex-shrink-0" aria-hidden="true" style={{ color: 'var(--text-light)' }} />
            </Link>
          ))}
          {count > sheets.length && <p className="text-[12px]" style={{ color: 'var(--text-light)' }}>And {count - sheets.length} more</p>}
        </div>
      ) : <p className="text-[13px]" style={{ color: 'var(--text-light)' }}>Nothing made yet.</p>}
    </div>
  );
}

export function shortDate(value) {
  if (!value) return '';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? '' : date.toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
}
