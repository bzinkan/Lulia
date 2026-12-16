// The Library reads the class's curriculum folders and work together. The server returns newest first.

export const CATEGORIES = [
  ['print', 'Worksheets and print materials'],
  ['slides', 'Slides'],
  ['plans', 'Lesson plans'],
  ['activities', 'Online activities'],
  ['games', 'Games'],
];
export const PAGE_SIZE = 12;

/** Keep the curriculum order after the current unit. Count before pagination, including every version.
 * A removed unit or an older API response must never make a material disappear. */
export function unitFolders(units, items, category = '') {
  const byId = new Map(units.map(unit => [unit.id, { ...unit, count: 0 }]));
  const unassigned = { id: 'unassigned', title: 'Unassigned', count: 0 };
  const work = items.map(item => {
    const folder = byId.get(item.unit_id) || unassigned;
    if (!category || category === item.category) folder.count++;
    return { ...item, folder };
  });
  const folders = [...byId.values()].sort((a, b) => Number(b.current) - Number(a.current));
  if (work.some(item => item.folder === unassigned)) folders.push(unassigned);
  return { folders, work };
}

/** What matches the search and the type menu, as one section a kind, each cut to its own page. */
export function workSections(items, { category = '', search = '', shown = {}, folder, recent = false } = {}) {
  const words = search.trim().toLowerCase();
  const matching = items.filter(item => (!folder || folder.id === item.folder?.id)
    && (!category || item.category === category)
    && `${item.title} ${item.label} ${item.folder?.title || ''}`.toLowerCase().includes(words));
  const groups = recent ? [['recent', 'Recently created']] : CATEGORIES;
  const sections = groups.map(([id, heading]) => {
    const all = recent ? matching : matching.filter(item => item.category === id);
    const limit = shown[id] || PAGE_SIZE;
    return { id, heading, entries: all.slice(0, limit), hidden: Math.max(all.length - limit, 0) };
  }).filter(section => section.entries.length);
  return { matching: matching.length, sections };
}

/** The words on a section's Show more: how many the next press adds. */
export function moreLabel(section) {
  return `Show ${Math.min(section.hidden, PAGE_SIZE)} more`;
}
