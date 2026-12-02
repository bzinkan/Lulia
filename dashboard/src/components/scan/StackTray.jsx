'use client';
import { useCallback, useEffect, useRef, useState } from 'react';
import { AlertTriangle, CheckCircle, FileText, Lightbulb, Loader2, Trash2, Upload } from 'lucide-react';
import { apiFetch, apiUpload } from '@/lib/api';
import { SIDES, canGrade, fileLine, headline, pagesWords, papersToGrade, scanTip } from '@/lib/scanCheck.mjs';

// The stack on its way to being graded (Phase 130). Scans are added one after another, as many as it
// takes (a one-sided scanner gives a PDF a side), and each time Lulia says whose papers are here and
// what is missing. Nothing is graded until Grade is pressed.

const TONE = {
  good: { background: 'rgba(107,160,138,0.12)', border: '1px solid rgba(107,160,138,0.4)', color: 'var(--green-text)', Icon: CheckCircle },
  wait: { background: 'var(--amber-bg)', border: '1px solid rgba(217,119,6,0.3)', color: 'var(--amber)', Icon: AlertTriangle },
  bad: { background: 'var(--red-bg)', border: '1px solid rgba(239,68,68,0.3)', color: 'var(--red)', Icon: AlertTriangle },
};
const button = 'inline-flex items-center justify-center gap-1.5 rounded-xl px-3.5 py-[9px] text-[13px] font-bold';

// One scan goes straight to storage through a signed address, so a large PDF
// never passes through the API. If storage cannot be reached from this browser,
// the same file is sent through the API instead, and the unused place is given back.
async function sendScan(batchId, file) {
  let slot = null;
  try {
    slot = await apiFetch(`/api/v1/scan-batches/${batchId}/uploads`, {
      method: 'POST',
      body: JSON.stringify({ filename: file.name, content_type: file.type || 'application/octet-stream' }),
    });
    const put = await fetch(slot.upload_url, { method: 'PUT', headers: slot.upload_headers || {}, body: file });
    if (!put.ok) throw new Error(`Upload ${put.status}`);
  } catch {
    const form = new FormData();
    form.append('file', file);
    await apiUpload(`/api/v1/scan-batches/${batchId}/files`, form);
    if (slot) await apiFetch(`/api/v1/scan-batches/${batchId}/files/${slot.file_id}`, { method: 'DELETE' }).catch(() => {});
  }
}

function Lines({ title, items, limit = 6 }) {
  const [all, setAll] = useState(false);
  if (!items.length) return null;
  const shown = all ? items : items.slice(0, limit);
  return (
    <div className="text-[13px]" style={{ color: 'var(--text-mid)' }}>
      <p className="font-bold" style={{ color: 'var(--text-dark)' }}>{title}</p>
      <ul className="mt-0.5 space-y-0.5">{shown.map((text, i) => <li key={`${i}-${text}`}>{text}</li>)}</ul>
      {items.length > limit && !all && (
        <button type="button" className="font-bold mt-0.5" style={{ color: 'var(--coral)' }} onClick={() => setAll(true)}>Show all {items.length}</button>
      )}
    </div>
  );
}

function Sides({ sides, onChoose, busy }) {
  const [how, setHow] = useState(sides.chosen || sides.offers[0]);
  return (
    <div className="rounded-xl p-3" style={{ background: 'white', border: '1px solid var(--border)' }}>
      <p className="text-sm font-bold" style={{ color: 'var(--text-dark)' }}>How did the second side come out?</p>
      <div role="radiogroup" aria-label="How did the second side come out?" className="grid sm:grid-cols-2 gap-2 my-2">
        {sides.offers.map((key) => (
          <button
            key={key} type="button" role="radio" aria-checked={how === key} onClick={() => setHow(key)}
            className="text-left rounded-xl px-3 py-2"
            style={{ border: `1.5px solid ${how === key ? 'var(--teal)' : 'var(--border)'}`, background: how === key ? 'rgba(78,140,150,0.08)' : 'white' }}
          >
            <span className="block text-[13px] font-bold" style={{ color: 'var(--text-dark)' }}>{SIDES[key][0]}</span>
            <span className="block text-[12px]" style={{ color: 'var(--text-mid)' }}>{SIDES[key][1]}</span>
          </button>
        ))}
      </div>
      <button type="button" className={`action-primary ${button}`} disabled={busy} onClick={() => onChoose(how)}>Put the sides together</button>
    </div>
  );
}

