'use client';
import { useState } from 'react';
import { Plus, X } from 'lucide-react';
import { SUBJECTS } from '@/lib/onboardingClasses.mjs';
import { subjectFrom } from '@/lib/courseLinks';
import { apiFetch } from '@/lib/api';
import { plainError } from '@/lib/plainError.mjs';
import { courseSetupPayload, setupProblem, studioGrade } from '@/lib/studio.mjs';
import styles from './Studio.module.css';

let nextId = 0;
const newSection = (grade = '9') => ({ key: ++nextId, period: '', grade_level: grade, class_id: '' });
const newCourse = existing => ({
  key: ++nextId, name: existing?.name || '', subject: existing?.subject || 'Mathematics',
  locked: Boolean(existing), sections: [newSection(studioGrade(existing?.sections[0]?.grade_level) || '9')],
});
const grades = ['9', '10', '11', '12'];

export default function CourseSetup({ availableClasses, existingCourse, onSaved, onCancel, cancelLabel = 'Cancel' }) {
  const [courses, setCourses] = useState(() => [newCourse(existingCourse)]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const linkable = availableClasses.filter(c => !c.course_id && studioGrade(c.grade_level));
  const subjects = [...new Set([...SUBJECTS, ...linkable.map(c => c.subject), existingCourse?.subject].filter(Boolean))];
  function changeCourse(key, update) {
    setError('');
    setCourses(current => current.map(course => course.key === key ? update(course) : course));
  }
  function changeSection(key, sectionKey, patch) {
    changeCourse(key, c => ({ ...c, sections: c.sections.map(s => s.key === sectionKey ? { ...s, ...patch } : s) }));
  }
  async function save(event) {
    event.preventDefault();
    const problem = setupProblem(courses);
    if (problem) { setError(problem); return; }
    setError(''); setBusy(true);
    try {
      const payload = courseSetupPayload(courses);
      await apiFetch('/api/v1/onboarding/step', {
        method: 'POST', body: JSON.stringify({ step: 'studio_courses', data: { courses: payload } }),
      });
      await onSaved(payload);
    } catch (e) {
      setError(plainError(e, 'Your courses could not be saved. Please try again.'));
    } finally { setBusy(false); }
  }
  return (
    <form onSubmit={save} className={styles.setup}>
      <fieldset disabled={busy} className={styles.fieldset}>
        {courses.map((course, i) => {
          const subject = subjectFrom(course.subject) || course.subject;
          const existing = linkable.filter(c => c.subject === course.subject || (subjectFrom(c.subject) || c.subject) === subject);
          return (
            <section key={course.key} className={styles.courseFields} aria-label={`Course ${i + 1}`}>
              <div className={styles.courseFieldsRow}>
                <label>Course name<input required maxLength={80} readOnly={course.locked} value={course.name} placeholder="e.g. Algebra 1"
                  onChange={e => changeCourse(course.key, c => ({ ...c, name: e.target.value }))} /></label>
                <label>Subject<select value={course.subject} disabled={course.locked}
                  onChange={e => changeCourse(course.key, c => ({ ...c, subject: e.target.value, sections: c.sections.map(s => ({ ...s, class_id: '' })) }))}>
                  {subjects.map(s => <option key={s}>{s}</option>)}
                </select></label>
                {courses.length > 1 && <button type="button" className={styles.iconButton} aria-label={`Remove course ${i + 1}`}
                  onClick={() => setCourses(all => all.filter(c => c.key !== course.key))}><X size={16} /></button>}
              </div>
              {course.sections.map((section, j) => (
                <div key={section.key} className={styles.sectionFields}>
                  {!!existing.length && <label>Class to use<select value={section.class_id}
                    onChange={e => {
                      const found = existing.find(c => c.class_id === e.target.value);
                      changeSection(course.key, section.key, found
                        ? { class_id: found.class_id, grade_level: studioGrade(found.grade_level), period: found.period || section.period }
                        : { class_id: '' });
                    }}>
                    <option value="">Create a new period</option>
                    {existing.map(c => <option value={c.class_id} key={c.class_id}>{c.name} · Grade {studioGrade(c.grade_level)}</option>)}
                  </select></label>}
                  <div className={styles.courseFieldsRow}>
                    <label>Period or section<input required maxLength={60} value={section.period} placeholder="e.g. Period 2"
                      onChange={e => changeSection(course.key, section.key, { period: e.target.value })} /></label>
                    <label>Grade<select value={section.grade_level} disabled={!!section.class_id}
                      onChange={e => changeSection(course.key, section.key, { grade_level: e.target.value })}>
                      {grades.map(g => <option key={g} value={g}>Grade {g}</option>)}
                    </select></label>
                    {course.sections.length > 1 && <button type="button" className={styles.iconButton}
                      aria-label={`Remove period ${j + 1} from ${course.name || 'course'}`}
                      onClick={() => changeCourse(course.key, c => ({ ...c, sections: c.sections.filter(s => s.key !== section.key) }))}>
                      <X size={16} /></button>}
                  </div>
                </div>
              ))}
              <button type="button" className={styles.secondary}
                onClick={() => changeCourse(course.key, c => ({ ...c, sections: [...c.sections, newSection(c.sections.at(-1).grade_level)] }))}>
                <Plus size={15} /> Add period
              </button>
            </section>
          );
        })}
        {!existingCourse && <button type="button" className={styles.secondary}
          onClick={() => setCourses(current => [...current, newCourse()])}><Plus size={15} /> Add another course</button>}
        {error && <p role="alert" className={styles.error}>{error}</p>}
        <div className={styles.actions}>
          {onCancel && <button type="button" className={styles.secondary} onClick={onCancel}>{cancelLabel}</button>}
          <button type="submit" className={styles.primary}>{busy ? 'Saving…' : existingCourse ? 'Save periods' : 'Save courses'}</button>
        </div>
      </fieldset>
    </form>
  );
}
