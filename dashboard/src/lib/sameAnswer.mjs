export const MAX_APPROVE_BATCH = 200;

export function paperCount(count) {
  return count + (count === 1 ? ' paper' : ' papers');
}

export function questionReviewHref(assignmentId, classId, waiting) {
  if (!assignmentId || !classId || waiting < 2) return null;
  return '/grades/questions/' + assignmentId + '?class=' + encodeURIComponent(classId);
}

export function groupMarkOptions(possible, draft) {
  const total = Number(possible);
  const half = total / 2;
  const options = [{ points: 0, label: 'None' }];
  if (Number.isInteger(half * 2)) options.push({ points: half, label: 'Half' });
  options.push({ points: total, label: 'Full' });
  if (draft != null && !options.some((option) => option.points === Number(draft))) {
    options.push({ points: Number(draft), label: 'Keep ' + Number(draft) });
  }
  return options.map((option) => ({ ...option, suggested: draft != null && option.points === Number(draft) }));
}

export function undoMessage({ restored, skipped }) {
  if (!skipped) return paperCount(restored) + (restored === 1 ? ' was restored.' : ' were restored.');
  return paperCount(restored) + ' restored. ' + paperCount(skipped) + ' kept their current marks.';
}
