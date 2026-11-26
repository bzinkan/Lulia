import {validReportPeriod} from './reportImport.mjs';

export function laterWindow(before, after) {
  return !!before && !!after && validReportPeriod(before.date_from,before.date_to) &&
    validReportPeriod(after.date_from,after.date_to) && after.date_to > before.date_to &&
    (after.date_from > before.date_to || after.date_from === before.date_from);
}

export function compareGoal(first, latest, target, provider) {
  if (!Number.isFinite(latest)) return 'Check the same item in a later export before changing this goal.';
  const delta = Number((latest - first).toFixed(2));
  const unit = provider === 'quill' ? 'percentage point' : 'SmartScore point';
  const direction = delta === 0 ? 'Score unchanged.' : (delta > 0 ? 'Up ' : 'Down ') + Math.abs(delta) +
    ' ' + unit + (Math.abs(delta) === 1 ? '' : 's') + '.';
  const practice = latest >= target ? 'Target met. Check this skill with an independent example before moving on.' :
    delta > 0 ? 'Continue practice on this item toward the saved target.' :
      'Review one worked example together, then try the same skill independently.';
  return direction + ' ' + practice;
}

export function classGoalScores(baseline, students) {
  const current = new Map(students.map(student => [student.student_id,student]));
  const scores = {};
  for (const goal of baseline.students) {
    if (goal.status !== 'reviewed') continue;
    const row = current.get(goal.student_id);
    const item = row?.ixlItems.find(entry => entry.skill === goal.skill);
    if (item && (!item.date || item.date > baseline.date_to)) {
      scores[goal.student_id] = {skill:item.skill,score:item.score};
    }
  }
  return scores;
}

export function periodLabel({date_from, date_to}) {
  return date_from === date_to ? date_to : date_from + ' through ' + date_to;
}
