'use client';

import ExportIcon from '@/components/exports/ExportIcon';
import { useEffect, useState } from 'react';
import { Download, Loader2 } from 'lucide-react';
import { API_BASE, apiFetch, getAuthToken } from '@/lib/api';
import GoogleIcon from '@/components/GoogleIcon';
import { connectAndReturn, loadGoogleProviders, takeResume } from '@/lib/googleIntegrations';
import { errorText } from './ExportMenu';
import { plainError } from '@/lib/plainError.mjs';

const NAMES = { gradebook: 'gradebook', class_list: 'class list', missing: 'missing work' };
const LABELS = { gradebook: 'Gradebook (Excel)', class_list: 'Class list (Excel)', missing: 'Missing work (Excel)' };

/**
 * A class's gradebook, class list or missing-work list as a file: Excel, CSV (gradebook
 * only), or a Google Sheet saved into the teacher's Drive when the server has Drive
 * switched on. The missing-work list is for ``termId``, the term the gradebook shows.
 */
export default function ClassFiles({ classId, className, sheet = 'gradebook', primary = true, termId = null, termName = null }) {
  const [busy, setBusy] = useState(null);
  const [message, setMessage] = useState(null);
  const [drive, setDrive] = useState(null);

  useEffect(() => {
    let live = true;
    loadGoogleProviders().then((providers) => { if (live) setDrive(providers.drive || null); });
    return () => { live = false; };
  }, []);

  useEffect(() => {
    const resume = takeResume((r) => r?.type === 'export' && r.kind === 'sheet' && r.class_id === classId && r.sheet === sheet
      && (sheet !== 'missing' || (r.term_id ?? null) === termId));
    if (resume) saveToSheets();
  }, [classId, sheet, termId]); // eslint-disable-line react-hooks/exhaustive-deps

  const term = sheet === 'missing' && termName ? ` - ${termName}` : '';
  const fileBase = `${(className || 'class')} ${NAMES[sheet]}${term}`.replace(/[\\/:*?"<>|]+/g, ' ');

  async function download(format) {
    setBusy(format); setMessage(null);
    try {
      const path = sheet === 'missing'
        ? `gradebook/classes/${classId}/missing.xlsx${termId ? `?term_id=${encodeURIComponent(termId)}` : ''}`
        : `class-folders/${classId}/${sheet === 'gradebook' ? `gradebook.${format}` : 'class-list.xlsx'}`;
      const res = await fetch(`${API_BASE}/api/v1/${path}`, { headers: { Authorization: `Bearer ${getAuthToken()}` } });
      if (!res.ok) throw new Error(`The ${NAMES[sheet]} could not be made.`);
      const url = URL.createObjectURL(await res.blob());
      const link = document.createElement('a');
      link.href = url;
      link.download = `${fileBase}.${format}`;
      link.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setMessage({ error: true, text: plainError(e, "Lulia couldn't make that file. Try again in a moment.") });
    }
    setBusy(null);
  }

  async function saveToSheets() {
    setBusy('google'); setMessage(null);
    try {
      const r = await apiFetch('/api/v1/google-exports', {
        method: 'POST', body: JSON.stringify({ kind: 'sheet', class_id: classId, sheet, ...(sheet === 'missing' ? { term_id: termId } : {}) }),
      });
      setMessage({ text: 'Saved to Google Sheets.', url: r.url });
    } catch (e) {
      const code = (() => { try { return JSON.parse(String(e.message).replace(/^API \d+: /, ''))?.detail?.code; } catch { return ''; } })();
      if (code === 'disconnected' || code === 'reconnect') {
        try {
          await connectAndReturn('drive', { resume: { type: 'export', kind: 'sheet', class_id: classId, sheet, term_id: termId } });
          return;
        } catch (inner) {
          setMessage({ error: true, text: errorText(inner, 'Google could not be reached. Try again.') });
        }
      } else {
        setMessage({ error: true, text: errorText(e) });
      }
    }
    setBusy(null);
  }

  const main = 'flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-[13px] font-bold disabled:opacity-60';
  const spin = <Loader2 className="w-4 h-4 animate-spin" />;

  return (
    <div className="flex flex-col items-end gap-1.5">
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" disabled={!!busy} onClick={() => download('xlsx')} className={`${main} ${primary ? 'action-primary' : 'action-secondary'}`}>
          {busy === 'xlsx' ? spin : <ExportIcon product="xlsx" onColor={primary} />} {LABELS[sheet]}
        </button>
        {sheet === 'gradebook' && (
          <button type="button" disabled={!!busy} onClick={() => download('csv')} className={`${main} action-secondary`}>
            {busy === 'csv' ? spin : <Download className="w-4 h-4" />} CSV
          </button>
        )}
        {drive?.enabled && (
          <button type="button" disabled={!!busy} onClick={saveToSheets} className={`${main} action-secondary`}>
            {busy === 'google' ? spin : <GoogleIcon product="sheets" size={18} />} Save to Google Sheets
          </button>
        )}
      </div>
      {message && (
        <p role="status" className="text-[12.5px]" style={{ color: message.error ? 'var(--red)' : 'var(--text-mid)' }}>
          {message.text}{' '}
          {message.url && <a href={message.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 align-middle font-bold underline">
            <GoogleIcon product="sheets" size={16} /> Open it
          </a>}
        </p>
      )}
    </div>
  );
}
