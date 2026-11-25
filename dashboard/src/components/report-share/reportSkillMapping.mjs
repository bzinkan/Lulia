import { catalog } from './reportEvidence.mjs';

export const activities = [
  { id: 'model', label: 'Worked example', instruction: 'Model one worked example and have students explain the steps.' },
  { id: 'practice', label: 'Guided practice', instruction: 'Practice two examples together, then check one independent response.' },
  { id: 'exit-ticket', label: 'Exit ticket', instruction: 'Give a short exit ticket and review the explanations before choosing the next lesson.' },
];

const stateCodes = new Set('AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY'.split(' '));
const subjects = new Map([
  ['math', 'Math'], ['mathematics', 'Math'], ['ela', 'ELA'], ['english', 'ELA'],
  ['english language arts', 'ELA'], ['language arts', 'ELA'], ['science', 'Science'],
  ['social studies', 'Social Studies'], ['history', 'Social Studies'], ['art', 'Art'], ['fine arts', 'Fine Arts'],
  ['music', 'Music'], ['pe', 'PE'], ['health & pe', 'Health & PE'], ['world languages', 'World Languages'],
  ['cte / electives', 'CTE / Electives'],
]);
const validCode = code => typeof code === 'string' && /^(?=.*\d)[a-z\d][a-z\d.()/-]{0,63}$/i.test(code);

export function publishedStandard(standard) {
  return (standard?.tier === 'state' || standard?.tier === 'national') && validCode(standard.code);
}

export function reviewedStandardsResult({ matches = [], fallback, note }) {
  const nearby = fallback?.used === 'adjacent_grade';
  const national = fallback?.used === 'national';
  const grade = nearby ? fallback.used_grade : national ? fallback.grade : null;
  return {
    note: note || '',
    matches: matches.filter(publishedStandard).map(standard => ({
      ...standard,
      matchContext: [
        nearby ? 'Nearby grade' : national ? 'National match' : '',
        grade && 'Grade ' + grade,
        standard.framework_name || fallback?.framework,
      ].filter(Boolean).join(' · '),
    })),
  };
}

export function reportSkillHeadings(evidence) {
  const headings = new Set();
  for (const row of evidence?.rows ?? []) {
    if (row.ambiguous) continue;
    for (const cell of row.cells) {
      if (cell.sourceHeading && cell.status === 'observed') headings.add(cell.sourceHeading);
    }
  }
  for (const aggregate of evidence?.aggregates ?? []) {
    if (aggregate.sourceHeading && !aggregate.conflict) headings.add(aggregate.sourceHeading);
  }
  return [...headings];
}

// Unit names and report headings are display/ranking inputs on the device. Only
// codes from the published class catalog or public matcher results become skills.
export function skillOptions(focus, classCatalog, matches = []) {
  const unitsByCode = new Map();
  const currentId = focus?.current_unit_id;
  if (focus?.source !== 'state') {
    for (const unit of focus?.units ?? []) {
      for (const standard of unit.standards) {
        if (!unitsByCode.has(standard.code) || unit.unit_id === currentId) unitsByCode.set(standard.code, unit);
      }
    }
  }
  const byCode = new Map();
  function addStandard(standard, source) {
    if (!publishedStandard(standard) || byCode.has(standard.code)) return;
    const unit = unitsByCode.get(standard.code);
    const group = unit ? (unit.unit_id === currentId ? 'Current unit' : 'Class curriculum') : source;
    byCode.set(standard.code, {
      id: 'standard:' + standard.code, label: standard.code, description: standard.description || '',
      group, unitName: unit?.name || '',
    });
  }
  for (const unit of focus?.units ?? []) {
    for (const standard of unit.standards) {
      addStandard(standard, 'Class standards');
    }
  }
  for (const standard of classCatalog?.standards ?? []) {
    addStandard(standard, standard.other_grade ? 'Nearby grades' : 'Class standards');
  }
  for (const match of matches) {
    addStandard(match, 'Published standards');
    if (publishedStandard(match) && match.matchContext) byCode.get(match.code).matchContext = match.matchContext;
  }
  const skills = Object.entries(catalog).map(([key, [label]]) => ({
    id: 'skill:' + key, label, description: '', group: 'Instructional skills', unitName: '',
  }));
  return [...byCode.values(), ...skills];
}

const ignoredWords = new Set('and the with for are from into using by how that use'.split(' '));
function words(value) {
  return new Set((value.toLowerCase().match(/[a-z]{2,}/g) || [])
    .filter(word => !ignoredWords.has(word)).map(word => word.replace(/s$/, '').replace(/(?<=.{3})ing$/, '')));
}
const priorities = ['Current unit', 'Class curriculum', 'Class standards', 'Instructional skills', 'Published standards', 'Nearby grades'];

export function rankSkills(heading, options) {
  // Provider skill numbers aren't state standards. Compare the teaching words
  // locally; a match can order suggestions, but cannot confirm one.
  const tokens = words(heading.replace(/^[a-z]{1,3}\.\d+\s+/i, ''));
  const scored = options.map(option => {
    const candidate = words(option.label + ' ' + option.description);
    const overlap = [...tokens].filter(word => candidate.has(word)).length;
    return { option, overlap, priority: priorities.indexOf(option.group) };
  });
  scored.sort((a, b) => b.overlap - a.overlap || a.priority - b.priority || a.option.label.localeCompare(b.option.label));
  return scored.map(entry => entry.option);
}

function selectedLabel(id, options) {
  if (!options.some(option => option.id === id)) return null;
  if (id.startsWith('skill:')) return catalog[id.slice(6)]?.[0] ?? null;
  const code = id.slice(9);
  return id.startsWith('standard:') && validCode(code) ? code : null;
}

// Called only by the teacher's explicit search button. No free-text argument:
// even a provider code that looks like a public standard must come from options.
export function matchingPath(id, options, classCatalog) {
  const topic = selectedLabel(id, options);
  const grade = String(classCatalog?.class_grade ?? '').trim();
  const subject = subjects.get(classCatalog?.subject?.trim().toLowerCase());
  const state = classCatalog?.state_code?.toUpperCase();
  if (!topic || !/^(Pre-K|K|[1-9]|1[0-2])$/i.test(grade) || !subject || !stateCodes.has(state)) return null;
  const params = new URLSearchParams({ topic, grade, subject, state_code: state });
  return '/api/v1/standards/match?' + params.toString();
}

export function confirmSkill(id, activityId, options) {
  const label = selectedLabel(id, options);
  const activity = activities.find(choice => choice.id === activityId);
  if (!label || !activity) return null;
  const method = id.startsWith('skill:') && activityId === 'model' ? catalog[id.slice(6)][2] : '';
  const matchContext = options.find(option => option.id === id)?.matchContext;
  return { id, label, activityId, action: method || activity.instruction, ...(matchContext && { matchContext }) };
}
