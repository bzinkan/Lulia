// The classes a new teacher lists in the welcome steps (Phase 167): one row a class, all saved together.
// A row's name follows its grade and subject until the teacher types their own.
import { defaultClassName } from './classNames.mjs';

export const GRADES = ['K', '1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11', '12'];
export const SUBJECTS = ['Mathematics', 'Science', 'English Language Arts', 'Social Studies',
  'History', 'Art', 'Music', 'PE', 'World Languages', 'CTE / Electives', 'Other'];
export const MAX_CLASSES = 8;   // the same limit the API holds the step to

let made = 0;

/** A row for a class. `name` stays empty until the teacher types one. */
export function newRow(grade = '4', subject = 'Mathematics') {
  made += 1;
  return { id: `row-${made}`, grade, subject, name: '' };
}

/** The name a row will be saved with: the teacher's own, else "5th Grade Science". */
export function rowName(row) {
  return String(row.name || '').replace(/\s+/g, ' ').trim() || defaultClassName(row.grade, row.subject);
}

/**
 * The row "Add another class" adds: the same grade as the last row, with the first subject that grade does not
 * have yet, because a teacher's next class is most often another subject with the same students.
 */
export function nextRow(rows) {
  const last = rows[rows.length - 1];
  if (!last) return newRow();
  const taken = new Set(rows.filter((r) => r.grade === last.grade).map((r) => r.subject));
  return newRow(last.grade, SUBJECTS.find((s) => !taken.has(s)) || last.subject);
}

/** Row ids whose name another row above them already has. Names are compared without case. */
export function sameNames(rows) {
  const seen = new Set();
  const again = [];
  rows.forEach((row) => {
    const key = rowName(row).toLowerCase();
    if (seen.has(key)) again.push(row.id);
    seen.add(key);
  });
  return again;
}

/** What the API is sent for the `classes` step. */
export function classesPayload(rows) {
  return rows.map((row) => ({ name: rowName(row), subject: row.subject, grade_level: row.grade }));
}

/** "Add this class", "Add these 3 classes". */
export function addLabel(count) {
  return count === 1 ? 'Add this class' : `Add these ${count} classes`;
}

/** "5th Grade Math", "5th Grade Math and 5th Grade Science", "A, B and C". */
export function nameList(names) {
  if (names.length < 2) return names[0] || '';
  return `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`;
}
