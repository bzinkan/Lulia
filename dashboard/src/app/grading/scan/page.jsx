'use client';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import Link from 'next/link';
import {
  AlertTriangle, CheckCircle, FileText, Loader2, Plus, Printer, ScanLine, Trash2, Upload, Users,
} from 'lucide-react';
import { apiFetch, apiUpload } from '@/lib/api';
import { useClassContext } from '@/components/ClassContext';
import PrintDialog from '@/components/PrintDialog';

// Lulia Scan stage 1: print sheets with a scan code, scan the stack on any
// scanner or copier (or photograph the pages), and the stack grades itself.
// The code says which sheet, class and student each page is, so nothing is typed
// and the class open in the app has no say in where a paper lands.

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

const toRow = (s) => ({ class_number: s.class_number, display_name: s.display_name || '', saved_name: s.display_name || '', who: null });
// A different name on a number that already had one: is it the same child or a new one?
const nameChanged = (r) => !!r.saved_name && !!r.display_name.trim() && r.display_name.trim() !== r.saved_name;

function ClassList({ classId, onSaved }) {
  const [rows, setRows] = useState(null);
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (!classId) return;
    setRows(null);
    apiFetch(`/api/v1/classes/${classId}/students`)
      .then((d) => { setRows(d.students.map(toRow)); setDirty(false); })
      .catch((e) => setError(message(e)));
  }, [classId]);

  function update(i, patch) {
    setRows((r) => r.map((row, j) => (j === i ? { ...row, ...patch } : row)));
    setDirty(true);
  }
  function addRows(n) {
    setRows((r) => {
      let next = r.reduce((m, x) => Math.max(m, Number(x.class_number) || 0), 0);
      const extra = Array.from({ length: n }, () => ({ class_number: ++next, display_name: '', saved_name: '', who: null }));
      return [...r, ...extra].filter((x) => x.class_number <= 99);
    });
    setDirty(true);
  }
  async function save() {
    setSaving(true); setError(null);
    try {
      const students = rows
        .filter((r) => r.class_number !== '' && !Number.isNaN(Number(r.class_number)))
        .map((r) => ({
          class_number: Number(r.class_number),
          display_name: r.display_name.trim() || null,
          new_student: nameChanged(r) && r.who === 'new',
        }));
      const d = await apiFetch(`/api/v1/classes/${classId}/students`, { method: 'PUT', body: JSON.stringify({ students }) });
      setRows(d.students.map(toRow));
      setDirty(false);
      onSaved?.(d.students);
    } catch (e) { setError(message(e)); }
    setSaving(false);
  }

  const unanswered = (rows || []).some((r) => nameChanged(r) && !r.who);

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
              <div key={i}>
              <div className="flex items-center gap-2">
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
              {nameChanged(r) && (
                <div role="radiogroup" aria-label={`Is ${r.display_name.trim()} the same student as ${r.saved_name}?`} className="flex flex-wrap items-center gap-x-3 gap-y-1 mt-1 ml-[72px] text-xs" style={{ color: 'var(--text-mid)' }}>
                  <label className="flex items-center gap-1"><input type="radio" name={`who-${i}`} checked={r.who === 'same'} onChange={() => update(i, { who: 'same' })} /> Same student, new spelling</label>
                  <label className="flex items-center gap-1"><input type="radio" name={`who-${i}`} checked={r.who === 'new'} onChange={() => update(i, { who: 'new' })} /> New student</label>
                </div>
              )}
              </div>
            ))}
          </div>
          <div className="flex flex-wrap items-center gap-2 mt-3">
            <button style={ghost} onClick={() => addRows(1)}><Plus className="w-4 h-4" /> Add a student</button>
            {rows.length === 0 && <button style={ghost} onClick={() => addRows(25)}>Number 1 to 25</button>}
            <button style={{ ...button('var(--teal)'), opacity: dirty && !saving && !unanswered ? 1 : 0.5 }} disabled={!dirty || saving || unanswered} onClick={save}>
              {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <CheckCircle className="w-4 h-4" />} Save list
            </button>
          </div>
        </>
      )}
      {error && <p className="text-sm mt-2" style={{ color: 'var(--red)' }}>{error}</p>}
    </div>
  );
}

