// What a material can become in the teacher's Google Drive (Phase 90), and what to say
// when it is there. Plain functions, so the page code and the tests share them.

export const GOOGLE_PLACES = {
  doc: 'Google Docs', slides: 'Google Slides', sheet: 'Google Sheets', form: 'Google Forms',
  student_slides: 'Google Slides',
};

const NOT_SHEETS = new Set(['label_diagram', 'interactive']);

/**
 * A sheet can save its existing questions as student slides or start a new teaching deck.
 * Finished decks, student slides and board pictures save directly to Google Slides.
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
    { kind: 'student_slides', label: 'Google Slides' },
    { kind: 'slides', label: 'Make teaching slides and save', needsDeck: true },
  ];
}

/** The line shown once Google has the file: what was made and the link to open it. */
export function googleResult(kind, r = {}) {
  if (kind === 'form') {
    if (r.verification_pending) {
      return {
        message: 'Lulia could not verify the saved draft. Review the questions, images, answers and points in Forms before publishing.',
        url: r.url || null, link: 'Review the draft', student: null,
      };
    }
    const parts = [r.existing ? 'This sheet already has a Google Form.' : r.draft ? 'Google Form draft saved.' : 'Google Form made.'];
    if (!r.existing) {
      const graded = Number(r.graded || 0);
      const manual = Number(r.manual || 0);
      parts.push(`${graded === 1 ? '1 question marks itself' : `${graded} questions mark themselves`}${manual ? `, ${manual} for you to mark in Forms` : ''}.`);
      // Google refused these as written, so they went in as plain text with a box to write in.
      const plain = Number(r.plain || 0);
      if (plain) parts.push(`Google would not take ${plain === 1 ? '1 item' : `${plain} items`} as written, so ${plain === 1 ? 'it is' : 'they are'} in the Form as plain text. Check ${plain === 1 ? 'it' : 'them'} there.`);
      if (plain && 'review_questions' in r) {
        const numbers = r.review_questions?.join(', ');
        parts.push(numbers ? `The Form is unpublished. Review question numbers ${numbers} before publishing.`
          : 'The Form is unpublished. Review the changed items before publishing.');
      }
      if (r.publication_pending) parts.push('Google did not confirm publication. Check the Form before sharing.');
      const missing = Number(r.pictures_missing || 0);
      if (r.drawings_pending) parts.push('The Form is unpublished. Add the missing question visuals before sharing.');
      else if (missing) parts.push(`${missing} image${missing === 1 ? '' : 's'} could not go in. Check the Form.`);
      if (r.draft && !plain && !r.drawings_pending) parts.push('Review the draft in Forms and select Publish when ready.');
    }
    if (r.existing && !r.responder_url) parts.push('Check the saved Form and its publication settings before sharing.');
    // `student` is the link students answer at; an unpublished Form has none yet.
    const withheld = r.draft || r.publication_pending || r.drawings_pending || Number(r.pictures_missing) > 0
      || Number(r.plain) > 0 || r.review_questions?.length;
    return { message: parts.join(' '), url: r.url || null, link: r.draft ? 'Review the draft' : 'Open the Form',
      student: withheld ? null : r.responder_url || null };
  }
  const place = GOOGLE_PLACES[kind] || 'Google Drive';
  return {
    message: r.existing ? 'Already in your Google Drive.' : `Saved to ${place}.`,
    url: r.url || null,
    link: `Open in ${place}`,
  };
}

/**
 * The save a turn's reply asks the page to start by itself (Phase 200): a quiz asked for as a Google Form is made
 * into one as soon as it is ready, with no second press. `{ kind, assignmentId, quiet }`, or null. Only a Form:
 * a Google Doc and Google Slides still wait for the teacher's press. `quiet` means Google's permission page is
 * never opened by it; the teacher is told to press the button instead.
 */
export function saveNowRun(message) {
  if (message?.save_now !== 'form' || !message?.artifact_id) return null;
  return { kind: 'form', assignmentId: message.artifact_id, quiet: true };
}

const BUTTON_NAMES = { form: 'Google Form', doc: 'Google Doc', slides: 'Google Slides', student_slides: 'Google Slides' };

/** Said when a save Lulia started by itself finds that Google has to ask the teacher first. */
export function needsOkLine(kind) {
  return `Google needs your OK before Lulia can make this. Press ${BUTTON_NAMES[kind] || 'the Google button'} and allow it.`;
}

/** What a Google button says while its save is running. */
export function savingLabel(kind) {
  return kind === 'form' ? 'Making the Form…' : 'Saving…';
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
