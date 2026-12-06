// Shared constants and date helpers for the teacher calendar (Phase 50).
import { studioMaterialLabel } from '@/lib/studio.mjs';
import { kindColour, kindLabel, kindOf } from '@/lib/materialKinds.mjs';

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
// A day the open class keeps for the teacher's own plans (Phase 169): this class only, never the whole Calendar.
export const OWN_DAY = { id: 'own_day', label: 'My own plans', color: '#4E8C96' };
export const OWN_DEFAULT_LABEL = 'Your own plans';
export function ownLabel(ownDay) {
  return ownDay?.label && ownDay.label !== OWN_DEFAULT_LABEL ? ownDay.label : OWN_DAY.label;
}

export const ITEM_KINDS = [
  { id: 'note',     label: 'Note',     color: '#E9C93F' },
  { id: 'reminder', label: 'Reminder', color: '#D86C52' },
  { id: 'meeting',  label: 'Meeting',  color: '#4E8C96' },
  { id: 'event',    label: 'Event',    color: '#8C5A82' },
];
export const ITEM_KIND_BY_ID = Object.fromEntries(ITEM_KINDS.map(k => [k.id, k]));

// A material's [kind, colour, label] (Phase 154: a kind in words with its own icon, components/MaterialBadge.jsx,
// in place of a letter). `job` is a worksheet's own job: a reteach, challenge or fluency sheet (decision 63).
export function materialKind(templateId, delivery, job, environment) {
  const kind = kindOf(templateId, delivery, job);
  const label = kindLabel(kind, templateId);
  return [kind, kindColour(kind), environment === 'high_school' ? studioMaterialLabel(kind, label, templateId) : label];
}

// Local-date helpers, shared with Next Week.
export { iso, addDays, mondayOf, currentSchoolWeek } from '@/lib/schoolWeek.mjs';
export function fromIso(s) { return new Date(`${s}T00:00:00`); }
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
