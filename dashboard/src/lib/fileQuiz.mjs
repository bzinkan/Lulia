// A quiz the teacher already has in a file, made a Google Form (Phase 162). What the upload window checks
// before anything is sent; the server checks again (tools/file_quiz.py).

export const ACCEPT = '.pdf,.docx,image/jpeg,image/png,image/webp';
export const MAX_MB = 20;
export const MAX_FILES = 12;       // the pages of one quiz as photos; a PDF or a Word file is one

export const CHOOSE = 'Choose the quiz: a PDF, a Word file, or a photo of each page.';
export const OLD_WORD = 'This is an older Word file (.doc). Open it in Word or Google Docs, save it as .docx or PDF, and upload that.';
export const NOT_READ = 'Lulia reads a PDF, a Word file (.docx) or photos of the pages. Save the quiz as one of those.';
export const ONE_WORD = 'Upload one Word file at a time.';
export const COULD_NOT_READ = 'Lulia could not read that file. Try again, or try a clearer copy.';

/** "pdf", "word", "old_word", "image" or "other", from the file's name and type. */
export function kindOf(file) {
  const name = String(file?.name || '').toLowerCase();
  const type = String(file?.type || '').toLowerCase();
  if (name.endsWith('.pdf') || type === 'application/pdf') return 'pdf';
  if (name.endsWith('.docx') || type.includes('wordprocessingml')) return 'word';
  if (name.endsWith('.doc') || type === 'application/msword') return 'old_word';
  if (/\.(jpe?g|png|webp)$/.test(name) || /^image\/(jpeg|png|webp)$/.test(type)) return 'image';
  return 'other';
}

/** Why these files cannot be sent, in the teacher's words, or null when they can. */
export function fileProblem(files, keyFiles = []) {
  const quiz = [...(files || [])];
  if (!quiz.length) return CHOOSE;
  for (const group of [quiz, [...(keyFiles || [])]]) {
    const kinds = group.map(kindOf);
    if (kinds.includes('old_word')) return OLD_WORD;
    if (kinds.includes('other')) return NOT_READ;
    if (kinds.includes('word') && group.length > 1) return ONE_WORD;
    if (group.length > MAX_FILES) return `Choose up to ${MAX_FILES} files at a time.`;
    const big = group.find((f) => Number(f.size || 0) > MAX_MB * 1024 * 1024);
    if (big) return `${big.name} is larger than ${MAX_MB} MB.`;
  }
  return null;
}

/** "Unit 3 Quiz.pdf", or "page1.jpg and 2 more". */
export function namesOf(files) {
  const names = [...(files || [])].map((f) => f.name).filter(Boolean);
  if (!names.length) return 'a file';
  return names.length === 1 ? names[0] : `${names[0]} and ${names.length - 1} more`;
}

/** Whether a reply in the thread should open the upload window by itself: it offers that and nothing else. */
export function opensUpload(message) {
  const actions = message?.actions || [];
  return message?.kind === 'file_quiz' && actions.length === 1 && actions[0].type === 'file_quiz';
}
