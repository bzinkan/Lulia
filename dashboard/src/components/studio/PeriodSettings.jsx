'use client';
import { useState } from 'react';
import { useClassContext } from '@/components/ClassContext';
import { plainError } from '@/lib/plainError.mjs';
import { studioGrade } from '@/lib/studio.mjs';
import styles from './Studio.module.css';

export default function PeriodSettings({ section, onClose }) {
  const { updateClass, archiveClass } = useClassContext();
  const [period, setPeriod] = useState(section.period);
  const [grade, setGrade] = useState(studioGrade(section.grade_level));
  const [confirmArchive, setConfirmArchive] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function submit(event) {
    event.preventDefault();
    setBusy(true); setError('');
    try {
      if (confirmArchive) {
        await archiveClass(section.class_id);
      } else {
        const label = period.trim().replace(/\s+/g, ' ');
        const patch = { period: label };
        if (grade !== studioGrade(section.grade_level)) patch.grade_level = grade;
        if (section.name === `${section.course_name} · ${section.period}`) patch.name = `${section.course_name} · ${label}`;
        await updateClass(section.class_id, patch);
      }
      onClose();
    } catch (cause) {
      setError(plainError(cause, 'Your changes could not be saved. Try again.'));
    } finally { setBusy(false); }
  }

  return <section className={styles.course}>
    <h2>{confirmArchive ? 'Archive' : 'Edit'} {section.course_name} · {section.period}</h2>
    <form onSubmit={submit} className={styles.setup}>
      <fieldset disabled={busy} className={styles.fieldset}>
        {confirmArchive ? <p>Archiving removes this period from Studio. Restore it with its students, materials and grades in Settings.</p>
          : <div className={styles.courseFieldsRow}>
            <label>Period or section<input required maxLength={60} value={period} onChange={e => setPeriod(e.target.value)} /></label>
            <label>Grade<select value={grade} onChange={e => setGrade(e.target.value)}>
              {['9', '10', '11', '12'].map(g => <option key={g} value={g}>Grade {g}</option>)}
            </select></label>
          </div>}
        {error && <p role="alert" className={styles.error}>{error}</p>}
        <div className={styles.actions}>
          {!confirmArchive && <button type="button" className={styles.secondary} onClick={() => setConfirmArchive(true)}>Archive period…</button>}
          <button type="button" className={styles.secondary} onClick={onClose}>Cancel</button>
          <button className={styles.primary} type="submit" disabled={!confirmArchive && !period.trim()}>
            {busy ? 'Saving…' : confirmArchive ? 'Archive period' : 'Save changes'}
          </button>
        </div>
      </fieldset>
    </form>
  </section>;
}
