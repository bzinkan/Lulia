'use client';
// Send Lulia this file's headings: for a report file that read wrong. The server works the heading row out from the
// file and it is shown here before anything is kept. A name on the class list, an email, a number, a date and any
// words code cannot tell from a name are already replaced, and nothing under the heading row is copied.
import { useState } from 'react';
import { Loader2 } from 'lucide-react';
import { apiRequest } from '@/lib/api';
import { WRONG, headingPreview } from '@/lib/scoreFile.mjs';

const chip = 'inline-block px-2 py-0.5 rounded-md text-[11.5px] mr-1 mb-1';

export default function SendHeadings({ classId, file, site, refused, problem }) {
  const [report, setReport] = useState(null);
  const [wrong, setWrong] = useState(refused ? 'refused' : 'column');
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState(null);

  async function ask(send) {
    setBusy(true); setError(null);
    try {
      const form = new FormData();
      form.append('file', file);
      form.append('send', send ? 'true' : 'false');
      if (send) {
        form.append('wrong', wrong);
        if (site?.trim()) form.append('site', site.trim().slice(0, 60));
      }
      const res = await apiRequest(`/api/v1/gradebook/classes/${classId}/score-file/headings`, { method: 'POST', body: form });
      if (!res.ok) throw new Error(`API ${res.status}: ${await res.text()}`);
      const next = await res.json();
      setReport(next);
      setSent(Boolean(next.sent));
    } catch (e) { setError(problem(e)); }
    setBusy(false);
  }

  if (!file) return null;
  if (sent) {
    return (
      <p role="status" className="mt-3 p-2.5 rounded-lg text-[12.5px]" style={{ background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--text-dark)' }}>
        Sent. Only the headings were kept. They go to the person who builds Lulia, to teach Lulia this kind of file.
      </p>
    );
  }
  if (!report) {
    return (
      <p className="mt-3 text-[12.5px]" style={{ color: 'var(--text-mid)' }}>
        {refused ? 'Should Lulia be able to read this file?' : 'Did Lulia read this file wrong?'}{' '}
        <button type="button" disabled={busy} onClick={() => ask(false)} className="font-extrabold underline underline-offset-2" style={{ color: 'var(--coral)' }}>
          Send Lulia this file&apos;s headings
        </button>
        {busy && <Loader2 className="inline w-3.5 h-3.5 ml-1 animate-spin" />}
        {error && <span className="block mt-1" style={{ color: '#B91C1C' }}>{error}</span>}
      </p>
    );
  }
  const tables = headingPreview(report);
  const hidden = tables.reduce((sum, table) => sum + table.hidden, 0);
  return (
    <div className="mt-3 rounded-xl p-3" style={{ background: 'var(--cream)', border: '1px solid var(--border)' }}>
      <p className="text-[13px] font-extrabold" style={{ color: 'var(--text-dark)' }}>This is all that will be sent</p>
      <p className="text-[12.5px] mb-2" style={{ color: 'var(--text-mid)' }}>
        The heading row of your file and what Lulia took each column for. No student&apos;s name and no score is in it.
      </p>
      {tables.map((table, index) => (
        <div key={index} className="mb-1.5">
          {tables.length > 1 && <p className="text-[11.5px] font-bold" style={{ color: 'var(--text-light)' }}>Sheet {index + 1}</p>}
          {table.cells.map((text, position) => (
            <span key={position} className={chip} style={{ background: 'white', border: '1px solid var(--border)', color: /^\(/.test(text) ? 'var(--text-light)' : 'var(--text-dark)' }}>{text}</span>
          ))}
          {!table.sure && (
            <p className="text-[11.5px]" style={{ color: 'var(--text-mid)' }}>
              Lulia could not find the heading row here, so only words it already knows are shown.
            </p>
          )}
        </div>
      ))}
      {hidden > 0 && (
        <p className="text-[11.5px] mb-2" style={{ color: 'var(--text-mid)' }}>
          {hidden} {hidden === 1 ? 'heading is' : 'headings are'} hidden: a name, an email, a number, a date, or words Lulia could not tell from a name.
        </p>
      )}
      <label className="flex flex-wrap items-center gap-2 text-[12.5px] mb-2" style={{ color: 'var(--text-dark)' }}>
        What went wrong?
        <select value={wrong} onChange={(e) => setWrong(e.target.value)} className="px-2 py-1 rounded-lg text-[12.5px] bg-white" style={{ border: '1px solid var(--border)' }}>
          {WRONG.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
      </label>
      <div className="flex items-center gap-2">
        <button type="button" disabled={busy} onClick={() => ask(true)} className="action-primary px-3 py-1.5 rounded-lg text-[12.5px] font-extrabold inline-flex items-center gap-1.5 disabled:opacity-60">
          {busy && <Loader2 className="w-3.5 h-3.5 animate-spin" />} Send these headings
        </button>
        <button type="button" disabled={busy} onClick={() => { setReport(null); setError(null); }} className="px-3 py-1.5 rounded-lg text-[12.5px] font-semibold"
          style={{ color: 'var(--text-mid)', border: '1px solid var(--border)', background: 'var(--warm-card)' }}>Don&apos;t send</button>
      </div>
      {error && <p className="text-[12.5px] mt-2" style={{ color: '#B91C1C' }}>{error}</p>}
    </div>
  );
}
