'use client';
import { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { useRouter } from 'next/navigation';
import { Loader2, X } from 'lucide-react';
import { API_BASE, getAuthToken } from '@/lib/api';
import { useClassContext } from '@/components/ClassContext';
import PrintDialog from '@/components/PrintDialog';
import { problemText, useLulia } from './LuliaContext';
import { plainError } from '@/lib/plainError.mjs';

const BASE = 'min-h-[44px] rounded-xl font-bold text-[13.5px] inline-flex items-center justify-center gap-1.5 disabled:opacity-60';

export function Primary({ className = '', ...props }) {
  return <button type="button" className={`action-primary ${BASE} px-4 ${className}`} {...props} />;
}

export function Quiet({ className = '', ...props }) {
  return (
    <button
      type="button"
      className={`${BASE} px-3.5 ${className}`}
      style={{ background: 'var(--warm-card)', color: 'var(--text-mid)', border: '1px solid var(--border)' }}
      {...props}
    />
  );
}

function DraftPreview({ assignmentId, title, onClose }) {
  const [html, setHtml] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    let live = true;
    fetch(`${API_BASE}/api/v1/assignments/${assignmentId}/preview`, { headers: { Authorization: `Bearer ${getAuthToken()}` } })
      .then((r) => { if (!r.ok) throw new Error('The preview could not be opened.'); return r.text(); })
      .then((text) => { if (live) setHtml(text); })
      .catch((e) => { if (live) setError(plainError(e, 'The preview could not be opened.')); });
    function onKey(e) { if (e.key === 'Escape') onClose(); }
    window.addEventListener('keydown', onKey);
    return () => { live = false; window.removeEventListener('keydown', onKey); };
  }, [assignmentId, onClose]);

  return createPortal(
    <div className="fixed inset-0 z-[120] flex items-center justify-center p-4" style={{ background: 'rgba(61,43,31,0.45)' }} onClick={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label={`Preview of ${title || 'this draft'}`}
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-[860px] h-[88vh] rounded-2xl overflow-hidden flex flex-col"
        style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}
      >
        <header className="flex items-center gap-3 px-4 py-2.5" style={{ borderBottom: '1px solid var(--border)' }}>
          <h2 className="flex-1 min-w-0 truncate font-serif text-[18px]" style={{ color: 'var(--text-dark)' }}>{title || 'Draft'}</h2>
          <button type="button" aria-label="Close preview" onClick={onClose} className="w-11 h-11 flex items-center justify-center" style={{ color: 'var(--text-mid)' }}>
            <X className="w-5 h-5" />
          </button>
        </header>
        {error && <p className="p-4 text-[13.5px]" style={{ color: 'var(--red)' }}>{error}</p>}
        {!error && html === null && <div className="flex-1 flex items-center justify-center"><Loader2 className="w-5 h-5 animate-spin" style={{ color: 'var(--coral)' }} /></div>}
        {html !== null && <iframe title="Draft preview" sandbox="" srcDoc={html} className="flex-1 w-full bg-white" />}
      </div>
    </div>,
    document.body,
  );
}

