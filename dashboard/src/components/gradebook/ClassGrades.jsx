'use client';
// One column for the whole class at once, the way a school gradebook's assignment page works: a points box for every
// student, Enter moves down, and one Save. A scanned paper's marks change only in Review, so its row is shown, not
// edited. Clicking one score in the gradebook still edits just that student.
import { useMemo, useRef, useState } from 'react';
import Link from 'next/link';
import { Loader2, X } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { cellText, shortDate } from '@/lib/gradebook.mjs';
import { classMarkChanges, startingRow } from '@/lib/classGrades.mjs';

const th = 'text-left text-[11px] font-extrabold uppercase tracking-wide px-2 py-1.5';
const td = 'px-2 py-1 text-[13px]';
const pill = 'px-3 py-2 rounded-xl text-[12.5px] font-extrabold';
const quiet = { background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--coral)' };

function problem(e) {
  const text = String(e?.message || e || '');
  try {
    const detail = JSON.parse(text.replace(/^API \d+: /, ''))?.detail;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail) && detail[0]?.msg) return detail[0].msg.replace(/^Value error, /, '');
  } catch { /* not JSON */ }
  return 'Those grades could not be saved. Try again.';
}

export default function ClassGradesModal({ classId, column, students, onClose, onSaved }) {
  const roster = useMemo(() => students.filter((s) => !s.former), [students]);
  const start = useMemo(() => Object.fromEntries(roster.map((s) => [s.student_id, startingRow(s.cells[column.key])])), [roster, column.key]);
  const [rows, setRows] = useState(start);
  const [fill, setFill] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const boxes = useRef({});
  const changes = classMarkChanges(start, rows);

  const set = (sid, patch) => setRows((all) => ({ ...all, [sid]: { ...all[sid], ...patch } }));
  const editable = roster.filter((s) => !rows[s.student_id].locked);

  function next(sid) {
    const i = editable.findIndex((s) => s.student_id === sid);
    const after = editable[i + 1];
    if (after) boxes.current[after.student_id]?.focus();
  }

  function fillEmpty() {
    if (fill.trim() === '' || Number.isNaN(Number(fill))) { setError('Type a number to put in the empty boxes.'); return; }
    setError(null);
    setRows((all) => Object.fromEntries(Object.entries(all).map(([sid, r]) => [sid,
      !r.locked && !r.excused && !r.missing && r.points.trim() === '' ? { ...r, points: fill.trim() } : r])));
  }

  async function save() {
    const bad = changes.find((c) => c.status === 'score' && (Number.isNaN(c.points) || c.points < 0));
    if (bad) { setError('Every score is a number of points, 0 or more.'); return; }
    setSaving(true); setError(null);
    try {
      await apiFetch(`/api/v1/gradebook/classes/${classId}/marks/class`, {
        method: 'PUT', body: JSON.stringify({ column: column.key, marks: changes }),
      });
      await onSaved(changes.length);
    } catch (e) { setError(problem(e)); setSaving(false); }
  }

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50" onClick={onClose}>
      <div className="rounded-card w-full max-w-3xl mx-4 max-h-[90vh] overflow-hidden flex flex-col"
        style={{ background: 'var(--warm-card)', boxShadow: '0 8px 32px rgba(60,40,20,0.2)' }}
        onClick={(e) => e.stopPropagation()} role="dialog" aria-modal="true" aria-label={`Grades for ${column.title}`}>
        <div className="px-5 pt-5 pb-3 flex items-start justify-between gap-3">
          <div>
            <h3 className="font-serif text-[20px] leading-tight" style={{ color: 'var(--text-dark)' }}>{column.title}</h3>
            <p className="text-[12px] mt-0.5" style={{ color: 'var(--text-light)' }}>
              {[shortDate(column.date), column.possible ? `out of ${column.possible} points` : null].filter(Boolean).join(' · ')}.
              {' '}Type a score and press Enter to go to the next student.
            </p>
          </div>
          <button type="button" onClick={onClose} aria-label="Close" style={{ color: 'var(--text-light)' }}><X className="w-5 h-5" /></button>
        </div>
        <div className="px-5 pb-2 flex flex-wrap items-center gap-2 text-[12.5px]" style={{ color: 'var(--text-mid)' }}>
          Fill the empty boxes with
          <input value={fill} onChange={(e) => setFill(e.target.value)} inputMode="decimal" aria-label="Score for every empty box"
            className="w-[70px] px-2 py-1 rounded-lg text-right" style={{ border: '1px solid var(--border)', background: 'white' }} />
          <button type="button" onClick={fillEmpty} className={pill} style={quiet}>Fill</button>
        </div>
        <div className="flex-1 overflow-y-auto px-5 pb-3">
          <table className="w-full">
            <thead><tr style={{ color: 'var(--text-light)' }}>
              <th className={th}>#</th><th className={th}>Student</th><th className={`${th} text-right`}>Points</th>
              <th className={`${th} text-center`}>Excused</th><th className={`${th} text-center`}>Missing</th><th className={th} />
            </tr></thead>
            <tbody>
              {roster.map((s) => {
                const r = rows[s.student_id];
                const cell = s.cells[column.key];
                const changed = changes.some((c) => c.student_id === s.student_id);
                return (
                  <tr key={s.student_id} style={{ borderTop: '1px solid var(--border)', background: changed ? '#FFF6DD' : undefined }}>
                    <td className={td} style={{ color: 'var(--text-light)' }}>{s.class_number ?? ''}</td>
                    <td className={td} style={{ color: 'var(--text-dark)' }}>{s.name}</td>
                    {r.locked ? (
                      <td className={td} colSpan={4} style={{ color: 'var(--text-mid)' }}>
                        Scanned paper: <b>{cellText(cell, column)}</b>.{' '}
                        {cell?.submission_id && <Link href={`/grades/${cell.submission_id}`} className="font-bold underline" style={{ color: 'var(--coral)' }}>Change it in Review</Link>}
                      </td>
                    ) : (<>
                      <td className={`${td} text-right`}>
                        <input ref={(el) => { boxes.current[s.student_id] = el; }} value={r.points} inputMode="decimal"
                          disabled={r.excused || r.missing} aria-label={`Points for ${s.name}`}
                          onChange={(e) => set(s.student_id, { points: e.target.value })}
                          onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); next(s.student_id); } }}
                          className="w-[80px] px-2 py-1 rounded-lg text-right"
                          style={{ border: '1px solid var(--border)', background: r.excused || r.missing ? 'var(--cream)' : 'white' }} />
                      </td>
                      <td className={`${td} text-center`}>
                        <input type="checkbox" checked={r.excused} aria-label={`${s.name} is excused`}
                          onChange={(e) => set(s.student_id, { excused: e.target.checked, missing: e.target.checked ? false : r.missing })} />
                      </td>
                      <td className={`${td} text-center`}>
                        <input type="checkbox" checked={r.missing} aria-label={`${s.name} is missing it`}
                          onChange={(e) => set(s.student_id, { missing: e.target.checked, excused: e.target.checked ? false : r.excused })} />
                      </td>
                      <td className={td} />
                    </>)}
                  </tr>
                );
              })}
            </tbody>
          </table>
          {error && <p className="text-[12.5px] mt-2" style={{ color: 'var(--red)' }}>{error}</p>}
        </div>
        <div className="px-5 py-4 flex items-center gap-2" style={{ borderTop: '1px solid var(--border)' }}>
          <button type="button" disabled={saving || !changes.length} onClick={save}
            className="action-primary px-4 py-2 rounded-xl text-[13px] font-extrabold inline-flex items-center gap-1.5">
            {saving && <Loader2 className="w-4 h-4 animate-spin" />}
            {changes.length ? `Save ${changes.length} ${changes.length === 1 ? 'change' : 'changes'}` : 'Nothing changed yet'}
          </button>
          <div className="flex-1" />
          <button type="button" onClick={onClose} className="text-[13px] font-bold" style={{ color: 'var(--text-mid)' }}>Cancel</button>
        </div>
      </div>
    </div>
  );
}
