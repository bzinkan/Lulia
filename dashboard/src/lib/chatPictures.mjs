// What a teacher attaches to a chat to show Lulia what they want (Phase 144: pictures; Phase 185: a PDF or a Word
// file too): which files a paste, a drop or the chooser holds, which of them Lulia takes, and what to say about the
// rest. No React here, so it is tested with node.

import { plainError } from './plainError.mjs';

export const MAX_PICTURES = 4;                       // things in one message, as the server allows
export const MAX_BYTES = 12 * 1024 * 1024;           // a picture
export const MAX_DOC_BYTES = 20 * 1024 * 1024;       // a PDF or a Word file
export const PICTURE_TYPES = ['image/png', 'image/jpeg', 'image/webp', 'image/gif'];
export const PDF = 'application/pdf';
export const WORD = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document';
export const ACCEPT = [...PICTURE_TYPES, PDF, WORD, '.pdf', '.docx'].join(',');
export const NOTE = 'Lulia reads it to see what you want, and makes its own like it. Leave out anything with a student’s name on it.';
export const NEEDS_WORDS = 'Say what to do with it.';
export const WHAT_IT_TAKES = 'Lulia reads pictures, PDFs and Word files (.docx) here.';

const extension = (file) => String(file?.name || '').toLowerCase().match(/\.([a-z0-9]+)$/)?.[1] || '';

export function isPicture(file) {
  return !!file && PICTURE_TYPES.includes(String(file.type || '').toLowerCase());
}

/** A PDF or a Word file. Some browsers give a dropped file no type, so its name decides then. */
export function isDocument(file) {
  if (!file) return false;
  const type = String(file.type || '').toLowerCase();
  if (type === PDF || type === WORD) return true;
  return !type && ['pdf', 'docx'].includes(extension(file));
}

/** What the tray calls a file: "picture", "pdf" or "word"; null when Lulia does not read it. */
export function kindOf(file) {
  if (isPicture(file)) return 'picture';
  if (!isDocument(file)) return null;
  return String(file.type || '').toLowerCase() === PDF || extension(file) === 'pdf' ? 'pdf' : 'word';
}

const attachable = (file) => isPicture(file) || isDocument(file);

/**
 * The files in a paste or a drop that Lulia reads. A paste that also holds words is words: text copied from Word or
 * a spreadsheet comes with a picture of itself, and the teacher meant the text.
 */
export function picturesFrom(transfer, { paste = false } = {}) {
  if (!transfer) return [];
  if (paste) {
    let words = '';
    try { words = transfer.getData?.('text/plain') || ''; } catch { words = ''; }
    if (words.trim()) return [];
  }
  const out = [];
  const add = (file) => { if (attachable(file) && !out.includes(file)) out.push(file); };
  for (const item of Array.from(transfer.items || [])) {
    if (item && item.kind === 'file') add(item.getAsFile?.());
  }
  if (!out.length) for (const file of Array.from(transfer.files || [])) add(file);
  return out;
}

/** Whether something dragged over the box could hold a file at all (the files themselves are hidden until the drop). */
export function carriesFiles(transfer) {
  return Array.from(transfer?.types || []).includes('Files');
}

const tooBig = (file) => file.size > (isPicture(file) ? MAX_BYTES : MAX_DOC_BYTES);

/**
 * Which of the chosen files are taken, with room for `have` already there, and one plain sentence about the rest.
 * `chosen` is what the teacher picked, whatever it was.
 */
export function takeFiles(chosen, have = 0) {
  const files = Array.from(chosen || []);
  const readable = files.filter(attachable);
  const small = readable.filter(file => !tooBig(file));
  const room = Math.max(0, MAX_PICTURES - have);
  const take = small.slice(0, room);
  let problem = null;
  if (small.length > room) problem = `Up to ${MAX_PICTURES} files or pictures in one message.`;
  else if (readable.length > small.length) {
    problem = readable.some(f => isPicture(f) && tooBig(f))
      ? 'That picture is over 12 MB. A screenshot of the part you need is enough.'
      : 'That file is over 20 MB. Save the pages you need as their own PDF.';
  } else if (files.some(f => extension(f) === 'doc')) {
    problem = 'This is an older Word file (.doc). Save it as .docx or PDF, and attach that.';
  } else if (files.length > readable.length) problem = WHAT_IT_TAKES;
  return { take, problem };
}

/** The ids to send with a message: the files that finished uploading. */
export function readyIds(pictures) {
  return (pictures || []).filter(p => p.status === 'ready' && p.id).map(p => p.id);
}

export function stillUploading(pictures) {
  return (pictures || []).some(p => p.status === 'uploading');
}

/** Whether Send may be pressed. In Next Week a file always needs words beside it. */
export function canSend(text, pictures, { wordsNeeded = false } = {}) {
  if (stillUploading(pictures)) return false;
  const words = !!String(text || '').trim();
  return words || (!wordsNeeded && readyIds(pictures).length > 0);
}

/** A file's tile: its kind's word and, for a document, how many pages Lulia keeps of it. */
export function tileLabel(picture) {
  if (!picture || picture.kind === 'picture' || !picture.kind) return '';
  const word = picture.kind === 'pdf' ? 'PDF' : 'Word';
  const pages = Number(picture.pages) || 0;
  return pages > 1 ? `${word} · ${pages} pages` : word;
}

/** What to say when a file did not upload: the server's own sentence, else the fallback (plainError, Phase 141). */
export function uploadProblem(error, fallback = 'Lulia couldn’t take that file. Try again.') {
  return plainError(error, fallback);
}
