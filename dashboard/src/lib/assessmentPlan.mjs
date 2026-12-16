// Assessment purpose is independent of the file students receive. Empty fields
// follow the current grade, level and allocations until the teacher overrides them.
export const PURPOSES = [
  { id: 'quiz', label: 'Quiz', counts: [5, 6, 7, 8], weight: 1 },
  { id: 'unit_test', label: 'Unit test', counts: [10, 12, 16, 20], weight: 1.5 },
  { id: 'exam', label: 'Cumulative exam', counts: [15, 20, 25, 30], weight: 2 },
];

export const FORMATS = [
  { id: 'multiple_choice', label: 'Multiple choice' },
  { id: 'multi_select', label: 'Select all that apply' },
  { id: 'short_answer', label: 'Short answer' },
  { id: 'open_response', label: 'Extended response' },
  { id: 'performance', label: 'Demonstration or drawing' },
];

export function assessmentLabel(purpose) {
  return PURPOSES.find(p => p.id === purpose)?.label || 'Quiz';
}

function gradeBand(grade) {
  const label = String(grade ?? '').trim();
  if (/^(?:grades?\s*)?(?:k|kindergarten|pre-?k)\b/i.test(label)) return 0;
  const n = /^(?:grades?\s*)?(\d{1,2})(?:st|nd|rd|th)?\b/i.exec(label)?.[1];
  if (!n && /\b(?:high school|hs|ap|ib|level [1-4]|algebra|geometry|calculus|statistics|english \d+|biology|chemistry|physics|anatomy|environmental science|earth & space science|computer science|economics|geography|psychology|sociology|government|history|choir|band|music theory|theatre|drama|visual art)\b/i.test(label)) return 3;
  return n <= 2 ? 0 : n <= 5 ? 1 : n <= 8 ? 2 : n <= 12 ? 3 : 1;
}

const present = value => value != null && value !== '';
const within = (n, low, high) => Number.isInteger(n) && n >= low && n <= high;

// Allocate the remainder only to blank cells. Explicit teacher edits stay
// fixed even when another skill is added or the overall target changes.
function split(total, values, minimums) {
  const result = values.map((value, i) => present(value) ? Number(value) : minimums[i]);
  const remaining = total - result.reduce((a, b) => a + b, 0);
  const spaces = values.filter(value => !present(value)).length;
  if (remaining < 0 || (!spaces && remaining !== 0)
    || result.some((n, i) => !within(n, minimums[i], total))) return null;
  if (!spaces) return result;
  let extra = remaining % spaces;
  return result.map((n, i) => present(values[i]) ? n : n + Math.floor(remaining / spaces) + (extra-- > 0 ? 1 : 0));
}

export function assessmentPlan(draft, { grade, level = 'on_grade', quizCount } = {}) {
  const d = draft || {};
  const band = gradeBand(grade);
  const purpose = PURPOSES.find(p => p.id === d.purpose) || PURPOSES[0];
  const count = present(d.question_count) ? Number(d.question_count)
    : purpose.id === 'quiz' && within(quizCount, 1, 50) ? quizCount : purpose.counts[band];
  const points = present(d.total_points) ? Number(d.total_points) : Math.ceil(count * purpose.weight);
  const formats = FORMATS.map(f => f.id).filter(id => d.formats?.includes(id));
  const counts = formats.length ? split(count, formats.map(id => d.format_counts?.[id]), formats.map(() => 1)) : [];
  const byFormat = Object.fromEntries(formats.map((id, i) => [id, counts?.[i]]));
  const estimated = Math.ceil(count * (purpose.id === 'quiz' ? 1 : 1.5)
    + (points - count) / 2 + 2 * ((byFormat.open_response || 0) + (byFormat.performance || 0)));
  const minutes = present(d.minutes) ? Number(d.minutes) : Math.min(240, estimated);
  const rows = d.skills || [];
  const qs = split(count, rows.map(row => row.question_count), rows.map(() => 1));
  const pts = qs && split(points, rows.map(row => row.points), qs);
  const skills = rows.map(({ name, code }, i) => ({
    name: name.trim(), ...(code ? { code } : {}), question_count: qs?.[i], points: pts?.[i],
  }));
  let error = '';
  if (!within(count, 1, 50)) error = 'Choose 1 to 50 questions.';
  else if (!within(points, count, 500)) error = `Choose ${count} to 500 points, at least one per question.`;
  else if (!within(minutes, 1, 240)) error = 'Choose 1 to 240 minutes.';
  else if (skills.some(skill => !skill.name || skill.name.length > 180)) error = 'Name each skill in 180 characters or fewer.';
  else if (new Set(skills.map(skill => skill.name.toLowerCase())).size < skills.length) error = 'Use a different name for each skill.';
  else if (rows.length && !qs) error = `Split ${count} questions across skills, at least one per skill. Clear a number to split automatically.`;
  else if (rows.length && !pts) error = `Split ${points} points across skills, at least one per question. Clear a number to split automatically.`;
  else if (!counts) error = `Split ${count} questions across formats, at least one per format. Clear a number to split automatically.`;
  const plan = { purpose: purpose.id, minutes, question_count: count, total_points: points, level: d.level || level,
    skills, formats, ...(formats.length ? { format_counts: byFormat } : {}) };
  return { plan, error, estimated, sessions: Math.max(minutes, estimated) > [15, 30, 45, 60][band] };
}

const skillName = value => typeof value === 'string' ? value.trim().replace(/\s+/g, ' ').slice(0, 180).trim() : '';

// Keep only the curriculum fields used in a plan. Each entry must have been
// explicitly marked taught. A class's sheets and student data never travel.
export function taughtSkills(data) {
  return Object.values(data?.standards || {}).filter(s => s?.taught === true && s.code && s.code.length <= 100)
    .map(s => ({ code: s.code, name: skillName(s.description) || s.code }))
    .sort((a, b) => a.code.localeCompare(b.code, undefined, { numeric: true }));
}

// Lesson names disambiguate the options on screen. Only the selected learning
// goal goes into the draft. Keep the most recent occurrence of repeated goals.
export function lessonSkills(data) {
  const seen = new Set();
  const options = [];
  for (const skill of Array.isArray(data?.skills) ? data.skills : []) {
    const name = skillName(skill?.name);
    if (!name || seen.has(name.toLowerCase())) continue;
    seen.add(name.toLowerCase());
    options.push({ name, lesson: skillName(skill.lesson) });
  }
  return options;
}

export function toggleFormat(draft, id) {
  const formats = draft?.formats || [];
  const counts = { ...draft?.format_counts };
  delete counts[id];
  return { ...draft, format_counts: counts,
    formats: formats.includes(id) ? formats.filter(f => f !== id) : [...formats, id] };
}

// Only dates, standard/lesson references and delivery leave the Make dialog.
// The teacher builds the plan in Create, outside the URL and browser storage.
export function assessmentLink(turn, purpose, classes) {
  if (turn?.template_id !== 'quiz_test' || !PURPOSES.some(p => p.id === purpose)
    || !classes.some(c => c.class_id === turn.class_id)) return null;
  const { google, file, student_support, ...source } = turn;
  return { kind: google === 'form' ? 'google_form' : 'quiz_test', file: google || file,
    studentSupport: student_support, source, plan: { purpose } };
}
