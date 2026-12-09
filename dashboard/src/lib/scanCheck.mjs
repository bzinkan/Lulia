// What the Scan page says about a stack before any of it is graded (Phase 133).
// Plain functions over the report the API makes, so the page and its tests agree.

const papers = (n) => `${n} ${n === 1 ? 'paper' : 'papers'}`;
const list = (numbers) => (numbers.length < 2 ? `${numbers[0]}` : `${numbers.slice(0, -1).join(', ')} and ${numbers.at(-1)}`);

/** The pages missing from a paper, as words: "page 3", "pages 2 and 4". */
export function pagesWords(numbers) {
  return `${numbers.length === 1 ? 'page' : 'pages'} ${list(numbers)}`;
}

/** What was found in one file. */
export function fileLine(file) {
  if (file.error) return 'Could not be opened';
  if (file.duplicate) return 'The same file again, so it is read once';
  const pages = `${file.pages} ${file.pages === 1 ? 'page' : 'pages'}`;
  const bad = file.pages - file.read - file.blank;
  const lined = file.lined || 0;     // pages with no code lined up with the sheet the teacher chose (Phase 181)
  const bits = [pages];
  if (file.blank) bits.push(`${file.blank} blank`);
  if (lined) bits.push(`${lined} lined up with the sheet`);
  if (bad) bits.push(lined ? `${bad} not read` : `${bad} with no code`);
  else if (!lined) bits.push('every code read');
  if (file.black_white) bits.push('black and white');
  else if (file.low_dpi) bits.push('low resolution');
  return bits.join(' · ');
}

/**
 * What to change on the scanner next time, or null. Black and white breaks light pencil
 * into dots, so handwriting is read less well (Phase 133).
 */
export function scanTip(check) {
  const files = (check?.files || []).filter((f) => !f.duplicate && !f.error);
  const bw = files.filter((f) => f.black_white).length;
  const low = files.filter((f) => f.low_dpi && !f.black_white).length;
  if (!bw && !low) return null;
  const which = files.length > 1 ? `${bw + low === files.length ? 'These files were' : 'Some of these files were'}` : 'This file was';
  const how = bw ? 'scanned in black and white, so light pencil may not read well' : 'scanned at a low resolution, so small handwriting may not read well';
  return `${which} ${how}. You can still grade them. Next time, set the scanner to grayscale at 300 dpi.`;
}

/**
 * The one line that says whether the stack is ready:
 * { tone: 'good' | 'wait' | 'bad', title, detail }.
 */
export function headline(check) {
  if (check.error) return { tone: 'bad', title: check.error, detail: null };
  if (check.sides?.waiting) {
    return { tone: 'wait', title: 'One question before grading', detail: 'These copies have no names on them, and they were scanned one side at a time.' };
  }
  const loose = check.uncoded?.pages || 0;
  if (!check.papers && loose && !check.uncoded?.chosen) {
    // ``card``: the card for these pages asks the question, so the page shows it in place of this line.
    return { tone: 'wait', title: `${pagesCount(loose)} with no Lulia code`, detail: 'Say what they are below, and Lulia will grade them.', card: true };
  }
  if (!check.papers && check.uncoded?.chosen?.setup) {
    // A worksheet of the teacher's own that still needs its key checked and its name box: the card says so.
    return { tone: 'wait', title: 'One step before these pages are read', detail: 'Check the worksheet’s answer key and show where students write their name, below.', card: true };
  }
  if (!check.papers && check.uncoded?.error) return { tone: 'bad', title: check.uncoded.error, detail: null };
  if (!check.papers) {
    const why = (check.problems || [])[0];
    return {
      tone: 'bad',
      title: check.pages ? 'None of these pages could be matched to a sheet' : 'There are no pages in these files',
      detail: why ? why.note : null,
    };
  }
  const gone = check.papers - check.complete;
  if (!gone) {
    const one = check.sheets.length === 1 ? check.sheets[0] : null;
    const all = one && one.pages > 1 ? `, all ${one.pages} pages each` : ', every page';
    return { tone: 'good', title: `${papers(check.papers)}${all}`, detail: 'Ready to grade.' };
  }
  // The same pages from every paper; with some papers lying face down in the pile, the pages differ from one to the next.
  const half = check.sheets.find((s) => s.missing_from_all.length && s.missing_per_paper !== 'mixed');
  if (half) {
    return {
      tone: 'wait',
      title: `${papers(half.papers)} found, but ${pagesWords(half.missing_from_all)} ${half.missing_from_all.length === 1 ? 'is' : 'are'} not in these files`,
      detail: 'If you scanned one side at a time, add the scan of the other side.',
    };
  }
  if (!check.complete && check.papers > 1) {
    return { tone: 'wait', title: `${papers(check.papers)} found, and every one is missing pages`, detail: 'If you scanned one side at a time, add the scan of the other side.' };
  }
  return {
    tone: 'wait',
    title: `${check.complete} of ${papers(check.papers)} ${check.complete === 1 ? 'is' : 'are'} complete`,
    detail: `${gone === 1 ? '1 paper is' : `${gone} papers are`} missing a page. Add the missing pages, or grade now and Lulia will flag ${gone === 1 ? 'it' : 'them'} for you.`,
  };
}

