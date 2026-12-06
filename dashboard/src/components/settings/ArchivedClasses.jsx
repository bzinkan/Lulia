'use client';

import { useCallback, useEffect, useState } from 'react';
import { apiFetch } from '@/lib/api';
import { plainError } from '@/lib/plainError.mjs';
import { studioGrade } from '@/lib/studio.mjs';
import { gradeTitle } from '@/lib/classNames.mjs';
import { useClassContext } from '@/components/ClassContext';

const button = 'inline-flex items-center gap-2 rounded-xl border border-gray-200 px-3 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50';

function archivedOn(iso) {
  const day = new Date(iso);
  return Number.isNaN(day.getTime()) ? '' : day.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
}

/**
 * Settings > Archived classes (Phase 141). Archiving a class said "You can restore it later from Settings", and
 * Settings had nowhere to do it. A restored class comes back with everything it had: archiving only hides it.
 */
export default function ArchivedClasses() {
  const { classes, environment, unarchiveClass } = useClassContext();
  const [archived, setArchived] = useState(null);     // null until the list has been read
  const [failed, setFailed] = useState(false);
  const [busyId, setBusyId] = useState(null);
  const [notice, setNotice] = useState(null);
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    setFailed(false);
    try {
      const data = await apiFetch('/api/v1/classes/?include_archived=true');
      setArchived((data?.classes || []).filter(c => c.archived_at && (environment !== 'high_school' || c.course_id || studioGrade(c.grade_level))));
    } catch {
      setFailed(true);
    }
  }, [environment]);

  // The open classes changing (one archived from the tab bar, one restored here) is when this list changes.
  useEffect(() => { load(); }, [load, classes.length]);

  async function restore(cls) {
    setBusyId(cls.class_id); setNotice(null); setError(null);
    try {
      await unarchiveClass(cls.class_id);
      setArchived((list) => (list || []).filter((c) => c.class_id !== cls.class_id));
      setNotice(`${cls.name} is back with your classes, with everything it had.`);
    } catch (e) {
      setError(plainError(e, `Lulia couldn't restore ${cls.name}. It is still archived.`));
    } finally {
      setBusyId(null);
    }
  }

  return (
    <section className="mb-6 rounded-card border border-gray-200 bg-white p-6" aria-labelledby="archived-heading">
      <h2 id="archived-heading" className="font-serif text-lg font-semibold text-gray-900">Archived classes</h2>
      <p className="mt-1 text-sm text-gray-500">
        An archived class is hidden, not deleted. Restore it and its curriculum, sheets and grades come back with it.
      </p>
      {notice && <p role="status" className="mt-3 text-sm text-green-700">{notice}</p>}
      {error && <p role="alert" className="mt-3 text-sm text-red-600">{error}</p>}
      {failed ? (
        <p role="alert" className="mt-3 text-sm text-gray-700">
          Lulia couldn&apos;t load your archived classes.{' '}
          <button type="button" className="font-medium underline" onClick={load}>Try again</button>
        </p>
      ) : archived === null ? (
        <p className="mt-3 text-sm text-gray-500">Loading…</p>
      ) : archived.length === 0 ? (
        <p className="mt-3 text-sm text-gray-700">You have no archived classes.</p>
      ) : (
        <ul className="mt-3 divide-y divide-gray-100">
          {archived.map((cls) => (
            <li key={cls.class_id} className="flex flex-wrap items-center justify-between gap-3 py-3">
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold text-gray-900">{cls.course_name ? `${cls.course_name} · ${cls.period}` : cls.name}</p>
                <p className="text-xs text-gray-500">
                  {[gradeTitle(cls.grade_level), cls.subject, archivedOn(cls.archived_at) && `archived ${archivedOn(cls.archived_at)}`].filter(Boolean).join(' · ')}
                </p>
              </div>
              <button type="button" className={button} disabled={busyId !== null} onClick={() => restore(cls)}>
                {busyId === cls.class_id ? 'Restoring…' : 'Restore'}
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
