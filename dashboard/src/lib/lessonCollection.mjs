export const extras = [
  ['study_guide', 'Study guide', 'Guided notes and practice'],
  ['task_cards', 'Task cards', 'Six independent tasks'],
  ['vocab_cards', 'Vocabulary cards', 'Six terms with visible definitions'],
  ['homework_packet', 'Homework packet', 'Eight questions over several nights'],
];

const text = value => typeof value === 'string' ? value : '';
const strings = items => Array.isArray(items) ? items.map(text).filter(Boolean) : [];

export function outlineFor(day) {
  const shared = day.lesson_connections || {};
  return {
    objectives: strings(day.learning_objectives).slice(0, 2),
    terms: strings(shared.terms).join(', '),
    evidence: text(shared.evidence),
    example: text(shared.example),
    fact: text(shared.fact),
    visual: text(shared.visual),
    source: text(shared.source),
    additions: extras.map(([id]) => id).filter(id => day.collection_additions?.includes(id)),
  };
}

export function outlinePayload(edit, revision) {
  return {
    ...edit,
    objectives: edit.objectives.map(s => s.trim()).filter(Boolean),
    terms: edit.terms.split(',').map(s => s.trim()).filter(Boolean),
    revision: revision ?? 0,
  };
}

export function previewFormats(day, additions) {
  const core = (day.work_orders || []).filter(order => !order.config?.collection_item);
  return [...new Set([...core.map(order => order.output_template_id), ...additions])].filter(Boolean);
}
