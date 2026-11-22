'use client';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import Link from 'next/link';
import {
  AlertTriangle, CheckCircle, FileText, Loader2, Plus, Printer, ScanLine, Trash2, Upload, Users,
} from 'lucide-react';
import { apiFetch, apiUpload } from '@/lib/api';
import { useClassContext } from '@/components/ClassContext';

// Lulia Scan stage 1: print sheets with a scan code, scan the stack on any
// scanner or copier (or photograph the pages), and the stack grades itself.
// The code says which sheet and which student each page is, so nothing is typed.

const CODED_TEMPLATES = ['worksheet', 'quiz_test', 'homework_packet', 'study_guide', 'task_cards', 'exit_ticket'];

const card = {
  background: 'var(--warm-card)',
  border: '1px solid var(--border)',
  borderRadius: 16,
  boxShadow: '0 4px 16px var(--shadow)',
};
const heading = { fontFamily: "'DM Serif Display', serif", color: 'var(--text-dark)' };
const button = (bg) => ({
  background: bg, color: 'white', borderRadius: 12, padding: '9px 14px', fontWeight: 700, fontSize: 13,
  display: 'inline-flex', alignItems: 'center', gap: 6,
});
const ghost = {
  background: 'transparent', color: 'var(--text-mid)', border: '1px solid var(--border)', borderRadius: 12,
  padding: '8px 12px', fontWeight: 700, fontSize: 13, display: 'inline-flex', alignItems: 'center', gap: 6,
};

function message(err) {
  const text = String(err?.message || err || '');
  const m = text.match(/\{.*\}$/s);
  if (m) {
    try {
      const body = JSON.parse(m[0]);
      return body.error || body.detail || text;
    } catch { /* fall through */ }
  }
  return text;
}

