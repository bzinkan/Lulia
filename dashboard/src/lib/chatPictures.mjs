// Pictures pasted into a chat (Phase 144): which files a paste or a drop holds, which of them Lulia takes, and what
// to say about the rest. No React here, so it is tested with node.

import { plainError } from './plainError.mjs';

export const MAX_PICTURES = 4;                       // in one message, as the server allows
export const MAX_BYTES = 12 * 1024 * 1024;
export const PICTURE_TYPES = ['image/png', 'image/jpeg', 'image/webp', 'image/gif'];
export const ACCEPT = PICTURE_TYPES.join(',');
export const NOTE = 'Lulia reads the picture to see what you want, and makes its own from it. Leave out anything with a student’s name on it.';
export const NEEDS_WORDS = 'Say what to do with the picture.';

export function isPicture(file) {
  return !!file && PICTURE_TYPES.includes(String(file.type || '').toLowerCase());
}

/**
 * The picture files in a paste or a drop. A paste that also holds words is words: text copied from Word or a
 * spreadsheet comes with a picture of itself, and the teacher meant the text.
 */
export function picturesFrom(transfer, { paste = false } = {}) {
  if (!transfer) return [];
  if (paste) {
    let words = '';
    try { words = transfer.getData?.('text/plain') || ''; } catch { words = ''; }
    if (words.trim()) return [];
  }
  const out = [];
  const add = (file) => { if (isPicture(file) && !out.includes(file)) out.push(file); };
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

/**
 * Which of the chosen files are taken, with room for `have` already there, and one plain sentence about the rest.
 * `chosen` is what the teacher picked, pictures or not.
 */
export function takeFiles(chosen, have = 0) {
  const files = Array.from(chosen || []);
  const pictures = files.filter(isPicture);
  const small = pictures.filter(file => !(file.size > MAX_BYTES));
  const room = Math.max(0, MAX_PICTURES - have);
  const take = small.slice(0, room);
  let problem = null;
  if (small.length > room) problem = `Up to ${MAX_PICTURES} pictures in one message.`;
  else if (pictures.length > small.length) problem = 'That picture is over 12 MB. A screenshot of the part you need is enough.';
  else if (files.length > pictures.length) problem = 'Lulia reads PNG, JPG, WebP and GIF pictures here. For another file, take a screenshot of it.';
  return { take, problem };
}

/** The ids to send with a message: the pictures that finished uploading. */
export function readyIds(pictures) {
  return (pictures || []).filter(p => p.status === 'ready' && p.id).map(p => p.id);
}

export function stillUploading(pictures) {
  return (pictures || []).some(p => p.status === 'uploading');
}

/** Whether Send may be pressed. In Next Week a picture always needs words beside it. */
export function canSend(text, pictures, { wordsNeeded = false } = {}) {
  if (stillUploading(pictures)) return false;
  const words = !!String(text || '').trim();
  return words || (!wordsNeeded && readyIds(pictures).length > 0);
}

/** What to say when a picture did not upload: the server's own sentence, else the fallback (plainError, Phase 141). */
export function uploadProblem(error, fallback = 'Lulia couldn’t take that picture. Try again.') {
  return plainError(error, fallback);
}
