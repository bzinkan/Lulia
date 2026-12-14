// These calculations stay in the signed-in teacher's Grades screen. Nothing in the
// reading (including the page's title) is a suggested prompt for Create.
import { parseScore } from './scoreFile.mjs';

export async function readerPreview(request, classId, file, title, signal) {
  const form = new FormData();
  form.append('file', file);
  form.append('source', 'reader-table');
  form.append('support_review', 'true');
  form.append('assignment_title', title);
  const response = await request('/api/v1/gradebook/classes/' + encodeURIComponent(classId) + '/score-file/read', {
    method: 'POST', body: form, signal,
  });
  if (!response.ok) throw new Error('Open the report again and check the class, student names and score format.');
  return response.json();
}

export function ixlReading(grid, skill, matches, roster = []) {
  const scores = new Map();
  const repeated = new Set();
  for (const { id, score } of skill.cells) {
    if (scores.has(id)) repeated.add(id);
    scores.set(id, score);
  }
  return {
    roster: roster.map(r => ({ name: r.display_name })),
    people: grid.students.map(s => ({ key: s.id, name: s.name, student_id: matches[s.id], repeated: repeated.has(s.id) })),
    columns: [{ title: skill.name, kind: 'smartscore', values: Object.fromEntries(scores) }],
  };
}

export function reviewScores(reading, cutoff) {
  const limit = Number(cutoff);
  if (!String(cutoff ?? '').trim() || !Number.isFinite(limit) || limit <= 0 || limit > 100) {
    return { error: 'Choose a cutoff greater than 0 and at most 100.' };
  }
  const column = reading.columns[0];
  const smart = column.kind === 'smartscore';
  const below = [];
  const exceptions = (reading.conflicts || []).map(name => ({ name, reason: 'Duplicate' }));
  const matches = new Map();
  for (const p of reading.people) {
    if (p.student_id) matches.set(p.student_id, 1 + (matches.get(p.student_id) || 0));
  }
  let valid = 0;
  for (const { key, name, student_id, repeated } of reading.people) {
    const raw = column.values[key];
    let reason = '';
    if (repeated || matches.get(student_id) > 1) reason = 'Duplicate';
    else if (!student_id) reason = 'Unmatched';
    else if (raw == null || raw === '') reason = 'Blank';
    else if (raw === 'Excused') reason = 'Excused';
    else {
      const [kind, score, whole = 100] = parseScore(raw) || [];
      if (!Number.isFinite(score) || score > whole || (smart
        ? kind !== 'number' || !Number.isInteger(score)
        : kind !== column.kind || whole !== column.out_of)) reason = 'Invalid';
      else {
        valid++;
        const delta = limit * whole - score * 100;
        if (delta > Number.EPSILON * 4 * Math.max(limit * whole, score * 100)) below.push({ name, evidence: smart ? 'SmartScore ' + raw : raw });
      }
    }
    if (reason) exceptions.push({ name, reason });
  }
  return { below, valid, exceptions };
}

function words(text) {
  return String(text || '').normalize('NFKD').toLowerCase().replace(/\p{M}/gu, '').match(/[\p{L}\p{N}]+/gu) || [];
}

export function preparePractice(classId, value, reading) {
  const skill = String(value || '').trim();
  if (!classId || !skill || skill.length > 160 || !/\p{L}/u.test(skill)) return { error: 'Enter the skill you want to reteach.' };
  const names = [...reading.people, ...(reading.roster || [])].map(p => p.name).concat(reading.conflicts || []);
  const privateWords = new Set(names.flatMap(words).filter(w => w.length > 1));
  const result = /\b(?:smartscore|scored?|earned|student|pupil|id)\s*(?:id|is|of)?\s*[:=#-]?\s*\d|\d\s*(?:\/|out of)\s*\d+\s+on\b/iu;
  if (words(skill).some(w => privateWords.has(w)) || result.test(skill) || /@|https?:|[\r\n]|\d\s*%|\d{7}/iu.test(skill)) {
    return { error: 'Enter just the skill. Leave out student names, contact details and scores.' };
  }
  return { body: { class_id: classId, action: 'make', template_id: 'worksheet', student_support: 'tutorial', message: skill } };
}
