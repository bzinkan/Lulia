// A failed generated assessment is still editable. Imported quizzes can carry
// cautions about transcribed answers without being held by the server.
export function assessmentReview(assignment) {
  const trust = assignment?.trust || {};
  const qa = assignment?.qa_report || {};
  const isAssessment = assignment?.output_template_id === 'quiz_test';
  const plan = isAssessment && !qa.from_file ? assignment.work_order?.assessment_plan : null;
  const report = qa.assessment || {};
  const unique = lines => [...new Set(lines.filter(line => typeof line === 'string' && line.trim()))];
  const issues = unique([
    ...(report.issues || []),
    ...(trust.check_these || []).map(c => c.what),
  ]);
  const advisories = unique([...(plan?.notes || []), ...(report.advisories || [])]);
  const teacherScored = [...new Set(report.teacher_scored || [])];
  const blocked = trust.release_blocked ?? Boolean(isAssessment && !qa.from_file &&
    (qa.approved === false || trust.key_problems || report.issues?.length));
  const needsReview = Boolean(blocked || trust.key_problems || issues.length || qa.approved === false);
  const coverage = (plan?.skills || []).map(skill => ({
    ...skill, actual: report.coverage?.find(row => row.name === skill.name),
  }));
  return { isAssessment, plan, blocked, needsReview, issues, advisories, coverage, teacherScored };
}

export function applyKeyCheck(assignment, id, response) {
  if (assignment?.assignment_id !== id || !response?.trust) return assignment;
  return { ...assignment, trust: response.trust, qa_report: response.qa_report ?? assignment.qa_report };
}
