// A diagram selection belongs to one reviewed preview. It travels only with explicit approval.
export function diagramScope(plan, classId) {
  return JSON.stringify([classId, plan?.plan_id, plan?.revision ?? 0]);
}

export function diagramApproval(draft, scope, classId) {
  if (!draft) return {};
  if (draft.scope !== scope) return { problem: 'The preview changed. Choose shared diagrams again or return to automatic.' };
  if (draft.items.some(item => !item.days.length)) return { problem: 'Choose at least one lesson for each diagram.' };
  return { payload: { class_id: classId, items: draft.items.map(({ diagram, digest, display, days }) =>
    ({ diagram, digest, display, days })) } };
}

export function selectDiagram(previous, art) {
  return {
    diagram: art.diagram,
    digest: art.digest,
    display: previous?.display === 'ink' || !art.colour ? 'ink' : 'colour',
    days: previous?.days || [],
  };
}

export function diagramDay(item, day) {
  return { ...item, days: item.days.includes(day) ? item.days.filter(key => key !== day) : [...item.days, day] };
}

export function hasSharedDiagrams(pack) {
  const figures = pack?.plan_data?.figures;
  return Boolean(pack?.plan_id && pack.status === 'complete' && figures?.source === 'library'
    && Array.isArray(figures.items) && figures.items.length);
}

const previewImage = value => typeof value === 'string' && value.length < 500000
  && /^data:image\/jpeg;base64,\/9j\/[a-zA-Z0-9+/]+={0,2}$/.test(value);
const text = value => typeof value === 'string' && !!value.trim();
const weekdays = ['mon', 'tue', 'wed', 'thu', 'fri'];

// A completed pack can change only the presentation of its original figure. The server signs
// the exact set of linked materials and rechecks that none has since been used.
export function packDiagramChoices(pack, response) {
  if (!hasSharedDiagrams(pack) || !Array.isArray(response?.items)) return null;
  const choices = [];
  for (const item of response.items) {
    const original = pack.plan_data.figures.items.find(figure => figure.letter === item?.letter);
    if (!original || !text(item?.letter) || !text(item.title) || !text(item.review)
        || !['ink', 'colour'].includes(item.display) || original.display !== item.display
        || choices.some(other => other.letter === item.letter)
        || !previewImage(item.ink) || !previewImage(item.colour) || item.ink === item.colour
        || !Array.isArray(item.affected) || !item.affected.length) return null;
    const groups = new Map();
    for (const entry of item.affected) {
      if (!weekdays.includes(entry?.day) || !text(entry.material) || typeof entry.support !== 'boolean') return null;
      if (!groups.has(entry.day)) groups.set(entry.day, []);
      groups.get(entry.day).push(entry.support ? entry.material + ' · support copy' : entry.material);
    }
    const next = item.display === 'ink' ? 'colour' : 'ink';
    choices.push({
      letter: item.letter, title: item.title, display: item.display, next,
      before: item[item.display], after: item[next], review: item.review, count: item.affected.length,
      days: weekdays.filter(day => groups.has(day)).map(day => ({ day, materials: groups.get(day) })),
    });
  }
  return choices;
}

export function packDiagramChange(classId, choice, loaded, confirmed) {
  if (!classId || !choice || !confirmed || !loaded.before || !loaded.after) return null;
  return { class_id: classId, letter: choice.letter, display: choice.next, review: choice.review };
}
