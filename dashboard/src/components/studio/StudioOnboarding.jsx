'use client';
import { useEffect, useState } from 'react';
import { apiFetch } from '@/lib/api';
import { studioCourses } from '@/lib/studio.mjs';
import CourseSetup from './CourseSetup';
import styles from './Studio.module.css';

export default function StudioOnboarding({ teacherId, onSaved, onBack }) {
  const [classes, setClasses] = useState(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setFailed(false);
    apiFetch(`/api/v1/classes/?teacher_id=${encodeURIComponent(teacherId)}`, { signal: controller.signal })
      .then(result => { if (!controller.signal.aborted) setClasses(result.classes.filter(c => !c.archived_at)); })
      .catch(() => { if (!controller.signal.aborted) setFailed(true); });
    return () => controller.abort();
  }, [teacherId, attempt]);
  const savedCourses = studioCourses(classes || []);
  return (
    <div>
      <h1 className="font-serif text-2xl">What courses do you teach?</h1>
      <p className="mt-1 text-sm text-stone-600">Add your courses, then choose which periods or sections you teach for each.</p>
      {failed ? <p role="alert" className={styles.error}>Your courses could not be loaded. <button type="button" onClick={() => setAttempt(n => n + 1)} className="underline">Try again</button></p>
        : !classes ? <p role="status" className="mt-4">Loading your courses…</p>
        : savedCourses.length ? <div className="mt-4"><ul>{savedCourses.map(c => <li key={c.id}><strong>{c.name}</strong> · {c.sections.map(s => s.period).join(', ')}</li>)}</ul>
          <button type="button" className={styles.primary + ' mt-4'} onClick={() => onSaved(savedCourses.map(c => c.name))}>Continue with saved courses</button></div>
        : <CourseSetup availableClasses={classes} onCancel={onBack} cancelLabel="Back" onSaved={courses => onSaved(courses.map(c => c.name))} />}
      {(!classes || savedCourses.length > 0) && <button type="button" className={styles.secondary + ' mt-4'} onClick={onBack}>Back</button>}
    </div>
  );
}
