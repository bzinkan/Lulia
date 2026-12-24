// Feedback from teachers (Phase 209): the words and small rules the Settings card and the admin page share.
// The server holds the real limits (tools/product_feedback.py); these only say them before a round trip.

export const FEEDBACK_PATH = '/api/v1/product-feedback';
export const FEEDBACK_ADMIN_PATH = '/api/v1/admin/product-feedback';
export const FEEDBACK_HERE = '/settings#feedback';
/** The window event the admin Feedback page sends when a message was answered or closed, so the menu's count follows. */
export const FEEDBACK_CHANGED = 'lulia-feedback-changed';

// What the box asks for, by the kind chosen.
const ASKS = {
  problem: 'What were you doing, and what happened instead?',
  idea: 'What do you wish Lulia did?',
  question: 'What would you like to know?',
  praise: 'What is working well for you?',
};

export function askFor(kind) {
  return ASKS[kind] || 'What would you like to tell Lulia?';
}

/** Why Send is off, in words for under the box; '' when the message can go. */
export function whyNotYet({ kind, message, max = 2000, leftToday = 1 }) {
  if (leftToday <= 0) return 'You have sent ten messages today, and Lulia has them all. You can send more tomorrow.';
  if (!kind) return 'Choose what kind of message this is.';
  const length = String(message || '').trim().length;
  if (!length) return 'Write a few words first.';
  if (length > max) return `That is ${length.toLocaleString('en-US')} characters. Keep it under ${max.toLocaleString('en-US')}, or send it in two parts.`;
  return '';
}

/** "1,940 of 2,000" once the box is nearly full; nothing before that. */
export function roomLeft(message, max = 2000) {
  const length = String(message || '').length;
  return length >= max * 0.8 ? `${length.toLocaleString('en-US')} of ${max.toLocaleString('en-US')}` : '';
}

/** What a teacher is told about one message they sent. */
export function teacherStatus(item) {
  const replies = item?.replies || [];
  const last = replies[replies.length - 1];
  if (last?.from === 'lulia') return { tone: 'answered', label: 'Lulia answered' };
  if (item?.status === 'resolved') return { tone: 'read', label: 'Read' };
  if (replies.some((r) => r.from === 'lulia')) return { tone: 'sent', label: 'You wrote back' };
  return { tone: 'sent', label: 'Sent' };
}

/** What was said after a message went, names left out or not. */
export function sentNotice(namesRemoved) {
  return namesRemoved
    ? "Thank you. Your message is in. Lulia left a student's name out of it before saving it."
    : 'Thank you. Your message is in, and it will be read.';
}

export function labelOf(list, id) {
  return (list || []).find((entry) => entry.id === id)?.label || '';
}

/** "Mon, Dec 23" this year, with the year otherwise. */
export function dayOf(iso, now = new Date()) {
  const day = new Date(iso);
  if (Number.isNaN(day.getTime())) return '';
  const options = { weekday: 'short', month: 'short', day: 'numeric' };
  if (day.getFullYear() !== now.getFullYear()) options.year = 'numeric';
  return day.toLocaleDateString('en-US', options);
}

// ---------------------------------------------------------------- the admin page

/** "grade 5 Math · OH · Chrome on a Chromebook": what the console shows under a teacher's name. */
export function teachesLine(item) {
  const teaches = [item?.grade ? `grade ${item.grade}` : '', item?.subject || ''].filter(Boolean).join(' ');
  return [teaches, item?.teacher?.state || '', item?.browser || ''].filter(Boolean).join(' · ');
}

/** The filter's query string; an empty choice is left out. */
export function inboxQuery({ status = '', kind = '', area = '' } = {}) {
  const params = new URLSearchParams();
  if (status) params.set('status', status);
  if (kind) params.set('kind', kind);
  if (area) params.set('area', area);
  const text = params.toString();
  return text ? `${FEEDBACK_ADMIN_PATH}?${text}` : FEEDBACK_ADMIN_PATH;
}

/** "3 problems · 1 idea" for one part of Lulia, most serious first. */
export function areaLine(entry) {
  const words = [['problem', 'problem', 'problems'], ['question', 'question', 'questions'],
    ['idea', 'idea', 'ideas'], ['praise', 'like', 'likes']];
  return words.filter(([key]) => entry?.[key] > 0)
    .map(([key, one, many]) => `${entry[key]} ${entry[key] === 1 ? one : many}`).join(' · ');
}