/** Papers that would be graded, for one sheet or for all of them. */
export function papersToGrade(check, only) {
  if (!only) return check.papers || 0;
  return (check.sheets || []).find((s) => s.assignment_id === only)?.papers || 0;
}

/** May "Grade" be pressed? Not while a question is open or there is nothing to grade. */
export function canGrade(check, only) {
  return !!check && !check.error && !check.sides?.waiting && papersToGrade(check, only) > 0;
}

/**
 * Why "Grade" cannot be pressed, for the line under it, or null when it can be or the page already says
 * why. A grey button with no reason reads as something broken.
 */
export function gradeBlock(check, only) {
  if (!check || check.error || canGrade(check, only)) return null;
  if (check.sides?.waiting) return 'Answer the question above first.';
  const loose = check.uncoded;
  if (loose?.pages && !loose.chosen) return 'Nothing to grade yet. Start with the pages with no code, above.';
  if (loose?.chosen?.setup) return 'Nothing to grade yet. Check the answer key and the name first, above.';
  return null;
}

const pagesCount = (n) => `${n} ${n === 1 ? 'page' : 'pages'}`;

/**
 * What the card for pages with no code says (Phase 181): { title, detail }, with ``failed`` when the detail is
 * why something went wrong, so the card shows it as that. ``uncoded`` is the check's
 * ``{ pages, placed, papers, chosen, error }``; null when the stack has no such pages and nothing was chosen.
 */
export function uncodedLine(uncoded) {
  if (!uncoded || (!uncoded.pages && !uncoded.chosen)) return null;
  const title = `${pagesCount(uncoded.pages)} ${uncoded.pages === 1 ? 'has' : 'have'} no Lulia code`;
  // Whose each paper is: read from the name on it where the reader is on (Phase 189), else the teacher says.
  const whose = uncoded.reads_names
    ? 'reads the name on each paper to find the student, asking you about any it is not sure of'
    : 'then you say whose each paper is';
  if (!uncoded.chosen) {
    if (uncoded.error) return { title, detail: uncoded.error, failed: true };       // the worksheet could not be taken from the stack
    return {
      title,
      detail: `Lulia can grade them whether or not it made the sheet. Say what they are below. It lines each page up with the sheet, covers the names, grades it, and ${whose}.`,
    };
  }
  if (uncoded.chosen.setup) {
    // A worksheet of the teacher's own that still needs them: nothing is read until they have looked.
    // ``made``: the blank was taken from this stack, the second of the three steps the card listed.
    const how = uncoded.chosen.made
      ? `Step 2 of 3. Lulia took the blank “${uncoded.chosen.title}” from your copies, with nobody’s writing on it, and wrote an answer key.`
      : `“${uncoded.chosen.title}” is your own worksheet.`;
    return { title, detail: `${how} Before any page is read, check its answer key and show where students write their name.`, setup: true };
  }
  if (uncoded.error) return { title, detail: uncoded.error, failed: true };
  const where = uncoded.chosen.class_name ? ` for ${uncoded.chosen.class_name}` : '';
  const all = uncoded.placed === uncoded.pages;
  const lined = all
    ? `Every page lined up with “${uncoded.chosen.title}”${where}`
    : `${uncoded.placed} of ${pagesCount(uncoded.pages)} lined up with “${uncoded.chosen.title}”${where}`;
  const made = uncoded.papers ? `, ${uncoded.papers} ${uncoded.papers === 1 ? 'paper' : 'papers'}` : '';
  const rest = all ? '' : ' The others are listed below with why.';
  const n = uncoded.earlier || 0;
  const earlier = n
    ? ` ${n === 1 ? '1 paper was' : `${n} papers were`} printed before the sheet was changed, so ${n === 1 ? 'it is' : 'they are'} marked against the version on ${n === 1 ? 'it' : 'them'}.`
    : '';
  const names = uncoded.papers && uncoded.reads_names
    ? ' When they are graded, Lulia reads the name on each paper and asks you about any it is not sure of.'
    : '';
  // A worksheet taken from this stack: the last of the three steps is the Grade button under the card.
  const last = uncoded.papers && uncoded.chosen.made ? ' Step 3 of 3: press Grade below.' : '';
  return { title, detail: `${lined}${made}.${earlier}${rest}${names}${last}` };
}