function ClassList({ classId, onSaved }) {
  const [rows, setRows] = useState(null);
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (!classId) return;
    setRows(null);
    apiFetch(`/api/v1/classes/${classId}/students`)
      .then((d) => { setRows(d.students.map((s) => ({ class_number: s.class_number, display_name: s.display_name || '' }))); setDirty(false); })
      .catch((e) => setError(message(e)));
  }, [classId]);

  function update(i, patch) {
    setRows((r) => r.map((row, j) => (j === i ? { ...row, ...patch } : row)));
    setDirty(true);
  }
  function addRows(n) {
    setRows((r) => {
      let next = r.reduce((m, x) => Math.max(m, Number(x.class_number) || 0), 0);
      const extra = Array.from({ length: n }, () => ({ class_number: ++next, display_name: '' }));
      return [...r, ...extra].filter((x) => x.class_number <= 99);
    });
    setDirty(true);
  }
  async function save() {
    setSaving(true); setError(null);
    try {
      const students = rows
        .filter((r) => r.class_number !== '' && !Number.isNaN(Number(r.class_number)))
        .map((r) => ({ class_number: Number(r.class_number), display_name: r.display_name.trim() || null }));
      const d = await apiFetch(`/api/v1/classes/${classId}/students`, { method: 'PUT', body: JSON.stringify({ students }) });
      setRows(d.students.map((s) => ({ class_number: s.class_number, display_name: s.display_name || '' })));
      setDirty(false);
      onSaved?.(d.students);
    } catch (e) { setError(message(e)); }
    setSaving(false);
  }

  return (
    <div style={card} className="p-5">
      <div className="flex items-center justify-between mb-1">
        <h2 className="text-[20px] flex items-center gap-2" style={heading}><Users className="w-5 h-5" style={{ color: 'var(--teal)' }} /> Class list</h2>
        <span className="text-xs" style={{ color: 'var(--text-light)' }}>{rows ? `${rows.length} students` : ''}</span>
      </div>
      <p className="text-sm mb-3" style={{ color: 'var(--text-mid)' }}>
        Each student has a class number. Names are optional: a class can run on numbers alone.
      </p>
      {rows === null ? (
        <Loader2 className="w-5 h-5 animate-spin" style={{ color: 'var(--coral)' }} />
      ) : (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 max-h-[320px] overflow-y-auto pr-1">
            {rows.map((r, i) => (
              <div key={i} className="flex items-center gap-2">
                <input
                  aria-label="Class number" type="number" min="0" max="99" value={r.class_number}
                  onChange={(e) => update(i, { class_number: e.target.value })}
                  className="w-16 rounded-xl px-2 py-2 text-sm text-center outline-none"
                  style={{ border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' }}
                />
                <input
                  aria-label="Name (optional)" value={r.display_name} placeholder="Name (optional)" maxLength={80}
                  onChange={(e) => update(i, { display_name: e.target.value })}
                  className="flex-1 min-w-0 rounded-xl px-3 py-2 text-sm outline-none"
                  style={{ border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' }}
                />
                <button aria-label="Remove student" onClick={() => { setRows((x) => x.filter((_, j) => j !== i)); setDirty(true); }} className="p-2" style={{ color: 'var(--text-light)' }}>
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
            ))}
          </div>
          <div className="flex flex-wrap items-center gap-2 mt-3">
            <button style={ghost} onClick={() => addRows(1)}><Plus className="w-4 h-4" /> Add a student</button>
            {rows.length === 0 && <button style={ghost} onClick={() => addRows(25)}>Number 1 to 25</button>}
            <button style={{ ...button('var(--teal)'), opacity: dirty && !saving ? 1 : 0.5 }} disabled={!dirty || saving} onClick={save}>
              {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <CheckCircle className="w-4 h-4" />} Save list
            </button>
          </div>
        </>
      )}
      {error && <p className="text-sm mt-2" style={{ color: 'var(--red)' }}>{error}</p>}
    </div>
  );
}

function PrintCard({ classId, rosterSize, onSheets }) {
  const [items, setItems] = useState(null);
  const [assignmentId, setAssignmentId] = useState('');
  const [duplex, setDuplex] = useState(false);
  const [spares, setSpares] = useState(3);
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    apiFetch('/api/v1/assignments/mine?limit=200')
      .then((d) => {
        const list = (d.items || []).filter((a) => CODED_TEMPLATES.includes(a.output_template_id)
          && (!classId || !a.class_id || a.class_id === classId));
        setItems(list);
        onSheets?.(list);
      })
      .catch((e) => setError(message(e)));
  }, [classId, onSheets]);

  async function open(kind) {
    setBusy(kind); setError(null);
    try {
      const q = new URLSearchParams({ download: 'true' });
      if (kind === 'class') { q.set('class_id', classId); if (duplex) q.set('duplex', 'true'); if (spares > 0) q.set('spares', String(spares)); }
      const d = await apiFetch(`/api/v1/assignments/${assignmentId}/coded-pdf?${q}`);
      window.open(d.pdf_url, '_blank', 'noopener');
    } catch (e) { setError(message(e)); }
    setBusy(null);
  }

  return (
    <div style={card} className="p-5">
      <h2 className="text-[20px] flex items-center gap-2 mb-1" style={heading}><Printer className="w-5 h-5" style={{ color: 'var(--coral)' }} /> 1. Print with scan codes</h2>
      <p className="text-sm mb-3" style={{ color: 'var(--text-mid)' }}>
        Every page gets a small code in the top corner. Print these copies, not the plain ones, or the stack cannot be read.
      </p>
      <select
        aria-label="Sheet to print" value={assignmentId} onChange={(e) => setAssignmentId(e.target.value)}
        className="w-full rounded-xl px-3 py-2 text-sm outline-none mb-3"
        style={{ border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' }}
      >
        <option value="">{items === null ? 'Loading your sheets…' : items.length ? 'Choose a sheet' : 'No sheets yet. Make one on Create.'}</option>
        {(items || []).map((a) => <option key={a.assignment_id} value={a.assignment_id}>{a.title}</option>)}
      </select>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <div className="rounded-xl p-3" style={{ border: '1px solid var(--border)' }}>
          <p className="text-sm font-bold" style={{ color: 'var(--text-dark)' }}>One master to photocopy</p>
          <p className="text-xs mb-2" style={{ color: 'var(--text-mid)' }}>Students fill in the bubbles for their class number.</p>
          <button style={{ ...button('var(--coral)'), opacity: assignmentId ? 1 : 0.5 }} disabled={!assignmentId || !!busy} onClick={() => open('master')}>
            {busy === 'master' ? <Loader2 className="w-4 h-4 animate-spin" /> : <FileText className="w-4 h-4" />} Master copy
          </button>
        </div>
        <div className="rounded-xl p-3" style={{ border: '1px solid var(--border)' }}>
          <p className="text-sm font-bold" style={{ color: 'var(--text-dark)' }}>A copy for each student</p>
          <p className="text-xs mb-2" style={{ color: 'var(--text-mid)' }}>
            {rosterSize ? `${rosterSize} copies, each with its own code. Nothing to fill in.` : 'Save a class list first.'}
          </p>
          <div className="flex flex-wrap items-center gap-3">
            <button style={{ ...button('var(--teal)'), opacity: assignmentId && rosterSize ? 1 : 0.5 }} disabled={!assignmentId || !rosterSize || !!busy} onClick={() => open('class')}>
              {busy === 'class' ? <Loader2 className="w-4 h-4 animate-spin" /> : <Users className="w-4 h-4" />} Class set
            </button>
            <label className="text-xs flex items-center gap-1.5" style={{ color: 'var(--text-mid)' }}>
              <input type="checkbox" checked={duplex} onChange={(e) => setDuplex(e.target.checked)} /> I print on both sides
            </label>
            <label className="text-xs flex items-center gap-1.5" style={{ color: 'var(--text-mid)' }}>
              <input
                aria-label="Spare copies" type="number" min="0" max="20" value={spares}
                onChange={(e) => setSpares(Math.max(0, Math.min(20, parseInt(e.target.value, 10) || 0)))}
                className="w-12 rounded-lg px-1 py-0.5 text-center outline-none" style={{ border: '1px solid var(--border)' }}
              /> spare copies
            </label>
          </div>
          <p className="text-xs mt-2" style={{ color: 'var(--text-light)' }}>
            Spares have no name: the student fills in their class number. Give a spare to a student who lost theirs, never another student&apos;s named copy.
          </p>
        </div>
      </div>
      {error && <p className="text-sm mt-3" style={{ color: 'var(--red)' }}>{error}</p>}
    </div>
  );
}

function Results({ batch, roster, onAssigned }) {
  const s = batch.summary || {};
  const copies = batch.copies || [];
  const review = copies.filter((c) => c.status === 'needs_review');
  const total = batch.roster_size || copies.length;
  const [saving, setSaving] = useState(null);

  async function assign(submissionId, studentId) {
    if (!studentId) return;
    setSaving(submissionId);
    try {
      await apiFetch(`/api/v1/submissions/${submissionId}/student`, { method: 'PUT', body: JSON.stringify({ student_id: studentId }) });
      onAssigned();
    } catch { /* the row stays as it was */ }
    setSaving(null);
  }

  if (batch.status === 'failed') {
    return <p className="text-sm" style={{ color: 'var(--red)' }}>This stack could not be read: {s.error || 'unknown error'}. Nothing was graded.</p>;
  }
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-3">
        {[
          [`${copies.length} of ${total}`, 'papers read', 'var(--sage)'],
          [String(review.length), 'need your review', review.length ? 'var(--mustard)' : 'var(--sage)'],
          [String((batch.missing || []).length), 'not in the stack', (batch.missing || []).length ? 'var(--coral)' : 'var(--sage)'],
          [String((batch.problems || []).length), 'pages not matched', (batch.problems || []).length ? 'var(--coral)' : 'var(--sage)'],
        ].map(([n, label, color]) => (
          <div key={label} className="rounded-xl px-4 py-3" style={{ border: '1px solid var(--border)', background: 'white', minWidth: 130 }}>
            <div className="text-[22px] font-bold" style={{ color }}>{n}</div>
            <div className="text-xs" style={{ color: 'var(--text-mid)' }}>{label}</div>
          </div>
        ))}
      </div>

      {s.replaced > 0 && (
        <p className="text-sm" style={{ color: 'var(--text-mid)' }}>
          {s.replaced === 1 ? '1 paper was' : `${s.replaced} papers were`} scanned before. The new scan took the place of the earlier one.
        </p>
      )}
      {s.duplicate_files > 0 && (
        <p className="text-sm" style={{ color: 'var(--text-mid)' }}>
          {s.duplicate_files === 1 ? '1 file was' : `${s.duplicate_files} files were`} sent twice and read once.
        </p>
      )}
      {batch.rescanned_later > 0 && (
        <p className="text-sm" style={{ color: 'var(--text-mid)' }}>
          {batch.rescanned_later === 1 ? '1 paper from this stack was' : `${batch.rescanned_later} papers from this stack were`} scanned again later. The later scan holds the grade.
        </p>
      )}
      {(batch.missing || []).length > 0 && (
        <p className="text-sm" style={{ color: 'var(--text-mid)' }}>
          <b style={{ color: 'var(--text-dark)' }}>Not in the stack:</b> {batch.missing.map((m) => m.label).join(', ')}
        </p>
      )}
      {(batch.problems || []).length > 0 && (
        <div className="rounded-xl p-3" style={{ background: 'var(--amber-bg)' }}>
          {batch.problems.map((p) => (
            <p key={p.seq} className="text-sm" style={{ color: 'var(--text-dark)' }}>
              <AlertTriangle className="w-3.5 h-3.5 inline mr-1" style={{ color: 'var(--amber)' }} />
              Page {p.seq} of the stack: {p.note || p.status}
            </p>
          ))}
        </div>
      )}

      <div className="space-y-2">
        {copies.map((c) => (
          <div key={c.submission_id} className="rounded-xl p-3 flex flex-wrap items-center gap-3" style={{ border: '1px solid var(--border)', background: 'white' }}>
            <div className="flex-1 min-w-[180px]">
              <div className="text-sm font-bold" style={{ color: 'var(--text-dark)' }}>{c.student_name || 'Unknown student'}</div>
              <div className="text-xs" style={{ color: 'var(--text-light)' }}>{c.assignment_title}</div>
              {c.note && <div className="text-xs mt-1" style={{ color: 'var(--amber)' }}>{c.note}</div>}
            </div>
            {!c.student_id && roster.length > 0 && (
              <select
                aria-label="Whose paper is this?" defaultValue="" disabled={saving === c.submission_id}
                onChange={(e) => assign(c.submission_id, e.target.value)}
                className="rounded-xl px-2 py-1.5 text-xs outline-none" style={{ border: '1px solid var(--border)', color: 'var(--text-dark)' }}
              >
                <option value="">Whose paper is this?</option>
                {roster.map((st) => <option key={st.student_id} value={st.student_id}>{st.display_name ? `${st.display_name} (#${st.class_number})` : `Student ${st.class_number}`}</option>)}
              </select>
            )}
            <div className="text-sm font-bold" style={{ color: c.status === 'needs_review' ? 'var(--amber)' : 'var(--green-text)' }}>
              {c.percentage === null ? '–' : `${c.percentage}%`} <span className="font-normal" style={{ color: 'var(--text-light)' }}>({c.earned}/{c.possible})</span>
            </div>
            <span className="text-xs font-bold rounded-full px-2.5 py-1" style={c.status === 'needs_review'
              ? { background: 'var(--amber-bg)', color: 'var(--amber)' } : { background: 'var(--green-bg)', color: 'var(--green-text)' }}>
              {c.status === 'needs_review' ? 'Needs review' : 'Graded'}
            </span>
          </div>
        ))}
      </div>
      <Link href="/grades?filter=review" className="text-sm font-bold" style={{ color: 'var(--coral)' }}>Open Grades to review &rsaquo;</Link>
    </div>
  );
}

// One scan goes straight to storage through a signed address, so a large PDF
// never passes through the API. If storage cannot be reached from this browser,
// the same file is sent through the API instead; the unused slot is dropped
// when the batch is completed.
async function sendScan(batchId, file) {
  try {
    const slot = await apiFetch(`/api/v1/scan-batches/${batchId}/uploads`, {
      method: 'POST',
      body: JSON.stringify({ filename: file.name, content_type: file.type || 'application/octet-stream' }),
    });
    const put = await fetch(slot.upload_url, { method: 'PUT', headers: slot.upload_headers || {}, body: file });
    if (!put.ok) throw new Error(`Upload ${put.status}`);
  } catch {
    const form = new FormData();
    form.append('file', file);
    await apiUpload(`/api/v1/scan-batches/${batchId}/files`, form);
  }
}

export default function ScanPage() {
  const { activeClassId, activeClass } = useClassContext();
  const [roster, setRoster] = useState([]);
  const [batch, setBatch] = useState(null);
  const [phase, setPhase] = useState('idle'); // idle | uploading | reading | done
  const [progress, setProgress] = useState('');
  const [error, setError] = useState(null);
  const [sheets, setSheets] = useState([]);
  const [stackSheet, setStackSheet] = useState('');
  const fileRef = useRef(null);
  const timer = useRef(null);

  useEffect(() => {
    if (!activeClassId) return;
    apiFetch(`/api/v1/classes/${activeClassId}/students`).then((d) => setRoster(d.students)).catch(() => setRoster([]));
  }, [activeClassId]);

  const refresh = useCallback(async (batchId) => {
    const d = await apiFetch(`/api/v1/scan-batches/${batchId}`);
    setBatch(d);
    return d;
  }, []);

  useEffect(() => () => clearTimeout(timer.current), []);

  const poll = useCallback((batchId) => {
    timer.current = setTimeout(async () => {
      try {
        const d = await refresh(batchId);
        if (d.status === 'done' || d.status === 'failed') { setPhase('done'); return; }
      } catch { /* a missed poll is retried */ }
      poll(batchId);
    }, 2000);
  }, [refresh]);

  async function handleFiles(files) {
    if (!files.length) return;
    setError(null); setBatch(null); setPhase('uploading');
    try {
      const made = await apiFetch('/api/v1/scan-batches', { method: 'POST', body: JSON.stringify({ ...(activeClassId ? { class_id: activeClassId } : {}), ...(stackSheet ? { assignment_id: stackSheet } : {}) }) });
      const ordered = [...files].sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true }));
      for (let i = 0; i < ordered.length; i++) {
        setProgress(`Sending ${i + 1} of ${ordered.length}`);
        await sendScan(made.batch_id, ordered[i]);
      }
      await apiFetch(`/api/v1/scan-batches/${made.batch_id}/complete`, { method: 'POST' });
      setPhase('reading');
      poll(made.batch_id);
    } catch (e) { setError(message(e)); setPhase('idle'); }
    if (fileRef.current) fileRef.current.value = '';
  }

  const busy = phase === 'uploading' || phase === 'reading';
  const subtitle = useMemo(() => (activeClass ? `${activeClass.name}` : 'Choose a class to match class numbers to students'), [activeClass]);

  return (
    <div className="space-y-6 max-w-[1100px] mx-auto">
      <div>
        <h1 className="text-[28px] flex items-center gap-2" style={heading}><ScanLine className="w-6 h-6" style={{ color: 'var(--coral)' }} /> Scan a stack</h1>
        <p className="text-sm mt-1" style={{ color: 'var(--text-mid)' }}>
          Print sheets with a scan code, scan the whole pile, and every paper is graded and filed under its student. {subtitle}.
        </p>
      </div>

      {activeClassId && <ClassList classId={activeClassId} onSaved={setRoster} />}
      <PrintCard classId={activeClassId} rosterSize={roster.length} onSheets={setSheets} />

      <div style={card} className="p-5">
        <h2 className="text-[20px] flex items-center gap-2 mb-1" style={heading}><Upload className="w-5 h-5" style={{ color: 'var(--sage)' }} /> 2. Scan the stack</h2>
        <p className="text-sm mb-3" style={{ color: 'var(--text-mid)' }}>
          Use the school copier&apos;s &ldquo;scan to PDF&rdquo; on both sides, any scanner, or photos of each page. Pages can be in any order and upside down.
        </p>
        <label className="text-sm block mb-3" style={{ color: 'var(--text-mid)' }}>
          What is in this stack?
          <select
            aria-label="Sheet in this stack" value={stackSheet} onChange={(e) => setStackSheet(e.target.value)} disabled={busy}
            className="w-full rounded-xl px-3 py-2 text-sm outline-none mt-1"
            style={{ border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' }}
          >
            <option value="">Any of my sheets (the codes decide)</option>
            {sheets.map((a) => <option key={a.assignment_id} value={a.assignment_id}>Only: {a.title}</option>)}
          </select>
          {stackSheet && <span className="text-xs block mt-1" style={{ color: 'var(--text-light)' }}>A page from any other sheet will be held and not graded.</span>}
        </label>
        <input type="file" ref={fileRef} accept="image/*,.pdf" multiple className="hidden" onChange={(e) => handleFiles(Array.from(e.target.files || []))} />
        <button
          onClick={() => !busy && fileRef.current?.click()} disabled={busy}
          className="w-full rounded-2xl p-8 text-center transition-colors"
          style={{ border: '2px dashed var(--coral-light)', background: 'white', cursor: busy ? 'default' : 'pointer' }}
        >
          {busy ? (
            <span className="flex flex-col items-center">
              <Loader2 className="w-8 h-8 animate-spin mb-3" style={{ color: 'var(--coral)' }} />
              <span className="text-sm font-bold" style={{ color: 'var(--text-dark)' }}>{phase === 'uploading' ? progress : 'Reading and grading the stack…'}</span>
              {phase === 'reading' && <span className="text-xs mt-1" style={{ color: 'var(--text-light)' }}>About 10 seconds a paper. You can leave this page; results are saved under Grades.</span>}
            </span>
          ) : (
            <span className="flex flex-col items-center">
              <Upload className="w-8 h-8 mb-3" style={{ color: 'var(--coral)' }} />
              <span className="text-sm font-bold" style={{ color: 'var(--text-dark)' }}>Choose the scanned PDF or the page photos</span>
              <span className="text-xs mt-1" style={{ color: 'var(--text-light)' }}>PDF, JPEG or PNG</span>
            </span>
          )}
        </button>
        {error && <p className="text-sm mt-3" style={{ color: 'var(--red)' }}>{error}</p>}
      </div>

      {batch && phase === 'done' && (
        <div style={card} className="p-5">
          <h2 className="text-[20px] mb-3" style={heading}>3. Results</h2>
          <Results batch={batch} roster={roster} onAssigned={() => refresh(batch.batch_id)} />
        </div>
      )}
    </div>
  );
}
