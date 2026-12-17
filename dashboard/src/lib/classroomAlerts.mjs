// Count each outstanding turn-in or quiz response once, including late resubmissions.
export function classroomPending(alerts) {
  return (alerts || []).reduce((sum, row) => sum + row.pending, 0);
}

export function classroomHeading(alerts) {
  const responses = classroomPending(alerts.filter(row => row.source === 'forms'));
  const submissions = classroomPending(alerts) - responses;
  const parts = [];
  if (submissions) parts.push(`${submissions} new Classroom ${submissions === 1 ? 'submission' : 'submissions'}`);
  if (responses) parts.push(`${responses} new quiz ${responses === 1 ? 'response' : 'responses'}`);
  return parts.join(' and ');
}

export function classroomAlertLine({ source, shared, pending, late, resubmitted }) {
  if (source === 'forms') {
    const parts = [`${pending} ${pending === 1 ? 'response' : 'responses'}`];
    if (resubmitted) parts.push(`${resubmitted} resubmitted`);
    if (shared) parts.push('Shared quiz · May include responses from other classes');
    return parts.join(' · ');
  }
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