/**
 * What a stack's pages with no code can be, as the two answers to "What are these pages?": [title, detail].
 * A teacher knows whether they made the sheet in Lulia; they do not know that a sheet Lulia did not make
 * has to be taken from the stack first, so the page never asks them to "make" anything.
 */
export const PAGE_KINDS = {
  lulia: ['A sheet I made in Lulia', 'Printed without the scan codes.'],
  other: ['Not a Lulia sheet', 'A publisher’s quiz or worksheet, or one of my own.'],
};

/**
 * The answer the question opens on: what was chosen before, what the teacher already said about the stack
 * (``said``: these are not Lulia sheets), the only one there can be, else none.
 */
export function startingKind({ chosen, sheets, said }) {
  if (chosen) return chosen.own || chosen.made ? 'other' : 'lulia';
  if (said) return 'other';
  if (!sheets) return '';
  return sheets.some((s) => !s.own) ? '' : 'other';
}

// A teacher who knows the stack is not Lulia sheets can say so before or while it is read (2026-12-08; Brian,
// watching "Reading the codes" on a publisher's quiz: can a teacher "tell lulia that it is not Lulia material
// being scanned so it skips trying to read code that isnt there?"). Lulia then gives each page only the quick
// look: a whole code is still read, and the slow searches for a damaged one are left out.
export const NOT_LULIA = {
  label: 'These are not Lulia sheets',
  about: 'A publisher’s quiz or worksheet, or one of my own. Lulia skips the search for its codes, so the pages are ready in seconds.',
  skip: 'Not Lulia sheets? Skip this',
};

/** Is the "not Lulia sheets" tick shown? Where it can matter: before anything is read, while codes are read, or once it is on. */
export function showNotLulia({ said, files, sending, codeReading }) {
  return !!said || !files || !!sending || !!codeReading;
}

/** The words beside the spinner while a stack is looked at, before anything is graded. */
export function readingLine({ lining, said }) {
  if (lining) return 'Reading the codes, and lining up the pages with no code.';
  return said ? 'Counting the pages. Lulia is not searching them for its codes, because you said these are not Lulia sheets.' : 'Reading the codes.';
}

/** The sheets one answer offers: those made in Lulia, or the teacher's own worksheets Lulia already has. */
export function kindSheets(sheets, kind) {
  return (sheets || []).filter((s) => (kind === 'other' ? !!s.own : !s.own));
}

/** Why the card's main button cannot be pressed yet, or null when it can. */
export function whyNotYet({ kind, sheet, sheetId, classId, classes }) {
  if (!kind) return 'Say what these pages are first.';
  if (kind === 'lulia' && !sheetId) return 'Choose the sheet first.';
  if (sheetId && sheet && !sheet.ready) return sheet.reason || 'This sheet cannot be graded from a scan.';
  if (!classId) {
    if (classes && !classes.length) return 'You have no class in Lulia yet. Add one in Classes, then come back.';
    // A new worksheet with one class needs no choice: the server takes the only class there is.
    if (kind === 'lulia' || sheetId || (classes || []).length > 1) return 'Choose the class first.';
  }
  return null;
}

/** The teacher's sheets for the picker: this class's first, then the rest. */
export function sheetGroups(sheets) {
  const mine = (sheets || []).filter((s) => s.in_class);
  const other = (sheets || []).filter((s) => !s.in_class);
  return [
    ...(mine.length ? [{ label: 'This class', sheets: mine }] : []),
    ...(other.length ? [{ label: mine.length ? 'Other sheets' : 'Your sheets', sheets: other }] : []),
  ];
}

/** The class a choice starts on: what was chosen, else the sheet's own class, else the class that is open. */
export function startingClass({ chosen, sheet, openClassId, classes }) {
  const known = new Set((classes || []).map((c) => c.class_id));
  for (const id of [chosen?.class_id, sheet?.class_id, openClassId]) {
    if (id && known.has(id)) return id;
  }
  return (classes || []).length === 1 ? classes[0].class_id : '';
}

export const SIDES = {
  reverse: ['Last paper first', 'I turned the whole pile over and scanned it again.'],
  same: ['Same order as the first', 'I put the pile back in order before scanning it again.'],
};
