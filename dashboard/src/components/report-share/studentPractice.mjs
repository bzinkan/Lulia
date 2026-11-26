import { catalog } from './reportEvidence.mjs';
import { instructionalSkillForItem, validReportPeriod } from './reportImport.mjs';

const catalogEntries = Object.values(catalog);
export const instructionalSkills = catalogEntries.map(([label]) => label).sort();
export const MAX_PRACTICE_TITLE = 120;

// The learner list exists only in the browser, for the teacher to match to the Lulia roster.
export function learnersInClass(report, classLabel) {
  const people = new Map();
  const nameKeys = new Map();
  for (const row of report.records) {
    if (row.classLabel !== classLabel) continue;
    const key = (row.stableId ? 'id:' : 'name:') + row.student;
    if (!people.has(key)) people.set(key, {key, label:row.sourceName, ambiguous:false, canConfirmSingleLearner:false, records:[]});
    const person = people.get(key);
    const first = person.records[0];
    if (first && (first.displayName !== row.displayName || (!row.stableId && first.sourceSlot !== row.sourceSlot))) {
      person.ambiguous = true;
    }
    person.records.push(row);
    if (!nameKeys.has(row.displayName)) nameKeys.set(row.displayName, new Set());
    nameKeys.get(row.displayName).add(key);
  }
  for (const keys of nameKeys.values()) {
    if (keys.size < 2) continue;
    const mixed = [...keys].some(key => !people.get(key).records[0].stableId);
    for (const key of keys) {
      const person = people.get(key);
      if (mixed) person.ambiguous = true;
      else person.label = person.records[0].sourceName + ' · ' + person.records[0].student;
    }
  }
  // Quill lets teachers filter the Data Export to a single student. Only
  // an entire file consistent with that filter can be resolved this way.
  if (report.provider === 'quill' && !report.omitted && people.size === 1) {
    const [person] = people.values();
    person.canConfirmSingleLearner = person.ambiguous && !person.records[0].stableId &&
      person.records.length === report.records.length;
  }
  return [...people.values()].sort((a, b) => a.label.localeCompare(b.label));
}

export function practiceForLearner(person, dated, target, filteredToOneStudent = false, filters) {
  const result = {items:[], unscored:0, ambiguous:0, invalidDate:0, recommended:null};
  if (!person || (person.ambiguous && !(person.canConfirmSingleLearner && filteredToOneStudent))) return result;
  const byItem = new Map();
  for (const row of person.records) {
    if (dated && !row.date) { result.invalidDate++; continue; }
    const grade = row.grade || filters?.grade;
    const subject = row.subject || filters?.subject;
    const item = filters && row.itemTitle ? [row.itemTitle,grade && 'Grade ' + grade,subject].filter(Boolean).join(' · ') : row.skill;
    if (!byItem.has(item)) byItem.set(item, []);
    if (row.score !== null) byItem.get(item).push(row);
  }
  for (const [item, rows] of byItem) {
    if (!rows.length) { result.unscored++; continue; }
    const date = rows.reduce((last, row) => row.date > last ? row.date : last, '');
    const scores = new Set(rows.filter(row => row.date === date).map(row => row.score));
    if (scores.size !== 1) { result.ambiguous++; continue; }
    result.items.push({item, skill:instructionalSkillForItem(item), score:[...scores][0], date});
  }
  result.items.sort((a, b) => a.score - b.score || a.item.localeCompare(b.item));
  result.recommended = result.items.find(item => item.score < target) || null;
  return result;
}

function publicTitle(value, privateNames, limit = MAX_PRACTICE_TITLE) {
  if (typeof value !== 'string') return null;
  const ref = value.trim();
  const privateOrLink = /@|:\/\/|\bwww\.|\b[\w-]+\.[a-z]{2,}\b|[<>]|\d{6,}|\b\d{3}-\d{2}-\d{4}\b|\b\d{3}[-. ]\d{3}[-. ]\d{4}\b|\b(?:student|learner|roster)[\s_-]*(?:name|number|id|#|:)/i;
  const words = text => text.toLowerCase().match(/[\p{L}\p{N}]+/gu)?.join(' ') || '';
  const normalized = ' ' + words(ref) + ' ';
  if (privateNames.some(name => name && words(name) && normalized.includes(' ' + words(name) + ' '))) return null;
  return ref.length > 0 && ref.length <= limit && /\p{L}/u.test(ref) &&
    !/[\p{C}\p{Zl}\p{Zp}]/u.test(ref) && !privateOrLink.test(ref) ? ref : null;
}

export function trackableItem(item, privateNames) {
  return Boolean(publicTitle(item,privateNames,180));
}

export function reviewedPractice({provider, student_id, skill, practice_ref, evidence_kind, baseline}, privateNames = []) {
  if (!['ixl','quill'].includes(provider) || !['export','diagnostic'].includes(evidence_kind) ||
      !/^[\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12}$/i.test(student_id) ||
      typeof practice_ref !== 'string') return null;
  const goal = publicTitle(skill, privateNames);
  const ref = practice_ref.trim();
  const reference = provider === 'quill' ? publicTitle(ref, privateNames) : /^[a-z0-9]{3}$/i.test(ref) && ref.toUpperCase();
  if (!goal || !reference) return null;
  const plan = {provider, student_id, skill:goal, practice_ref:reference, evidence_kind};
  if (baseline) {
    const {item,score,target,date_from,date_to} = baseline;
    if (evidence_kind !== 'export' || !trackableItem(item,privateNames) || !validReportPeriod(date_from,date_to) ||
        ![score,target].every(n => Number.isFinite(n) && n >= 0 && n <= 100) ||
        (provider === 'ixl' && !Number.isInteger(score))) return null;
    plan.baseline = {item:item.trim(),score,target,date_from,date_to};
  }
  return plan;
}