function Report({ check, only, setOnly, onSides, busy }) {
  const line = headline(check);
  const tone = TONE[line.tone];
  const problems = (line.tone === 'bad' && check.problems?.length === 1 ? [] : check.problems || [])
    .filter((p) => !(p.status === 'needs_pairing' && check.sides?.waiting));      // the question above says it
  const wholeSide = check.sheets?.some((s) => s.missing_from_all.length) && check.incomplete.length === check.papers;
  return (
    <div className="space-y-3">
      <div className="rounded-xl p-3 flex gap-2.5" style={{ background: tone.background, border: tone.border }} role="status">
        <tone.Icon className="w-5 h-5 shrink-0 mt-0.5" style={{ color: tone.color }} />
        <div>
          <p className="text-[15px] font-bold" style={{ color: 'var(--text-dark)' }}>{line.title}</p>
          {line.detail && <p className="text-[13px]" style={{ color: 'var(--text-mid)' }}>{line.detail}</p>}
        </div>
      </div>

      {check.sides?.waiting > 0 && <Sides sides={check.sides} onChoose={onSides} busy={busy} />}

      {scanTip(check) && (
        <p className="text-[13px] rounded-xl px-3 py-2 flex gap-2" style={{ background: 'var(--cream)', color: 'var(--text-mid)' }}>
          <Lightbulb className="w-4 h-4 shrink-0 mt-0.5" style={{ color: 'var(--mustard)' }} />
          <span>{scanTip(check)}</span>
        </p>
      )}

      {check.sheets?.length > 0 && (
        <div className="space-y-1">
          {check.sheets.map((s) => (
            <p key={s.assignment_id} className="text-[13px]" style={{ color: 'var(--text-mid)' }}>
              <b style={{ color: 'var(--text-dark)' }}>{s.title}</b>
              {s.classes.length ? ` · ${s.classes.join(', ')}` : ''} · {s.papers} {s.papers === 1 ? 'paper' : 'papers'}
            </p>
          ))}
        </div>
      )}
      {check.sheets?.length > 1 && (
        <label className="block text-[13px]" style={{ color: 'var(--text-mid)' }}>
          This stack has {check.sheets.length} different sheets. Grade
          <select
            aria-label="Which sheets to grade" value={only} onChange={(e) => setOnly(e.target.value)}
            className="ml-2 rounded-xl px-2 py-1.5 text-[13px] outline-none max-w-full" style={{ border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' }}
          >
            <option value="">all of them</option>
            {check.sheets.map((s) => <option key={s.assignment_id} value={s.assignment_id}>only {s.title}</option>)}
          </select>
        </label>
      )}

      <Lines title="Missing a page" items={wholeSide ? [] : (check.incomplete || []).map((p) => `${p.label}: ${pagesWords(p.missing)}`)} />
      <Lines title="Look at these after grading" items={(check.look_at || []).map((p) => `${p.label}: ${p.notes.join(' ')}`)} />
      {(check.absent || []).map((a) => (
        <p key={`${a.assignment_id}-${a.class}`} className="text-[13px]" style={{ color: 'var(--text-mid)' }}>
          <b style={{ color: 'var(--text-dark)' }}>Not in this stack{a.class ? ` (${a.class})` : ''}:</b> {a.students.join(', ')}
        </p>
      ))}
      {problems.length > 0 && (
        <div className="rounded-xl p-3 space-y-1.5" style={{ background: 'var(--amber-bg)' }}>
          {problems.map((p) => (
            <p key={`${p.status}-${p.note}`} className="text-[13px]" style={{ color: 'var(--text-dark)' }}>
              <AlertTriangle className="w-3.5 h-3.5 inline mr-1" style={{ color: 'var(--amber)' }} />
              <b>{p.count} {p.count === 1 ? 'page' : 'pages'}:</b> {p.note}{p.where ? <span style={{ color: 'var(--text-mid)' }}> ({p.where})</span> : null}
            </p>
          ))}
        </div>
      )}
    </div>
  );
}

export default function StackTray({ batch, onBatch, onGrading, startOver, errorText }) {
  const [sending, setSending] = useState('');           // what is being uploaded, '' when nothing is
  const [error, setError] = useState(null);
  const [over, setOver] = useState(false);
  const [only, setOnly] = useState('');
  const [starting, setStarting] = useState(false);
  const input = useRef(null);
  const timer = useRef(null);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; clearTimeout(timer.current); };
  }, []);

  const refresh = useCallback(async (batchId) => {
    const d = await apiFetch(`/api/v1/scan-batches/${batchId}`);
    if (mounted.current) onBatch(d);
    return d;
  }, [onBatch]);

  // Ask for a check, then look until it is done. A file that arrived as the last check ended is checked too.
  const check = useCallback(async (batchId, body, tries = 0) => {
    await apiFetch(`/api/v1/scan-batches/${batchId}/check`, { method: 'POST', body: JSON.stringify(body || {}) });
    const look = async () => {
      let d = null;
      try { d = await refresh(batchId); } catch { /* a missed look is tried again */ }
      if (!mounted.current) return;
      if (d && d.status !== 'checking') {
        if (d.status === 'open' && tries < 2 && (d.file_list || []).some((f) => !f.read)) check(batchId, null, tries + 1).catch(() => {});
        return;
      }
      clearTimeout(timer.current);
      timer.current = setTimeout(look, 1200);
    };
    await look();
  }, [refresh]);

  // Opened again from its address before it was graded: carry on where it was.
  const resumed = useRef(false);
  useEffect(() => {
    if (resumed.current || !batch) return;
    resumed.current = true;
    if (batch.status === 'checking' || (batch.files > 0 && !batch.checked)) check(batch.batch_id).catch((e) => setError(errorText(e)));
  }, [batch, check, errorText]);

  async function add(files) {
    const chosen = files.filter((f) => f.type === 'application/pdf' || f.type.startsWith('image/') || /\.(pdf|jpe?g|png)$/i.test(f.name));
    if (!chosen.length) {
      if (files.length) setError('Add a PDF, or pictures of the pages (JPEG or PNG).');
      return;
    }
    setError(null);
    resumed.current = true;
    let id = batch?.batch_id;
    try {
      setSending('Getting ready');
      if (!id) id = (await apiFetch('/api/v1/scan-batches', { method: 'POST', body: JSON.stringify({}) })).batch_id;
      const ordered = [...chosen].sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true }));
      for (let i = 0; i < ordered.length; i += 1) {
        setSending(ordered.length > 1 ? `Sending ${i + 1} of ${ordered.length}` : `Sending ${ordered[i].name}`);
        await sendScan(id, ordered[i]);
      }
      setSending('');
      await check(id);
    } catch (e) {
      setError(errorText(e));
      setSending('');
      if (id) refresh(id).catch(() => {});
    }
    if (input.current) input.current.value = '';
  }

  async function remove(fileId) {
    setError(null);
    try {
      await apiFetch(`/api/v1/scan-batches/${batch.batch_id}/files/${fileId}`, { method: 'DELETE' });
      const d = await refresh(batch.batch_id);
      if (d.files) await check(batch.batch_id);
    } catch (e) { setError(errorText(e)); }
  }

  async function grade() {
    setStarting(true); setError(null);
    try {
      await apiFetch(`/api/v1/scan-batches/${batch.batch_id}/complete`, { method: 'POST', body: JSON.stringify(only ? { assignment_id: only } : {}) });
      onGrading(batch.batch_id);
    } catch (e) { setError(errorText(e)); setStarting(false); }
  }

  const files = batch?.file_list || [];
  const report = batch?.checked;
  const infos = Object.fromEntries((report?.files || []).map((f) => [f.file_id, f]));
  const reading = batch?.status === 'checking' || !!sending;
  const count = report ? papersToGrade(report, only) : 0;
  const line = report ? headline(report) : null;
  const all = line?.tone === 'good';

  return (
    <div className="space-y-3">
      <input ref={input} type="file" accept="image/*,.pdf" multiple className="hidden" onChange={(e) => add(Array.from(e.target.files || []))} />
      <button
        type="button" onClick={() => !sending && input.current?.click()} disabled={!!sending}
        onDragOver={(e) => { e.preventDefault(); setOver(true); }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); if (!sending) add(Array.from(e.dataTransfer.files || [])); }}
        className={`w-full rounded-2xl text-center transition-colors ${files.length ? 'p-4' : 'p-8'}`}
        style={{ border: `2px dashed ${over ? 'var(--coral)' : 'var(--coral-light)'}`, background: over ? 'var(--cream)' : 'white' }}
      >
        <span className="flex flex-col items-center">
          {sending ? <Loader2 className="w-7 h-7 animate-spin mb-2" style={{ color: 'var(--coral)' }} /> : <Upload className="w-7 h-7 mb-2" style={{ color: 'var(--coral)' }} />}
          <span className="text-sm font-bold" style={{ color: 'var(--text-dark)' }}>
            {sending || (files.length ? 'Add another scan' : 'Drop your scans here, or click to choose')}
          </span>
          <span className="text-xs mt-1" style={{ color: 'var(--text-light)' }}>
            {files.length ? 'The other side, or more pages. Nothing is graded until you press Grade.' : 'PDF, JPEG or PNG. Add as many files as you need; nothing is graded until you press Grade.'}
          </span>
        </span>
      </button>

      {files.length > 0 && (
        <ul className="rounded-xl overflow-hidden" style={{ border: '1px solid var(--border)', background: 'white' }}>
          {files.map((f, i) => (
            <li key={f.file_id} className="flex items-center gap-2.5 px-3 py-2" style={i ? { borderTop: '1px solid var(--border)' } : undefined}>
              <FileText className="w-4 h-4 shrink-0" style={{ color: 'var(--coral)' }} />
              <span className="flex-1 min-w-0">
                <span className="block text-[13.5px] font-semibold truncate" style={{ color: 'var(--text-dark)' }}>{f.filename || `Scan ${i + 1}`}</span>
                <span className="block text-[12px]" style={{ color: 'var(--text-light)' }}>
                  {infos[f.file_id] ? fileLine(infos[f.file_id]) : reading ? 'Reading the codes…' : 'Not read yet'}
                </span>
              </span>
              <button type="button" aria-label={`Remove ${f.filename || `scan ${i + 1}`}`} disabled={reading || starting} onClick={() => remove(f.file_id)} className="p-1.5 rounded-lg disabled:opacity-40" style={{ color: 'var(--text-light)' }}>
                <Trash2 className="w-4 h-4" />
              </button>
            </li>
          ))}
        </ul>
      )}

      {batch?.status === 'checking' && !sending && (
        <p className="text-[13px] flex items-center gap-2" style={{ color: 'var(--text-mid)' }}><Loader2 className="w-4 h-4 animate-spin" /> Reading the codes. No AI is used, and nothing is graded yet.</p>
      )}
      {report && !reading && files.length > 0 && (
        <Report check={report} only={only} setOnly={setOnly} busy={reading} onSides={(sides) => check(batch.batch_id, { sides }).catch((e) => setError(errorText(e)))} />
      )}
      {error && <p className="text-sm" style={{ color: 'var(--red)' }} role="alert">{error}</p>}

      {files.length > 0 && (
        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button" className={`${all ? 'action-primary' : 'action-secondary'} ${button}`}
            disabled={reading || starting || !canGrade(report, only)} onClick={grade}
          >
            {starting ? <Loader2 className="w-4 h-4 animate-spin" /> : <CheckCircle className="w-4 h-4" />}
            {all ? `Grade ${count} ${count === 1 ? 'paper' : 'papers'}` : `Grade what is here${count ? ` (${count})` : ''}`}
          </button>
          {!reading && !starting && (
            <button type="button" className="text-[13px] font-bold" style={{ color: 'var(--text-mid)' }} onClick={startOver}>Start over</button>
          )}
        </div>
      )}
    </div>
  );
}