function PrintCard({ classId, onSheets }) {
  const [items, setItems] = useState(null);
  const [assignmentId, setAssignmentId] = useState('');
  const [printing, setPrinting] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    apiFetch('/api/v1/assignments/mine?limit=200')
      .then((d) => {
        const list = (d.items || []).filter((a) => CODED_TEMPLATES.includes(a.output_template_id));
        setItems(list);
        onSheets?.(list);
      })
      .catch((e) => setError(message(e)));
  }, [onSheets]);

  const chosen = (items || []).find((a) => a.assignment_id === assignmentId);

  return (
    <div style={card} className="p-5">
      <h2 className="text-[20px] flex items-center gap-2 mb-1" style={heading}><Printer className="w-5 h-5" style={{ color: 'var(--coral)' }} /> 1. Print for a class</h2>
      <p className="text-sm mb-3" style={{ color: 'var(--text-mid)' }}>
        Every page gets a small code that says which sheet and class it belongs to. You can also print from any sheet with its Print button.
      </p>
      <div className="flex flex-col sm:flex-row gap-2">
        <select
          aria-label="Sheet to print" value={assignmentId} onChange={(e) => setAssignmentId(e.target.value)}
          className="flex-1 min-w-0 rounded-xl px-3 py-2 text-sm outline-none"
          style={{ border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' }}
        >
          <option value="">{items === null ? 'Loading your sheets…' : items.length ? 'Choose a sheet' : 'No sheets yet. Make one on Create.'}</option>
          {(items || []).map((a) => <option key={a.assignment_id} value={a.assignment_id}>{a.title}</option>)}
        </select>
        <button style={{ ...button('var(--coral)'), opacity: assignmentId ? 1 : 0.5, justifyContent: 'center' }} disabled={!assignmentId} onClick={() => setPrinting(true)}>
          <Printer className="w-4 h-4" /> Print…
        </button>
      </div>
      {error && <p className="text-sm mt-3" style={{ color: 'var(--red)' }}>{error}</p>}
      {printing && chosen && (
        <PrintDialog assignmentId={chosen.assignment_id} title={chosen.title} defaultClassId={chosen.class_id || classId} onClose={() => setPrinting(false)} />
      )}
    </div>
  );
}

function HeldStack({ held, classes, onResolve, busy }) {
  const [classId, setClassId] = useState(held.suggested_class_id || '');
  return (
    <div className="rounded-xl p-3" style={{ background: 'var(--amber-bg)' }}>
      <p className="text-sm font-bold" style={{ color: 'var(--text-dark)' }}>
        {held.copies} {held.copies === 1 ? 'paper' : 'papers'} of &ldquo;{held.title}&rdquo; {held.copies === 1 ? 'has' : 'have'} no class on {held.copies === 1 ? 'it' : 'them'}. Which class?
      </p>
      <p className="text-xs mb-2" style={{ color: 'var(--text-mid)' }}>These were printed before sheets carried their class. Nothing is graded until you choose.</p>
      <div className="flex flex-wrap gap-2">
        <select
          aria-label={`Class for ${held.title}`} value={classId} onChange={(e) => setClassId(e.target.value)}
          className="rounded-xl px-2 py-1.5 text-sm outline-none" style={{ border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' }}
        >
          <option value="">Choose a class</option>
          {classes.map((c) => <option key={c.class_id} value={c.class_id}>{c.name}</option>)}
        </select>
        <button style={{ ...button('var(--teal)'), opacity: classId && !busy ? 1 : 0.5 }} disabled={!classId || busy} onClick={() => onResolve(held.code, classId)}>
          Grade them
        </button>
      </div>
    </div>
  );
}

const STATE_PILL = {
  needs_you: ['Needs you', { background: 'var(--amber-bg)', color: 'var(--amber)' }],
  ready: ['Ready to approve', { background: 'rgba(78,140,150,0.12)', color: 'var(--teal)' }],
  approved: ['Approved', { background: 'var(--green-bg)', color: 'var(--green-text)' }],
};

function Results({ batch, classes, onAssigned, onResolve, busy }) {
  const s = batch.summary || {};
  const copies = batch.copies || [];
  const review = copies.filter((c) => c.review_state === 'needs_you');
  const clean = copies.filter((c) => c.review_state === 'ready');
  const [approving, setApproving] = useState(false);
  const held = batch.held || [];
  const inStack = batch.classes || [];
  const total = batch.roster_size || copies.length;
  const [saving, setSaving] = useState(null);
  const [rosters, setRosters] = useState({});

  // "Whose paper is this?" lists that paper's own class.
  const classKey = useMemo(() => [...new Set(copies.filter((c) => !c.student_id && c.class_id).map((c) => c.class_id))].join(','), [copies]);
  useEffect(() => {
    classKey.split(',').filter(Boolean).forEach((id) => {
      apiFetch(`/api/v1/classes/${id}/students`).then((d) => setRosters((r) => ({ ...r, [id]: d.students }))).catch(() => {});
    });
  }, [classKey]);

  async function approveClean() {
    setApproving(true);
    try {
      await apiFetch(`/api/v1/scan-batches/${batch.batch_id}/approve-clean`, { method: 'POST' });
      onAssigned();
    } catch { /* the papers stay as they were */ }
    setApproving(false);
  }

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
          [String(review.length), 'need you', review.length ? 'var(--mustard)' : 'var(--sage)'],
          [String((batch.missing || []).length), 'not in the stack', (batch.missing || []).length ? 'var(--coral)' : 'var(--sage)'],
          [String((batch.problems || []).length), 'pages not matched', (batch.problems || []).length ? 'var(--coral)' : 'var(--sage)'],
        ].map(([n, label, color]) => (
          <div key={label} className="rounded-xl px-4 py-3" style={{ border: '1px solid var(--border)', background: 'white', minWidth: 130 }}>
            <div className="text-[22px] font-bold" style={{ color }}>{n}</div>
            <div className="text-xs" style={{ color: 'var(--text-mid)' }}>{label}</div>
          </div>
        ))}
      </div>

      {held.map((h) => <HeldStack key={h.code} held={h} classes={classes} onResolve={onResolve} busy={busy} />)}

      {inStack.length > 0 && (
        <div className="space-y-1">
          {inStack.map((c) => (
            <p key={c.class_id} className="text-sm" style={{ color: 'var(--text-mid)' }}>
              <b style={{ color: 'var(--text-dark)' }}>{c.name || 'A class'}:</b> {c.copies} {c.copies === 1 ? 'paper' : 'papers'} filed
              {c.missing.length > 0 ? `. Not in the stack: ${c.missing.map((m) => m.label).join(', ')}` : c.roster_size ? '. Everyone is in.' : ''}
            </p>
          ))}
        </div>
      )}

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
      {(batch.problems || []).length > 0 && (
        <div className="rounded-xl p-3" style={{ background: 'var(--amber-bg)' }}>
          {batch.problems.map((p) => (
            <p key={`${p.seq}-${p.page_number}`} className="text-sm" style={{ color: 'var(--text-dark)' }}>
              <AlertTriangle className="w-3.5 h-3.5 inline mr-1" style={{ color: 'var(--amber)' }} />
              Page {p.seq} of the stack: {p.note || p.status}
            </p>
          ))}
        </div>
      )}

      <div className="space-y-2">
        {copies.map((c) => {
          const list = rosters[c.class_id] || [];
          return (
            <div key={c.submission_id} className="rounded-xl p-3 flex flex-wrap items-center gap-3" style={{ border: '1px solid var(--border)', background: 'white' }}>
              <div className="flex-1 min-w-[180px]">
                <Link href={`/grades/${c.submission_id}`} className="text-sm font-bold underline-offset-2 hover:underline" style={{ color: 'var(--text-dark)' }}>{c.student_name || 'Unknown student'}</Link>
                <div className="text-xs" style={{ color: 'var(--text-light)' }}>{c.class_name ? `${c.class_name} · ` : ''}{c.assignment_title}</div>
                {c.note && <div className="text-xs mt-1" style={{ color: 'var(--amber)' }}>{c.note}</div>}
              </div>
              {!c.student_id && list.length > 0 && (
                <select
                  aria-label="Whose paper is this?" defaultValue="" disabled={saving === c.submission_id}
                  onChange={(e) => assign(c.submission_id, e.target.value)}
                  className="rounded-xl px-2 py-1.5 text-xs outline-none" style={{ border: '1px solid var(--border)', color: 'var(--text-dark)' }}
                >
                  <option value="">Whose paper is this?</option>
                  {list.map((st) => <option key={st.student_id} value={st.student_id}>{st.display_name ? `${st.display_name} (#${st.class_number})` : `Student ${st.class_number}`}</option>)}
                </select>
              )}
              <div className="text-sm font-bold" style={{ color: c.review_state === 'needs_you' ? 'var(--amber)' : 'var(--green-text)' }}>
                {c.percentage === null ? '–' : `${c.percentage}%`} <span className="font-normal" style={{ color: 'var(--text-light)' }}>({c.earned}/{c.possible})</span>
              </div>
              <span className="text-xs font-bold rounded-full px-2.5 py-1" style={(STATE_PILL[c.review_state] || STATE_PILL.needs_you)[1]}>
                {(STATE_PILL[c.review_state] || STATE_PILL.needs_you)[0]}
              </span>
            </div>
          );
        })}
      </div>
      <div className="flex flex-wrap items-center gap-3">
        {clean.length > 0 && (
          <button style={{ ...button('var(--teal)'), opacity: approving ? 0.6 : 1 }} disabled={approving} onClick={approveClean}>
            {approving ? <Loader2 className="w-4 h-4 animate-spin" /> : <CheckCircle className="w-4 h-4" />} Approve the {clean.length} with nothing flagged
          </button>
        )}
        {review.length > 0 && (
          <Link href={`/grades/${review[0].submission_id}`} style={button('var(--coral)')}>Review the {review.length} that need you</Link>
        )}
        <Link href="/grades" className="text-sm font-bold" style={{ color: 'var(--coral)' }}>Open Grades &rsaquo;</Link>
      </div>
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
  const { activeClassId, classes } = useClassContext();
  const [batch, setBatch] = useState(null);
  const [phase, setPhase] = useState('idle'); // idle | uploading | reading | done
  const [progress, setProgress] = useState('');
  const [error, setError] = useState(null);
  const [sheets, setSheets] = useState([]);
  const [stackSheet, setStackSheet] = useState('');
  const fileRef = useRef(null);
  const timer = useRef(null);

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
      const made = await apiFetch('/api/v1/scan-batches', { method: 'POST', body: JSON.stringify(stackSheet ? { assignment_id: stackSheet } : {}) });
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

  async function resolveClass(code, classId) {
    setError(null);
    try {
      await apiFetch(`/api/v1/scan-batches/${batch.batch_id}/resolve-class`, { method: 'POST', body: JSON.stringify({ code, class_id: classId }) });
      setPhase('reading');
      poll(batch.batch_id);
    } catch (e) { setError(message(e)); }
  }

  const busy = phase === 'uploading' || phase === 'reading';

  return (
    <div className="space-y-6 max-w-[1100px] mx-auto">
      <div>
        <h1 className="text-[28px] flex items-center gap-2" style={heading}><ScanLine className="w-6 h-6" style={{ color: 'var(--coral)' }} /> Scan a stack</h1>
        <p className="text-sm mt-1" style={{ color: 'var(--text-mid)' }}>
          Print sheets for a class, scan the whole pile, and every paper is graded and filed under its class and student.
        </p>
      </div>

      {activeClassId && <ClassList classId={activeClassId} />}
      <PrintCard classId={activeClassId} onSheets={setSheets} />

      <div style={card} className="p-5">
        <h2 className="text-[20px] flex items-center gap-2 mb-1" style={heading}><Upload className="w-5 h-5" style={{ color: 'var(--sage)' }} /> 2. Scan the stack</h2>
        <p className="text-sm mb-3" style={{ color: 'var(--text-mid)' }}>
          Use the school copier&apos;s &ldquo;scan to PDF&rdquo; on both sides, any scanner, or photos of each page. Pages can be in any order and upside down, and one stack can hold more than one class.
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
          <Results batch={batch} classes={classes} onAssigned={() => refresh(batch.batch_id)} onResolve={resolveClass} busy={busy} />
        </div>
      )}
    </div>
  );
}
