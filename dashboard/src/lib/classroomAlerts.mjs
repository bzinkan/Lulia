// New work only. A blocked check does not mean the student has finished a copy.
export function classroomPending(alerts) {
  return (alerts || []).reduce((sum, row) => sum + (row.pending || 0), 0);
}

// Count a permission-only assignment once, without double-counting a turn-in
// that the teacher also needs to open in Drive.
export function classroomWaiting(alerts) {
  return (alerts || []).reduce((sum, row) =>
    sum + (row.pending || Number(Boolean(row.needs_access || row.consent_required))), 0);
}

export function driveAccessLine(count) {
  return `Google Drive access needed for ${count} ${count === 1 ? 'copy' : 'copies'}`;
}

export function classroomHeading(alerts) {
  const responses = classroomPending(alerts.filter(row => row.source === 'forms'));
  const direct = alerts.reduce((sum, row) => sum + (row.direct || 0), 0);
  const submissions = classroomPending(alerts) - responses - direct;
  const parts = [];
  if (submissions) parts.push(`${submissions} new Classroom ${submissions === 1 ? 'submission' : 'submissions'}`);
  if (direct) parts.push(`${direct} Slides ${direct === 1 ? 'copy' : 'copies'} with new answers`);
  if (responses) parts.push(`${responses} new quiz ${responses === 1 ? 'response' : 'responses'}`);
  const notes = [];
  if (alerts.some(row => row.consent_required)) notes.push('Review Slides permissions');
  if (alerts.some(row => row.needs_access)) notes.push('Google Drive access needed');
  return [parts.join(' and '), ...notes].filter(Boolean).join(' · ');
}

export function classroomAlertLine({ source, shared, pending, late, resubmitted, direct = 0, needs_access, consent_required }) {
  if (source === 'forms') {
    const parts = [`${pending} ${pending === 1 ? 'response' : 'responses'}`];
    if (resubmitted) parts.push(`${resubmitted} resubmitted`);
    if (shared) parts.push('Shared quiz · May include responses from other classes');
    return parts.join(' · ');
  }
  const parts = [];
  const turnedIn = pending - direct;
  if (turnedIn === 1) {
    const action = resubmitted ? 'Resubmitted' : 'Turned in';
    parts.push(late ? `${action} late` : action);
  } else if (turnedIn > 1) {
    parts.push(`${turnedIn} submissions`);
    if (late) parts.push(`${late} late`);
    if (resubmitted) parts.push(`${resubmitted} resubmitted`);
  }
  if (direct) parts.push(`${direct} ${direct === 1 ? 'copy' : 'copies'} with all answer boxes filled in`);
  if (needs_access) parts.push(driveAccessLine(needs_access));
  if (consent_required) parts.push('Review how Lulia checks Slides automatically');
  return parts.join(' · ');
}

export function classroomAlertHref({ course_id, coursework_id, consent_required, pending, needs_access }) {
  if (!course_id || !coursework_id || (consent_required && !pending && !needs_access)) return '/grades/classroom';
  return `/grades/classroom?course=${encodeURIComponent(course_id)}&work=${encodeURIComponent(coursework_id)}`;
}

// Send exactly the versions the teacher saw, including any collapsed assignments.
// Never send a blanket class dismissal or retry with newer versions.
export function classroomDismissal(classId, alerts) {
  if (!classId || !alerts?.length || alerts.some(alert => !alert.version)) return null;
  return { class_id: classId, versions: alerts.map(alert => alert.version) };
}

export function dismissalNotice(changed) {
  if (!changed) return '';
  const reason = changed === 1 ? 'One alert changed or was already cleared.' : `${changed} alerts changed or were already cleared.`;
  return `${reason} Newer alerts stay on the list.`;
}
