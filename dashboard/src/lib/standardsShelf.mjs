// What the standards tabs of Curriculum show (Phase 124): a state's list, and the teacher's uploads.
import { standardCheck } from './stateStandards.mjs';

const count = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

/** "13 standards · 4 taught · 9 with HMH lessons · 6 with sheets". Nothing is said about a zero but what is taught. */
export function totalsLine(totals) {
  if (!totals?.standards) return '';
  return [count(totals.standards, 'standard'), `${totals.taught} taught`,
    totals.with_hmh && `${totals.with_hmh} with HMH lessons`,
    totals.with_sheets && `${totals.with_sheets} with sheets`].filter(Boolean).join(' · ');
}

// The local-list shortcut belongs to the teacher’s home state. A different state
// is for browsing only. Only a complete row-by-row conflict check can say that
// every code is on hold. Wording differences alone do not block a whole list.
export function localListReason({ home_state, state_code, class_grade, subject, coverage, units, is_fallback }) {
  if (!home_state || state_code !== home_state || is_fallback || !class_grade || !subject
      || !Array.isArray(units) || !coverage?.key) return '';
  const [state, grade, discipline, course] = coverage.key.split('/');
  if (state !== state_code || !grade || !discipline || course !== undefined) return '';
  if (coverage.status === 'unavailable' && coverage.count === 0 && units.length === 0) return 'empty';
  if (coverage.status !== 'ambiguous') return '';
  const rows = units.flatMap(unit => unit.standards);
  return rows.length && rows.length === coverage.count && rows.every(row =>
    row?.tier === 'state' && row.code && coverage.code_checks?.[row.code] === 'conflict') ? 'conflicts' : '';
}

/** What the class has on one standard: "2 HMH lessons · 1 sheet · In My Plan: Module 6". */
export function coverLine(standard) {
  return [standard.hmh?.length && count(standard.hmh.length, 'HMH lesson'),
    standard.sheets && count(standard.sheets, 'sheet'),
    standard.plan?.length && `In My Plan: ${standard.plan.slice(0, 2).join(', ')}${standard.plan.length > 2 ? ` and ${standard.plan.length - 2} more` : ''}`]
    .filter(Boolean).join(' · ');
}

/** Search topics and codes, optionally filtering by teaching status or edition checks. */
export function searchStandards(units, query, { onlyOpen = false, checkReview = null } = {}) {
  const words = String(query || '').toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length && !onlyOpen && !checkReview) return units || [];
  return (units || []).map((unit) => ({
    ...unit,
    standards: unit.standards.filter((s) => (!checkReview || standardCheck(checkReview, s.code)) &&
      (!onlyOpen || !s.taught) && words.every((word) =>
      [unit.name, unit.strand, s.code, s.description, ...(s.hmh || []).map((h) => h.title)].filter(Boolean).join(' ').toLowerCase().includes(word))),
  })).filter((unit) => unit.standards.length);
}

/** How many of a unit's standards are taught. */
export const unitProgress = (unit) => ({ total: unit.standards.length, taught: unit.standards.filter((s) => s.taught).length });

/** What an upload did, for the teacher: how many it read, and what it could not. */
export function uploadText(result) {
  if (!result) return '';
  const parts = [`${count(result.standards_loaded || 0, 'standard')} added from ${result.name || 'your file'}.`];
  if (result.parts_failed) parts.push(`${result.parts_failed} of the file’s ${count(result.parts, 'part')} could not be read, so some standards may be missing. Upload it again to retry.`);
  if (result.truncated) parts.push('The file is longer than Lulia reads at once, so its last pages were left out. Upload them as a second file.');
  return parts.join(' ');
}

/** The state a class's tab shows: the one picked on this computer while Lulia still has it, else the teacher's own. */
export function stateFor(picked, home, states) {
  return picked && (!states?.length || states.includes(picked)) ? picked : home || null;
}

export const stateKey = (classId) => `lulia.curriculum.state.${classId}`;
