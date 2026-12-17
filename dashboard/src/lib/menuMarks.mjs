// The small marks beside a menu entry (Phase 167): what is waiting in the class that is open, never a running total.
// `waiting` is what GET /lulia/today counts for the open class: { papers, draft_week }.
import { classroomHeading, classroomWaiting } from './classroomAlerts.mjs';

/** The mark for a menu entry, or null: `text` is what shows and `label` is what it means, in words. */
export function menuMark(href, waiting, classroomAlerts) {
  if (href === '/grades') {
    const papers = Number(waiting?.papers) || 0;
    const pending = classroomWaiting(classroomAlerts);
    const count = papers + pending;
    if (!count) return null;
    const labels = [];
    if (papers) labels.push(`${papers} ${papers === 1 ? 'paper' : 'papers'} to review`);
    if (pending) labels.push(classroomHeading(classroomAlerts));
    return { text: count > 99 ? '99+' : String(count), label: labels.join(' and ') };
  }
  if (href === '/next-week' && waiting?.draft_week) {
    return { text: 'Draft', label: 'A week you previewed is not approved yet' };
  }
  return null;
}
