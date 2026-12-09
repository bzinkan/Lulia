'use client';
// One column for the whole class at once, the way a school gradebook's assignment page works: a points box for every
// student, Tab or Enter moves down, and one Save. A class-wide score is a gradebook override for each student.
import { useMemo, useRef, useState } from 'react';
import { useCloseGuard } from '@/components/CloseGuard';
import Link from 'next/link';
import { Loader2, X } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { cellText, shortDate } from '@/lib/gradebook.mjs';
import { boxForKey, classMarkChanges, fillClassScores, startingRow } from '@/lib/classGrades.mjs';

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
  const changedStudents = new Set(changes.map((change) => change.student_id));
  const { requestClose, guard } = useCloseGuard(changes.length > 0, onClose, { what: changes.length === 1 ? 'a grade you changed' : 'the grades you changed' });
  const close = () => { if (!saving) requestClose(); };

  const set = (sid, patch) => setRows((all) => ({ ...all, [sid]: { ...all[sid], ...patch } }));
  const order = roster.map((s) => s.student_id);
  const keep = (sid, col) => (el) => { boxes.current[`${col}:${sid}`] = el; };

  // Tab and Enter go down the Points column, the way a stack of scores is typed; the tick boxes are out of Tab's path
  // (tabIndex -1) and are reached with a click or the arrow keys.
  function onKey(e, sid, col) {
    if (e.altKey || e.ctrlKey || e.metaKey) return;
    const el = e.currentTarget;
    const to = boxForKey({
      key: e.key, shift: e.shiftKey, col, student: sid, order, rows,
      atEnd: col !== 'points' || (el.selectionStart === el.value.length && el.selectionEnd === el.value.length),
    });
    if (!to) return;
    e.preventDefault();
    const box = boxes.current[`${to.col}:${to.student}`];
    box?.focus();
    if (to.col === 'points') box?.select();
  }

  function applyScore(value, everyone) {
    const points = Number(value);
    if (value.trim() === '' || !Number.isFinite(points) || points < 0) {
      setError('Enter a score of 0 or more.');
      return;
    }
    setError(null);
    setFill(value);
    setRows((all) => fillClassScores(all, points, { everyone }));
  }

  async function save() {
    const bad = changes.find((c) => c.status === 'score' && (!Number.isFinite(c.points) || c.points < 0));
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
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50" onClick={close}>
      <div className="rounded-card w-full max-w-3xl mx-4 max-h-[90vh] overflow-hidden flex flex-col"
        style={{ background: 'var(--warm-card)', boxShadow: '0 8px 32px rgba(60,40,20,0.2)' }}
        onClick={(e) => e.stopPropagation()} role="dialog" aria-modal="true" aria-label={`Grades for ${column.title}`}>
        <div className="px-5 pt-5 pb-3 flex items-start justify-between gap-3">
          <div>
            <h3 className="font-serif text-[20px] leading-tight" style={{ color: 'var(--text-dark)' }}>{column.title}</h3>
            <p className="text-[12px] mt-0.5" style={{ color: 'var(--text-light)' }}>
              {[shortDate(column.date), column.possible ? `out of ${column.possible} points` : null].filter(Boolean).join(' · ')}.
              {' '}Type a score and press Tab or Enter to go to the next student.
            </p>
          </div>
          <button type="button" onClick={close} disabled={saving} aria-label="Close" style={{ color: 'var(--text-light)' }}><X className="w-5 h-5" /></button>
        </div>
        <div className="px-5 pb-3 text-[12.5px]" style={{ color: 'var(--text-mid)' }}>
          <fieldset disabled={saving || !roster.length} className="flex flex-wrap items-center gap-2">
            <label className="inline-flex items-center gap-2 font-bold">
              Class score
              <input value={fill} onChange={(e) => setFill(e.target.value)} inputMode="decimal"
                className="w-[70px] px-2 py-1 rounded-lg text-right" style={{ border: '1px solid var(--border)', background: 'white' }} />
            </label>
            <button type="button" onClick={() => applyScore(fill, true)} className={pill} style={quiet}>Apply to everyone</button>
            {column.possible > 0 && <button type="button" onClick={() => applyScore(String(column.possible), true)} className={pill} style={quiet}>Full credit</button>}
            <button type="button" onClick={() => applyScore(fill, false)} className={pill} style={quiet}>Fill empty boxes</button>
          </fieldset>
          <p className="mt-1">Class-wide scores replace existing grades, including missing and excused marks, when you save.</p>
          {error && <p role="alert" className="mt-2" style={{ color: 'var(--red)' }}>{error}</p>}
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
                const changed = changedStudents.has(s.student_id);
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
                        <input ref={keep(s.student_id, 'points')} value={r.points} inputMode="decimal"
                          disabled={saving || r.excused || r.missing} aria-label={`Points for ${s.name}`}
                          onChange={(e) => set(s.student_id, { points: e.target.value })}
                          onKeyDown={(e) => onKey(e, s.student_id, 'points')}
                          className="w-[80px] px-2 py-1 rounded-lg text-right"
                          style={{ border: '1px solid var(--border)', background: r.excused || r.missing ? 'var(--cream)' : 'white' }} />
                      </td>
                      <td className={`${td} text-center`}>
                        <input ref={keep(s.student_id, 'excused')} type="checkbox" tabIndex={-1} checked={r.excused} disabled={saving}
                          aria-label={`${s.name} is excused`} onKeyDown={(e) => onKey(e, s.student_id, 'excused')}
                          onChange={(e) => set(s.student_id, { excused: e.target.checked, missing: e.target.checked ? false : r.missing })} />
                      </td>
                      <td className={`${td} text-center`}>
                        <input ref={keep(s.student_id, 'missing')} type="checkbox" tabIndex={-1} checked={r.missing} disabled={saving}
                          aria-label={`${s.name} is missing it`} onKeyDown={(e) => onKey(e, s.student_id, 'missing')}
                          onChange={(e) => set(s.student_id, { missing: e.target.checked, excused: e.target.checked ? false : r.excused })} />
                      </td>
                      <td className={td} />
                    </>)}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <div className="px-5 py-4 flex items-center gap-2" style={{ borderTop: '1px solid var(--border)' }}>
          <button type="button" disabled={saving || !changes.length} onClick={save}
            className="action-primary px-4 py-2 rounded-xl text-[13px] font-extrabold inline-flex items-center gap-1.5">
            {saving && <Loader2 className="w-4 h-4 animate-spin" />}
            {changes.length ? `Save ${changes.length} ${changes.length === 1 ? 'change' : 'changes'}` : 'Nothing changed yet'}
          </button>
          <div className="flex-1" />
          <button type="button" onClick={close} disabled={saving} className="text-[13px] font-bold" style={{ color: 'var(--text-mid)' }}>Cancel</button>
        </div>
        {guard}
      </div>
    </div>
  );
}
