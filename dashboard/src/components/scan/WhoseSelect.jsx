'use client';
import { useState } from 'react';
import { studentLabel } from '@/lib/whosePaper.mjs';

/**
 * "Whose paper is this?" for a scanned paper with no name (Phases 181 and 187): one list, or one group a class when
 * the paper has no code and may be any of the teacher's classes'. `groups` comes from `whoseGroups`.
 */
export default function WhoseSelect({ groups, disabled, onPick, className, style, label = 'Whose paper is this?' }) {
  if (!groups?.length) return null;
  const many = groups.length > 1;
  const options = (students) => students.map((st) => <option key={st.student_id} value={st.student_id}>{studentLabel(st)}</option>);
  return (
    <select
      aria-label="Whose paper is this?" value="" disabled={disabled}
      onChange={(e) => { if (e.target.value) onPick(e.target.value); }}
      className={className} style={style}
    >
      <option value="">{label}</option>
      {many
        ? groups.map((g) => <optgroup key={g.class_id} label={g.name}>{options(g.students)}</optgroup>)
        : options(groups[0].students)}
    </select>
  );
}

/**
 * Leave a paper with no code out of the stack when it is none of the teacher's students' (Phase 188). Asks first,
 * because its marks are deleted.
 */
export function LeaveOut({ onLeave, busy, className = 'text-xs' }) {
  const [asking, setAsking] = useState(false);
  if (!asking) {
    return (
      <button type="button" className={`${className} font-bold`} style={{ color: 'var(--text-mid)' }} disabled={busy} onClick={() => setAsking(true)}>
        None of my students
      </button>
    );
  }
  return (
    <span className={`${className} inline-flex flex-wrap items-center gap-2`} style={{ color: 'var(--text-dark)' }}>
      Leave this paper out? Its marks are deleted.
      <button type="button" className="font-bold" style={{ color: 'var(--red)' }} disabled={busy} onClick={onLeave}>Leave it out</button>
      <button type="button" className="font-bold" style={{ color: 'var(--text-mid)' }} disabled={busy} onClick={() => setAsking(false)}>Keep it</button>
    </span>
  );
}
