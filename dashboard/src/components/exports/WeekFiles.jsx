'use client';

import { useEffect, useRef, useState } from 'react';
import { ChevronDown, ExternalLink, FileDown, Loader2, X } from 'lucide-react';
import { API_BASE, apiFetch, getAuthToken } from '@/lib/api';
import { connectAndReturn, loadGoogleProviders, takeResume } from '@/lib/googleIntegrations';
import { googleResult, needsGooglePermission } from '@/lib/googleChoices.mjs';
import { errorText } from './ExportMenu';
import { plainError } from '@/lib/plainError.mjs';

/**
 * Save the week (Phase 90): the week at a glance as a spreadsheet, or the week's lesson
 * plans as a document. Google Sheets and Google Docs when the server has Google Drive
 * switched on, and always the Excel and Word files they are converted from.
 */
export default function WeekFiles({ planId, fileBase = 'week', disabled = false, className = '', style }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(null);
  const [result, setResult] = useState(null);
  const [drive, setDrive] = useState(null);
  const ref = useRef(null);

  useEffect(() => {
    let live = true;
    loadGoogleProviders().then((providers) => { if (live) setDrive(providers.drive || null); });
    return () => { live = false; };
  }, []);

  useEffect(() => {
    if (!planId) return;
    const resume = takeResume((r) => r?.type === 'week_export' && r.plan_id === planId);
    if (resume) saveToGoogle(resume.kind);
  }, [planId]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!open) return undefined;
    const away = (event) => { if (ref.current && !ref.current.contains(event.target)) setOpen(false); };
    document.addEventListener('mousedown', away);
    return () => document.removeEventListener('mousedown', away);
  }, [open]);

  async function saveToGoogle(kind) {
    setOpen(false); setBusy(kind); setResult(null);
    try {
      const r = await apiFetch('/api/v1/google-exports', {
        method: 'POST',
        body: JSON.stringify({ kind, plan_id: planId }),
      });
      setResult(googleResult(kind, r));
    } catch (e) {
      if (needsGooglePermission(e)) {
        try {
          await connectAndReturn('drive', { resume: { type: 'week_export', kind, plan_id: planId } });
          return;
        } catch (inner) {
          setResult({ error: true, message: errorText(inner, 'Google could not be reached. Try again.') });
        }
      } else {
        setResult({ error: true, message: errorText(e) });
      }
    } finally {
      setBusy(null);
    }
  }

  async function download(format) {
    setOpen(false); setBusy(format); setResult(null);
    try {
      const res = await fetch(`${API_BASE}/api/v1/next-week/${planId}/week.${format}`, {
        headers: { Authorization: `Bearer ${getAuthToken()}` },
      });
      if (!res.ok) throw new Error('The file could not be made. Try again.');
      const url = URL.createObjectURL(await res.blob());
      const link = document.createElement('a');
      link.href = url;
      link.download = `${fileBase.replace(/[\\/:*?"<>|]+/g, ' ')} - ${format === 'xlsx' ? 'week' : 'lesson plans'}.${format}`;
      link.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setResult({ error: true, message: plainError(e, "Lulia couldn't make that file. Try again in a moment.") });
    } finally {
      setBusy(null);
    }
  }

  const google = drive?.enabled;
  const items = [
    google && { key: 'sheet', label: 'Google Sheets: the week at a glance', run: () => saveToGoogle('sheet') },
    google && { key: 'doc', label: 'Google Docs: the lesson plans', run: () => saveToGoogle('doc') },
    { key: 'xlsx', label: 'Excel file: the week at a glance', run: () => download('xlsx') },
    { key: 'docx', label: 'Word file: the lesson plans', run: () => download('docx') },
  ].filter(Boolean);

  return (
    <div ref={ref} className="relative">
      <button type="button" disabled={disabled || !planId || !!busy} onClick={() => setOpen((o) => !o)}
        className={className} style={style} aria-haspopup="menu" aria-expanded={open}>
        {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <FileDown className="w-4 h-4" />}
        {busy ? 'Getting it ready…' : 'Save the week'}
        <ChevronDown className="w-3.5 h-3.5" />
      </button>
      {open && (
        <div role="menu" className="absolute right-0 z-50 mt-1 min-w-[270px] overflow-hidden rounded-xl"
          style={{ background: 'var(--warm-card, #fff)', border: '1px solid var(--border, #E7E5E4)', boxShadow: '0 8px 24px rgba(60,40,20,0.15)' }}>
          {items.map((item) => (
            <button key={item.key} type="button" role="menuitem" onClick={item.run}
              className="block w-full px-4 py-2.5 text-left text-[13px]"
              style={{ color: 'var(--text-dark, #1C1917)', background: 'transparent', border: 'none' }}
              onMouseEnter={(e) => { e.currentTarget.style.background = 'var(--cream, #FFF7ED)'; }}
              onMouseLeave={(e) => { e.currentTarget.style.background = 'transparent'; }}>
              {item.label}
            </button>
          ))}
        </div>
      )}
      {result && (
        <div role="status" className="absolute right-0 z-40 mt-1 w-[290px] rounded-xl p-3 text-[12px]"
          style={{ background: result.error ? 'var(--amber-bg, #FEF3C7)' : 'var(--warm-card, #fff)', color: result.error ? 'var(--amber, #B45309)' : 'var(--text-dark, #1C1917)', border: '1px solid var(--border, #E7E5E4)', boxShadow: '0 8px 24px rgba(60,40,20,0.12)' }}>
          <button type="button" aria-label="Close" onClick={() => setResult(null)} className="float-right ml-2" style={{ background: 'transparent', border: 'none' }}>
            <X className="w-3.5 h-3.5" />
          </button>
          <p>{result.message}</p>
          {result.url && (
            <a href={result.url} target="_blank" rel="noopener noreferrer" className="mt-1.5 inline-flex items-center gap-1 font-bold underline">
              {result.link} <ExternalLink className="w-3 h-3" />
            </a>
          )}
        </div>
      )}
    </div>
  );
}
