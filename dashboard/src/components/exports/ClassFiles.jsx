'use client';

import { useEffect, useState } from 'react';
import { Download, ExternalLink, Loader2 } from 'lucide-react';
import { API_BASE, apiFetch, getAuthToken } from '@/lib/api';
import { connectAndReturn, loadGoogleProviders, takeResume } from '@/lib/googleIntegrations';
import { errorText } from './ExportMenu';

const NAMES = { gradebook: 'gradebook', class_list: 'class list' };

/**
 * A class's gradebook or class list as a file: Excel, CSV (gradebook only), or a
 * Google Sheet saved into the teacher's Drive when the server has Drive switched on.
 */
export default function ClassFiles({ classId, className, sheet = 'gradebook', primary = true }) {
  const [busy, setBusy] = useState(null);
  const [message, setMessage] = useState(null);
  const [drive, setDrive] = useState(null);

  useEffect(() => {
    let live = true;
    loadGoogleProviders().then((providers) => { if (live) setDrive(providers.drive || null); });
    return () => { live = false; };
  }, []);

  useEffect(() => {
    const resume = takeResume((r) => r?.type === 'export' && r.kind === 'sheet' && r.class_id === classId && r.sheet === sheet);
    if (resume) saveToSheets();
  }, [classId, sheet]); // eslint-disable-line react-hooks/exhaustive-deps

  const fileBase = `${(className || 'class').replace(/[\\/:*?"<>|]+/g, ' ')} ${NAMES[sheet]}`;

  async function download(format) {
    setBusy(format); setMessage(null);
    try {
      const path = sheet === 'gradebook' ? `gradebook.${format}` : 'class-list.xlsx';
      const res = await fetch(`${API_BASE}/api/v1/class-folders/${classId}/${path}`, { headers: { Authorization: `Bearer ${getAuthToken()}` } });
      if (!res.ok) throw new Error(`The ${NAMES[sheet]} could not be made.`);
      const url = URL.createObjectURL(await res.blob());
      const link = document.createElement('a');
      link.href = url;
      link.download = `${fileBase}.${format}`;
      link.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setMessage({ error: true, text: e.message });
    }
    setBusy(null);
  }

  async function saveToSheets() {
    setBusy('google'); setMessage(null);
    try {
      const r = await apiFetch('/api/v1/google-exports', {
        method: 'POST', body: JSON.stringify({ kind: 'sheet', class_id: classId, sheet }),
      });
      setMessage({ text: 'Saved to Google Sheets.', url: r.url });
    } catch (e) {
      const code = (() => { try { return JSON.parse(String(e.message).replace(/^API \d+: /, ''))?.detail?.code; } catch { return ''; } })();
      if (code === 'disconnected' || code === 'reconnect') {
        try {
          await connectAndReturn('drive', { resume: { type: 'export', kind: 'sheet', class_id: classId, sheet } });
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
  const solid = { background: 'var(--teal)', color: 'white' };
  const plain = { background: 'var(--cream)', color: 'var(--text-dark)', border: '1px solid var(--border)' };
  const spin = <Loader2 className="w-4 h-4 animate-spin" />;
  const icon = <Download className="w-4 h-4" />;

  return (
    <div className="flex flex-col items-end gap-1.5">
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" disabled={!!busy} onClick={() => download('xlsx')} className={main} style={primary ? solid : plain}>
          {busy === 'xlsx' ? spin : icon} {sheet === 'gradebook' ? 'Gradebook (Excel)' : 'Class list (Excel)'}
        </button>
        {sheet === 'gradebook' && (
          <button type="button" disabled={!!busy} onClick={() => download('csv')} className={main} style={plain}>
            {busy === 'csv' ? spin : icon} CSV
          </button>
        )}
        {drive?.enabled && (
          <button type="button" disabled={!!busy} onClick={saveToSheets} className={main} style={plain}>
            {busy === 'google' ? spin : <ExternalLink className="w-4 h-4" />} Save to Google Sheets
          </button>
        )}
      </div>
      {message && (
        <p role="status" className="text-[12.5px]" style={{ color: message.error ? 'var(--red)' : 'var(--text-mid)' }}>
          {message.text}{' '}
          {message.url && <a href={message.url} target="_blank" rel="noopener noreferrer" className="font-bold underline">Open it</a>}
        </p>
      )}
    </div>
  );
}
