/**
 * What a window with a Save holds that closing it would lose. A window asks before it closes (backdrop, Escape, X or
 * Cancel) only while this says the teacher entered something not saved yet; a window opened and closed untouched
 * closes at once.
 */

/** A value as text that ignores the order of an object's keys and the spaces around words. */
export function stableKey(value) {
  return JSON.stringify(settle(value));
}

function settle(value) {
  if (typeof value === 'string') return value.trim();
  if (Array.isArray(value)) return value.map(settle);
  if (value instanceof Set) return [...value].map(settle).sort();
  if (value && typeof value === 'object') {
    const out = {};
    for (const key of Object.keys(value).sort()) {
      if (value[key] !== undefined) out[key] = settle(value[key]);
    }
    return out;
  }
  return value ?? null;
}

/** Whether what a window holds now differs from what it opened with. Spaces around words are not a change. */
export function changedFrom(before, now) {
  return stableKey(before) !== stableKey(now);
}

/** Whether a value holds anything the teacher entered: words, a ticked item, a chosen file. */
export function hasEntries(value) {
  if (value == null || value === false) return false;
  if (typeof value === 'string') return value.trim().length > 0;
  if (typeof value === 'number') return true;
  if (Array.isArray(value)) return value.some(hasEntries);
  if (value instanceof Set || value instanceof Map) return value.size > 0;
  if (typeof value === 'object') return Object.values(value).some(hasEntries);
  return Boolean(value);
}

/** The question's words. `what` names what is not saved, as it reads mid-sentence ("this unit", "your quarters");
 * without it the window speaks of changes. */
export function closeWords(what = '') {
  const thing = String(what || '').trim() || 'your changes';
  return {
    title: 'Close without saving?',
    body: `You have not saved ${thing} yet. If you close this window now, what you entered is lost.`,
    keep: 'Keep editing',
    leave: 'Close without saving',
  };
}