/** One thing Lulia noticed, with the next step one tap away. Nothing happens without that tap. */
export default function ItemCard({ item, compact = false }) {
  const router = useRouter();
  const lulia = useLulia();
  const { classes, activeClassId, setActiveClassId } = useClassContext();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [printing, setPrinting] = useState(null);
  const [previewing, setPreviewing] = useState(false);
  const printed = useRef(false);

  const { action, draft } = item;
  const className = classes.find((c) => c.class_id === item.class_id)?.name || 'this class';
  const draftUsable = draft && ['generating', 'complete', 'prepared'].includes(draft.status);
  const draftReady = draft && ['complete', 'prepared'].includes(draft.status);

  async function attempt(work) {
    setBusy(true); setError(null);
    try {
      await work();
    } catch (e) {
      setError(problemText(e));
    }
    setBusy(false);
  }

  function primary() {
    if (action.type === 'copy_class_list') attempt(() => lulia.copyClassList(action.class_id));
    else if (action.type === 'link') {
      // With no class open the list is every class's: the link opens in the item's own class.
      if (item.class_id !== activeClassId && classes.some((c) => c.class_id === item.class_id)) setActiveClassId(item.class_id);
      router.push(action.href);
    }
    else if (action.type === 'print') setPrinting({ id: action.assignment_id, title: action.sheet_title, finish: false });
    else attempt(() => lulia.run(item.item_id));
  }

  function closePrint() {
    const finish = printing?.finish && printed.current;
    printed.current = false;
    setPrinting(null);
    if (finish) attempt(() => lulia.done(item.item_id));
    else lulia.refresh();
  }

  const showPrimary = action.label && !draftUsable;
  const label = draft?.status === 'failed' ? 'Try again' : action.label;

  return (
    <section aria-label={item.title} className={`rounded-2xl ${compact ? 'p-3' : 'px-5 py-4'}`} style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
      <div className={`flex flex-wrap gap-3 ${compact ? '' : 'items-center'}`}>
        <div className="flex-1 min-w-[min(100%,220px)] break-words">
          <p className="text-[12.5px] font-extrabold" style={{ color: 'var(--text-mid)' }}>{item.title}</p>
          <p className={`${compact ? 'text-[13.5px]' : 'text-[15px]'} font-semibold leading-snug`} style={{ color: 'var(--text-dark)' }}>{item.body}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {showPrimary && (
            <Primary disabled={busy} onClick={primary}>
              {busy && <Loader2 className="w-4 h-4 animate-spin" />}{label}
            </Primary>
          )}
          <Quiet disabled={busy} onClick={() => attempt(() => lulia.later(item.item_id))}>Not now</Quiet>
        </div>
      </div>

      {draft?.status === 'generating' && (
        <p role="status" className="mt-3 flex items-center gap-2 text-[13.5px] font-semibold" style={{ color: 'var(--text-mid)' }}>
          <Loader2 className="w-4 h-4 animate-spin" style={{ color: 'var(--coral)' }} /> Making it. This takes about a minute.
        </p>
      )}
      {draft?.status === 'failed' && (
        <p role="alert" className="mt-3 text-[13.5px] font-semibold" style={{ color: 'var(--red)' }}>That sheet could not be made.</p>
      )}
      {draftReady && (
        <div className="mt-3 pt-3 flex flex-wrap items-center gap-3" style={{ borderTop: '1px solid var(--border)' }}>
          <div className="flex-1 min-w-[min(100%,220px)] break-words">
            <p className="text-[14px] font-extrabold" style={{ color: 'var(--text-dark)' }}>{draft.title || 'Your draft'}</p>
            <p className="text-[12.5px]" style={{ color: draft.status === 'prepared' ? '#92400E' : 'var(--text-mid)' }}>
              {draft.status === 'prepared' ? 'Lulia prepared this draft. It does not count until you keep it.' : 'Ready when you are.'}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Primary disabled={busy} onClick={() => setPrinting({ id: draft.assignment_id, title: draft.title, finish: true })}>
              Print for {className}
            </Primary>
            <Quiet onClick={() => setPreviewing(true)}>Look at it</Quiet>
            {draft.status === 'prepared' && <Quiet disabled={busy} onClick={() => attempt(() => lulia.keep(draft.assignment_id))}>Keep it</Quiet>}
            <Quiet disabled={busy} onClick={() => attempt(() => lulia.discard(item.item_id))}>Discard</Quiet>
          </div>
        </div>
      )}
      {error && <p role="alert" className="mt-2 text-[13px]" style={{ color: 'var(--red)' }}>{error}</p>}

      {printing && (
        <PrintDialog
          assignmentId={printing.id}
          title={printing.title}
          defaultClassId={item.class_id}
          onPrinted={() => { printed.current = true; }}
          onClose={closePrint}
        />
      )}
      {previewing && <DraftPreview assignmentId={draft.assignment_id} title={draft.title} onClose={() => setPreviewing(false)} />}
    </section>
  );
}
