export const NOTE_LIMIT = 600;

let pendingNote;

export function appendPlanningNote(note, evidence) {
  const addition = typeof evidence === 'string' ? evidence.trim() : '';
  if (!addition) return note;
  if (note.split('\n\n').includes(addition)) return note;
  const combined = [note.trimEnd(), addition].filter(Boolean).join('\n\n');
  return combined.length <= NOTE_LIMIT ? combined : null;
}

export function queuePlanningNote(teacherId, classId, evidence) {
  if (!teacherId || !classId || typeof evidence !== 'string') return false;
  const note = evidence.trim();
  if (!note || note.length > NOTE_LIMIT) return false;
  pendingNote = { teacherId, classId, note };
  return true;
}

export function takePlanningNote(teacherId, classId) {
  if (pendingNote?.teacherId !== teacherId || pendingNote?.classId !== classId) return null;
  const note = pendingNote.note;
  pendingNote = undefined;
  return note;
}

const GOOGLE_HOSTS = new Set(['drive.google.com', 'docs.google.com', 'classroom.google.com']);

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
