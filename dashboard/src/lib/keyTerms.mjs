// Key terms (Phase 184): a list of the words a unit or a lesson needs and what each means. Plain functions, so the
// Create pane, a material's page and the tests share them.

/** The changes offered under a list. Lines in place of the definitions (or the definitions back) are a new version at
 * once with no model call (`key_terms.layout_from_text` on the server reads the same words); the rest are written by
 * the list's own job, which changes only the words a message names. */
export const KEY_TERMS_CHIPS = ['Use simpler words', 'Add 3 more words', 'Add an example to each word'];

/** Whether the student copy has lines in place of the definitions: a material's page has the content, Create's pane
 * the one field it needs (`definitions` in its artifact summary). */
export function isBlank(assignment) {
  return (assignment?.content_json?.layout?.definitions ?? assignment?.definitions) === 'blank';
}

export function keyTermsChips(assignment) {
  return [{ text: isBlank(assignment) ? 'Put the definitions back' : 'Leave the definitions blank for students' },
    ...KEY_TERMS_CHIPS.map((text) => ({ text }))];
}

/** "30 words" for a list's card; null while it has none. */
export function termCountLine(count) {
  const n = Number(count);
  if (!Number.isFinite(n) || n <= 0) return null;
  return n === 1 ? '1 word' : `${n} words`;
}
