export function scopedInsight(data, classId, assignmentId) {
  const insight = data?.insight;
  if (data?.class_id !== classId || !insight?.assignment_id ||
      (assignmentId && assignmentId !== insight.assignment_id)) return null;
  return insight;
}

// "lost_points" counts papers below full credit, including partial credit.
export function insightEvidence({ lost_points, marked, shared_count, waiting }) {
  const lines = [`${lost_points} of ${marked} approved papers earned less than full credit.`];
  if (shared_count) lines.push(`Of those, ${shared_count} had the same answer.`);
  if (waiting) lines.push(`${waiting} more ${waiting === 1 ? 'paper is' : 'papers are'} awaiting approval.`);
  return lines.join(' ');
}
