// What a teacher is told about standards when they pick their state: at sign-up, in onboarding and in Settings.
//
// The note used to promise "<State> state standards" to every teacher, though Lulia holds only some states' lists.
// It now says one of three things, and never more than Lulia knows:
//   loaded === true   At least one list has standards. Individual classes may have gaps.
//   loaded === false  Lulia does not have them yet, and says what it uses meanwhile.
//   loaded === null   Lulia could not find out (still asking, or the request failed), so it promises neither.

/** Whether `code` is in the list `GET /standards/states` gave. `states` is null until that list is known. */
export function stateLoaded(states, code) {
  const wanted = String(code || '').trim().toUpperCase();
  if (!wanted || !Array.isArray(states)) return null;
  return states.some((row) => String(row?.state_code || '').toUpperCase() === wanted);
}

/** What Lulia uses for a state it does not have: true of every such state, so Settings says it too. */
export const MEANWHILE = 'math and English use Common Core, and science and social studies are made from your topic and grade';

const UPLOAD = ' You can also upload your own standards.';

/**
 * The note in three parts, so the page can set the middle one in bold: { before, strong, after }.
 * `name` is the state's full name ("Texas").
 */
export function standardsNote(name, loaded) {
  if (loaded === true) {
    return { before: 'Lulia has ', strong: `${name} state standards`, after: ` for some classes. Check Curriculum for your grade and subject.${UPLOAD}` };
  }
  if (loaded === false) {
    return { before: "Lulia doesn't have ", strong: `${name} standards`, after: ` yet. For now, ${MEANWHILE}.${UPLOAD}` };
  }
  return {
    before: 'Lulia uses ', strong: `${name} standards`,
    after: ` where it has them, and Common Core for math and English where it does not.${UPLOAD}`,
  };
}

/** Settings, after a teacher saves a state Lulia does not have. */
export function savedWithoutStandards(name) {
  return `Saved. Lulia doesn't have ${name} standards yet. For now, ${MEANWHILE}.`;
}

/** A state-wide catalog is separate from the edition used by a specific class. */
export function coverageLine(review) {
  switch (review?.status) {
    case 'verified': return `Verified against the ${review.edition} edition`;
    case 'unverified': return 'State standards · Edition review pending';
    case 'national_fallback': return 'National standards used for this class';
    case 'custom': return 'Your uploaded standards';
    case 'ambiguous': return 'Some codes have conflicting editions or wording. Check the source before using them.';
    case 'mixed': return 'This selection uses more than one framework';
    case 'unavailable': return 'No standards selected for this class';
    default: return '';
  }
}

/** Use the code as displayed. Only the server resolves framework aliases. */
export function standardCheck(review, code) {
  if (!['unverified', 'ambiguous'].includes(review?.status)) return '';
  switch (review.code_checks?.[code]) {
    case 'conflict': return 'Conflicting entries · Check the edition';
    case 'wording': return 'Wording differs from the state publication';
    case 'other': return 'Code absent from this state publication';
    default: return '';
  }
}

/** Keep automated source comparisons separate from human review. */
export function publicationLine(review) {
  const source = review?.publication;
  if (!source || review.status !== 'unverified') return '';
  const extra = source.unexpected.length;
  const match = `${source.matched} of ${source.expected} published codes appear in this list.`;
  const lines = [match];
  if (extra) lines.push(`${extra} other ${extra === 1 ? 'code needs' : 'codes need'} review.`);
  const differences = source.different_wording?.length;
  if (differences) {
    lines.push(`The wording differs for ${differences} ${differences === 1 ? 'code' : 'codes'}. Check the state publication before teaching.`);
  } else if (source.matching_wording === source.expected && !extra) {
    lines.push('The statements match the source text. Edition review is pending.');
  }
  return lines.join(' ');
}
