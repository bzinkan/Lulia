'use client';
import { useEffect, useState } from 'react';
import { CheckCircle, Loader2, Plus, Trash2, Users } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { apiError } from '@/components/calendar/calendarShared';
import { classListSummary, connectAndReturn, copyClassLists, googleRequest, loadGoogleProviders, takeResume } from '@/lib/googleIntegrations';
import { integrationError } from '@/lib/integrationHandoff.mjs';
import { useLulia } from '@/components/lulia/LuliaContext';
import { useLeaveGuard } from '@/components/ClassContext';

const card = { background: 'var(--warm-card)', border: '1px solid var(--border)', borderRadius: 16, boxShadow: '0 4px 16px var(--shadow)' };
const heading = { fontFamily: "'DM Serif Display', serif", color: 'var(--text-dark)' };
const ghost = {
  background: 'transparent', color: 'var(--text-mid)', border: '1px solid var(--border)', borderRadius: 12,
  padding: '8px 12px', fontWeight: 700, fontSize: 13, display: 'inline-flex', alignItems: 'center', gap: 6,
};
const primary = {
  borderRadius: 12, padding: '9px 14px', fontWeight: 700, fontSize: 13,
  display: 'inline-flex', alignItems: 'center', gap: 6,
};

const toRow = (s) => ({ class_number: s.class_number, display_name: s.display_name || '', saved_name: s.display_name || '', who: null });
// A different name on a number that already had one: is it the same child or a new one?
const nameChanged = (r) => !!r.saved_name && !!r.display_name.trim() && r.display_name.trim() !== r.saved_name;

/** The class list: a number for each student, and a name if the teacher wants one. */
export default function ClassListEditor({ classId, onSaved }) {
  const [rows, setRows] = useState(null);
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const [classroom, setClassroom] = useState(null); // { linked, canRead } when a Classroom course is linked here
  const [copying, setCopying] = useState(false);
  const [notice, setNotice] = useState('');
  const lulia = useLulia();
  useLeaveGuard(dirty, () => window.confirm('Leave this class list without saving your changes?'));

  function loadRows() {
    return apiFetch(`/api/v1/classes/${classId}/students`)
      .then((d) => { setRows(d.students.map(toRow)); setDirty(false); return d.students; });
  }

  useEffect(() => {
    if (!classId) return;
    setRows(null);
    setNotice('');
    loadRows().catch((e) => setError(apiError(e)));
  }, [classId]); // eslint-disable-line react-hooks/exhaustive-deps

  // Offer the linked Classroom course's students, when there is one.
  useEffect(() => {
    if (!classId) return undefined;
    let active = true;
    (async () => {
      const providers = await loadGoogleProviders();
      const state = providers.classroom;
      if (!state?.enabled || !state.connected) return;
      const data = await googleRequest('/sources').catch(() => ({ sources: [] }));
      const linked = (data.sources || []).some((s) => s.provider === 'classroom' && s.class_id === classId);
      if (!active || !linked) return;
      setClassroom({ canRead: Boolean(state.can_read_rosters) });
      // Back from Google after allowing class lists: finish the copy that was asked for.
      if (takeResume((r) => r.action === 'copy-class-lists' && r.classId === classId)) copyFromClassroom(true);
    })().catch(() => {});
    return () => { active = false; };
  }, [classId]); // eslint-disable-line react-hooks/exhaustive-deps

  async function copyFromClassroom(allowed = classroom?.canRead) {
    setError(null);
    setNotice('');
    if (!allowed) {
      await connectAndReturn('classroom', { roster: true, resume: { action: 'copy-class-lists', classId } })
        .catch((e) => setError(integrationError(e).message));
      return;
    }
    setCopying(true);
    try {
      const result = await copyClassLists(classId);
      await loadRows();
      onSaved?.();
      lulia?.refresh?.();
      setNotice(classListSummary(result.classes));
    } catch (e) {
      setError(integrationError(e).message);
    }
    setCopying(false);
  }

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
      lulia?.refresh?.();
    } catch (e) { setError(apiError(e)); }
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
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 max-h-[420px] overflow-y-auto pr-1">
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
            {classroom && (
              <button style={ghost} disabled={copying || dirty} title={dirty ? 'Save your changes first' : undefined} onClick={() => copyFromClassroom()}>
                {copying ? <Loader2 className="w-4 h-4 animate-spin" /> : <Users className="w-4 h-4" />} Copy from Google Classroom
              </button>
            )}
            <button className="action-primary" style={primary} disabled={!dirty || saving || unanswered} onClick={save}>
              {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <CheckCircle className="w-4 h-4" />} Save list
            </button>
          </div>
        </>
      )}
      {notice && <p role="status" className="text-sm mt-2" style={{ color: 'var(--text-mid)' }}>{notice}</p>}
      {error && <p className="text-sm mt-2" style={{ color: 'var(--red)' }}>{error}</p>}
    </div>
  );
}
