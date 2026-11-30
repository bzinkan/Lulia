// Shared constants and date helpers for the teacher calendar (Phase 50).

export const DAY_TYPES = [
  { id: 'school_day',               label: 'School day', color: '#6BA08A' },
  { id: 'half_day',                 label: 'Half day',   color: '#B8891F' },
  { id: 'no_school',                label: 'No school',  color: '#94A3B8' },
  { id: 'holiday',                  label: 'Holiday',    color: '#EF4444' },
  { id: 'professional_development', label: 'PD day',     color: '#8B5CF6' },
  { id: 'snow_day',                 label: 'Snow day',   color: '#3B82F6' },
  { id: 'break',                    label: 'Break',      color: '#F97316' },
];
export const DAY_TYPE_BY_ID = Object.fromEntries(DAY_TYPES.map(t => [t.id, t]));

export const ITEM_KINDS = [
  { id: 'note',     label: 'Note',     color: '#E9C93F' },
  { id: 'reminder', label: 'Reminder', color: '#D86C52' },
  { id: 'meeting',  label: 'Meeting',  color: '#4E8C96' },
  { id: 'event',    label: 'Event',    color: '#8C5A82' },
];
export const ITEM_KIND_BY_ID = Object.fromEntries(ITEM_KINDS.map(k => [k.id, k]));

// output_template_id → [letter, colour, label]
const MATERIALS = {
  worksheet:       ['W', '#6BA08A', 'Sheet'],
  quiz_test:       ['Q', '#4E8C96', 'Quiz'],
  quiz:            ['Q', '#4E8C96', 'Quiz'],
  exit_ticket:     ['E', '#C3787E', 'Exit ticket'],
  slide_deck:      ['S', '#DAB04E', 'Slides'],
  slides:          ['S', '#DAB04E', 'Slides'],
  task_cards:      ['T', '#8C5A82', 'Task cards'],
  homework_packet: ['P', '#78503C', 'Packet'],
  study_guide:     ['G', '#4E8C96', 'Study guide'],
  own_sheet:       ['Y', '#9A6B4E', 'Your own sheet'],
};
export function materialKind(templateId, delivery) {
  // Student slides are a sheet of questions given as slides (Phase 85).
  if (delivery === 'student_slides') return ['S', '#DAB04E', 'Student slides'];
  if (MATERIALS[templateId]) return MATERIALS[templateId];
  const label = String(templateId || 'Material').replace(/_/g, ' ');
  return [label.charAt(0).toUpperCase(), '#9A8678', label.charAt(0).toUpperCase() + label.slice(1)];
}

// Local-date helpers. toISOString() is UTC and shifts the day west of UTC.
export function iso(d) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}
export function fromIso(s) { return new Date(`${s}T00:00:00`); }
export function addDays(d, n) { const x = new Date(d); x.setDate(x.getDate() + n); return x; }
export function mondayOf(d) {
  const x = new Date(d.getFullYear(), d.getMonth(), d.getDate());
  const dow = x.getDay();                      // Sun = 0
  return addDays(x, dow === 0 ? -6 : 1 - dow);
}
// The school week to open on: this week, or next week once it is the weekend.
export function currentSchoolWeek(today = new Date()) {
  const dow = today.getDay();
  return mondayOf(dow === 6 ? addDays(today, 2) : dow === 0 ? addDays(today, 1) : today);
}
export function time12(hhmm) {
  if (!hhmm) return '';
  const [h, m] = hhmm.split(':').map(Number);
  return `${((h + 11) % 12) + 1}:${String(m).padStart(2, '0')} ${h < 12 ? 'AM' : 'PM'}`;
}
export function longDate(isoDate) {
  return fromIso(isoDate).toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric' });
}
export function apiError(e) {
  const m = /^API \d+: (.*)$/s.exec(e?.message || '');
  if (!m) return e?.message || 'Something went wrong.';
  try {
    const body = JSON.parse(m[1]);
    const d = body.detail ?? body.error;
    if (Array.isArray(d)) return d.map(x => String(x.msg || '').replace(/^Value error, /, '')).join('. ');
    return String(d || m[1]);
  } catch { return m[1]; }
}
