// What a material can become in the teacher's Google Drive (Phase 90), and what to say
// when it is there. Plain functions, so the page code and the tests share them.

export const GOOGLE_PLACES = {
  doc: 'Google Docs', slides: 'Google Slides', sheet: 'Google Sheets', form: 'Google Forms',
  student_slides: 'Google Slides',
};

const NOT_SHEETS = new Set(['label_diagram', 'interactive']);

/**
 * The Google buttons for one material. A sheet becomes a Google Form, a Google Doc or
 * (through its teaching slides) Google Slides; a deck becomes Google Slides; student
 * slides go to Google Slides as they are, and so do a teacher guide's board pictures. An online activity has no Google copy.
 */
export function googleChoicesFor(templateId) {
  const template = String(templateId || 'worksheet');
  if (NOT_SHEETS.has(template)) return [];
  // A teacher guide's board pictures (Phase 119); the guide itself stays a page to print.
  if (template === 'teacher_guide') return [{ kind: 'slides', label: 'Google Slides' }];
  // Key terms (Phase 184) are a page of words and what they mean: a Doc, never a Form or slides.
  if (template === 'key_terms') return [{ kind: 'doc', label: 'Google Doc' }];
  if (template === 'slide_deck') return [{ kind: 'slides', label: 'Google Slides' }];
  if (template === 'student_slides') return [{ kind: 'student_slides', label: 'Google Slides' }];
  return [
    { kind: 'form', label: 'Google Form' },
    { kind: 'doc', label: 'Google Doc' },
    { kind: 'slides', label: 'Google Slides', needsDeck: true },
  ];
}

/** The line shown once Google has the file: what was made and the link to open it. */
export function googleResult(kind, r = {}) {
  if (kind === 'form') {
    const parts = [r.existing ? 'This sheet already has a Google Form.' : 'Google Form made.'];
    if (!r.existing) {
      const graded = Number(r.graded || 0);
      const manual = Number(r.manual || 0);
      parts.push(`${graded === 1 ? '1 question marks itself' : `${graded} questions mark themselves`}${manual ? `, ${manual} for you to mark in Forms` : ''}.`);
      // Google refused these as written, so they went in as plain text with a box to write in.
      const plain = Number(r.plain || 0);
      if (plain) parts.push(`Google would not take ${plain === 1 ? '1 item' : `${plain} items`} as written, so ${plain === 1 ? 'it is' : 'they are'} in the Form as plain text. Check ${plain === 1 ? 'it' : 'them'} there.`);
      const missing = Number(r.pictures_missing || 0);
      if (r.drawings_pending) parts.push('The Form is unpublished. Add the missing question visuals before sharing.');
      else if (missing) parts.push(`${missing} image${missing === 1 ? '' : 's'} could not go in. Check the Form.`);
    }
    return { message: parts.join(' '), url: r.url || null, link: 'Open the Form' };
  }
  const place = GOOGLE_PLACES[kind] || 'Google Drive';
  return {
    message: r.existing ? 'Already in your Google Drive.' : `Saved to ${place}.`,
    url: r.url || null,
    link: `Open in ${place}`,
  };
}

/** The code inside an apiFetch error ("API 409: {detail: {code}}"), or ''. */
export function googleErrorCode(error) {
  const match = String(error?.message ?? '').match(/^API \d+: ([\s\S]*)$/);
  try { return JSON.parse(match?.[1] ?? '{}')?.detail?.code || ''; } catch { return ''; }
}

/** True when the teacher has to give Google permission first. */
export function needsGooglePermission(error) {
  return ['disconnected', 'reconnect'].includes(googleErrorCode(error));
}
