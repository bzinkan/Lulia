export const extras = [
  ['slide_deck', 'Teaching slides', '11 slides to teach and model the lesson'],
  ['key_terms', 'Guided notes', 'Six terms with writing lines and a teacher copy'],
  ['study_guide', 'Study guide', 'A worked example and guided practice'],
  ['task_cards', 'Task cards', 'Six independent tasks'],
  ['vocab_cards', 'Vocabulary cards', 'Six terms with visible definitions'],
  ['homework_packet', 'Homework packet', 'Eight questions over several nights'],
];

export const lessonCore = ['warm_up', 'teacher_guide', 'worksheet', 'student_slides', 'exit_ticket', 'quiz_test'];
export const supportProfiles = {
  iep_reading_reduced: 'Reduced reading and fewer questions',
  '504_extended_time': 'Fewer questions, larger type and checklist',
  ell_beginner: 'Beginning English with sentence starters',
  ell_intermediate: 'Intermediate English with a glossary',
  gifted_enriched: 'Enrichment and extension questions',
};
const adaptable = new Set(['worksheet', 'warm_up', 'student_slides', 'exit_ticket', 'quiz_test',
  'study_guide', 'task_cards', 'homework_packet']);

export function versionTargets(days, plan) {
  if (!plan?.day_shape?.by_lesson || plan.reader_lesson_date) return [];
  return days.flatMap(item => {
    const day = item.day?.toLowerCase().slice(0, 3);
    if (!day || plan.humanities_days?.[day]) return [];
    const types = (item.work_orders || []).map(wo => wo.output_template_id);
    return types.filter(k => adaptable.has(k) && types.indexOf(k) === types.lastIndexOf(k))
      .map(template => ({ day, template, id: `${day}/${template}` }));
  });
}

export function versionPayload(targets, choices) {
  return targets.flatMap(({ day, template, id }) => {
    const profiles = Object.keys(supportProfiles).filter(p => choices[id]?.includes(p));
    return profiles.length ? [{ day, template, profiles }] : [];
  });
}

export function coreFor(day) {
  const formats = (day.work_orders || []).filter(o => !o.config?.collection_item)
    .map(o => ['morning_work', 'homework_packet'].includes(o.output_template_id) ? 'worksheet' : o.output_template_id);
  return lessonCore.filter(k => formats.includes(k));
}

const text = value => typeof value === 'string' ? value : '';
const strings = items => Array.isArray(items) ? items.map(text).filter(Boolean) : [];

// This record belongs to the approved source, never to the editable outline.
// Omit the whole table if a preview would drop a heading, cell or row.
export function lessonEvidence(day) {
  const { record, caption } = day?.lesson_connections || {};
  if (!Array.isArray(record) || record.length < 2 || record.length > 9) return null;
  const [headings, ...rows] = record;
  if (!Array.isArray(headings) || headings.length < 2 || headings.length > 5 ||
    !headings.every(cell => text(cell).trim())) return null;
  if (!rows.every(row => Array.isArray(row) && row.length === headings.length &&
    row.every(cell => typeof cell === 'string' || Number.isFinite(cell)))) return null;
  return { headings, rows, caption: text(caption).trim() || 'Lesson data' };
}

// Use the print renderer's validated dimensions. Never infer shapes from the prompt.
export function measurementPreview(day) {
  const source = lessonEvidence(day);
  const { rectangles, unit } = day?.measurement_preview || {};
  if (!source || source.headings.length !== 3 || !Array.isArray(rectangles) ||
      rectangles.length !== source.rows.length || !['mm', 'cm', 'm', 'km', 'in', 'ft', 'yd', 'mi', 'unit'].includes(unit)) return null;
  const valid = n => Number.isInteger(n) && n >= 1 && n <= 20;
  const names = new Set();
  for (const [i, grid] of rectangles.entries()) {
    const { name, columns, rows } = grid || {};
    if (!text(name).trim() || name.length > 28 || names.has(name.toLowerCase()) || !valid(columns) || !valid(rows)) return null;
    const row = source.rows[i];
    const values = row.filter(v => v !== name).map(Number);
    if (values.length !== 2 || !((values[0] === columns && values[1] === rows) ||
      (values[1] === columns && values[0] === rows))) return null;
    names.add(name.toLowerCase());
  }
  // All panels share one cell size, even when the longest side is vertical.
  const longest = Math.max(...rectangles.flatMap(grid => [grid.columns, grid.rows]));
  return { rectangles, unit, cell: Math.min(18, Math.floor(180 / longest)) };
}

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

export function previewFormats(day, additions, selected) {
  const core = (day.work_orders || []).filter(order => !order.config?.collection_item);
  const formats = core.map(order => order.output_template_id);
  const result = !selected ? formats : [
    ...formats.filter(k => !lessonCore.includes(k)),
    ...selected.filter(k => k !== 'worksheet' || !formats.some(t => ['morning_work', 'homework_packet'].includes(t))),
  ];
  return [...new Set([...result, ...additions])].filter(Boolean);
}
