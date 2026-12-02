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
  const bits = [pages];
  if (file.blank) bits.push(`${file.blank} blank`);
  bits.push(bad ? `${bad} with no code` : 'every code read');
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

export const SIDES = {
  reverse: ['Last paper first', 'I turned the whole pile over and scanned it again.'],
  same: ['Same order as the first', 'I put the pile back in order before scanning it again.'],
};
