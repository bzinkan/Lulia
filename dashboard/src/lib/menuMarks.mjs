// The small marks beside a menu entry (Phase 167): what is waiting in the class that is open, never a running total.
// `waiting` is what GET /lulia/today counts for the open class: { papers, draft_week }.

/** The mark for a menu entry, or null: `text` is what shows and `label` is what it means, in words. */
export function menuMark(href, waiting) {
  if (!waiting) return null;
  const papers = Number(waiting.papers) || 0;
  if (href === '/grades' && papers > 0) {
    return { text: papers > 99 ? '99+' : String(papers), label: `${papers} ${papers === 1 ? 'paper' : 'papers'} to review` };
  }
  if (href === '/next-week' && waiting.draft_week) {
    return { text: 'Draft', label: 'A week you previewed is not approved yet' };
  }
  return null;
}
