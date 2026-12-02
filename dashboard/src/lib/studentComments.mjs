// Comments for the student on a marked paper (Phase 137). Plain, so its test reads the same words the page shows.
//
// A comment is for the child: the teacher's own, or Lulia's draft when the teacher pressed Draft comments. The box
// saves as the teacher types; an empty box is no comment. Comments are on or off for a class.

export const COMMENT_MAX = 400;
export const SAVE_AFTER_MS = 700;

/** Who wrote the comment, as the box labels it. */
export function commentLabel(by) {
  return by === 'lulia' ? "Lulia's draft" : 'Your comment';
}

/** What pressing Draft comments did, in one line. */
export function draftNote(r) {
  if (!r || !r.answers) return 'Nothing to draft: no answer on these papers lost points without a comment.';
  const drafted = Number(r.drafted || 0);
  const papers = Number(r.papers || 0);
  const left = Number(r.left || 0);
  const parts = [];
  if (drafted) {
    parts.push(`Lulia drafted ${drafted} ${drafted === 1 ? 'comment' : 'comments'} on ${papers} ${papers === 1 ? 'paper' : 'papers'}`);
  } else {
    parts.push('Lulia drafted no comments');
  }
  if (left) parts.push(`${left} ${left === 1 ? 'answer is' : 'answers are'} left for you to write`);
  return `${parts.join('; ')}. Read them before you hand papers back.`;
}

/** The text to save: one line, trimmed, and null when it has not changed since the last save. */
export function commentToSave(text, saved) {
  const clean = String(text ?? '').split(/\s+/).filter(Boolean).join(' ');
  const before = String(saved ?? '').split(/\s+/).filter(Boolean).join(' ');
  return clean === before ? null : clean;
}
