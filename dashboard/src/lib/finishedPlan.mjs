// Finish polling even when some workers timed out. Older plans counted failures as complete.
export function finishedPlan(planId, data) {
  if (!['complete', 'partial'].includes(data?.status)) return null;
  const progress = data.plan_data?.generation_progress;
  const assignments = Array.isArray(progress?.assignments) ? progress.assignments : [];
  const ready = assignments.filter(a => ['complete', 'ready', 'completed'].includes(a.status)).length;
  const total = Math.max(progress?.total || 0, assignments.length);
  const partial = data.status === 'partial' || ready < total;
  const summary = partial
    ? `${ready} of ${total} materials ready. Check the list for unfinished items.`
    : `Plan approved with ${ready} ${ready === 1 ? 'material' : 'materials'} ready.`;
  return { plan_id: planId, status: partial ? 'partial' : 'complete', assignments, summary };
}
