export const emptyDrafts = { growthEdits: {}, gradeEdits: {}, growthChecks: {}, gradeChecks: {} };

export function draftReducer(state, { type, key, value }) {
  switch (type) {
    case 'reset': return emptyDrafts;
    case 'recalculateGrades': return { ...state, gradeEdits: {}, gradeChecks: {} };
    case 'editGrowth': return { ...state, growthEdits: { ...state.growthEdits, [key]: value }, growthChecks: { ...state.growthChecks, [key]: null } };
    case 'editGrade': return { ...state, gradeEdits: { ...state.gradeEdits, [key]: value }, gradeChecks: { ...state.gradeChecks, [key]: null } };
    case 'verifyGrowth': return { ...state, growthChecks: { ...state.growthChecks, [key]: value } };
    case 'verifyGrade': return { ...state, gradeChecks: { ...state.gradeChecks, [key]: value } };
    default: return state;
  }
}

export function hasDraftWork(drafts) {
  return Object.keys(drafts.growthEdits).length > 0 || Object.keys(drafts.gradeEdits).length > 0
    || Object.values(drafts.growthChecks).some(Boolean) || Object.values(drafts.gradeChecks).some(Boolean);
}

function observedIdentity(cell) {
  return [cell.sourceHeading, cell.heading, cell.type, cell.value, cell.maximum, cell.status];
}

export function gradeForReview(grade, drafts, possible) {
  const points = drafts.gradeEdits[grade.id] ?? grade.draft;
  const eligible = grade.status === 'observed' && Number.isFinite(grade.draft) && Number.isFinite(possible) && possible > 0
    && points !== '' && Number.isFinite(Number(points)) && Number(points) >= 0 && Number(points) <= possible;
  const signature = JSON.stringify([grade.label, ...observedIdentity(grade), grade.draft, points, possible]);
  return { ...grade, points, possible, signature, eligible, reviewed: eligible && drafts.gradeChecks[grade.id] === signature };
}

export function growthForReview(row, drafts) {
  const key = JSON.stringify([row.id, row.skill, row.evidence.sourceHeading ?? row.evidence.heading]);
  const text = drafts.growthEdits[key] ?? row.plan;
  const eligible = row.evidence.status === 'observed' && Boolean(text.trim());
  const signature = JSON.stringify([row.label, ...observedIdentity(row.evidence), row.metric, row.plan, text]);
  return { ...row, key, text, eligible, signature, reviewed: eligible && drafts.growthChecks[key] === signature };
}

export function reviewedText(mode, rows) {
  const selected = rows.filter((row) => row.reviewed);
  if (!selected.length) return '';
  const growth = mode === 'growth';
  const title = growth ? 'Draft growth plans' : 'Draft grades';
  const entries = selected.map((row) => growth ? row.label + ' · ' + row.skillLabel + '\n' + row.text
    : row.label + ' · ' + row.heading + '\n' + row.points + ' / ' + row.possible + ' points');
  return [title + ' · ' + selected.length + ' reviewed', ...entries].join('\n\n');
}
