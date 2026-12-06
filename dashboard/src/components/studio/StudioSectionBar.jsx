'use client';
import Link from 'next/link';
import { useClassContext } from '@/components/ClassContext';
import { studioCourses } from '@/lib/studio.mjs';
import styles from './Studio.module.css';

export default function StudioSectionBar() {
  const { classes, activeClassId, enterClass } = useClassContext();
  return <nav className={styles.bar} aria-label="Studio section">
    <Link href="/studio">Courses and periods</Link>
    <select aria-label="Course and period" value={activeClassId || ''} onChange={event => enterClass(event.target.value)}>
      {studioCourses(classes).map(course => <optgroup key={course.id} label={course.name}>
        {course.sections.map(section => <option key={section.class_id} value={section.class_id}>{course.name} · {section.period}</option>)}
      </optgroup>)}
    </select>
  </nav>;
}
