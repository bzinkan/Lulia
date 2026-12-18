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
