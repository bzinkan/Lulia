// A resubmission can also be late. Count each outstanding turn-in once.
export function classroomPending(alerts) {
  return (alerts || []).reduce((sum, row) => sum + row.pending, 0);
}

export function classroomHeading(count) {
  return `${count} new Classroom ${count === 1 ? 'submission' : 'submissions'}`;
}

export function classroomAlertLine({ pending, late, resubmitted }) {
  if (pending === 1) {
    if (resubmitted) return late ? 'Resubmitted late' : 'Resubmitted';
    return late ? 'Turned in late' : 'Turned in';
  }
  const parts = [`${pending} submissions`];
  if (late) parts.push(`${late} late`);
  if (resubmitted) parts.push(`${resubmitted} resubmitted`);
  return parts.join(' · ');
}

export function classroomAlertHref({ course_id, coursework_id }) {
  return `/grades/classroom?course=${encodeURIComponent(course_id)}&work=${encodeURIComponent(coursework_id)}`;
}
