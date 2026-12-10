// The Library's Created work list, grouped by kind. Each kind keeps its own first page and its own
// Show more, so a week of new slides never pushes a class's worksheets out of sight.

export const CATEGORIES = [
  ['print', 'Worksheets and print materials'],
  ['slides', 'Slides'],
  ['plans', 'Lesson plans'],
  ['activities', 'Online activities'],
  ['games', 'Games'],
];
export const PAGE_SIZE = 12;

/** What matches the search and the type menu, as one section a kind, each cut to its own page. */
export function workSections(items, { category = '', search = '', shown = {} } = {}) {
  const words = search.trim().toLowerCase();
  const matching = items.filter(item => (!category || item.category === category)
    && `${item.title} ${item.label}`.toLowerCase().includes(words));
  const sections = CATEGORIES.map(([id, heading]) => {
    const all = matching.filter(item => item.category === id);
    const limit = shown[id] || PAGE_SIZE;
    return { id, heading, entries: all.slice(0, limit), hidden: Math.max(all.length - limit, 0) };
  }).filter(section => section.entries.length);
  return { matching: matching.length, sections };
}

/** The words on a section's Show more: how many the next press adds. */
export function moreLabel(section) {
  return `Show ${Math.min(section.hidden, PAGE_SIZE)} more`;
}
