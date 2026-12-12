'use client';
import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { ArrowRight, Pencil, Plus } from 'lucide-react';
import { useAuth } from '@/components/AuthContext';
import { useClassContext } from '@/components/ClassContext';
import { apiFetch } from '@/lib/api';
import { plainError } from '@/lib/plainError.mjs';
import { studioCourses, studioGrade } from '@/lib/studio.mjs';
import { SubjectIcon } from '@/lib/subjectIcons';
import CourseStandards from '@/components/curriculum/CourseStandards';
import PeriodSettings from '@/components/studio/PeriodSettings';
import CourseSetup from '@/components/studio/CourseSetup';
import styles from '@/components/studio/Studio.module.css';

export default function StudioHome() {
  const router = useRouter();
  const { teacher, refresh } = useAuth();
  const { classes, availableClasses, loadClasses, enterClass } = useClassContext();
  const [editing, setEditing] = useState(null);
  const [adding, setAdding] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const studio = teacher?.workspace_environment === 'high_school';
  const courses = studioCourses(classes);
  const [canReturn, setCanReturn] = useState(false);
  const emptyOptIn = studio && !courses.length && availableClasses.some(c => !c.course_id);
  useEffect(() => {
    setCanReturn(false);
    if (!emptyOptIn) return;
    const controller = new AbortController();
    apiFetch('/api/v1/onboarding/status', { signal: controller.signal })
      .then(status => { if (!controller.signal.aborted) setCanReturn(status.can_return_to_k8); })
      .catch(() => {});
    return () => controller.abort();
  }, [emptyOptIn, teacher?.teacher_id]);

  async function changeWorkspace(returning = false) {
    setBusy(true); setError('');
    try {
      await apiFetch('/api/v1/onboarding/step', {
        method: 'POST', body: JSON.stringify(returning ? { step: 'return_to_k8', data: {} }
          : { step: 'environment', data: { workspace_environment: 'high_school' } }),
      });
      if (!await refresh()) throw new Error('Your workspace could not be loaded. Please try again.');
      if (returning) router.replace('/dashboard');
    } catch (e) { setError(plainError(e)); } finally { setBusy(false); }
  }

  async function finishAdding() {
    setAdding(null);
    await loadClasses();
  }

  return (
    <section className={`${styles.home} fn-studio`}>
      <header className={`${styles.heading} fn-work-heading`}>
        <h1>{studio ? 'Courses and periods' : 'High School Studio'}</h1>
        {studio && courses.length > 0 && !adding && !editing && <button type="button" className={styles.primary} onClick={() => setAdding('new')}>
          <Plus size={17} /> Add course</button>}
      </header>
      {!studio ? <section className={styles.course}>
        <h2>Teach by course and period</h2>
        <p>High School Studio opens to your courses at sign-in. Link an existing high school class to a period to bring its students and materials with it.</p>
        <button type="button" disabled={busy} className={styles.primary} onClick={() => changeWorkspace()}>{busy ? 'Opening…' : 'Use High School Studio'}</button>
        {error && <p role="alert" className={styles.error}>{error}</p>}
      </section> : editing ? <PeriodSettings section={editing} onClose={() => setEditing(null)} /> : adding || !courses.length ? <section className={styles.course}>
        <h2>{adding && adding !== 'new' ? `Add a period to ${adding.name}` : courses.length ? 'Add a course' : 'Add your first course'}</h2>
        <CourseSetup availableClasses={availableClasses} existingCourse={adding && adding !== 'new' ? adding : undefined}
          onCancel={courses.length ? () => setAdding(null) : undefined} onSaved={finishAdding} />
        {emptyOptIn && canReturn && <button type="button" className={styles.secondary} disabled={busy}
          onClick={() => changeWorkspace(true)}>Return to my K–8 classes</button>}
        {error && <p role="alert" className={styles.error}>{error}</p>}
      </section> : <div className={styles.courseGrid}>
        {courses.map(course => (
          <article key={course.id} className={`${styles.course} fn-course-card`}>
            <div className="fn-course-id">
              <span className="fn-object"><SubjectIcon subject={course.subject} /></span>
              <div>
                <p className={styles.subject}>{course.subject}</p>
                <h2>{course.name}</h2>
              </div>
            </div>
            <ul>{course.sections.map(section => (
              <li key={section.class_id} className={styles.periodRow}>
                <Link className={styles.period} href={`/classes/${encodeURIComponent(section.class_id)}?tab=materials`}
                  aria-label={`${course.name}, ${section.period}, materials`}
                  onClick={event => {
                    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
                    if (!enterClass(section.class_id)) event.preventDefault();
                  }}>
                  <span>{section.period}</span><span className={styles.periodInfo}>Grade {studioGrade(section.grade_level)} <ArrowRight size={16} /></span>
                </Link>
                <button type="button" className={styles.iconButton} onClick={() => setEditing(section)}
                  aria-label={`Edit ${course.name}, ${section.period}`} title="Edit period"><Pencil size={15} /></button>
              </li>))}</ul>
            <CourseStandards classId={course.sections[0].class_id} courseName={course.name} state={teacher.state_code} />
            <button type="button" className={styles.secondary} onClick={() => setAdding(course)}><Plus size={15} /> Add period</button>
          </article>
        ))}
      </div>}
    </section>
  );
}
