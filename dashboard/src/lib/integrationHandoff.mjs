export const NOTE_LIMIT = 600;

// Tab memory only. Scope both sides of a dashboard/Next Week navigation to the same account and class.
const pendingNotes = new Map();
const planningNotes = new Map();

function scope(teacherId, classId) {
  return teacherId && classId ? JSON.stringify([teacherId, classId]) : null;
}

export function currentPlanningNote(teacherId, classId) {
  return planningNotes.get(scope(teacherId, classId)) ?? '';
}

export function rememberPlanningNote(teacherId, classId, note) {
  const key = scope(teacherId, classId);
  if (!key) return;
  if (note) planningNotes.set(key, note);
  else planningNotes.delete(key);
}

function paragraphBreak(note) {
  if (!note || note.endsWith('\n\n')) return '';
  return note.endsWith('\n') ? '\n' : '\n\n';
}

export function planningNoteCapacity(note) {
  return Math.max(0, NOTE_LIMIT - note.length - paragraphBreak(note).length);
}

export function appendPlanningNote(note, evidence) {
  const addition = typeof evidence === 'string' ? evidence.trim() : '';
  if (!addition) return note;
  const existing = new Set(note.split('\n\n'));
  const newParagraphs = [...new Set(addition.split('\n\n').filter(Boolean))].filter((item) => !existing.has(item));
  if (!newParagraphs.length) return note;
  const combined = note + paragraphBreak(note) + newParagraphs.join('\n\n');
  return combined.length <= NOTE_LIMIT ? combined : null;
}

export function queuePlanningNote(teacherId, classId, evidence) {
  const key = scope(teacherId, classId);
  if (!key || typeof evidence !== 'string') return false;
  const note = evidence.trim();
  if (!note || note.length > NOTE_LIMIT) return false;
  if (pendingNotes.has(key) && pendingNotes.get(key) !== note) return false;
  pendingNotes.set(key, note);
  return true;
}

export function peekPlanningNote(teacherId, classId) {
  return pendingNotes.get(scope(teacherId, classId)) ?? null;
}

export function finishPlanningNote(teacherId, classId, expected) {
  const key = scope(teacherId, classId);
  return Boolean(key && expected && pendingNotes.get(key) === expected && pendingNotes.delete(key));
}

// Commit the note before consuming the evidence. A full note leaves both intact for review.
export function acceptPlanningNote(teacherId, classId, expected, selected = expected) {
  if (!expected || !selected?.trim() || peekPlanningNote(teacherId, classId) !== expected) return null;
  const combined = appendPlanningNote(currentPlanningNote(teacherId, classId), selected);
  if (combined === null) return null;
  rememberPlanningNote(teacherId, classId, combined);
  finishPlanningNote(teacherId, classId, expected);
  return combined;
}

const GOOGLE_HOSTS = new Set(['drive.google.com', 'docs.google.com', 'classroom.google.com']);

export function defaultClassroomCourse(linked, active, requested, requireChoice) {
  if (!requested) return !requireChoice && linked.length === 1 ? linked[0].id : '';
  const normalize = text => String(text || '').trim().toLowerCase().replace(/\s+/g, ' ');
  const name = normalize(requested);
  const matches = (active || []).filter(c =>
    [c.id, c.name, c.section, c.section && c.name + ' ' + c.section, c.section && c.name + ' — ' + c.section]
      .some(label => label && normalize(label) === name));
  return matches.length === 1 && linked.some(c => c.id === matches[0].id) ? matches[0].id : '';
}

export function allowedGoogleUrl(value) {
  try {
    const url = new URL(value);
    return url.protocol === 'https:' && !url.port && !url.username && !url.password && GOOGLE_HOSTS.has(url.hostname)
      ? url.href
      : null;
  } catch {
    return null;
  }
}

export function classroomWorkId(input) {
  const value = input.trim();
  if (/^\d{1,40}$/.test(value)) return value;
  const safe = allowedGoogleUrl(value);
  if (!safe) return null;
  const url = new URL(safe);
  if (url.hostname !== 'classroom.google.com') return null;
  const id = url.pathname.match(/^\/c\/[^/]+\/a\/([A-Za-z0-9_-]+)(?:\/|$)/)?.[1];
  if (/^\d{1,40}$/.test(id ?? '')) return id;
  try {
    const decoded = atob(id.replaceAll('-', '+').replaceAll('_', '/'));
    return /^\d{1,40}$/.test(decoded) ? decoded : null;
  } catch {
    return null;
  }
}

export function integrationError(error) {
  const fallback = 'Lulia couldn’t complete that Google request. Try again.';
  const match = String(error?.message ?? '').match(/^API (\d+): ([\s\S]*)$/);
  if (!match) return { code: '', message: fallback };
  try {
    const { detail } = JSON.parse(match[2]);
    const message = typeof detail === 'string' ? detail : detail?.message;
    return {
      code: detail?.code || '',
      message: typeof message === 'string' && message.length <= 400 ? message : fallback,
    };
  } catch {
    return { code: '', message: fallback };
  }
}
